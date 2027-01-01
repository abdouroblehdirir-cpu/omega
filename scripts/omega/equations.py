#!/usr/bin/env python3
"""OMEGA reverse-equation layer.

Implements all 1,000,000 EQ7 equations from the supplied v7 generator:
ten families, each a 500 x 200 parameter grid. The equations are addressed in
O(1) by EQ7-0000001 .. EQ7-1000000 and can be screened or evaluated without
storing a million rows.

The equations read 1X2 probabilities. To keep the audit honest, the model's
own fair odds (1 / probability) are passed as the three prices, so no closing
line, opening line or bookmaker price becomes a model input.

The full million-equation screen is a search over a fixed, deterministic
sample of real settled matches. A short list from each family is then scored
on a separate validation slice. Only the winning family equations are offered
to the walk-forward test in backtest.py.
"""
import concurrent.futures
import datetime as dt
import math
import os

FAMILY_NAMES = (
    "Inv-Hyperbolic-v7",
    "Inv-Geometric-v7",
    "Inv-Arsinh-v7",
    "Inv-HypGeom-v7",
    "Inv-LogLinear-v7",
    "Inv-PoisSkew-v7",
    "Inv-VigRate-v7",
    "Inv-OddsSpread-v7",
    "Inv-Harmonic-v7",
    "Inv-Skellam-v7",
)

# (low1, high1, low2, high2) for the exact 500 x 200 grid of each family.
FAMILY_GRIDS = (
    (0.28007, 1.38007, 1.55007, 4.25007),
    (0.40011, 1.02011, 1.18011, 1.88011),
    (0.70013, 2.40013, 0.52013, 1.50013),
    (0.02017, 0.98017, 0.42017, 0.96017),
    (0.14019, 0.58019, 0.28019, 0.74019),
    (2.20023, 3.80023, 0.34023, 0.98023),
    (2.35029, 3.95029, -4.50029, 6.20029),
    (2.10031, 3.40031, 0.04031, 0.56031),
    (1.02037, 2.08037, 0.14037, 0.76037),
    (2.25041, 3.85041, 0.28041, 1.02041),
)
GRID_N1 = 500
GRID_N2 = 200
PER_FAMILY = GRID_N1 * GRID_N2
N_EQUATIONS = len(FAMILY_NAMES) * PER_FAMILY
MAX_GOALS = 8
_LN2 = math.log(2.0)


def _grid_values(lo, hi, n):
    step = (hi - lo) / (n - 1)
    return [lo + step * i for i in range(n)]


# Precompute the exact parameter ticks once. This is 500 + 200 values, not 1M rows.
_TICKS = []
for _lo1, _hi1, _lo2, _hi2 in FAMILY_GRIDS:
    _TICKS.append((_grid_values(_lo1, _hi1, GRID_N1), _grid_values(_lo2, _hi2, GRID_N2)))


def parse_equation_id(eq_id):
    """Return (number, family_index, row, col) or raise ValueError."""
    text = str(eq_id).strip().upper()
    if text.startswith("EQ7-"):
        text = text[4:]
    if not text.isdigit():
        raise ValueError("Use an equation ID from EQ7-0000001 to EQ7-1000000")
    number = int(text)
    if not 1 <= number <= N_EQUATIONS:
        raise ValueError("Use an equation ID from EQ7-0000001 to EQ7-1000000")
    zero = number - 1
    fam = zero // PER_FAMILY
    rem = zero % PER_FAMILY
    return number, fam, rem // GRID_N2, rem % GRID_N2


def parameters_at(number):
    """Return (eq_id, family, a, b) for every valid equation number."""
    _, fam, i1, i2 = parse_equation_id(number)
    a = _TICKS[fam][0][i1]
    b = _TICKS[fam][1][i2]
    return f"EQ7-{number:07d}", FAMILY_NAMES[fam], a, b


def get_equation(eq_id):
    """O(1) lookup of any equation ID, with its family, parameters and formula."""
    number, fam, i1, i2 = parse_equation_id(eq_id)
    a = _TICKS[fam][0][i1]
    b = _TICKS[fam][1][i2]
    return {
        "id": f"EQ7-{number:07d}",
        "number": number,
        "familyIndex": fam,
        "family": FAMILY_NAMES[fam],
        "a": a,
        "b": b,
        "formula": formula_text(fam, a, b),
    }


def formula_text(fam, a, b):
    """The readable formula for one family and parameter pair."""
    if fam == 0:
        return f"l_HA = 0.5 * (mu_h +/- {b:.5f} * tanh({a:.5f} * ln(pH/pA)))"
    if fam == 1:
        return f"lH = {b:.5f}*(OA/OH)^{a:.5f}; lA = {b - 0.06:.5f}*(OH/OA)^{a:.5f}"
    if fam == 2:
        return f"lH = 1.46*arsinh({a:.5f}*pH/pA)^{0.65*b:.5f}; lA = 1.39*arsinh({a:.5f}*pA/pH)^{0.65*b:.5f}"
    if fam == 3:
        return f"l_HA = {a:.5f}*l_geom({b:.5f}) + {1 - a:.5f}*l_hyp(0.80, 2.45)"
    if fam == 4:
        return f"lH = exp({a:.5f} + {b:.5f}*ln(OA/OH)); lA = exp({a - 0.04:.5f} - {b:.5f}*ln(OA/OH))"
    if fam == 5:
        return f"mu = {a:.5f}*(0.26/pD)^0.35; dm = {b:.5f}*ln(pH/pA)"
    if fam == 6:
        return f"mu = {a:.5f} + {b:.5f}*(V - 0.08); dm = 0.62*ln(pH/pA)"
    if fam == 7:
        return f"mu = {a:.5f} + {b:.5f}*|ln(OA/OH)|; dm = 0.66*ln(pH/pA)"
    if fam == 8:
        return f"lH = {a:.5f}*OA/(OH + {b:.5f}*OD); lA = {a - 0.06:.5f}*OH/(OA + {b:.5f}*OD)"
    return f"mu = {a:.5f}*(1 - 0.5*(pD-0.24)); dm = {b:.5f}*sqrt(mu)*1.45*(pH-pA)"


def compute_lambdas(fam, a, b, ph, pd, pa):
    """Exact v7 lambda formulas for model 1X2 probabilities as fair prices."""
    ph = max(1e-6, float(ph))
    pd = max(1e-6, float(pd))
    pa = max(1e-6, float(pa))
    s = ph + pd + pa
    ph, pd, pa = ph / s, pd / s, pa / s
    # Fair odds from probabilities. Devigging fair odds returns these probabilities.
    oh, od, oa = 1.0 / ph, 1.0 / pd, 1.0 / pa
    vig = 0.0
    log_ratio = math.log(max(ph, 1e-6) / max(pa, 1e-6))
    oa_oh = max(0.03, min(35.0, oa / max(oh, 0.1)))
    oh_oa = max(0.03, min(35.0, oh / max(oa, 0.1)))
    mu_hyp = max(1.4, min(4.9, 2.85 + 0.9 * (0.28 - pd) * 4.0))

    if fam == 0:
        dm = b * math.tanh(a * log_ratio)
        return 0.5 * (mu_hyp + dm), 0.5 * (mu_hyp - dm)
    if fam == 1:
        return b * (oa_oh ** a), (b - 0.06) * (oh_oa ** a)
    if fam == 2:
        return (1.46 * (math.asinh(a * max(ph, 1e-4) / max(pa, 0.03)) ** (0.65 * b)),
                1.39 * (math.asinh(a * max(pa, 1e-4) / max(ph, 0.03)) ** (0.65 * b)))
    if fam == 3:
        lhg, lag = 1.48 * (oa_oh ** b), 1.42 * (oh_oa ** b)
        dmh = 2.45 * math.tanh(0.80 * log_ratio)
        lhh, lah = 0.5 * (mu_hyp + dmh), 0.5 * (mu_hyp - dmh)
        return a * lhg + (1.0 - a) * lhh, a * lag + (1.0 - a) * lah
    if fam == 4:
        return math.exp(a + b * math.log(oa_oh)), math.exp(a - 0.04 - b * math.log(oa_oh))
    if fam == 5:
        mu = max(1.4, min(4.9, a * ((0.26 / max(pd, 0.06)) ** 0.35)))
        dm = b * log_ratio
        return 0.5 * (mu + dm), 0.5 * (mu - dm)
    if fam == 6:
        mu = max(1.4, min(5.0, a + b * (vig - 0.08)))
        dm = 0.62 * log_ratio
        return 0.5 * (mu + dm), 0.5 * (mu - dm)
    if fam == 7:
        mu = max(1.4, min(5.0, a + b * abs(math.log(oa_oh))))
        dm = 0.66 * log_ratio
        return 0.5 * (mu + dm), 0.5 * (mu - dm)
    if fam == 8:
        return a * (oa / (oh + b * od)), (a - 0.06) * (oh / (oa + b * od))
    mu = max(1.4, min(4.9, a * (1.0 - 0.5 * (pd - 0.24))))
    dm = b * math.sqrt(mu) * 1.45 * (ph - pa)
    return 0.5 * (mu + dm), 0.5 * (mu - dm)


def _poisson_vec(lam):
    p = math.exp(-lam)
    out = [p]
    for k in range(1, MAX_GOALS):
        p = p * lam / k
        out.append(p)
    return out


def result_from_lambdas(lh, la):
    """Independent-Poisson 1X2 from the v7 lambdas, using the 0..7 goal grid."""
    lh = max(0.08, min(4.60, lh))
    la = max(0.08, min(4.60, la))
    phv = _poisson_vec(lh)
    pav = _poisson_vec(la)
    home = draw = 0.0
    for i in range(MAX_GOALS):
        hi = phv[i]
        for j in range(MAX_GOALS):
            z = hi * pav[j]
            if i > j:
                home += z
            elif i == j:
                draw += z
    total = sum(phv) * sum(pav)
    if total <= 0:
        return [0.4, 0.3, 0.3]
    home /= total
    draw /= total
    away = max(0.0, 1.0 - home - draw)
    s = home + draw + away
    return [home / s, draw / s, away / s]


def equation_predict(fam, a, b, probs):
    """Apply one equation to a 1X2 probability vector."""
    lh, la = compute_lambdas(fam, a, b, probs[0], probs[1], probs[2])
    return result_from_lambdas(lh, la)


def equation_predict_id(eq_id, probs):
    """Apply any EQ7 ID to a 1X2 probability vector."""
    eq = get_equation(eq_id)
    return {
        "equation": eq,
        "probabilities": equation_predict(eq["familyIndex"], eq["a"], eq["b"], probs),
    }


def _poisson_logloss(pred, outcome):
    p = max(1e-9, pred[outcome])
    return -math.log(p)


def _screen_family(args):
    fam, probs, ys, shortlist_per_family = args
    vals1, vals2 = _TICKS[fam]
    candidates = []
    for i1, a in enumerate(vals1):
        for i2, b in enumerate(vals2):
            total = 0.0
            for p, y in zip(probs, ys):
                q = equation_predict(fam, a, b, p)
                total -= math.log(max(1e-9, q[y]))
            candidates.append((total, i1, i2))
    candidates.sort(key=lambda x: x[0])
    out = []
    for total, i1, i2 in candidates[:shortlist_per_family]:
        number = fam * PER_FAMILY + i1 * GRID_N2 + i2 + 1
        a, b = vals1[i1], vals2[i2]
        out.append({
            "id": f"EQ7-{number:07d}",
            "number": number,
            "familyIndex": fam,
            "family": FAMILY_NAMES[fam],
            "a": a,
            "b": b,
            "screenLogLoss": round(total / len(ys), 6),
            "formula": formula_text(fam, a, b),
        })
    return out


def screen_equations(records, screen_count=12, shortlist_per_family=40, workers=None):
    """Evaluate all 1,000,000 equations on a small real-match screen.

    records: dicts with ``model`` [pH,pD,pA] and ``y`` in {0,1,2}.
    The screen uses every screen_count-th record after sorting by match identity,
    so it is deterministic and unchanged between runs with the same data.

    Returns the best ``shortlist_per_family`` candidates per family by total
    log-loss on the screen, plus a count of equations evaluated. The ten
    families run in parallel when the host allows it, so the exact million-row
    pass does not multiply the workflow runtime by ten.
    """
    if not records:
        return {"evaluated": 0, "perFamily": len(FAMILY_NAMES), "shortlist": [], "screenMatches": 0}
    ordered = sorted(records, key=lambda r: (r.get("home", ""), r.get("away", ""), r.get("date", "")))
    n = len(ordered)
    take = min(n, max(1, int(screen_count)))
    if take == 1:
        sample = ordered[:1]
    else:
        sample = [ordered[round(i * (n - 1) / (take - 1))] for i in range(take)]
    probs = [[max(1e-6, float(x)) for x in r["model"]] for r in sample]
    for p in probs:
        s = sum(p)
        p[0], p[1], p[2] = p[0] / s, p[1] / s, p[2] / s
    ys = [int(r["y"]) for r in sample]

    jobs = [(fam, probs, ys, shortlist_per_family) for fam in range(len(FAMILY_NAMES))]
    if workers is None:
        workers = min(len(jobs), max(1, os.cpu_count() or 1))
    if workers <= 1:
        by_family = [_screen_family(job) for job in jobs]
    else:
        try:
            with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as pool:
                by_family = list(pool.map(_screen_family, jobs))
        except Exception:
            by_family = [_screen_family(job) for job in jobs]
    shortlist = [item for group in by_family for item in group]
    return {
        "evaluated": N_EQUATIONS,
        "perFamily": len(FAMILY_NAMES),
        "screenMatches": len(sample),
        "shortlist": shortlist,
        "workers": workers,
        "generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
    }


def score_equation(records, fam, a, b, blend_weight=1.0):
    """Score one equation (or a blend with the model) on records."""
    if not records:
        return None
    weight = max(0.0, min(1.0, float(blend_weight)))
    ll = rps = brier = 0.0
    hits = 0
    for r in records:
        m = [float(x) for x in r["model"]]
        s = sum(m) or 1.0
        m = [x / s for x in m]
        e = equation_predict(fam, a, b, m)
        p = [weight * e[k] + (1.0 - weight) * m[k] for k in range(3)]
        s = sum(p) or 1.0
        p = [x / s for x in p]
        y = int(r["y"])
        ll -= math.log(max(1e-9, p[y]))
        brier += sum((p[k] - (1.0 if k == y else 0.0)) ** 2 for k in range(3)) / 3.0
        cp = [p[0], p[0] + p[1]]
        cy = [1.0 if y == 0 else 0.0, 1.0 if y in (0, 1) else 0.0]
        rps += sum((cp[k] - cy[k]) ** 2 for k in range(2)) / 2.0
        if max(range(3), key=lambda k: p[k]) == y:
            hits += 1
    n = len(records)
    return {
        "n": n,
        "blendWeight": weight,
        "logLoss": round(ll / n, 6),
        "rps": round(rps / n, 6),
        "brier": round(brier / n, 6),
        "hitRate": round(hits / n, 6),
    }


def registry_summary():
    """Metadata for the website: all ten families and the million-equation index."""
    return {
        "equations": N_EQUATIONS,
        "families": len(FAMILY_NAMES),
        "perFamily": PER_FAMILY,
        "grid": [GRID_N1, GRID_N2],
        "range": ["EQ7-0000001", "EQ7-1000000"],
        "familyNames": list(FAMILY_NAMES),
        "familyRanges": [
            {
                "family": FAMILY_NAMES[i],
                "index": i,
                "from": f"EQ7-{i * PER_FAMILY + 1:07d}",
                "to": f"EQ7-{(i + 1) * PER_FAMILY:07d}",
                "a": [FAMILY_GRIDS[i][0], FAMILY_GRIDS[i][1]],
                "b": [FAMILY_GRIDS[i][2], FAMILY_GRIDS[i][3]],
            }
            for i in range(len(FAMILY_NAMES))
        ],
    }


# ------------------------------------------------------- walk-forward audit --
def _rps3(p, y):
    cp = (p[0], p[0] + p[1])
    cy = (1.0 if y == 0 else 0.0, 1.0 if y in (0, 1) else 0.0)
    return sum((cp[k] - cy[k]) ** 2 for k in range(2)) / 2.0


def _blend_metrics(records, fam, a, b, weight):
    """Score one blended equation over records with model probs and outcomes."""
    ll = rps = brier = 0.0
    hits = clv_n = 0
    clv = 0.0
    for r in records:
        m = [float(x) for x in r["model"]]
        s = sum(m) or 1.0
        m = [x / s for x in m]
        e = equation_predict(fam, a, b, m)
        w = max(0.0, min(1.0, float(weight)))
        p = [w * e[k] + (1.0 - w) * m[k] for k in range(3)]
        s = sum(p) or 1.0
        p = [x / s for x in p]
        y = int(r["y"])
        ll -= math.log(max(1e-9, p[y]))
        brier += sum((p[k] - (1.0 if k == y else 0.0)) ** 2 for k in range(3)) / 3.0
        rps += _rps3(p, y)
        if max(range(3), key=lambda k: p[k]) == y:
            hits += 1
        odds = r.get("odds") or []
        if len(odds) >= 3 and all(isinstance(x, (int, float)) and x > 1.0 for x in odds[:3]):
            pick = max(range(3), key=lambda k: p[k])
            clv += p[pick] * float(odds[pick]) - 1.0
            clv_n += 1
    n = max(len(records), 1)
    return {
        "n": len(records),
        "logLoss": round(ll / n, 6),
        "rps": round(rps / n, 6),
        "brier": round(brier / n, 6),
        "hitRate": round(hits / n, 6),
        "clv": round(clv / clv_n, 6) if clv_n else None,
        "clvPriced": clv_n,
    }


def audit_walkforward(records, screen_count=12, shortlist_per_family=40):
    """Run the full 1,000,000-equation audit on real walk-forward records.

    The model's own out-of-sample 1X2 probabilities are the only inputs.
    No bookmaker price enters the screen. Odds are used only to measure CLV
    on the final promotion test. The candidate is promoted only if it lowers
    log-loss, lowers RPS and raises average CLV at the same time.
    """
    mapped = []
    for r in records:
        hg, ag = int(r["hg"]), int(r["ag"])
        y = 0 if hg > ag else (1 if hg == ag else 2)
        odds = r.get("odds") or []
        mapped.append({
            "home": r.get("h", ""), "away": r.get("a", ""), "date": r.get("d", ""),
            "model": [float(x) for x in r["p"][:3]], "y": y,
            "odds": [float(odds[i]) for i in range(3)] if len(odds) >= 3 and all(isinstance(odds[i], (int, float)) and odds[i] > 1.0 for i in range(3)) else None,
        })
    if not mapped:
        return {"evaluated": 0, "promoted": False, "applied": False, "familyWinners": [],
                "registry": registry_summary(), "screenMatches": 0, "validationMatches": 0, "testMatches": 0}
    ordered = sorted(mapped, key=lambda r: (r["date"], r["home"], r["away"]))
    n = len(ordered)
    screen = screen_equations(ordered, screen_count=min(screen_count, n), shortlist_per_family=shortlist_per_family)
    shortlist = screen.get("shortlist", [])
    # Validation slice: up to 756 real records. Test slice: latest priced records, up to 600.
    val_end = max(1, n - 400)
    val_start = max(0, val_end - 756)
    validation = ordered[val_start:val_end] or ordered[-min(756, n):]
    priced = [r for r in ordered if r.get("odds")]
    test = priced[-600:] if priced else ordered[-min(600, n):]
    weights = (0.02, 0.05, 0.10, 0.20, 0.40, 0.60, 1.0)
    baseline_val = _blend_metrics(validation, 0, 0.5, 1.5, 0.0)
    baseline_test = _blend_metrics(test, 0, 0.5, 1.5, 0.0)
    by_family = {}
    for item in shortlist:
        fam = int(item["familyIndex"])
        best = None
        for w in weights:
            m = _blend_metrics(validation, fam, item["a"], item["b"], w)
            if best is None or m["logLoss"] < best["metrics"]["logLoss"]:
                best = {"weight": w, "metrics": m}
        if best is None:
            continue
        if fam not in by_family or best["metrics"]["logLoss"] < by_family[fam]["metrics"]["logLoss"]:
            by_family[fam] = {"item": item, "weight": best["weight"], "metrics": best["metrics"]}
    family_winners = []
    for fam in range(len(FAMILY_NAMES)):
        if fam not in by_family:
            continue
        chosen = by_family[fam]
        item = chosen["item"]
        t = _blend_metrics(test, fam, item["a"], item["b"], chosen["weight"])
        family_winners.append({
            "id": item["id"], "familyIndex": fam, "family": item["family"],
            "a": round(float(item["a"]), 6), "b": round(float(item["b"]), 6),
            "formula": item["formula"], "blendWeight": chosen["weight"],
            "screenLogLoss": item["screenLogLoss"],
            "validation": chosen["metrics"],
            "test": t,
        })
    family_winners.sort(key=lambda x: x["validation"]["logLoss"])
    selected = family_winners[0] if family_winners else None
    promoted = bool(
        selected
        and baseline_test["logLoss"] is not None
        and selected["test"]["logLoss"] < baseline_test["logLoss"]
        and selected["test"]["rps"] < baseline_test["rps"]
        and baseline_test["clv"] is not None
        and selected["test"]["clv"] is not None
        and selected["test"]["clv"] > baseline_test["clv"]
    )
    return {
        "evaluated": screen["evaluated"], "perFamily": screen["perFamily"],
        "registry": registry_summary(), "generatedAt": screen.get("generatedAt"),
        "screenMatches": screen["screenMatches"],
        "validationMatches": len(validation), "testMatches": len(test),
        "pricedTestMatches": sum(1 for r in test if r.get("odds")),
        "shortlistPerFamily": shortlist_per_family,
        "familyWinners": family_winners,
        "selected": selected,
        "candidate": selected,
        "baseline": {"validation": baseline_val, "test": baseline_test},
        "promotionGate": {
            "needs": "lower log-loss, lower RPS and higher average CLV than the live model",
            "baselineLogLoss": baseline_test["logLoss"], "baselineRps": baseline_test["rps"],
            "baselineClv": baseline_test["clv"],
            "candidateLogLoss": selected["test"]["logLoss"] if selected else None,
            "candidateRps": selected["test"]["rps"] if selected else None,
            "candidateClv": selected["test"]["clv"] if selected else None,
            "promoted": promoted,
        },
        "promoted": promoted,
        "applied": False,
        "note": "All 1,000,000 EQ7 equations are screened on real settled matches. Live forecasts use the candidate only when all three promotion checks pass.",
    }
