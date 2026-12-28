"""OMEGA engine: walk-forward evaluation, online ensemble, calibration, live forecasts."""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import date

import numpy as np

from . import config as C
from .models import (KMAX, MODEL_NAMES, EloState, FormState, GaussianState, PoissonFit,
                     implied_1x2, matrix_bp, matrix_dc, matrix_poisson)

TOT_GRID = np.add.outer(np.arange(KMAX + 1), np.arange(KMAX + 1))
PROB_NAMES = ["h", "d", "a", "o15", "o25", "o35", "btts", "dc1x", "dcx2", "dc12"]
MARKET_ORDER = ["1x2", "dc", "dnb", "ou15", "ou25", "ou35", "btts", "cs", "safest"]
BOOK_NAMES = {
    "b365": "Bet365", "bf": "Betfair", "bv": "BetVictor", "bw": "Betway",
    "pp": "Pinnacle", "skb": "Sportingbet", "avg": "Market average", "max": "Market maximum",
}


def day_ord(s: str) -> int:
    return date.fromisoformat(s).toordinal()


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30, 30)))


# ----------------------------------------------------------- market maths ----
def raw_probs(m: np.ndarray) -> np.ndarray:
    h, d_, a = implied_1x2(m)
    over = lambda L: float(m[TOT_GRID > L].sum())
    btts = float(m[1:, 1:].sum())
    return np.array([h, d_, a, over(1.5), over(2.5), over(3.5), btts, h + d_, d_ + a, h + a])


MARKET_MODEL = "market"


def market_probs(odds_1x2, odds_ou=None):
    """Normalised market-implied probabilities from average odds. Returns (p1x2 or None, p_over25 or None)."""
    m = None
    if odds_1x2 and all(odds_1x2) and all(float(o) > 1.0 for o in odds_1x2):
        inv = [1.0 / float(o) for o in odds_1x2]
        s = sum(inv)
        m = [x / s for x in inv]
    o25 = None
    if odds_ou and all(odds_ou) and all(float(o) > 1.0 for o in odds_ou):
        inv = [1.0 / float(o) for o in odds_ou]
        s = sum(inv)
        o25 = inv[0] / s
    return m, o25


def identity_calib() -> dict:
    return {"T": 1.0, "platt": [[1.0, 0.0] for _ in range(7)], "market_w": {"1x2": 0.0, "ou25": 0.0}}


def calibrate(raw: np.ndarray, calib: dict, mkt=None) -> np.ndarray:
    p = np.array(raw, dtype=float)
    T = float(calib.get("T", 1.0))
    x = np.clip(p[:3], 1e-9, 1.0) ** (1.0 / T)
    p[:3] = x / x.sum()
    for j, (a, b) in zip(range(3, 10), calib.get("platt", [])):
        q = min(max(float(p[j]), 1e-6), 1 - 1e-6)
        z = math.log(q / (1 - q))
        p[j] = float(sigmoid(a * z + b))
    # Shrink toward the market consensus, with a weight fitted on earlier forecasts only.
    mw = calib.get("market_w") or {}
    if mkt:
        m12, m25 = mkt
        w = float(mw.get("1x2", 0.0))
        if m12 and w > 0:
            p[:3] = (1.0 - w) * p[:3] + w * np.array(m12, dtype=float)
            p[:3] = p[:3] / p[:3].sum()
        w2 = float(mw.get("ou25", 0.0))
        if m25 is not None and w2 > 0:
            p[4] = (1.0 - w2) * float(p[4]) + w2 * float(m25)
    return p


_BIN_Y = {
    3: lambda hg, ag: hg + ag > 1.5,
    4: lambda hg, ag: hg + ag > 2.5,
    5: lambda hg, ag: hg + ag > 3.5,
    6: lambda hg, ag: hg > 0 and ag > 0,
    7: lambda hg, ag: hg >= ag,
    8: lambda hg, ag: ag >= hg,
    9: lambda hg, ag: hg != ag,
}


def _fit_platt(p: np.ndarray, y: np.ndarray):
    q = np.clip(p, 1e-6, 1 - 1e-6)
    z = np.log(q / (1 - q))
    a, b = 1.0, 0.0
    for _ in range(8):
        s = sigmoid(a * z + b)
        ga = float(((s - y) * z).sum()) + 1e-3 * (a - 1.0)
        gb = float((s - y).sum()) + 1e-3 * b
        w = s * (1 - s) + 1e-6
        haa = float((w * z * z).sum()) + 1e-3
        hab = float((w * z).sum())
        hbb = float(w.sum()) + 1e-3
        det = haa * hbb - hab * hab
        if det <= 1e-12:
            break
        a -= (hbb * ga - hab * gb) / det
        b -= (haa * gb - hab * ga) / det
    a, b = float(np.clip(a, 0.25, 2.5)), float(np.clip(b, -2.0, 2.0))
    if not (math.isfinite(a) and math.isfinite(b)):
        return 1.0, 0.0
    return a, b


def fit_calibration(buffer: list) -> dict:
    """Temperature scaling for 1X2 and Platt scaling for binary markets."""
    raws = np.array([b[0] for b in buffer], dtype=float)
    hg = np.array([b[1] for b in buffer], dtype=float)
    ag = np.array([b[2] for b in buffer], dtype=float)
    y = np.where(hg > ag, 0, np.where(hg == ag, 1, 2))
    n = len(y)
    best_T, best_ll = 1.0, 1e18
    for T in np.arange(0.55, 1.95, 0.025):
        x = np.clip(raws[:, :3], 1e-9, 1.0) ** (1.0 / T)
        x = x / x.sum(axis=1, keepdims=True)
        ll = -float(np.log(np.clip(x[np.arange(n), y], 1e-12, 1)).mean())
        if ll < best_ll:
            best_T, best_ll = float(T), ll
    platt = []
    for j in range(3, 10):
        yj = np.array([1.0 if _BIN_Y[j](int(a), int(b)) else 0.0 for a, b in zip(hg, ag)])
        platt.append(list(_fit_platt(raws[:, j], yj)))
    # Market shrink weight: grid search on earlier forecasts that carried market odds.
    market_w = {"1x2": 0.0, "ou25": 0.0}
    x12 = np.clip(raws[:, :3], 1e-9, 1.0) ** (1.0 / best_T)
    x12 = x12 / x12.sum(axis=1, keepdims=True)
    mk12 = [(i, b[3]) for i, b in enumerate(buffer) if len(b) > 3 and b[3]]
    if len(mk12) >= 100:
        idx = np.array([i for i, _ in mk12])
        mkt = np.array([m for _, m in mk12], dtype=float)
        yy = y[idx]
        base = x12[idx]
        best_w, best_v = 0.0, 1e18
        for w in np.arange(0.0, C.MARKET_SHRINK_MAX + 1e-9, 0.05):
            q = (1.0 - w) * base + w * mkt
            q = q / q.sum(axis=1, keepdims=True)
            v = -float(np.log(np.clip(q[np.arange(len(yy)), yy], 1e-12, 1)).mean())
            if v < best_v:
                best_w, best_v = float(w), v
        market_w["1x2"] = round(best_w, 3)
    a25, b25 = platt[1]
    o25_p = np.array([float(sigmoid(a25 * math.log(min(max(float(q), 1e-6), 1 - 1e-6) /
                      (1 - min(max(float(q), 1e-6), 1 - 1e-6))) + b25)) for q in raws[:, 4]])
    mko = [(i, b[4]) for i, b in enumerate(buffer) if len(b) > 4 and b[4] is not None]
    if len(mko) >= 100:
        idx = np.array([i for i, _ in mko])
        mkt = np.array([m for _, m in mko], dtype=float)
        yy = (hg[idx] + ag[idx] > 2.5).astype(float)
        base = o25_p[idx]
        best_w, best_v = 0.0, 1e18
        for w in np.arange(0.0, C.MARKET_SHRINK_MAX + 1e-9, 0.05):
            q = np.clip((1.0 - w) * base + w * mkt, 1e-9, 1 - 1e-9)
            v = -float((yy * np.log(q) + (1 - yy) * np.log(1 - q)).mean())
            if v < best_v:
                best_w, best_v = float(w), v
        market_w["ou25"] = round(best_w, 3)
    return {"T": round(best_T, 4), "platt": [[round(a, 5), round(b, 5)] for a, b in platt],
            "market_w": market_w, "market_n": len(mk12)}


def top_scores(m: np.ndarray, n: int = 6):
    flat = m.ravel()
    idx = np.argsort(flat)[::-1][:n]
    out = []
    for k in idx:
        i, j = divmod(int(k), KMAX + 1)
        out.append([f"{i}-{j}", round(float(flat[k]), 4)])
    return out


def pick_set(p: np.ndarray, top_scores_list) -> dict:
    h, d_, a = float(p[0]), float(p[1]), float(p[2])
    o15, o25, o35, btts = float(p[3]), float(p[4]), float(p[5]), float(p[6])
    dc1x, dcx2, dc12 = float(p[7]), float(p[8]), float(p[9])
    picks = {}
    picks["1x2"] = ("1" if h >= d_ and h >= a else ("X" if d_ >= a else "2"), max(h, d_, a))
    dcp = {"1X": dc1x, "X2": dcx2, "12": dc12}
    k = max(dcp, key=dcp.get)
    picks["dc"] = (k, dcp[k])
    picks["dnb"] = ("H" if h >= a else "A", max(h, a))
    picks["ou15"] = ("O1.5" if o15 >= 0.5 else "U1.5", max(o15, 1 - o15))
    picks["ou25"] = ("O2.5" if o25 >= 0.5 else "U2.5", max(o25, 1 - o25))
    picks["ou35"] = ("O3.5" if o35 >= 0.5 else "U3.5", max(o35, 1 - o35))
    picks["btts"] = ("BTTS" if btts >= 0.5 else "NOBTTS", max(btts, 1 - btts))
    picks["cs"] = (top_scores_list[0][0], float(top_scores_list[0][1]))
    cands = ["1x2", "dc", "ou15", "ou25", "ou35", "btts"]
    best = max(cands, key=lambda c: picks[c][1])
    picks["safest"] = (best, picks[best][0], picks[best][1])
    return picks


def pick_hits(pick: str, hg: int, ag: int):
    """Return True/False, or None when the market is a push (draw on DNB)."""
    if pick == "1":
        return hg > ag
    if pick == "X":
        return hg == ag
    if pick == "2":
        return hg < ag
    if pick == "1X":
        return hg >= ag
    if pick == "X2":
        return ag >= hg
    if pick == "12":
        return hg != ag
    if pick == "H":
        return None if hg == ag else hg > ag
    if pick == "A":
        return None if hg == ag else ag > hg
    if pick.startswith("O"):
        return hg + ag > float(pick[1:])
    if pick.startswith("U"):
        return hg + ag < float(pick[1:])
    if pick == "BTTS":
        return hg > 0 and ag > 0
    if pick == "NOBTTS":
        return not (hg > 0 and ag > 0)
    return pick == f"{hg}-{ag}"


# --------------------------------------------------------- competition ------
class CompEngine:
    def __init__(self, comp: str, rows: list[dict], team_names: list[str] | None = None):
        self.comp = comp
        self.rows = sorted(rows, key=lambda r: r["date"])
        teams = sorted({r["home"] for r in self.rows} | {r["away"] for r in self.rows})
        self.teams = teams
        self.tidx = {t: i for i, t in enumerate(teams)}
        nt = len(teams)
        self.elo = EloState()
        self.ts = GaussianState()
        self.form = FormState()
        self.pois = PoissonFit(nt, half_life=C.HALF_LIFE["poisson"], ridge=C.RIDGE["poisson"])
        self.dc = PoissonFit(nt, half_life=C.HALF_LIFE["dc"], ridge=C.RIDGE["dc"])
        self.bp = PoissonFit(nt, half_life=C.HALF_LIFE["bp"], ridge=C.RIDGE["bp"])
        self.arr_hi = np.array([self.tidx[r["home"]] for r in self.rows], dtype=int)
        self.arr_ai = np.array([self.tidx[r["away"]] for r in self.rows], dtype=int)
        self.arr_hg = np.array([r["hg"] for r in self.rows], dtype=float)
        self.arr_ag = np.array([r["ag"] for r in self.rows], dtype=float)
        self.arr_ord = np.array([day_ord(r["date"]) for r in self.rows], dtype=int)
        self.idx = 0
        self.base_counts = np.array([4.0, 3.0, 4.0])
        self.total_days: list[int] = []
        self.total_vals: list[int] = []
        self.last_fit = 0

    # ---- learning ----
    def _learn(self, i: int) -> None:
        r = self.rows[i]
        dt = date.fromordinal(int(self.arr_ord[i]))
        hg, ag = int(r["hg"]), int(r["ag"])
        self.elo.update(r["home"], r["away"], hg, ag, dt)
        self.ts.update(r["home"], r["away"], hg, ag, dt)
        self.form.update(r["home"], r["away"], hg, ag, r.get("hs"), r.get("as"), r.get("hst"), r.get("ast"))
        self.base_counts *= 0.997
        self.base_counts[0 if hg > ag else (1 if hg == ag else 2)] += 1.0
        self.total_days.append(int(self.arr_ord[i]))
        self.total_vals.append(hg + ag)

    def advance_until(self, ordinal: int) -> None:
        while self.idx < len(self.rows) and self.arr_ord[self.idx] < ordinal:
            self._learn(self.idx)
            self.idx += 1

    def base_probs(self) -> list[float]:
        s = float(self.base_counts.sum())
        return [round(float(x / s), 6) for x in self.base_counts]

    def total_goals(self, ordinal: int) -> float:
        if len(self.total_vals) < 20:
            return 2.6
        arr_d = np.array(self.total_days[-4000:])
        arr_v = np.array(self.total_vals[-4000:], dtype=float)
        m = arr_d >= ordinal - 1500
        if not m.any():
            m = np.ones(len(arr_d), dtype=bool)
        w = np.power(0.5, np.maximum(ordinal - arr_d[m], 0) / 420.0)
        return float(np.clip((w * arr_v[m]).sum() / w.sum(), 1.9, 3.9))

    def fit_for(self, ordinal: int, force: bool = False) -> bool:
        n = self.idx
        if n < 30:
            return False
        if not force and self.last_fit == ordinal:
            return True
        hi, ai = self.arr_hi[:n], self.arr_ai[:n]
        hg, ag = self.arr_hg[:n], self.arr_ag[:n]
        ords = self.arr_ord[:n]
        mask = ords >= ordinal - 1500
        if int(mask.sum()) < 60:
            mask = np.ones(n, dtype=bool)
        args = (hi[mask], ai[mask], hg[mask], ag[mask], ords[mask], ordinal)
        for f in (self.pois, self.dc, self.bp):
            f.fit(*args, iters=3 if f.fitted else 14)
        self.elo.fit_mapping(date.fromordinal(ordinal))
        self.last_fit = ordinal
        return True

    # ---- prediction ----
    def matrices(self, home: str, away: str, ordinal: int, total: float):
        hi, ai = self.tidx.get(home), self.tidx.get(away)
        if hi is None or ai is None:
            hi = hi if hi is not None else -1
            ai = ai if ai is not None else -1
        mats, lams = [], {}
        if hi >= 0 and ai >= 0:
            lh, la = self.pois.lambdas(hi, ai)
            mats.append(matrix_poisson(lh, la)); lams["poisson"] = [lh, la]
            lh, la = self.dc.lambdas(hi, ai)
            mats.append(matrix_dc(lh, la, self.dc.rho)); lams["dixon_coles"] = [lh, la]
            lh, la = self.bp.lambdas(hi, ai)
            mats.append(matrix_bp(lh, la, self.bp.lc)); lams["bivariate_poisson"] = [lh, la]
        else:
            eh = 0.1 if hi < 0 else 0.0
            ea = 0.1 if ai < 0 else 0.0
            for _ in range(3):
                mats.append(matrix_poisson(max(total / 2 + 0.15 - eh, 0.4), max(total / 2 - 0.15 - ea, 0.4)))
            for nm in ("poisson", "dixon_coles", "bivariate_poisson"):
                lams[nm] = [round(max(total / 2 + 0.15 - eh, 0.4), 3), round(max(total / 2 - 0.15 - ea, 0.4), 3)]
        dt = date.fromordinal(ordinal)
        lh, la = self.elo.lambdas(home, away, dt, total)
        mats.append(matrix_poisson(lh, la)); lams["elo"] = [lh, la]
        lh, la = self.ts.lambdas(home, away, total)
        mats.append(matrix_poisson(lh, la)); lams["trueskill"] = [lh, la]
        lh, la = self.form.lambdas(home, away)
        mats.append(matrix_poisson(lh, la)); lams["form"] = [lh, la]
        return mats, lams

    def blend(self, mats: list[np.ndarray], weights: np.ndarray) -> np.ndarray:
        S = np.zeros_like(mats[0])
        for w, m in zip(weights, mats):
            S += float(w) * m
        return S / S.sum()


def make_prediction(eng: CompEngine, home: str, away: str, ordinal: int, weights: np.ndarray, calib: dict,
                    total: float | None = None, mkt=None):
    T = total if total is not None else eng.total_goals(ordinal)
    mats, lams = eng.matrices(home, away, ordinal, T)
    S = eng.blend(mats, weights)
    raw = raw_probs(S)
    p = calibrate(raw, calib, mkt)
    return S, raw, p, lams, T, mats


# ------------------------------------------------------------ backtest ------
def run_walkforward(engines: dict[str, CompEngine], starts: dict[str, int], log=print):
    from .models import implied_1x2 as i12

    calib = identity_calib()
    weights = np.ones(len(MODEL_NAMES)) / len(MODEL_NAMES)
    dloss = np.full(len(MODEL_NAMES), 0.95)   # discounted mean 1X2 log loss per model
    buffer: list[tuple] = []
    records: list[dict] = []
    cal = defaultdict(set)
    for comp, eng in engines.items():
        st = starts[comp]
        eng.advance_until(st)
        for i in range(eng.idx, len(eng.rows)):
            if eng.arr_ord[i] >= st:
                cal[int(eng.arr_ord[i])].add(comp)
    cur_month = None
    days = sorted(cal)
    log(f"[walkforward] {len(days)} match dates, {sum(len(v) for v in cal.values())} competition-days")
    for day in days:
        ym = date.fromordinal(day).strftime("%Y-%m")
        if ym != cur_month:
            if len(buffer) >= C.CALIB_MIN_SAMPLES:
                calib = fit_calibration(buffer)
                log(f"[calibration] refit at {ym}: T={calib['T']} buffer={len(buffer)}")
            cur_month = ym
        day_recs = []
        for comp in sorted(cal[day]):
            eng = engines[comp]
            eng.advance_until(day)
            j = eng.idx
            todays = []
            while j < len(eng.rows) and eng.arr_ord[j] == day:
                todays.append(eng.rows[j]); j += 1
            if not todays:
                continue
            if not eng.fit_for(day):
                continue
            T = eng.total_goals(day)
            base = eng.base_probs()
            for r in todays:
                odds = [r.get("odd_h"), r.get("odd_d"), r.get("odd_a"), r.get("odd_over"), r.get("odd_under")]
                mkt = market_probs(odds[:3], odds[3:5])
                S, raw, p, lams, _, mats = make_prediction(eng, r["home"], r["away"], day, weights, calib, T, mkt)
                mp = []
                for m in mats:
                    h, d_, a = i12(m)
                    mp.append([round(h, 6), round(d_, 6), round(a, 6)])
                cs = top_scores(S, 3)
                rec = {
                    "d": r["date"], "c": comp, "h": r["home"], "a": r["away"], "hg": int(r["hg"]), "ag": int(r["ag"]),
                    "p": [round(float(x), 6) for x in p], "raw": [round(float(x), 6) for x in raw],
                    "mp": mp, "base": base, "cs": cs,
                    "mkt": [round(x, 6) for x in mkt[0]] if mkt[0] else None,
                    "mkt_ou25": round(mkt[1], 6) if mkt[1] is not None else None,
                    "odds": odds,
                    "odds_max": [r.get("max_h") or r.get("odd_h"), r.get("max_d") or r.get("odd_d"), r.get("max_a") or r.get("odd_a")],
                }
                records.append(rec); day_recs.append(rec)
        # settle the day: learn results, update buffers and online weights
        for comp in sorted(cal[day]):
            engines[comp].advance_until(day + 1)
        for rec in day_recs:
            hg, ag = rec["hg"], rec["ag"]
            y = 0 if hg > ag else (1 if hg == ag else 2)
            buffer.append((np.array(rec["raw"]), hg, ag, rec.get("mkt"), rec.get("mkt_ou25")))
            for i in range(len(MODEL_NAMES)):
                pr = max(rec["mp"][i][y], 1e-9)
                dloss[i] = 0.997 * dloss[i] + 0.003 * (-math.log(pr))
        z = -C.HEDGE_ETA * (dloss - dloss.min())
        w = np.exp(np.clip(z, -30, 0))
        weights = w / w.sum()
    return records, weights, calib, buffer


# ----------------------------------------------------------- aggregation ----
def _season_of(d: str) -> str:
    y, m = int(d[:4]), int(d[5:7])
    return f"{y}/{str(y + 1)[-2:]}" if m >= 7 else f"{y - 1}/{str(y)[-2:]}"


def aggregate(records: list[dict], comps_meta: dict) -> dict:
    agg = {
        "n": 0, "brier": 0.0, "logloss": 0.0, "hit1x2": 0, "cs_hits": 0,
        "model_ll": [0.0] * len(MODEL_NAMES), "model_brier": [0.0] * len(MODEL_NAMES),
        "prev12_brier": 0.0, "prev12_ll": 0.0, "base_brier": 0.0, "base_ll": 0.0, "base_hit": 0,
        "markets": {k: [0, 0] for k in MARKET_ORDER},
        "league": {}, "season": {}, "month": {}, "bands": {}, "bands_safest": {},
        "value": {"n": 0, "wins": 0, "profit": 0.0, "staked": 0.0, "ev_sum": 0.0, "picks": [], "by_market": {},
                  "by_ev": {k: [0, 0, 0.0] for k in ("0.05", "0.08", "0.12", "0.20")},
                  "by_conf": {k: [0, 0, 0.0] for k in ("lt35", "35to50", "ge50")}},
        "thresholds": {f"{t:.2f}": [0, 0] for t in (0.60, 0.65, 0.70, 0.75, 0.80, 0.85)},
        "ece_1x2": 0.0,
        "market": {"n": 0, "ll": 0.0, "brier": 0.0, "hits": 0},
    }
    n = len(records)
    if n == 0:
        return agg
    y_all = np.zeros(n, dtype=int)
    p_all = np.zeros((n, 3))
    conf_pick = np.zeros(n)
    conf_hit = np.zeros(n)
    for i, r in enumerate(records):
        hg, ag, p = r["hg"], r["ag"], r["p"]
        y = 0 if hg > ag else (1 if hg == ag else 2)
        y_all[i] = y
        p_all[i] = p[:3]
        onehot = np.zeros(3); onehot[y] = 1.0
        brier = float(((np.array(p[:3]) - onehot) ** 2).sum())
        ll = -math.log(max(float(p[y]), 1e-9))
        agg["n"] += 1
        agg["brier"] += brier
        agg["logloss"] += ll
        picks = pick_set(np.array(p), r["cs"])
        hit12 = pick_hits(picks["1x2"][0], hg, ag)
        agg["hit1x2"] += int(bool(hit12))
        # per-model 1X2
        for mi, mp in enumerate(r["mp"]):
            oh = np.zeros(3); oh[y] = 1.0
            agg["model_ll"][mi] += -math.log(max(mp[y], 1e-9))
            agg["model_brier"][mi] += float(((np.array(mp) - oh) ** 2).sum())
        # baselines
        bp = r["base"]
        agg["base_brier"] += float(((np.array(bp) - onehot) ** 2).sum())
        agg["base_ll"] += -math.log(max(bp[y], 1e-9))
        agg["base_hit"] += int(int(np.argmax(bp)) == y)
        # market consensus (7th view, scored only where average odds exist)
        if r.get("mkt"):
            mk = agg["market"]
            mm = r["mkt"]
            mk["n"] += 1
            mk["ll"] += -math.log(max(float(mm[y]), 1e-9))
            mk["brier"] += float(((np.array(mm) - onehot) ** 2).sum())
            mk["hits"] += int(int(np.argmax(mm)) == y)
        views = []
        for mp in r["mp"]:
            views.append(np.array(mp))
            views.append(0.5 * np.array(mp) + 0.5 * np.array(bp))
        p12 = np.mean(views, axis=0)
        agg["prev12_brier"] += float(((p12 - onehot) ** 2).sum())
        agg["prev12_ll"] += -math.log(max(float(p12[y]), 1e-9))
        # markets
        for mk in MARKET_ORDER:
            if mk == "safest":
                mname, pk, prob = picks["safest"]
                h = pick_hits(pk, hg, ag); key = mname
            elif mk == "cs":
                pk, prob = picks["cs"]; h = pick_hits(pk, hg, ag); key = "cs"
            else:
                pk, prob = picks[mk]; h = pick_hits(pk, hg, ag); key = mk
            if h is None:
                continue
            pred_hit = 1 if h else 0
            m_ = agg["markets"][key]
            if mk != "safest":
                m_[0] += pred_hit; m_[1] += 1
            agg["markets"][mk][0] += pred_hit; agg["markets"][mk][1] += 1
        # confidence band for 1X2 top pick, safest pick
        cp, ch = picks["1x2"][1], 1 if hit12 else 0
        b = min(int(cp * 10), 9)
        band = agg["bands"].setdefault(f"{b/10:.1f}", [0, 0, 0.0])
        band[0] += ch; band[1] += 1; band[2] += cp
        sp, sh = picks["safest"][2], 1 if pick_hits(picks["safest"][1], hg, ag) else 0
        b = min(int(sp * 10), 9)
        band = agg["bands_safest"].setdefault(f"{b/10:.1f}", [0, 0, 0.0])
        band[0] += sh; band[1] += 1; band[2] += sp
        for t in agg["thresholds"]:
            if sp >= float(t):
                agg["thresholds"][t][0] += sh; agg["thresholds"][t][1] += 1
        # league  [n, hits, brier, ll, safest hits, safest n, base ll, base brier, prev12 ll, base hits]
        c = agg["league"].setdefault(r["c"], [0, 0, 0.0, 0.0, 0, 0, 0.0, 0.0, 0.0, 0])
        c[0] += 1; c[1] += int(bool(hit12)); c[2] += brier; c[3] += ll; c[4] += sh; c[5] += 1
        c[6] += -math.log(max(bp[y], 1e-9))
        c[7] += float(((np.array(bp) - onehot) ** 2).sum())
        c[8] += -math.log(max(float(p12[y]), 1e-9))
        c[9] += int(int(np.argmax(bp)) == y)
        # season & month
        s = agg["season"].setdefault(_season_of(r["d"]), [0, 0, 0.0, 0.0])
        s[0] += 1; s[1] += int(bool(hit12)); s[2] += brier; s[3] += ll
        mo = agg["month"].setdefault(r["d"][:7], [0, 0, 0.0, 0.0, 0, 0.0])
        mo[0] += 1; mo[1] += int(bool(hit12)); mo[2] += brier; mo[3] += ll; mo[4] += sh; mo[5] += sp
        # value bets (only where bookmaker odds exist)
        odds = r.get("odds") or [None] * 5
        omax = r.get("odds_max") or odds[:3]
        cands = []
        for side, pr, od, lab in ((0, float(p[0]), omax[0], "1"), (1, float(p[1]), omax[1], "X"), (2, float(p[2]), omax[2], "2")):
            if od and pr > 0.02:
                cands.append((pr * od - 1.0, "1x2", lab, pr, float(od)))
        if odds[3] and float(p[4]) > 0.02:
            cands.append((float(p[4]) * odds[3] - 1.0, "ou25", "O2.5", float(p[4]), float(odds[3])))
        if odds[4] and 1 - float(p[4]) > 0.02:
            cands.append(((1 - float(p[4])) * odds[4] - 1.0, "ou25", "U2.5", 1 - float(p[4]), float(odds[4])))
        if cands:
            ev, mkt, lab, pr, od = max(cands)
            if ev >= C.VALUE_MIN_EV:
                h = pick_hits(lab, hg, ag)
                won = 1 if h else 0
                v = agg["value"]
                pay = (od - 1.0) if won else -1.0
                v["n"] += 1; v["wins"] += won; v["staked"] += 1.0
                v["profit"] += pay
                v["ev_sum"] += ev
                bm = v["by_market"].setdefault(mkt, [0, 0, 0.0])
                bm[0] += 1; bm[1] += won; bm[2] += pay
                for t_ in v["by_ev"]:
                    if ev >= float(t_):
                        b_ = v["by_ev"][t_]; b_[0] += 1; b_[1] += won; b_[2] += pay
                ck = "lt35" if pr < 0.35 else ("35to50" if pr < 0.50 else "ge50")
                cb = v["by_conf"][ck]; cb[0] += 1; cb[1] += won; cb[2] += pay
                if len(v["picks"]) < 400:
                    v["picks"].append({"d": r["d"], "c": r["c"], "h": r["h"], "a": r["a"],
                                       "mkt": mkt, "pick": lab, "p": round(pr, 4), "odds": od,
                                       "ev": round(ev, 4), "won": won, "score": f"{hg}-{ag}"})
    agg["brier"] /= n
    agg["logloss"] /= n
    agg["prev12_brier"] /= n
    agg["prev12_ll"] /= n
    agg["base_brier"] /= n
    agg["base_ll"] /= n
    agg["model_ll"] = [x / n for x in agg["model_ll"]]
    agg["model_brier"] = [x / n for x in agg["model_brier"]]
    # ECE for 1X2 top pick (10 bins)
    ece = 0.0
    for k, band in agg["bands"].items():
        hits, cnt, psum = band
        if cnt > 0:
            ece += cnt / n * abs(hits / cnt - psum / cnt)
    agg["ece_1x2"] = ece
    return agg


# -------------------------------------------------------------- live --------
def _fair(p: float) -> float:
    return round(1.0 / max(p, 1e-6), 2)


def fixture_payload(fx: dict, eng: CompEngine | None, meta: dict, weights: np.ndarray, calib: dict, today_ord: int) -> dict:
    """Build the JSON object for one fixture (rated or not)."""
    out = {
        "id": f"{fx['comp']}-{fx.get('home_key')}-{fx.get('away_key')}-{fx.get('date_eat')}",
        "comp": fx["comp"],
        "league_en": meta.get("name_en", fx["comp"]), "league_fr": meta.get("name_fr", fx["comp"]),
        "country_en": meta.get("country_en", ""), "country_fr": meta.get("country_fr", ""),
        "kickoff_utc": fx.get("kickoff_utc"), "kickoff_eat": fx.get("kickoff_eat"),
        "date_eat": fx.get("date_eat"), "time_tbc": fx.get("time_tbc", False),
        "home": fx.get("home") or fx.get("raw_home"), "away": fx.get("away") or fx.get("raw_away"),
        "raw_home": fx.get("raw_home"), "raw_away": fx.get("raw_away"),
        "sources": sorted(fx.get("sources", [])), "verified": len(fx.get("sources", [])) >= 2,
        "rated": False,
    }
    bks = fx.get("bookmakers") or {}
    books = []
    for key in ("b365", "bf", "bv", "bw", "pp", "skb", "avg", "max"):
        od = bks.get(key)
        if od and all(od):
            inv = [1.0 / o for o in od]
            s = sum(inv)
            books.append({"key": key, "name": BOOK_NAMES[key], "odds": od,
                          "implied": [round(x / s, 4) for x in inv], "overround": round(s - 1.0, 4)})
    out["books"] = books
    ou = fx.get("ou25") or {}
    ou_out = {}
    for key in ("b365", "avg", "max"):
        od = ou.get(key)
        if od and all(od):
            inv = [1.0 / o for o in od]; s = sum(inv)
            ou_out[key] = {"odds": od, "implied": [round(x / s, 4) for x in inv], "overround": round(s - 1.0, 4)}
    out["ou25_odds"] = ou_out

    if eng is None or not fx.get("home") or not fx.get("away") or fx["home"] not in eng.tidx or fx["away"] not in eng.tidx:
        out["reason"] = "outside_rated_coverage"
        return out
    if not eng.fit_for(today_ord, force=False):
        out["reason"] = "insufficient_history"
        return out
    T = eng.total_goals(today_ord)
    mkt = market_probs(bks.get("avg"), ou.get("avg"))
    S, raw, p, lams, T, mats = make_prediction(eng, fx["home"], fx["away"], today_ord, weights, calib, T, mkt)
    cs = top_scores(S, 6)
    picks = pick_set(p, cs)
    h, d_, a = float(p[0]), float(p[1]), float(p[2])
    model_probs = {}
    for name, m in zip(MODEL_NAMES, mats):
        mh, md, ma = implied_1x2(m)
        model_probs[name] = [round(mh, 4), round(md, 4), round(ma, 4)]
    if mkt[0]:
        model_probs[MARKET_MODEL] = [round(x, 4) for x in mkt[0]]
    out.update({
        "rated": True,
        "model_1x2": model_probs,
        "mkt_probs": {"1x2": [round(x, 4) for x in mkt[0]] if mkt[0] else None,
                      "ou25_over": round(mkt[1], 4) if mkt[1] is not None else None},
        "xg": {"home": round(lams["bivariate_poisson"][0], 3), "away": round(lams["bivariate_poisson"][1], 3),
               "total": round(T, 3), "poisson": [round(x, 3) for x in lams["poisson"]],
               "dixon_coles": [round(x, 3) for x in lams["dixon_coles"]],
               "elo": [round(x, 3) for x in lams["elo"]], "trueskill": [round(x, 3) for x in lams["trueskill"]],
               "form": [round(x, 3) for x in lams["form"]]},
        "probs": {
            "1x2": [round(h, 4), round(d_, 4), round(a, 4)],
            "dc": {"1X": round(h + d_, 4), "X2": round(d_ + a, 4), "12": round(h + a, 4)},
            "ou": {"1.5": [round(float(p[3]), 4), round(1 - float(p[3]), 4)],
                   "2.5": [round(float(p[4]), 4), round(1 - float(p[4]), 4)],
                   "3.5": [round(float(p[5]), 4), round(1 - float(p[5]), 4)]},
            "btts": [round(float(p[6]), 4), round(1 - float(p[6]), 4)],
            "dnb": [round(h / max(h + a, 1e-9), 4), round(a / max(h + a, 1e-9), 4)],
        },
        "top_scores": cs,
        "top_pick": {"market": "1x2", "pick": picks["1x2"][0], "p": round(picks["1x2"][1], 4), "fair": _fair(picks["1x2"][1])},
        "safest": {"market": picks["safest"][0], "pick": picks["safest"][1], "p": round(picks["safest"][2], 4),
                   "fair": _fair(picks["safest"][2])},
        "picks": {k: [v[0], round(v[1], 4)] for k, v in picks.items() if k != "safest"},
        "stars": int(1 + min(4, max(0, int((picks["safest"][2] - 0.62) / 0.055)))),
        "ratings": {"elo_home": round(eng.elo.dr(fx["home"], fx["away"], date.fromordinal(today_ord)) - C.ELO["home"] + 1500 + 0, 1),
                    "elo_diff": round(eng.elo.dr(fx["home"], fx["away"], date.fromordinal(today_ord)), 1),
                    "form_home": round(eng.form.att.get(fx["home"], 1.0), 3),
                    "form_away": round(eng.form.att.get(fx["away"], 1.0), 3)},
    })
    # value board: calibrated probability vs best available price
    vals = []
    ox = bks.get("max") or bks.get("avg")
    if ox and all(ox):
        for i, (lab, pr) in enumerate((("1", h), ("X", d_), ("2", a))):
            ev = pr * ox[i] - 1.0
            if ev > 0.005:
                vals.append({"market": "1x2", "pick": lab, "p": round(pr, 4), "odds": ox[i],
                             "book": "Market maximum", "ev": round(ev, 4), "fair": _fair(pr)})
    omx = ou.get("max") or ou.get("avg")
    if omx and all(omx):
        for lab, pr, od in (("O2.5", float(p[4]), omx[0]), ("U2.5", 1 - float(p[4]), omx[1])):
            ev = pr * od - 1.0
            if ev > 0.005:
                vals.append({"market": "ou25", "pick": lab, "p": round(pr, 4), "odds": od,
                             "book": "Market maximum", "ev": round(ev, 4), "fair": _fair(pr)})
    vals.sort(key=lambda x: -x["ev"])
    out["value"] = vals[:5]
    out["specials"] = {
        "h_o05": round(1.0 - float(S[0, :].sum()), 4), "a_o05": round(1.0 - float(S[:, 0].sum()), 4),
        "h_wtn": round(float(sum(S[i, 0] for i in range(1, KMAX + 1))), 4),
        "a_wtn": round(float(sum(S[0, j] for j in range(1, KMAX + 1))), 4),
        "even": round(float(sum(S[i, j] for i in range(KMAX + 1) for j in range(KMAX + 1) if (i + j) % 2 == 0)), 4),
    }
    return out
