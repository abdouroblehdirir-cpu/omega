"""Backtest, prediction assembly and entry point for OMEGA (split from build_data.py)."""
from omega_data import *  # noqa: F401,F403
from omega_teams import *  # noqa: F401,F403
from omega_teams import _BAD_STAGE_RE, _BAD_TEAM_RE  # noqa: F401
from omega_core import *  # noqa: F401,F403
from omega_core import _g  # noqa: F401

class LgData:
    def __init__(self, lg, matches):
        self.lg = lg
        self.m = sorted(matches, key=lambda x: (x["ord"], x["home"]))
        self.teams = sorted({x["home"] for x in self.m} | {x["away"] for x in self.m})
        self.idx = {t: i for i, t in enumerate(self.teams)}
        self.n = len(self.teams)
        self.ord = np.array([x["ord"] for x in self.m], dtype=float)
        self.date = [x["date"] for x in self.m]
        self.hi = np.array([self.idx[x["home"]] for x in self.m], dtype=int)
        self.ai = np.array([self.idx[x["away"]] for x in self.m], dtype=int)
        self.hg = np.array([x["hg"] for x in self.m], dtype=float)
        self.ag = np.array([x["ag"] for x in self.m], dtype=float)
        self.hcn = np.array([x["hc"] if x["hc"] is not None else 0.0 for x in self.m], dtype=float)
        self.acn = np.array([x["ac"] if x["ac"] is not None else 0.0 for x in self.m], dtype=float)
        self.hyn = np.array([x["hy"] if x["hy"] is not None else 0.0 for x in self.m], dtype=float)
        self.ayn = np.array([x["ay"] if x["ay"] is not None else 0.0 for x in self.m], dtype=float)
        self.ht_valid = np.array([x["hthg"] is not None and x["htag"] is not None for x in self.m])
        self.hthg = np.array([x["hthg"] if x["hthg"] is not None else -1 for x in self.m], dtype=float)
        self.htag = np.array([x["htag"] if x["htag"] is not None else -1 for x in self.m], dtype=float)
        self.hxg = np.array([x["hxg"] for x in self.m], dtype=float)
        self.axg = np.array([x["axg"] for x in self.m], dtype=float)


def extend_ex_for_baseline(st, ex, M_ens, lam_h, lam_a, lg_share):
    ex["lg_ht_share"] = getattr(st, "lg_ht_share", 0.45)
    bm = ex["baseline_matrix"]
    ex["base_ht_matrix"] = score_matrix(st.g_home * ex["lg_ht_share"], st.g_away * ex["lg_ht_share"])
    ex["base_sh_matrix"] = score_matrix(st.g_home * (1 - ex["lg_ht_share"]), st.g_away * (1 - ex["lg_ht_share"]))
    return ex


# ---------------------------------------------------------------- backtest

def run_backtest(league_data, all_matches):
    log("preparing Elo sequences...")
    elo_pre, final_elo = compute_elo_sequence(all_matches, 22.0, 65.0, True)
    elo2_pre, final_elo2 = compute_elo_sequence(all_matches, 20.0, 60.0, False)
    for m, e1, e2 in zip(all_matches, elo_pre, elo2_pre):
        m["elo"] = e1
        m["elo2"] = e2

    weights = np.full(NM, 1.0 / NM)
    ema = np.full(NM, 1.0)
    T = 1.0
    eta, dec, burn = 16.0, 0.995, 300

    model_stat = [{"ll": 0.0, "n": 0, "hit": 0} for _ in range(NM)]
    cand_rows = []
    agg = {"n": 0, "acc": 0, "ll": 0.0, "brier": 0.0, "ou_acc": 0, "ou_n": 0, "btts_acc": 0, "btts_n": 0,
           "mk_ll": 0.0, "mk_n": 0, "mk_acc": 0}
    by_league = {lg: {"n": 0, "acc": 0, "ll": 0.0, "brier": 0.0} for lg in LG_CODES}
    by_season = {s: {"n": 0, "acc": 0, "ll": 0.0, "brier": 0.0} for s in ("2025", "2026")}
    safe_rule = {"n": 0, "hit": 0, "ev": 0.0}
    strong_rule = {"n": 0, "hit": 0, "ev": 0.0}
    value_rule = {"n": 0, "hit": 0, "profit": 0.0, "staked": 0.0}
    calib_bins = [{"lo": 0.35 + 0.05 * i, "lo2": 0.40 + 0.05 * i, "n": 0, "sp": 0.0, "hit": 0} for i in range(12)]
    bins_top = [{"n": 0, "sp": 0.0, "hit": 0} for _ in range(10)]
    series = []
    snaps = []
    recent = []
    bucket = {"n": 0, "ll": 0.0, "mk_ll": 0.0, "mk_n": 0, "acc": 0, "hit": 0}
    league_dates = {}
    for lg, D in league_data.items():
        allowed = BACKTEST_CORE if lg in CORE_CODES else BACKTEST_EXTRA
        idx = [i for i, m in enumerate(D.m) if m["season"] in allowed]
        dates = sorted({D.date[i] for i in idx})
        league_dates[lg] = (idx, dates)

    t0 = time.time()
    all_dates = sorted({d for lg in LG_CODES for d in league_dates[lg][1]})
    log(f"backtest: {len(all_dates)} match days across {len(LG_CODES)} competitions")
    for di, d in enumerate(all_dates):
        dord = datetime.strptime(d, "%Y-%m-%d").date().toordinal()
        for lg in LG_CODES:
            D = league_data[lg]
            idx, dates = league_dates[lg]
            if d not in dates:
                continue
            lo = bisect.bisect_left(D.date, d)
            hi_ = bisect.bisect_right(D.date, d)
            st = build_state(D, lo, dord)
            for i in range(lo, hi_):
                m = D.m[i]
                if m["season"] not in (BACKTEST_CORE if lg in CORE_CODES else BACKTEST_EXTRA):
                    continue
                models, ex = predict_models(st, m["home"], m["away"], m["elo"][0], m["elo"][1], m["elo2"][0], m["elo2"][1])
                mats = [models[mid][2] for mid in MODEL_IDS]
                ens = np.zeros((GRID, GRID))
                for w, M in zip(weights, mats):
                    ens += w * M
                ph, pd_, pa = mkt_1x2(ens)
                raw = np.array([ph, pd_, pa])
                cal = np.power(raw, T); cal = cal / cal.sum()
                hM, sM, _ = half_matrices(st, ens, ex)
                extend_ex_for_baseline(st, ex, ens, 0, 0, st.lg_ht_share)
                cands = candidate_probs(ens, hM, sM, ex, calibrated_1x2=cal)

                y = 0 if m["hg"] > m["ag"] else (1 if m["hg"] == m["ag"] else 2)
                yvec = np.zeros(3); yvec[y] = 1.0
                ll = -math.log(max(cal[y], 1e-9))
                brier = float(((cal - yvec) ** 2).sum())
                hit = int(int(np.argmax(cal)) == y)
                pick_p = float(cal.max())
                agg["n"] += 1; agg["acc"] += hit; agg["ll"] += ll; agg["brier"] += brier
                for coll in (by_league[lg], by_season[m["season"]]):
                    coll["n"] += 1; coll["acc"] += hit; coll["ll"] += ll; coll["brier"] += brier
                bucket["n"] += 1; bucket["ll"] += ll; bucket["hit"] += hit
                tb = min(9, max(0, int((pick_p - 0.3) / 0.05)))
                bins_top[tb]["n"] += 1; bins_top[tb]["sp"] += pick_p; bins_top[tb]["hit"] += hit

                tot_over = int(m["hg"] + m["ag"] >= 3)
                btts = int(m["hg"] > 0 and m["ag"] > 0)
                for mi, (mid, Mx) in enumerate(zip(MODEL_IDS, mats)):
                    a1 = np.array(mkt_1x2(Mx))
                    a1 = np.clip(a1, 1e-6, 1)
                    ll1 = -math.log(a1[y])
                    over = float(sum(Mx[q, r] for q in range(GRID) for r in range(GRID) if q + r >= 3))
                    over = min(max(over, 1e-6), 1 - 1e-6)
                    b = float(Mx[1:, 1:].sum()); b = min(max(b, 1e-6), 1 - 1e-6)
                    ll2 = -(math.log(over) if tot_over else math.log(1 - over))
                    ll3 = -(math.log(b) if btts else math.log(1 - b))
                    comp = 0.5 * ll1 + 0.3 * ll2 + 0.2 * ll3
                    model_stat[mi]["ll"] += comp
                    model_stat[mi]["n"] += 1
                    model_stat[mi]["hit"] += int(int(np.argmax(a1)) == y)
                    ema[mi] = dec * ema[mi] + (1 - dec) * comp
                if agg["n"] > burn:
                    ew = -eta * (ema - ema.min())
                    weights = np.exp(np.clip(ew, -50, 0))
                    weights /= weights.sum()

                logp = np.log(np.clip(raw, 1e-9, 1))
                q = np.exp(T * logp); q = q / q.sum()
                grad_T = -logp[y] + float((q * logp).sum())
                T = float(min(max(T - 0.0015 * grad_T, 0.65), 1.6))

                if m["odds"][0] is not None:
                    imp = np.array([1.0 / o for o in m["odds"]])
                    imp = imp / imp.sum()
                    mll = -math.log(max(imp[y], 1e-9))
                    agg["mk_ll"] += mll; agg["mk_n"] += 1
                    agg["mk_acc"] += int(int(np.argmax(imp)) == y)
                    bucket["mk_ll"] += mll; bucket["mk_n"] += 1

                cdict = {c[0]: c for c in cands}
                if float(ens[1:, 1:].sum()) >= 0.5:
                    agg["btts_n"] += 1; agg["btts_acc"] += btts
                else:
                    agg["btts_n"] += 1; agg["btts_acc"] += 1 - btts
                over_p = cdict["ou25:over"][3]
                agg["ou_n"] += 1; agg["ou_acc"] += int((over_p >= 0.5) == bool(tot_over))

                best_safe = None
                best_strong = None
                for key, market, side, p, base in cands:
                    if p < 0.35 or p > 0.975:
                        continue
                    ah = actual_hit(key, m)
                    if ah is None:
                        continue
                    cand_rows.append((p, int(bool(ah)), market))
                    bi = int((p - 0.40) / 0.05)
                    if 0 <= bi < len(calib_bins):
                        calib_bins[bi]["n"] += 1; calib_bins[bi]["sp"] += p; calib_bins[bi]["hit"] += int(bool(ah))
                    if p >= 0.72 and (best_safe is None or p > best_safe[3]):
                        best_safe = (key, market, side, p, base, ah)
                    if 0.58 <= p <= 0.93:
                        edge = p - base
                        if best_strong is None or edge > (best_strong[3] - best_strong[4]):
                            best_strong = (key, market, side, p, base, ah)
                    odds = None; imp_p = None
                    if key in ("ft1x2:1", "ft1x2:X", "ft1x2:2") and m["odds"][0] is not None:
                        odds = m["odds"][{"1": 0, "X": 1, "2": 2}[side]]
                        imp_p = 1.0 / odds
                    elif key == "ou25:over" and m["over25"]:
                        odds = m["over25"]; imp_p = 1.0 / odds
                    elif key == "ou25:under" and m["under25"]:
                        odds = m["under25"]; imp_p = 1.0 / odds
                    if odds and odds > 1.01:
                        if p - imp_p >= 0.04 and p >= 0.45:
                            value_rule["n"] += 1
                            value_rule["hit"] += int(bool(ah))
                            value_rule["staked"] += 1.0
                            value_rule["profit"] += (odds - 1.0) if ah else -1.0
                if best_safe:
                    safe_rule["n"] += 1; safe_rule["hit"] += int(bool(best_safe[5]))
                    safe_rule["ev"] += best_safe[3]
                if best_strong:
                    strong_rule["n"] += 1; strong_rule["hit"] += int(bool(best_strong[5]))
                    strong_rule["ev"] += best_strong[3] - best_strong[4]

                recent.append({"d": m["date"], "lg": lg, "h": m["home"], "a": m["away"], "hg": m["hg"], "ag": m["ag"],
                               "p": [r4(cal[0]), r4(cal[1]), r4(cal[2])], "pick": "1X2"[int(np.argmax(cal))], "hit": hit})
                if len(recent) > 14:
                    recent.pop(0)

                if bucket["n"] >= 400:
                    series.append({"n": agg["n"], "ll": r4(bucket["ll"] / bucket["n"]),
                                   "mk": r4(bucket["mk_ll"] / bucket["mk_n"]) if bucket["mk_n"] else None,
                                   "acc": r4(bucket["hit"] / bucket["n"])})
                    bucket = {"n": 0, "ll": 0.0, "mk_ll": 0.0, "mk_n": 0, "acc": 0, "hit": 0}
                if agg["n"] % 1000 == 0:
                    snaps.append({"n": agg["n"], "T": r4(T), "w": [r4(x) for x in weights],
                                  "acc": r4(agg["acc"] / agg["n"])})
        if di % 30 == 0:
            log(f"backtest {d} · {agg['n']} matches · {time.time()-t0:.1f}s")

    n = agg["n"]
    ll_avg = agg["ll"] / n
    log(f"backtest done: {n} matches, acc={agg['acc']/n:.3f}, LL={ll_avg:.4f}, {time.time()-t0:.1f}s")

    def rel_from_bins(bins):
        out = []
        for b in bins:
            if b["n"] > 0:
                out.append({"p": r4(b["sp"] / b["n"]), "obs": r4(b["hit"] / b["n"]), "n": b["n"]})
        return out

    top_bins = [{"lo": 0.30 + 0.05 * i, "n": b["n"], "p": r4(b["sp"] / b["n"]) if b["n"] else None,
                 "obs": r4(b["hit"] / b["n"]) if b["n"] else None} for i, b in enumerate(bins_top)]
    ece = sum(b["n"] * abs(b["sp"] / b["n"] - b["hit"] / b["n"]) for b in calib_bins if b["n"]) / max(1, sum(b["n"] for b in calib_bins))
    ece_top = sum(b["n"] * abs(b["sp"] / b["n"] - b["hit"] / b["n"]) for b in bins_top if b["n"]) / max(1, sum(b["n"] for b in bins_top))

    return {
        "summary": {
            "matches": n, "seasons": ["2025/26", "2026/27"], "leagues": len([lg for lg in LG_CODES if by_league[lg]["n"] > 0]),
            "acc": r4(agg["acc"] / n), "log_loss": r4(ll_avg), "brier": r4(agg["brier"] / n),
            "ou_acc": r4(agg["ou_acc"] / agg["ou_n"]), "btts_acc": r4(agg["btts_acc"] / agg["btts_n"]),
            "market_log_loss": r4(agg["mk_ll"] / agg["mk_n"]) if agg["mk_n"] else None,
            "market_acc": r4(agg["mk_acc"] / agg["mk_n"]) if agg["mk_n"] else None,
            "market_n": agg["mk_n"],
            "ece": r4(ece), "ece_top": r4(ece_top),
            "candidates": len(cand_rows),
        },
        "by_league": {lg: {"n": v["n"], "acc": r4(v["acc"] / max(1, v["n"])), "ll": r4(v["ll"] / max(1, v["n"])),
                           "brier": r4(v["brier"] / max(1, v["n"]))} for lg, v in by_league.items()},
        "by_season": {s: {"n": v["n"], "acc": r4(v["acc"] / max(1, v["n"])), "ll": r4(v["ll"] / max(1, v["n"]))} for s, v in by_season.items()},
        "models": [{"id": mid, "weight": r4(weights[i]), "log_loss": r4(model_stat[i]["ll"] / max(1, model_stat[i]["n"])),
                    "acc": r4(model_stat[i]["hit"] / max(1, model_stat[i]["n"]))} for i, mid in enumerate(MODEL_IDS)],
        "rules": {
            "safe": {"n": safe_rule["n"], "hit_rate": r4(safe_rule["hit"] / max(1, safe_rule["n"])), "avg_p": r4(safe_rule["ev"] / max(1, safe_rule["n"]))},
            "strong": {"n": strong_rule["n"], "hit_rate": r4(strong_rule["hit"] / max(1, strong_rule["n"])), "avg_edge": r4(strong_rule["ev"] / max(1, strong_rule["n"]))},
            "value": {"n": value_rule["n"], "hit_rate": r4(value_rule["hit"] / max(1, value_rule["n"])),
                      "roi": r4(value_rule["profit"] / max(0.001, value_rule["staked"])), "profit": r4(value_rule["profit"])},
        },
        "reliability": rel_from_bins(calib_bins),
        "reliability_top": top_bins,
        "series": series,
        "snapshots": snaps,
        "recent": recent,
    }, {"weights": weights, "T": T, "final_elo": final_elo, "final_elo2": final_elo2}


# ---------------------------------------------------------------- team stats

def build_team_stats(league_data):
    out = {}
    for lg, D in league_data.items():
        rows = [m for m in D.m if m["season"] == CURRENT_SEASON]
        stats = {}
        for t in D.teams:
            tm = [m for m in rows if m["home"] == t or m["away"] == t]
            if not tm:
                continue
            w = d = l = gf = ga = cgf = cga = yf = ya = xgf = xga = pts = 0.0
            form = []
            for m in tm:
                home = m["home"] == t
                g1, g2 = (m["hg"], m["ag"]) if home else (m["ag"], m["hg"])
                gf += g1; ga += g2; pts += 3 if g1 > g2 else (1 if g1 == g2 else 0)
                w += g1 > g2; d += g1 == g2; l += g1 < g2
                form.append("W" if g1 > g2 else ("D" if g1 == g2 else "L"))
                if m["hc"] is not None and m["ac"] is not None:
                    cgf += m["hc"] if home else m["ac"]; cga += m["ac"] if home else m["hc"]
                if m["hy"] is not None and m["ay"] is not None:
                    yf += m["hy"] if home else m["ay"]; ya += m["ay"] if home else m["hy"]
                xgf += m["hxg"] if home else m["axg"]; xga += m["axg"] if home else m["hxg"]
            n = len(tm)
            stats[t] = {"mp": n, "w": int(w), "d": int(d), "l": int(l), "pts": int(pts),
                        "gf": r4(gf / n), "ga": r4(ga / n), "cgf": r4(cgf / max(1, n)), "cga": r4(cga / max(1, n)),
                        "yf": r4(yf / max(1, n)), "ya": r4(ya / max(1, n)), "xgf": r4(xgf / n), "xga": r4(xga / n),
                        "form": "".join(form[-5:])}
        out[lg] = stats
    return out


# ---------------------------------------------------------------- prediction helpers

def select_picks(cands):
    allc = [(k, m, s, p, b) for k, m, s, p, b in cands if 0.34 <= p <= 0.972]
    safe_pool = [(k, m, s, p, b) for k, m, s, p, b in allc if 0.68 <= p <= 0.965]
    safe_pool.sort(key=lambda c: -(c[3] - (0.02 if c[1].startswith(("cn", "yc")) else 0.0)))
    strong_pool = [(k, m, s, p, b) for k, m, s, p, b in allc if 0.55 <= p <= 0.93 and p - b > 0.01]
    strong_pool.sort(key=lambda c: -(c[3] - c[4]))
    return safe_pool[:3], strong_pool[:3]


def full_prediction(D, st, h, a, weights, T, final_elo, final_elo2):
    models, ex = predict_models(st, h, a, elo_h=final_elo.get(h, 1500.0), elo_a=final_elo.get(a, 1500.0),
                                elo2_h=final_elo2.get(h, 1500.0), elo2_a=final_elo2.get(a, 1500.0))
    mats = [models[mid][2] for mid in MODEL_IDS]
    ens = np.zeros((GRID, GRID))
    for w, M in zip(weights, mats):
        ens += w * M
    ph, pd_, pa = mkt_1x2(ens)
    raw = np.array([ph, pd_, pa])
    cal = np.power(raw, T); cal = cal / cal.sum()
    lam_h, lam_a = expected_goals(ens)
    hM, sM, (lh1, la1) = half_matrices(st, ens, ex)
    extend_ex_for_baseline(st, ex, ens, 0, 0, st.lg_ht_share)
    cands = candidate_probs(ens, hM, sM, ex, calibrated_1x2=cal)
    cn = ex["corners"]; yc = ex["cards"]
    md = []
    for Mx in mats:
        x, y, z = mkt_1x2(Mx)
        md.append([r3(x), r3(y), r3(z)])
    return {
        "p": [r4(cal[0]), r4(cal[1]), r4(cal[2])], "lam": [r4(lam_h), r4(lam_a)], "ht": [r4(lh1), r4(la1)],
        "cn": [r4(cn[0]), r4(cn[1])] if cn else None, "yc": [r4(yc[0]), r4(yc[1])] if yc else None,
        "md": md, "cands": cands, "hM": hM, "sM": sM,
    }


def cross_prediction(hcode, h, acode, a, states):
    vh = states.get(hcode); va = states.get(acode)
    if vh is None or va is None:
        return None
    ih = vh.team_idx.get(h, -1); ia = va.team_idx.get(a, -1)
    if ih < 0 or ia < 0:
        return None
    vvh, vva = vh.venue, va.venue
    lh = vvh["gh"] * max(_g(vvh["ha"], ih) / vvh["gh"], 1e-6) ** 0.9 * max(_g(vva["ad"], ia) / vva["ga"], 1e-6) ** 0.9
    la = vva["ga"] * max(_g(vva["aa"], ia) / vva["ga"], 1e-6) ** 0.9 * max(_g(vvh["hd"], ih) / vvh["gh"], 1e-6) ** 0.9
    lh = min(max(lh, 0.2), 4.5); la = min(max(la, 0.2), 4.5)
    M = score_matrix(lh, la, RHO)
    p = mkt_1x2(M)
    hsh = min(max(0.5 * (_g(vh.ht_scored, ih) + _g(va.ht_conceded, ia)), 0.30), 0.60)
    ash = min(max(0.5 * (_g(va.ht_scored, ia) + _g(vh.ht_conceded, ih)), 0.30), 0.60)
    hM = score_matrix(lh * hsh, la * ash)
    sM = score_matrix(max(lh - lh * hsh, 0.08), max(la - la * ash, 0.08))
    bh = (vvh["gh"] + vva["gh"]) / 2; ba = (vvh["ga"] + vva["ga"]) / 2
    bm = score_matrix(bh, ba, RHO)
    ex = {"baseline_matrix": bm,
          "base_ht_matrix": score_matrix(bh * 0.45, ba * 0.45),
          "base_sh_matrix": score_matrix(bh * 0.55, ba * 0.55),
          "corners": None, "cards": None}
    cal = np.array(p); cal = cal / cal.sum()
    cands = candidate_probs(M, hM, sM, ex, calibrated_1x2=cal)
    return {"p": [r4(x) for x in p], "lam": [r4(lh), r4(la)], "ht": [r4(lh * hsh), r4(la * ash)],
            "cn": None, "yc": None, "md": None, "cands": cands, "hM": hM, "sM": sM}


def pick_payload(pred, hs, as_, hth, hta):
    """Safest pick + hit/miss for a finished match."""
    if pred is None or hs is None or as_ is None:
        return None
    safe, strong = select_picks(pred["cands"])
    pick = safe[0] if safe else (strong[0] if strong else None)
    m = {"hg": hs, "ag": as_, "hthg": hth, "htag": hta, "hc": None, "ac": None, "hy": None, "ay": None}
    out = {}
    if pick:
        hit = actual_hit(pick[0], m)
        out["pk"] = {"m": pick[1], "s": pick[2], "p": r3(pick[3]), "hit": None if hit is None else int(bool(hit))}
    # headline 1X2 pick
    top_i = int(np.argmax(pred["p"]))
    side = ["1", "X", "2"][top_i]
    hit1 = actual_hit(f"ft1x2:{side}", m)
    out["x1"] = {"s": side, "p": r3(pred["p"][top_i]), "hit": int(bool(hit1))}
    return out


def summarise_day(days):
    total_hit = total_miss = 0
    for day in days:
        h_ = m_ = handled = 0
        for ev in day["m"]:
            pk = ev.get("pk")
            if pk and pk.get("hit") is not None:
                handled += 1
                if pk["hit"]:
                    h_ += 1
                else:
                    m_ += 1
        day["hit"] = h_; day["miss"] = m_; day["graded"] = handled
        total_hit += h_; total_miss += m_
    return total_hit, total_miss


# ---------------------------------------------------------------- main

def main():
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    matches = load_football_data()
    raw_of = load_openfootball()

    league_data = {lg: LgData(lg, [m for m in matches if m["lg"] == lg]) for lg in LG_CODES}
    for lg in LG_CODES:
        if not league_data[lg].m:
            # ensure at least the structure is valid
            pass

    bt, final = run_backtest(league_data, matches)
    weights, T, final_elo, final_elo2 = final["weights"], final["T"], final["final_elo"], final["final_elo2"]

    # final states for all leagues (current data)
    states = {}
    for lg in LG_CODES:
        D = league_data[lg]
        states[lg] = build_state(D, len(D.m), SNAPSHOT_ORD)
    log(f"final states built: {len(states)} competitions · {time.time()-t0:.1f}s")

    # ---- LiveScore daily feed (today-2 .. today+6)
    today = SNAPSHOT_DT.date()
    ls_events = []
    for off in range(-LIVE_DAYS_BACK, LIVE_DAYS_AHEAD + 1):
        day = today + timedelta(days=off)
        evs = fetch_livescore_day(day)
        log(f"livescore {day.isoformat()}: {len(evs)} events")
        ls_events.extend(evs)

    resolver = Resolver(league_data)

    def resolve_event(ev):
        if is_excluded_stage(ev.get("comp", ""), ev.get("h", ""), ev.get("a", "")):
            return None, None, None
        for nm in (ev.get("h", ""), ev.get("a", "")):
            if _BAD_TEAM_RE.search(nm.strip()):
                return None, None, None
        hint = stage_hint(ev.get("c", ""), ev.get("comp", ""))
        if hint is None and _BAD_STAGE_RE.search(base_name(ev.get("comp", ""))):
            return None, None, None
        rh = resolver.resolve(ev["h"], hint)
        ra = resolver.resolve(ev["a"], hint)
        return hint, rh, ra

    # cache states for a given reference ordinal (for daily/live pre-match predictions)
    state_cache = {}

    def state_at(lg, ord_day):
        key = (lg, ord_day)
        if key not in state_cache:
            D = league_data[lg]
            cut = int(np.searchsorted(D.ord, ord_day, side="left"))
            state_cache[key] = build_state(D, cut, ord_day)
        return state_cache[key]

    def predict_for_event(ev, ref_ord):
        hint, rh, ra = resolve_event(ev)
        if not rh or not ra:
            return None, None, rh, ra
        hcode, h = rh; acode, a = ra
        if hcode == acode:
            lg = hcode
            st = states[lg] if ref_ord == SNAPSHOT_ORD else state_at(lg, ref_ord)
            pred = full_prediction(league_data[lg], st, h, a, weights, T, final_elo, final_elo2)
            return lg, pred, rh, ra
        pred = cross_prediction(hcode, h, acode, a, states)
        return hcode, pred, rh, ra

    # ---- Live / today (all matches today, with pre-match model probabilities where covered)
    today_events = sorted([e for e in ls_events if e["d"] == SNAPSHOT_DATE], key=lambda e: (e["t"], e["comp"], e["h"]))
    live_matches = []
    for ev in today_events:
        lg, pred, rh, ra = predict_for_event(ev, SNAPSHOT_ORD)
        e = {"id": "ls-" + ev["eid"], "d": ev["d"], "t": ev["t"], "st": ev["st"], "min": ev["min"],
             "hs": ev["hs"], "as": ev["as"], "hth": ev["hth"], "hta": ev["hta"],
             "comp": comp_label(ev["c"], ev["comp"]), "c": ev["c"], "h": ev["h"], "a": ev["a"]}
        if lg and pred:
            e["lg"] = lg
            e["k"] = "lg" if (rh and ra and rh[0] == ra[0]) else "cross"
            e["p"] = pred["p"]; e["lam"] = pred["lam"]
            safe, strong = select_picks(pred["cands"])
            pk = safe[0] if safe else (strong[0] if strong else None)
            if pk:
                e["pk"] = {"m": pk[1], "s": pk[2], "p": r3(pk[3])}
        live_matches.append(e)
    live = {"date": SNAPSHOT_DATE, "updated_at": SNAPSHOT_DT.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "counts": {"all": len(live_matches), "live": sum(1 for e in live_matches if e["st"] in ("LIVE", "HT")),
                       "predicted": sum(1 for e in live_matches if "p" in e)},
            "m": live_matches}

    # ---- Daily ledger: finished matches from today-2 and today-1 with hit/miss
    daily_days = []
    for off in range(-LIVE_DAYS_BACK, 0):
        day = today + timedelta(days=off)
        dstr = day.isoformat()
        ord_day = day.toordinal()
        evs = sorted([e for e in ls_events if e["d"] == dstr and e["st"] == "FT"], key=lambda e: (e["t"], e["comp"], e["h"]))
        out_evs = []
        for ev in evs:
            lg, pred, rh, ra = predict_for_event(ev, ord_day)
            item = {"id": "ls-" + ev["eid"], "t": ev["t"], "comp": comp_label(ev["c"], ev["comp"]), "c": ev["c"],
                    "h": ev["h"], "a": ev["a"], "hs": ev["hs"], "as": ev["as"], "hth": ev["hth"], "hta": ev["hta"]}
            if lg and pred:
                item["lg"] = lg
                item["k"] = "lg" if (rh and ra and rh[0] == ra[0]) else "cross"
                item["p"] = pred["p"]
                pp = pick_payload(pred, ev["hs"], ev["as"], ev["hth"], ev["hta"])
                if pp:
                    item.update(pp)
            out_evs.append(item)
        day_obj = {"d": dstr, "m": out_evs}
        daily_days.append(day_obj)
    tot_hit, tot_miss = summarise_day(daily_days)
    # keep payload small: only modelled matches get full detail in the ledger; keep the rest compact
    daily = {"hit": tot_hit, "miss": tot_miss, "days": daily_days}

    # ---- Fixtures
    fixtures = []
    seen = set()

    def seen_key(lg, comp, h, a, d):
        return (lg or ("c:" + base_name(comp)), " ".join(sorted([match_key(h), match_key(a)])))

    def date_close(d1, d2):
        return d1 == d2

    # Livescore upcoming/today events
    for ev in sorted([e for e in ls_events if e["d"] >= SNAPSHOT_DATE], key=lambda e: (e["d"], e["t"], e["comp"], e["h"])):
        if (ev["d"] == SNAPSHOT_DATE and ev["st"] == "OFF"):
            continue
        lg, pred, rh, ra = predict_for_event(ev, SNAPSHOT_ORD)
        hname = rh[1] if rh else ev["h"]
        aname = ra[1] if ra else ev["a"]
        same_lg = bool(rh and ra and rh[0] == ra[0])
        lg_code = lg if lg else ""
        comp = comp_label(ev["c"], ev["comp"])
        if lg_code and same_lg:
            comp = LEAGUE_BY_CODE[lg_code]["name_en"]
        sk = (lg_code or ("c:" + base_name(comp)), " ".join(sorted([match_key(hname), match_key(aname)])), ev["d"])
        if sk in seen:
            continue
        seen.add(sk)
        fid = "ls-" + ev["eid"]
        item = {"id": fid, "d": ev["d"], "t": ev["t"], "tz": "UTC", "src": "livescore",
                "lg": lg_code, "r": None, "h": hname, "a": aname,
                "comp": comp, "c": ev["c"], "st": ev["st"], "hs": ev["hs"], "as": ev["as"]}
        if pred:
            item["k"] = "lg" if same_lg else "cross"
            item.update({kk: pred[kk] for kk in ("p", "lam", "ht", "cn", "yc", "md")})
        else:
            item["k"] = "none"
            item["p"] = None
        fixtures.append(item)

    # openfootball calendar (8 leagues, full season) — add fixtures not already in the daily feed
    for f in raw_of:
        if f["d"] < SNAPSHOT_DATE:
            continue
        code = f["lg"]
        D = league_data[code]
        h, a = f["h"], f["a"]
        if h not in D.idx or a not in D.idx:
            continue
        sk_candidates = {(code, " ".join(sorted([match_key(h), match_key(a)])), f["d"])}
        if any(s in seen for s in sk_candidates):
            continue
        # tolerate a 1-day date shift between sources
        dup = False
        for dd in ((datetime.strptime(f["d"], "%Y-%m-%d").date() + timedelta(days=k)).isoformat() for k in (-1, 1)):
            if (code, " ".join(sorted([match_key(h), match_key(a)])), dd) in seen:
                dup = True
                break
        if dup:
            continue
        pred = full_prediction(D, states[code], h, a, weights, T, final_elo, final_elo2)
        fid = f"{code.lower()}-{f['d'].replace('-', '')}-{slug(h)[:14]}-{slug(a)[:14]}"
        item = {"id": fid, "d": f["d"], "t": f["t"], "tz": f.get("tz", "local"), "src": f["src"],
                "lg": code, "r": f["r"], "h": h, "a": a,
                "comp": LEAGUE_BY_CODE[code]["name_en"], "c": LEAGUE_BY_CODE[code]["country_en"],
                "st": "NS", "k": "lg"}
        item.update({kk: pred[kk] for kk in ("p", "lam", "ht", "cn", "yc", "md")})
        fixtures.append(item)
        seen.add((code, " ".join(sorted([match_key(h), match_key(a)])), f["d"]))
    fixtures.sort(key=lambda x: (x["d"], x["t"], x.get("lg") or "", x["h"]))
    n_pred = sum(1 for f in fixtures if f.get("p"))
    log(f"fixtures: {len(fixtures)} total · {n_pred} with a model prediction · {len(fixtures)-n_pred} without coverage")

    # ---- league metadata
    league_meta_out = []
    for lg in LEAGUES:
        code = lg["code"]
        D = league_data[code]
        st = states[code]
        league_meta_out.append({
            "code": code, "name_en": lg["name_en"], "name_fr": lg["name_fr"],
            "country_en": lg["country_en"], "country_fr": lg["country_fr"],
            "teams": len(D.teams), "upcoming": sum(1 for f in fixtures if f.get("lg") == code),
            "matches": len(D.m),
            "bl": [r4(st.g_home), r4(st.g_away)],
            "cnb": [r4(st.corners["gh"]), r4(st.corners["ga"])] if st.corners else None,
            "ycb": [r4(st.cards["gh"]), r4(st.cards["ga"])] if st.cards else None,
            "hts": r4(st.lg_ht_share),
        })

    team_stats = build_team_stats(league_data)

    # ---- news
    news = load_news()

    # ---- meta / sources
    n_countries = len({l["country_en"] for l in LEAGUES})
    sources = [
        {"name": "football-data.co.uk", "url": "https://www.football-data.co.uk/",
         "detail_en": f"Results, half-time scores, corners, cards, xG and closing odds: {len(LEAGUES)} competitions in {n_countries} countries, four seasons.",
         "detail_fr": f"Résultats, scores à la mi-temps, corners, cartons, xG et cotes de clôture : {len(LEAGUES)} compétitions dans {n_countries} pays, quatre saisons.",
         "count": len(matches)},
        {"name": "openfootball/football.json", "url": "https://github.com/openfootball/football.json",
         "detail_en": f"2026/27 fixture calendar for eight leagues ({len(raw_of)} fixtures added for the rest of the season).",
         "detail_fr": f"Calendrier 2026/27 pour huit ligues ({len(raw_of)} matchs ajoutés pour le reste de la saison).",
         "count": len(raw_of)},
        {"name": "LiveScore public feed", "url": "https://www.livescore.com/",
         "detail_en": "All soccer matches worldwide per day: kickoff (UTC), live minute, score and half-time score. Powers today's live board, yesterday's hit/miss ledger and the daily fixture list.",
         "detail_fr": "Tous les matchs de football dans le monde par jour : coup d'envoi (UTC), minute en direct, score et score à la mi-temps. Alimente le tableau live, le registre réussite/échec de la veille et la liste quotidienne des matchs.",
         "count": len(ls_events)},
        {"name": "RSS news feeds (BBC, Sky, Guardian, 90min)", "url": "https://feeds.bbci.co.uk/sport/football/rss.xml",
         "detail_en": "Headlines and summaries refreshed on every build. Links open the original publisher.",
         "detail_fr": "Titres et résumés rafraîchis à chaque build. Les liens ouvrent l'éditeur d'origine.",
         "count": len(news)},
    ]

    core = {
        "meta": {
            "generated_at": SNAPSHOT_DT.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "snapshot_date": SNAPSHOT_DATE,
            "seasons": ["2023/24", "2024/25", "2025/26", "2026/27"],
            "backtest_seasons": bt["summary"]["seasons"],
            "current_season": CURRENT_SEASON,
            "leagues": LG_CODES,
            "countries": n_countries,
            "models": NM,
            "fixture_count": len(fixtures),
            "predicted_count": n_pred,
            "unmodelled_count": len(fixtures) - n_pred,
            "team_count": sum(len(v) for v in team_stats.values()),
            "live_count": live["counts"]["all"],
            "news_count": len(news),
            "rl": "This site is free, has no bookmaker links, and records its mistakes. It cannot guarantee outcomes.",
            "sources": sources,
        },
        "leagues": league_meta_out,
        "teams": team_stats,
        "models": MODELS,
        "backtest": bt,
        "live": live,
        "daily": daily,
        "news": news,
    }
    payload = json.dumps(core, ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    core["meta"]["data_sha256"] = digest
    final_payload = json.dumps(core, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(final_payload, encoding="utf-8")
    fx_payload = json.dumps({"generated_at": core["meta"]["generated_at"], "data_sha256": digest, "fixtures": fixtures},
                            ensure_ascii=False, separators=(",", ":"))
    OUT_FX.write_text(fx_payload, encoding="utf-8")
    (OUT_DIR / "omega.meta.json").write_text(json.dumps({
        "generated_at": core["meta"]["generated_at"], "data_sha256": digest,
        "bytes": len(final_payload) + len(fx_payload),
        "fixtures": len(fixtures), "predicted": n_pred, "live": live["counts"]["all"],
        "daily_hit": tot_hit, "daily_miss": tot_miss, "models": NM, "leagues": len(LEAGUES),
        "backtest_matches": bt["summary"]["matches"], "news": len(news),
    }, indent=2), encoding="utf-8")
    log(f"wrote {OUT} ({len(final_payload)/1024:.0f} KB) + {OUT_FX.name} ({len(fx_payload)/1024:.0f} KB) · {len(fixtures)} fixtures · hash {digest[:12]}")
    log(f"backtest summary: {json.dumps(bt['summary'])}")
    log(f"rules: {json.dumps(bt['rules'])}")
    log(f"models: {json.dumps(bt['models'])}")
    log(f"daily ledger: {tot_hit} hit / {tot_miss} miss; live today: {live['counts']}")
    log(f"total time {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
