"""Model math, state, predictions and grading for OMEGA (split from build_data.py)."""
from omega_data import *  # noqa: F401,F403
from omega_teams import *  # noqa: F401,F403

GRID = 11
K = np.arange(GRID, dtype=float)
FACT = np.array([math.factorial(i) for i in range(GRID)], dtype=float)


def pois_vec(lam):
    lam = float(min(max(lam, 0.03), 6.0))
    p = np.exp(-lam) * np.power(lam, K) / FACT
    return p / p.sum()


def score_matrix(lh, la, rho=0.0):
    ph, pa = pois_vec(lh), pois_vec(la)
    M = np.outer(ph, pa)
    if rho:
        M[0, 0] *= max(1.0 - lh * la * rho, 0.05)
        M[0, 1] *= max(1.0 + lh * rho, 0.05)
        M[1, 0] *= max(1.0 + la * rho, 0.05)
        M[1, 1] *= max(1.0 - rho, 0.05)
        M /= M.sum()
    return M


def nb_vec(lam, r):
    lam = float(min(max(lam, 0.03), 8.0))
    logp = np.array([math.lgamma(kk + r) - math.lgamma(r) - math.lgamma(kk + 1) for kk in K])
    logp += r * math.log(r / (r + lam)) + K * np.log(lam / (r + lam))
    p = np.exp(logp)
    return p / p.sum()


def mix_vec(lam, r, weight=0.5):
    return (1 - weight) * pois_vec(lam) + weight * nb_vec(lam, r)


def nb_matrix(lh, la, r=7.0):
    return np.outer(nb_vec(lh, r), nb_vec(la, r))


def conv_total(vh, va, maxn=44):
    out = np.zeros(maxn + 1)
    for i in range(len(vh)):
        for j in range(min(len(va), maxn + 1 - i)):
            out[i + j] += vh[i] * va[j]
    return out


def p_over_dist(dist, line):
    k = int(math.floor(line)) + 1
    return float(dist[k:].sum()) if k < len(dist) else 0.0


def mkt_1x2(M):
    return float(np.tril(M, -1).sum()), float(np.trace(M)), float(np.triu(M, 1).sum())


def expected_goals(M):
    gh = M.sum(axis=1)
    ga = M.sum(axis=0)
    return float((gh * K).sum()), float((ga * K).sum())


def w_hl(days, hl):
    return np.power(0.5, np.clip(days, 0, None) / hl)


def fit_dc(hi, ai, hg, ag, w, n, ridge=1.5, iters=115, lr=0.055):
    mu, gam = 0.0, 0.22
    att = np.zeros(n)
    dfn = np.zeros(n)
    mm = np.zeros(2); vm = np.zeros(2)
    ma = np.zeros(n); va = np.zeros(n)
    md = np.zeros(n); vd = np.zeros(n)
    b1, b2, eps = 0.9, 0.999, 1e-8
    r_att, r_dfn, r_gam = ridge, ridge, 0.8
    if len(w) == 0:
        return {"mu": 0.0, "gam": 0.22, "att": att, "dfn": dfn}
    for t in range(1, iters + 1):
        eh = mu + gam + att[hi] + dfn[ai]
        ea = mu + att[ai] + dfn[hi]
        lh = np.exp(np.clip(eh, -3.0, 1.8))
        la = np.exp(np.clip(ea, -3.0, 1.8))
        rh = w * (hg - lh)
        ra = w * (ag - la)
        gmu = rh.sum() + ra.sum() - 0.15 * mu
        ggam = rh.sum() - r_gam * (gam - 0.22)
        gatt = np.bincount(hi, weights=rh, minlength=n) + np.bincount(ai, weights=ra, minlength=n) - r_att * att
        gdfn = np.bincount(ai, weights=rh, minlength=n) + np.bincount(hi, weights=ra, minlength=n) - r_dfn * dfn
        gm = np.array([gmu, ggam])
        mm = b1 * mm + (1 - b1) * gm
        vm = b2 * vm + (1 - b2) * gm * gm
        mu += lr * (mm[0] / (1 - b1 ** t)) / (math.sqrt(vm[0] / (1 - b2 ** t)) + eps)
        gam += lr * (mm[1] / (1 - b1 ** t)) / (math.sqrt(vm[1] / (1 - b2 ** t)) + eps)
        ma = b1 * ma + (1 - b1) * gatt
        va = b2 * va + (1 - b2) * gatt * gatt
        att += lr * (ma / (1 - b1 ** t)) / (np.sqrt(va / (1 - b2 ** t)) + eps)
        md = b1 * md + (1 - b1) * gdfn
        vd = b2 * vd + (1 - b2) * gdfn * gdfn
        dfn += lr * (md / (1 - b1 ** t)) / (np.sqrt(vd / (1 - b2 ** t)) + eps)
    return {"mu": float(mu), "gam": float(gam), "att": att, "dfn": dfn}


def fit_davidson(hi, ai, outcome, w, n, ridge=1.0, iters=80, lr=0.06):
    th = np.zeros(n)
    lnu = math.log(0.72)
    mt = np.zeros(n); vt = np.zeros(n)
    ml = 0.0; vl = 0.0
    if len(w) == 0:
        return th, 0.72
    b1, b2, eps = 0.9, 0.999, 1e-8
    oh = (outcome == 0).astype(float)
    od = (outcome == 1).astype(float)
    oa = (outcome == 2).astype(float)
    for t in range(1, iters + 1):
        sh = np.exp(np.clip(th[hi], -2.2, 2.2))
        sa = np.exp(np.clip(th[ai], -2.2, 2.2))
        nu = math.exp(lnu)
        s = np.sqrt(sh * sa)
        Z = sh + sa + nu * s
        pd = nu * s / Z
        dh = sh + 0.5 * nu * s
        da = sa + 0.5 * nu * s
        tot = oh + od + oa
        gh = (oh + 0.5 * od) - dh / Z * tot
        ga = (oa + 0.5 * od) - da / Z * tot
        gth = np.bincount(hi, weights=w * gh, minlength=n) + np.bincount(ai, weights=w * ga, minlength=n) - ridge * th
        gl = float((w * (od - pd)).sum()) - 0.2 * (lnu - math.log(0.72))
        mt = b1 * mt + (1 - b1) * gth
        vt = b2 * vt + (1 - b2) * gth * gth
        th += lr * (mt / (1 - b1 ** t)) / (np.sqrt(vt / (1 - b2 ** t)) + eps)
        ml = b1 * ml + (1 - b1) * gl
        vl = b2 * vl + (1 - b2) * gl * gl
        lnu += lr * (ml / (1 - b1 ** t)) / (math.sqrt(vl / (1 - b2 ** t)) + eps)
        lnu = max(min(lnu, 0.3), -1.2)
    return th, float(math.exp(lnu))


def ipf_1x2(target, M0):
    M = M0.copy()
    masks = [np.tril(np.ones((GRID, GRID)), -1) > 0, np.eye(GRID) > 0, np.triu(np.ones((GRID, GRID)), 1) > 0]
    for _ in range(30):
        for mask, tgt in zip(masks, target):
            s = M[mask].sum()
            if s > 1e-12 and tgt > 1e-9:
                M[mask] *= tgt / s
    M /= M.sum()
    return M


def compute_elo_sequence(matches, kf=22.0, home_adv=65.0, use_margin=True):
    ratings = {}
    H, KF = home_adv, kf
    pre = []
    for m in matches:
        rh = ratings.get(m["home"], 1500.0)
        ra = ratings.get(m["away"], 1500.0)
        pre.append((rh, ra))
        eh = 1.0 / (1.0 + 10 ** (-(rh + H - ra) / 400.0))
        sh = 1.0 if m["hg"] > m["ag"] else (0.5 if m["hg"] == m["ag"] else 0.0)
        gd = abs(m["hg"] - m["ag"])
        mult = 1.0 if (not use_margin or gd <= 1) else 1.0 + 0.5 * math.log1p(gd - 1)
        delta = KF * mult * (sh - eh)
        ratings[m["home"]] = rh + delta
        ratings[m["away"]] = ra - delta
    return pre, ratings


def venue_params(hi, ai, vh, va, w, n, shrink=5.0):
    g_home = float((w * vh).sum() / w.sum()) if w.sum() > 0 else 1.0
    g_away = float((w * va).sum() / w.sum()) if w.sum() > 0 else 1.0
    wfh = np.bincount(hi, weights=w * vh, minlength=n)
    wdh = np.bincount(hi, weights=w, minlength=n)
    wfa = np.bincount(ai, weights=w * va, minlength=n)
    wda = np.bincount(ai, weights=w, minlength=n)
    home_att = (wfh + shrink * g_home) / (wdh + shrink)
    away_att = (wfa + shrink * g_away) / (wda + shrink)
    wch = np.bincount(hi, weights=w * va, minlength=n)
    wca = np.bincount(ai, weights=w * vh, minlength=n)
    home_def = (wch + shrink * g_away) / (wdh + shrink)
    away_def = (wca + shrink * g_home) / (wda + shrink)
    return {"ha": home_att, "aa": away_att, "hd": home_def, "ad": away_def, "gh": g_home, "ga": g_away}


def draft_params(hi, ai, vh, va, w, n, gavg, shrink=6.0):
    wf = np.bincount(hi, weights=w * vh, minlength=n) + np.bincount(ai, weights=w * va, minlength=n)
    wa = np.bincount(ai, weights=w * vh, minlength=n) + np.bincount(hi, weights=w * va, minlength=n)
    den = np.bincount(hi, weights=w, minlength=n) + np.bincount(ai, weights=w, minlength=n)
    return (wf + shrink * gavg) / (den + shrink), (wa + shrink * gavg) / (den + shrink)


class State:
    pass


def build_state(D, cut, ref_ord, elo=None):
    hi, ai = D.hi[:cut], D.ai[:cut]
    n = D.n
    hg, ag = D.hg[:cut], D.ag[:cut]
    days = ref_ord - D.ord[:cut]
    st = State()
    st.n = n
    st.team_idx = D.idx
    wb = w_hl(days, 365.0)
    den = wb.sum()
    st.g_home = float(min(max((wb * hg).sum() / den if den > 0 else 1.4, 0.9), 2.2))
    st.g_away = float(min(max((wb * ag).sum() / den if den > 0 else 1.15, 0.7), 1.9))

    for key, hl, ridge, iters in [("dc_long", 420.0, 1.5, 115), ("dc_mid", 150.0, 1.5, 115), ("dc_short", 60.0, 1.5, 115),
                                  ("dc_vlong", 800.0, 1.5, 90), ("dc_reg", 150.0, 4.0, 80),
                                  ("dc_reg_long", 480.0, 4.0, 85), ("dc_reg_strong", 150.0, 9.0, 70),
                                  ("dc_reg_strong_long", 480.0, 9.0, 70), ("dc_reg_ultra", 150.0, 16.0, 60)]:
        setattr(st, key, fit_dc(hi, ai, hg, ag, w_hl(days, hl), n, ridge=ridge, iters=iters))

    st.venue = venue_params(hi, ai, hg, ag, w_hl(days, 300.0), n)
    wf = w_hl(days, 45.0) * (days <= 200)
    if wf.sum() < 1e-6:
        wf = w_hl(days, 120.0)
    st.form = draft_params(hi, ai, hg, ag, wf, n, (st.g_home + st.g_away) / 2, shrink=5.0)
    wx = w_hl(days, 90.0) * (days <= 300)
    if wx.sum() < 1e-6:
        wx = w_hl(days, 240.0)
    st.xg = draft_params(hi, ai, D.hxg[:cut], D.axg[:cut], wx, n, (st.g_home + st.g_away) / 2, shrink=6.0)
    wx2 = w_hl(days, 300.0) * (days <= 640)
    if wx2.sum() < 1e-6:
        wx2 = w_hl(days, 420.0)
    st.xg_long = draft_params(hi, ai, D.hxg[:cut], D.axg[:cut], wx2, n, (st.g_home + st.g_away) / 2, shrink=8.0)
    st.xg_venue = venue_params(hi, ai, D.hxg[:cut], D.axg[:cut], wx, n, shrink=8.0)

    outcome = np.where(hg > ag, 0, np.where(hg == ag, 1, 2))
    st.dav_th, st.dav_nu = fit_davidson(hi, ai, outcome, w_hl(days, 240.0), n)
    st.elo_final = elo or {}

    hcn = np.array([x["hc"] is not None and x["ac"] is not None for x in D.m[:cut]])
    wc = w_hl(days, 240.0) * hcn
    if hcn.sum() > 30 and wc.sum() > 0:
        st.corners = venue_params(hi, ai, D.hcn[:cut], D.acn[:cut], wc, n, shrink=6.0)
    else:
        st.corners = None
    hyn = np.array([x["hy"] is not None and x["ay"] is not None for x in D.m[:cut]])
    wy = w_hl(days, 240.0) * hyn
    if hyn.sum() > 30 and wy.sum() > 0:
        st.cards = venue_params(hi, ai, D.hyn[:cut], D.ayn[:cut], wy, n, shrink=6.0)
    else:
        st.cards = None

    valid = (D.hthg[:cut] >= 0) & (D.htag[:cut] >= 0)
    wht = w_hl(days, 400.0) * valid
    if wht.sum() > 0:
        hthg = np.clip(D.hthg[:cut], 0, None)
        htag = np.clip(D.htag[:cut], 0, None)
        ft_s = np.bincount(hi, weights=wht * hg, minlength=n) + np.bincount(ai, weights=wht * ag, minlength=n)
        ht_s = np.bincount(hi, weights=wht * hthg, minlength=n) + np.bincount(ai, weights=wht * htag, minlength=n)
        ft_c = np.bincount(hi, weights=wht * ag, minlength=n) + np.bincount(ai, weights=wht * hg, minlength=n)
        ht_c = np.bincount(hi, weights=wht * htag, minlength=n) + np.bincount(ai, weights=wht * hthg, minlength=n)
        lg_share = float(min(max(ht_s.sum() / max(ft_s.sum(), 1e-9), 0.36), 0.52))
        kk = 1.2
        st.ht_scored = np.clip((ht_s + kk * lg_share) / (ft_s + kk), 0.30, 0.60)
        st.ht_conceded = np.clip((ht_c + kk * lg_share) / (ft_c + kk), 0.30, 0.60)
        st.lg_ht_share = lg_share
    else:
        st.ht_scored = np.full(n, 0.45)
        st.ht_conceded = np.full(n, 0.45)
        st.lg_ht_share = 0.45
    return st


def _g(arr, i):
    return float(arr[i]) if i >= 0 else 0.0


def predict_models(st, h, a, elo_h=None, elo_a=None, elo2_h=None, elo2_a=None):
    """Returns (models: dict id -> (lh, la, M), aux dict)."""
    ih, ia = st.team_idx.get(h, -1), st.team_idx.get(a, -1)
    out = {}
    ex = {"ih": ih, "ia": ia}

    for key in ("dc_long", "dc_mid", "dc_short", "dc_vlong", "dc_reg", "dc_reg_long", "dc_reg_strong", "dc_reg_strong_long", "dc_reg_ultra"):
        p = getattr(st, key)
        lh = math.exp(p["mu"] + p["gam"] + _g(p["att"], ih) + _g(p["dfn"], ia))
        la = math.exp(p["mu"] + _g(p["att"], ia) + _g(p["dfn"], ih))
        lh, la = min(max(lh, 0.2), 4.5), min(max(la, 0.2), 4.5)
        out[key] = (lh, la, score_matrix(lh, la, RHO))

    v = st.venue
    lh = v["gh"] * max(_g(v["ha"], ih) / v["gh"], 1e-6) ** 0.9 * max(_g(v["ad"], ia) / v["gh"], 1e-6) ** 0.9
    la = v["ga"] * max(_g(v["aa"], ia) / v["ga"], 1e-6) ** 0.9 * max(_g(v["hd"], ih) / v["ga"], 1e-6) ** 0.9
    lh, la = min(max(lh, 0.2), 4.5), min(max(la, 0.2), 4.5)
    out["venue"] = (lh, la, score_matrix(lh, la, RHO))

    rh = st.elo_final.get(h, 1500.0) if elo_h is None else elo_h
    ra = st.elo_final.get(a, 1500.0) if elo_a is None else elo_a
    diff = ((rh + 65.0) - ra) / 400.0
    lh = min(max(st.g_home * math.exp(0.34 * diff), 0.2), 4.5)
    la = min(max(st.g_away * math.exp(-0.34 * diff), 0.2), 4.5)
    out["elo"] = (lh, la, score_matrix(lh, la, RHO))

    rh2 = st.elo_final.get(h, 1500.0) if elo2_h is None else elo2_h
    ra2 = st.elo_final.get(a, 1500.0) if elo2_a is None else elo2_a
    diff2 = ((rh2 + 60.0) - ra2) / 400.0
    lh = min(max(st.g_home * math.exp(0.30 * diff2), 0.2), 4.5)
    la = min(max(st.g_away * math.exp(-0.30 * diff2), 0.2), 4.5)
    out["elo_plain"] = (lh, la, score_matrix(lh, la, RHO))

    fa, fd = st.form
    lh = st.g_home * max(_g(fa, ih) / st.g_home, 1e-6) ** 0.9 * max(_g(fd, ia) / st.g_home, 1e-6) ** 0.9
    la = st.g_away * max(_g(fa, ia) / st.g_away, 1e-6) ** 0.9 * max(_g(fd, ih) / st.g_away, 1e-6) ** 0.9
    lh, la = min(max(lh, 0.2), 4.5), min(max(la, 0.2), 4.5)
    out["form"] = (lh, la, score_matrix(lh, la, RHO))

    xa, xd = st.xg
    lh = min(max(0.5 * (_g(xa, ih) + _g(xd, ia)) * 1.07, 0.25), 4.2)
    la = min(max(0.5 * (_g(xa, ia) + _g(xd, ih)) * 0.95, 0.25), 4.2)
    out["xg"] = (lh, la, score_matrix(lh, la, RHO))

    xa2, xd2 = st.xg_long
    lh = min(max(0.5 * (_g(xa2, ih) + _g(xd2, ia)) * 1.07, 0.25), 4.2)
    la = min(max(0.5 * (_g(xa2, ia) + _g(xd2, ih)) * 0.95, 0.25), 4.2)
    out["xg_long"] = (lh, la, score_matrix(lh, la, RHO))

    xv = st.xg_venue
    lh = xv["gh"] * max(_g(xv["ha"], ih) / xv["gh"], 1e-6) ** 0.9 * max(_g(xv["ad"], ia) / xv["gh"], 1e-6) ** 0.9
    la = xv["ga"] * max(_g(xv["aa"], ia) / xv["ga"], 1e-6) ** 0.9 * max(_g(xv["hd"], ih) / xv["ga"], 1e-6) ** 0.9
    lh, la = min(max(lh, 0.2), 4.5), min(max(la, 0.2), 4.5)
    out["xg_venue"] = (lh, la, score_matrix(lh, la, RHO))

    mh, ma, _ = out["dc_mid"]
    out["negbin"] = (mh, ma, nb_matrix(mh, ma, 7.0))
    lh_l, la_l, _ = out["dc_long"]
    out["negbin_tail"] = (lh_l, la_l, nb_matrix(lh_l, la_l, 4.0))

    bm = score_matrix(st.g_home, st.g_away, RHO)
    out["baseline"] = (st.g_home, st.g_away, bm)
    ex["baseline_matrix"] = bm

    sh_ = math.exp(min(max(_g(st.dav_th, ih), -2.2), 2.2))
    sa_ = math.exp(min(max(_g(st.dav_th, ia), -2.2), 2.2))
    s = math.sqrt(sh_ * sa_)
    Z = sh_ + sa_ + st.dav_nu * s
    dm = ipf_1x2((sh_ / Z, st.dav_nu * s / Z, sa_ / Z), bm)
    dh, da = expected_goals(dm)
    out["davidson"] = (dh, da, dm)

    if st.corners is not None:
        c = st.corners
        ch = min(max(c["gh"] * max(_g(c["ha"], ih) / c["gh"], 1e-6) ** 0.9 * max(_g(c["ad"], ia) / c["gh"], 1e-6) ** 0.9, 0.5), 12.0)
        ca = min(max(c["ga"] * max(_g(c["aa"], ia) / c["ga"], 1e-6) ** 0.9 * max(_g(c["hd"], ih) / c["ga"], 1e-6) ** 0.9, 0.5), 12.0)
        ex["corners"] = (ch, ca, c["gh"], c["ga"])
    else:
        ex["corners"] = None
    if st.cards is not None:
        y = st.cards
        yh = min(max(y["gh"] * max(_g(y["ha"], ih) / y["gh"], 1e-6) ** 0.9 * max(_g(y["ad"], ia) / y["gh"], 1e-6) ** 0.9, 0.2), 6.0)
        ya = min(max(y["ga"] * max(_g(y["aa"], ia) / y["ga"], 1e-6) ** 0.9 * max(_g(y["hd"], ih) / y["ga"], 1e-6) ** 0.9, 0.2), 6.0)
        ex["cards"] = (yh, ya, y["gh"], y["ga"])
    else:
        ex["cards"] = None

    hsh = 0.5 * (_g(st.ht_scored, ih) + _g(st.ht_conceded, ia))
    ash = 0.5 * (_g(st.ht_scored, ia) + _g(st.ht_conceded, ih))
    ex["ht_shares"] = (min(max(hsh, 0.30), 0.60), min(max(ash, 0.30), 0.60))
    return out, ex


def half_matrices(st, M, ex):
    lh, la = expected_goals(M)
    hs, as_ = ex["ht_shares"]
    lh1, la1 = lh * hs, la * as_
    hM = score_matrix(lh1, la1)
    sM = score_matrix(max(lh - lh1, 0.08), max(la - la1, 0.08))
    return hM, sM, (lh1, la1)


def aux_market_probs(ex):
    out = {}
    for name, key, r, lines in [("cn", "corners", 12.0, [8.5, 9.5, 10.5]), ("yc", "cards", 9.0, [2.5, 3.5, 4.5, 5.5])]:
        v = ex.get(key)
        if v is None:
            continue
        lh, la = v[0], v[1]
        dist = conv_total(mix_vec(lh, r), mix_vec(la, r))
        for line in lines:
            over = p_over_dist(dist, line)
            sk = f"{name}_{str(line).replace('.', '')}"
            out[sk + "_over"] = over
            out[sk + "_under"] = 1.0 - over
        bdist = conv_total(mix_vec(v[2], r), mix_vec(v[3], r))
        for line in lines:
            over = p_over_dist(bdist, line)
            sk = f"{name}_{str(line).replace('.', '')}"
            out["base_" + sk + "_over"] = over
            out["base_" + sk + "_under"] = 1.0 - over
    return out


def candidate_probs(M, hM, sM, ex, calibrated_1x2=None):
    h, d, a = mkt_1x2(M)
    if calibrated_1x2 is not None:
        h, d, a = calibrated_1x2
    out = []

    def add(market, side, p, base):
        out.append((f"{market}:{side}", market, side, float(p), float(base)))

    bm = ex["baseline_matrix"]
    x0 = mkt_1x2(bm)
    add("ft1x2", "1", h, x0[0]); add("ft1x2", "X", d, x0[1]); add("ft1x2", "2", a, x0[2])
    add("dc", "1X", h + d, x0[0] + x0[1]); add("dc", "12", h + a, x0[0] + x0[2]); add("dc", "X2", d + a, x0[1] + x0[2])

    mbtts, bbtts = float(M[1:, 1:].sum()), float(bm[1:, 1:].sum())
    add("btts", "yes", mbtts, bbtts); add("btts", "no", 1 - mbtts, 1 - bbtts)
    for line, key in [(1.5, "ou15"), (2.5, "ou25"), (3.5, "ou35")]:
        g = int(math.floor(line)) + 1
        po = float(sum(M[i, j] for i in range(GRID) for j in range(GRID) if i + j >= g))
        pbo = float(sum(bm[i, j] for i in range(GRID) for j in range(GRID) if i + j >= g))
        add(key, "over", po, pbo); add(key, "under", 1 - po, 1 - pbo)
    gh, ga = M.sum(axis=1), M.sum(axis=0)
    bgh, bga = bm.sum(axis=1), bm.sum(axis=0)
    for name, vec, bvec, lines in [("th", gh, bgh, [0.5, 1.5]), ("ta", ga, bga, [0.5, 1.5])]:
        for line in lines:
            g = int(math.floor(line)) + 1
            po = float(vec[g:].sum()); pbo = float(bvec[g:].sum())
            key = f"{name}_{str(line).replace('.', '')}"
            add(key, "over", po, pbo); add(key, "under", 1 - po, 1 - pbo)

    for Mx, bMx, prefix, lines in [(hM, ex["base_ht_matrix"], "ht", [0.5, 1.5]), (sM, ex["base_sh_matrix"], "sh", [0.5, 1.5])]:
        x, y, z = mkt_1x2(Mx); xb, yb, zb = mkt_1x2(bMx)
        add(prefix + "1x2", "1", x, xb); add(prefix + "1x2", "X", y, yb); add(prefix + "1x2", "2", z, zb)
        for line in lines:
            g = int(math.floor(line)) + 1
            po = float(sum(Mx[i, j] for i in range(GRID) for j in range(GRID) if i + j >= g))
            pbo = float(sum(bMx[i, j] for i in range(GRID) for j in range(GRID) if i + j >= g))
            key = f"{prefix}_ou{str(line).replace('.', '')}"
            add(key, "over", po, pbo); add(key, "under", 1 - po, 1 - pbo)

    ap = aux_market_probs(ex)
    for name, lines in [("cn", [8.5, 9.5, 10.5]), ("yc", [2.5, 3.5, 4.5, 5.5])]:
        for line in lines:
            key = f"{name}_ou{str(line).replace('.', '')}"
            if key + "_over" in ap:
                add(key, "over", ap[key + "_over"], ap.get("base_" + key + "_over", 0.5))
                add(key, "under", ap[key + "_under"], ap.get("base_" + key + "_under", 0.5))
    return out


def _line_of(market):
    mm = re.search(r"(\d+)$", market)
    return int(mm.group(1)) / 10.0 if mm else 2.5


def actual_hit(key, m):
    market, side = key.split(":")
    hg, ag = m["hg"], m["ag"]
    th, ta = (m["hthg"], m["htag"]) if m["hthg"] is not None and m["htag"] is not None else (None, None)
    sh = None if th is None else hg - th
    sa = None if ta is None else ag - ta
    if market == "ft1x2":
        return (side == "1" and hg > ag) or (side == "X" and hg == ag) or (side == "2" and ag > hg)
    if market == "dc":
        return (side == "1X" and hg >= ag) or (side == "12" and hg != ag) or (side == "X2" and ag >= hg)
    if market == "btts":
        return (hg > 0 and ag > 0) if side == "yes" else (hg == 0 or ag == 0)
    if market in ("ou15", "ou25", "ou35"):
        line = _line_of(market)
        return (hg + ag > line) if side == "over" else (hg + ag < line)
    if market in ("th05", "th15", "ta05", "ta15", "th_05", "th_15", "ta_05", "ta_15"):
        line = _line_of(market)
        v = hg if market.startswith("th") else ag
        return (v > line) if side == "over" else (v < line)
    if market == "ht1x2":
        if th is None:
            return None
        return (side == "1" and th > ta) or (side == "X" and th == ta) or (side == "2" and ta > th)
    if market in ("ht_ou05", "ht_ou15"):
        if th is None:
            return None
        line = _line_of(market)
        return (th + ta > line) if side == "over" else (th + ta < line)
    if market == "sh1x2":
        if sh is None:
            return None
        return (side == "1" and sh > sa) or (side == "X" and sh == sa) or (side == "2" and sa > sh)
    if market in ("sh_ou05", "sh_ou15"):
        if sh is None:
            return None
        line = _line_of(market)
        return (sh + sa > line) if side == "over" else (sh + sa < line)
    if market.startswith("cn_ou"):
        if m.get("hc") is None or m.get("ac") is None:
            return None
        line = _line_of(market)
        tot = m["hc"] + m["ac"]
        return (tot > line) if side == "over" else (tot < line)
    if market.startswith("yc_ou"):
        if m.get("hy") is None or m.get("ay") is None:
            return None
        line = _line_of(market)
        tot = m["hy"] + m["ay"]
        return (tot > line) if side == "over" else (tot < line)
    return None


# ---------------------------------------------------------------- league container
