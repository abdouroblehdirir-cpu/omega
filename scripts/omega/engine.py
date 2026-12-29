"""OMEGA engine: walk-forward evaluation, online ensemble, calibration, live forecasts."""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, datetime, timezone

import numpy as np

from . import config as C
from .models import (KMAX, MODEL_NAMES, EloState, FormState, GaussianState, PoissonFit,
                     implied_1x2, matrix_bp, matrix_dc, matrix_poisson)
from .validation import wilson_interval

TOT_GRID = np.add.outer(np.arange(KMAX + 1), np.arange(KMAX + 1))
PROB_NAMES = ["h", "d", "a", "o15", "o25", "o35", "btts", "dc1x", "dcx2", "dc12"]
MARKET_ORDER = ["1x2", "dc", "dnb", "ou15", "ou25", "ou35", "btts", "cs", "safest"]
BOOK_NAMES = {
    "b365": "Bet365", "bf": "Betfair", "bv": "BetVictor", "bw": "Betway",
    "pp": "Pinnacle", "skb": "Sportingbet", "avg": "Market average", "max": "Market maximum",
}


def valid_decimal_odds(values, expected: int) -> bool:
    """Accept only a complete, finite decimal-odds vector with prices above 1."""
    if not isinstance(values, (list, tuple)) or len(values) != expected:
        return False
    for value in values:
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return False
        try:
            price = float(value)
        except (TypeError, ValueError, OverflowError):
            return False
        if not math.isfinite(price) or price <= 1.0:
            return False
    return True


def odds_provenance(fx: dict) -> dict:
    """Fail closed unless OMEGA retrieved actual odds strictly before kickoff."""
    retrieved_raw = fx.get("odds_retrieved_at_utc")
    kickoff_raw = fx.get("kickoff_utc")
    source = fx.get("odds_source")
    bks = fx.get("bookmakers") or {}
    ou = fx.get("ou25") or {}

    has_odds = any(valid_decimal_odds(values, 3) for values in bks.values()) or any(
        valid_decimal_odds(values, 2) for values in ou.values()
    )
    eligible = False
    if (has_odds and isinstance(source, str) and source.strip()
            and isinstance(retrieved_raw, str) and isinstance(kickoff_raw, str)):
        try:
            retrieved = datetime.fromisoformat(retrieved_raw.replace("Z", "+00:00"))
            kickoff = datetime.fromisoformat(kickoff_raw.replace("Z", "+00:00"))
            if retrieved.tzinfo is not None and kickoff.tzinfo is not None:
                eligible = retrieved.astimezone(timezone.utc) < kickoff.astimezone(timezone.utc)
        except (TypeError, ValueError, OverflowError):
            eligible = False
    return {
        "source": source if isinstance(source, str) and source else None,
        "retrieved_at_utc": retrieved_raw if isinstance(retrieved_raw, str) else None,
        "eligible": bool(eligible),
        "status": "retrieved_before_kickoff" if eligible else "unverified_timing",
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


def calibration_diagnostics(buffer: list) -> dict:
    """Describe the evidence supporting each fitted transform."""
    n = len(buffer)
    if n:
        hg = np.array([b[1] for b in buffer], dtype=int)
        ag = np.array([b[2] for b in buffer], dtype=int)
        outcomes = np.where(hg > ag, 0, np.where(hg == ag, 1, 2))
        outcome_counts = np.bincount(outcomes, minlength=3)
    else:
        hg = ag = np.array([], dtype=int)
        outcome_counts = np.zeros(3, dtype=int)
    minimum = 20
    one_x_two_fitted = n >= C.CALIB_MIN_SAMPLES and int(outcome_counts.min()) >= minimum
    binary = {}
    for index, key in ((3, "o15"), (4, "o25"), (5, "o35"), (6, "btts")):
        positives = int(sum(_BIN_Y[index](int(h), int(a)) for h, a in zip(hg, ag)))
        negatives = n - positives
        binary[key] = {
            "positive": positives, "negative": negatives,
            "status": "fitted" if n >= C.CALIB_MIN_SAMPLES and positives >= minimum and negatives >= minimum else "identity_fallback",
        }
    return {
        "samples": n,
        "minimum_total_samples": C.CALIB_MIN_SAMPLES,
        "minimum_per_class": minimum,
        "one_x_two": {
            "status": "fitted" if one_x_two_fitted else "identity_fallback",
            "home": int(outcome_counts[0]), "draw": int(outcome_counts[1]), "away": int(outcome_counts[2]),
        },
        "binary": binary,
    }


def identity_calib() -> dict:
    # Only four independent binary markets are calibrated. Double-chance
    # probabilities are derived from calibrated 1X2 to preserve coherence.
    return {"T": 1.0, "platt": [[1.0, 0.0] for _ in range(4)],
            "diagnostics": calibration_diagnostics([])}


def calibrate(raw: np.ndarray, calib: dict) -> np.ndarray:
    p = np.array(raw, dtype=float)
    T = float(calib.get("T", 1.0))
    x = np.clip(p[:3], 1e-9, 1.0) ** (1.0 / T)
    p[:3] = x / x.sum()
    for j, (a, b) in zip(range(3, 7), calib.get("platt", [])):
        q = min(max(float(p[j]), 1e-6), 1 - 1e-6)
        z = math.log(q / (1 - q))
        p[j] = float(sigmoid(a * z + b))
    # Double-chance markets are not independent events. Derive them from
    # the calibrated mutually-exclusive 1X2 distribution.
    p[7] = p[0] + p[1]
    p[8] = p[1] + p[2]
    p[9] = p[0] + p[2]
    return p


_BIN_Y = {
    3: lambda hg, ag: hg + ag > 1.5,
    4: lambda hg, ag: hg + ag > 2.5,
    5: lambda hg, ag: hg + ag > 3.5,
    6: lambda hg, ag: hg > 0 and ag > 0,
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
    min_class_samples = 20
    best_T, best_ll = 1.0, 1e18
    # Do not tune multiclass calibration unless every outcome is represented
    # by a minimally useful number of prior out-of-sample examples.
    if int(np.bincount(y, minlength=3).min()) >= min_class_samples:
        for T in np.arange(0.55, 1.95, 0.025):
            x = np.clip(raws[:, :3], 1e-9, 1.0) ** (1.0 / T)
            x = x / x.sum(axis=1, keepdims=True)
            ll = -float(np.log(np.clip(x[np.arange(n), y], 1e-12, 1)).mean())
            if ll < best_ll:
                best_T, best_ll = float(T), ll
    platt = []
    for j in range(3, 7):
        yj = np.array([1.0 if _BIN_Y[j](int(a), int(b)) else 0.0 for a, b in zip(hg, ag)])
        # Sparse positive or negative classes are not enough to estimate a
        # stable market-specific calibration curve; retain identity scaling.
        if int(yj.sum()) < min_class_samples or int(n - yj.sum()) < min_class_samples:
            platt.append([1.0, 0.0])
        else:
            platt.append(list(_fit_platt(raws[:, j], yj)))
    return {"T": round(best_T, 4), "platt": [[round(a, 5), round(b, 5)] for a, b in platt],
            "diagnostics": calibration_diagnostics(buffer)}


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
    # Double chance is derived from the calibrated 1X2 distribution so the
    # selected pick and displayed market probabilities share one source.
    dc1x, dcx2, dc12 = h + d_, d_ + a, h + a
    picks = {}
    picks["1x2"] = ("1" if h >= d_ and h >= a else ("X" if d_ >= a else "2"), max(h, d_, a))
    dcp = {"1X": dc1x, "X2": dcx2, "12": dc12}
    k = max(dcp, key=dcp.get)
    picks["dc"] = (k, dcp[k])
    # DNB probabilities are conditional on the match not finishing level.
    non_draw = max(h + a, 1e-9)
    picks["dnb"] = ("H" if h >= a else "A", max(h, a) / non_draw)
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
        self.team_last_ord: dict[str, int] = {}

    def prepare_team_state(self, team: str, ordinal: int) -> None:
        """Reset stale team-specific ratings after a long absence from this competition."""
        last = self.team_last_ord.get(team)
        if last is None or ordinal - last <= C.TEAM_HISTORY_MAX_AGE_DAYS:
            return
        self.elo.r.pop(team, None)
        self.elo.last.pop(team, None)
        self.ts.mu.pop(team, None)
        self.ts.var.pop(team, None)
        self.ts.last.pop(team, None)
        self.form.att.pop(team, None)
        self.form.dfn.pop(team, None)
        team_idx = self.tidx.get(team)
        if team_idx is not None:
            for fit in (self.pois, self.dc, self.bp):
                fit.theta[2 + team_idx] = 0.0
                fit.theta[2 + fit.n + team_idx] = 0.0

    # ---- learning ----
    def _learn(self, i: int) -> None:
        r = self.rows[i]
        ordinal = int(self.arr_ord[i])
        self.prepare_team_state(r["home"], ordinal)
        self.prepare_team_state(r["away"], ordinal)
        dt = date.fromordinal(ordinal)
        hg, ag = int(r["hg"]), int(r["ag"])
        self.elo.update(r["home"], r["away"], hg, ag, dt)
        self.ts.update(r["home"], r["away"], hg, ag, dt)
        self.form.update(r["home"], r["away"], hg, ag, r.get("hs"), r.get("as"), r.get("hst"), r.get("ast"))
        self.team_last_ord[r["home"]] = ordinal
        self.team_last_ord[r["away"]] = ordinal
        self.base_counts *= 0.997
        self.base_counts[0 if hg > ag else (1 if hg == ag else 2)] += 1.0
        self.total_days.append(int(self.arr_ord[i]))
        self.total_vals.append(hg + ag)

    def advance_until(self, ordinal: int) -> None:
        while self.idx < len(self.rows) and self.arr_ord[self.idx] < ordinal:
            self._learn(self.idx)
            self.idx += 1

    def team_history_count(self, team: str, ordinal: int) -> int:
        """Count only completed competition matches within the recent-history window."""
        team_idx = self.tidx.get(team)
        if team_idx is None or self.idx <= 0:
            return 0
        recent = self.arr_ord[:self.idx] >= ordinal - C.TEAM_HISTORY_MAX_AGE_DAYS
        return int(
            np.count_nonzero((self.arr_hi[:self.idx] == team_idx) & recent)
            + np.count_nonzero((self.arr_ai[:self.idx] == team_idx) & recent)
        )

    def has_minimum_team_history(self, home: str, away: str, ordinal: int) -> bool:
        self.prepare_team_state(home, ordinal)
        self.prepare_team_state(away, ordinal)
        minimum = C.MIN_TEAM_HISTORY_MATCHES
        return (
            self.team_history_count(home, ordinal) >= minimum
            and self.team_history_count(away, ordinal) >= minimum
        )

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


def make_prediction(eng: CompEngine, home: str, away: str, ordinal: int, weights: np.ndarray, calib: dict, total: float | None = None):
    T = total if total is not None else eng.total_goals(ordinal)
    mats, lams = eng.matrices(home, away, ordinal, T)
    S = eng.blend(mats, weights)
    raw = raw_probs(S)
    p = calibrate(raw, calib)
    return S, raw, p, lams, T, mats


# ------------------------------------------------------------ backtest ------
def weighting_diagnostics(records: list[dict], weights: np.ndarray) -> dict:
    """Expose comparable OOS skill and discounted scores behind ensemble weights."""
    decay = 0.997
    n_models = len(MODEL_NAMES)
    logloss_sum = np.zeros(n_models, dtype=float)
    brier_sum = np.zeros(n_models, dtype=float)
    dloss = np.full(n_models, 0.95, dtype=float)
    by_day = defaultdict(list)
    for record in records:
        by_day[record.get("d", "")].append(record)
        outcome = 0 if int(record["hg"]) > int(record["ag"]) else (1 if int(record["hg"]) == int(record["ag"]) else 2)
        for i, probabilities in enumerate(record["mp"][:n_models]):
            p = np.asarray(probabilities, dtype=float)
            logloss_sum[i] += -math.log(max(float(p[outcome]), 1e-9))
            onehot = np.zeros(3, dtype=float)
            onehot[outcome] = 1.0
            brier_sum[i] += float(np.sum((p - onehot) ** 2))
    for day in sorted(by_day):
        dloss = _update_daily_model_losses(dloss, by_day[day])
    n = len(records)
    per_model = [
        {
            "key": name,
            "matches": n,
            "mean_logloss": round(float(logloss_sum[i] / n), 6) if n else None,
            "mean_brier": round(float(brier_sum[i] / n), 6) if n else None,
            "discounted_logloss": round(float(dloss[i]), 6),
            "final_weight": round(float(weights[i]), 8),
        }
        for i, name in enumerate(MODEL_NAMES)
    ]
    return {
        "method": "daily_batch_exponential_weights_on_mean_realised_1x2_logloss",
        "comparison_basis": "same_walkforward_fixtures_for_all_models",
        "learning_rate": C.HEDGE_ETA,
        "per_match_decay": decay,
        "effective_half_life_matches": round(math.log(0.5) / math.log(decay), 1),
        "matches_used": n,
        "trained_through": max((r.get("d", "") for r in records), default=None) or None,
        "initial_model_logloss": 0.95,
        "final_weight_sum": round(float(np.sum(weights)), 8),
        "per_model": per_model,
    }



def rolling_model_stability(records: list[dict], windows: tuple[int, ...] = (30, 90, 365)) -> dict:
    """Compare OOS forecasts with equal-weight and prior league-frequency baselines."""
    if not records:
        return {"trained_through": None, "windows": [], "by_competition": [], "by_season": []}

    def score(sample: list[dict]) -> dict:
        n = len(sample)
        ensemble_ll = ensemble_brier = equal_ll = equal_brier = 0.0
        base_ll = base_brier = 0.0
        base_n = 0
        for rec in sample:
            outcome = 0 if int(rec["hg"]) > int(rec["ag"]) else (1 if int(rec["hg"]) == int(rec["ag"]) else 2)
            onehot = np.zeros(3, dtype=float)
            onehot[outcome] = 1.0
            p = np.asarray(rec["raw"][:3], dtype=float)
            ensemble_ll += -math.log(max(float(p[outcome]), 1e-9))
            ensemble_brier += float(np.sum((p - onehot) ** 2))
            model_probs = np.asarray(rec["mp"][:len(MODEL_NAMES)], dtype=float)
            mean_p = model_probs.mean(axis=0)
            mean_p = mean_p / max(float(mean_p.sum()), 1e-12)
            equal_ll += -math.log(max(float(mean_p[outcome]), 1e-9))
            equal_brier += float(np.sum((mean_p - onehot) ** 2))
            prior = rec.get("base")
            if isinstance(prior, (list, tuple)) and len(prior) == 3:
                base_p = np.asarray(prior, dtype=float)
                if np.all(np.isfinite(base_p)) and np.all(base_p >= 0) and float(base_p.sum()) > 0:
                    base_p = base_p / base_p.sum()
                    base_ll += -math.log(max(float(base_p[outcome]), 1e-9))
                    base_brier += float(np.sum((base_p - onehot) ** 2))
                    base_n += 1
        ensemble_mean = ensemble_ll / n if n else None
        equal_mean = equal_ll / n if n else None
        base_mean = base_ll / base_n if base_n else None
        enough = n >= 20
        return {
            "matches": n,
            "ensemble_logloss": round(ensemble_mean, 6) if ensemble_mean is not None else None,
            "ensemble_brier": round(ensemble_brier / n, 6) if n else None,
            "equal_weight_logloss": round(equal_mean, 6) if equal_mean is not None else None,
            "equal_weight_brier": round(equal_brier / n, 6) if n else None,
            "equal_weight_gap": round(ensemble_mean - equal_mean, 6) if enough and equal_mean is not None else None,
            "league_baseline_matches": base_n,
            "league_baseline_logloss": round(base_mean, 6) if base_mean is not None else None,
            "league_baseline_brier": round(base_brier / base_n, 6) if base_n else None,
            "league_baseline_gap": round(ensemble_mean - base_mean, 6)
                if enough and base_n >= 20 and base_mean is not None else None,
            "status": "ranked" if enough else "insufficient_sample",
        }

    end = max(day_ord(r["d"]) for r in records)
    results = []
    for days in windows:
        sample = [r for r in records if end - days < day_ord(r["d"]) <= end]
        summary = score(sample)
        model_scores = []
        n = len(sample)
        for i, name in enumerate(MODEL_NAMES):
            ll = brier = 0.0
            for rec in sample:
                outcome = 0 if int(rec["hg"]) > int(rec["ag"]) else (1 if int(rec["hg"]) == int(rec["ag"]) else 2)
                p = np.asarray(rec["mp"][i], dtype=float)
                onehot = np.zeros(3, dtype=float)
                onehot[outcome] = 1.0
                ll += -math.log(max(float(p[outcome]), 1e-9))
                brier += float(np.sum((p - onehot) ** 2))
            model_scores.append({"key": name, "logloss": round(ll / n, 6) if n else None,
                                 "brier": round(brier / n, 6) if n else None})
        ranked = sorted(model_scores, key=lambda item: item["logloss"] if item["logloss"] is not None else math.inf)
        results.append({
            "days": days, **summary,
            "best_model": ranked[0]["key"] if summary["status"] == "ranked" and ranked and ranked[0]["logloss"] is not None else None,
            "best_model_logloss": ranked[0]["logloss"] if summary["status"] == "ranked" and ranked else None,
            "models": model_scores,
        })

    # Normalize absent/blank identifiers before sorting. Walk-forward records
    # normally carry a string competition key, but diagnostics must remain
    # renderable for legacy or partially populated records too.
    competition_keys = [str(r.get("c") or "unknown") for r in records]
    by_competition = []
    for comp in sorted(set(competition_keys)):
        item = score([r for r, key in zip(records, competition_keys) if key == comp])
        by_competition.append({"competition": comp, **item})
    by_season = []
    for season in sorted({_season_of(r["d"]) for r in records}):
        item = score([r for r in records if _season_of(r["d"]) == season])
        by_season.append({"season": season, **item})
    return {
        "trained_through": max((r.get("d", "") for r in records), default=None) or None,
        "windows": results, "by_competition": by_competition, "by_season": by_season,
    }



def _update_daily_model_losses(dloss: np.ndarray, day_records: list[dict]) -> np.ndarray:
    """Update online model losses once per day, independent of row ordering."""
    if not day_records:
        return np.array(dloss, dtype=float, copy=True)
    daily_losses = []
    for rec in day_records:
        hg, ag = int(rec["hg"]), int(rec["ag"])
        outcome = 0 if hg > ag else (1 if hg == ag else 2)
        daily_losses.append([
            -math.log(max(float(model_probs[outcome]), 1e-9))
            for model_probs in rec["mp"]
        ])
    mean_daily_loss = np.mean(np.asarray(daily_losses, dtype=float), axis=0)
    decay = 0.997 ** len(day_records)
    return decay * np.asarray(dloss, dtype=float) + (1.0 - decay) * mean_daily_loss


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
                eng.prepare_team_state(r["home"], day)
                eng.prepare_team_state(r["away"], day)
                S, raw, p, lams, _, mats = make_prediction(eng, r["home"], r["away"], day, weights, calib, T)
                mp = []
                for m in mats:
                    h, d_, a = i12(m)
                    mp.append([round(h, 6), round(d_, 6), round(a, 6)])
                cs = top_scores(S, 3)
                rec = {
                    "d": r["date"], "c": comp, "h": r["home"], "a": r["away"], "hg": int(r["hg"]), "ag": int(r["ag"]),
                    "p": [round(float(x), 6) for x in p], "raw": [round(float(x), 6) for x in raw],
                    "mp": mp, "base": base, "cs": cs,
                    # Historical odds have no per-selection capture timestamp or
                    # verified pre-kickoff availability. Keep them out of ROI backtests.
                    "odds": [None, None, None, None, None],
                    "odds_max": [None, None, None],
                }
                records.append(rec); day_recs.append(rec)
        # settle the day: learn results, update buffers and online weights
        for comp in sorted(cal[day]):
            engines[comp].advance_until(day + 1)
        for rec in day_recs:
            buffer.append((np.array(rec["raw"]), rec["hg"], rec["ag"]))
        dloss = _update_daily_model_losses(dloss, day_recs)
        z = -C.HEDGE_ETA * (dloss - dloss.min())
        w = np.exp(np.clip(z, -30, 0))
        weights = w / w.sum()
    # The last walk-forward date has no following month boundary to trigger a
    # calibration refit. Refresh once after all historical outcomes are known
    # so live forecasts use every prior out-of-sample result, not a month-old fit.
    if len(buffer) >= C.CALIB_MIN_SAMPLES:
        calib = fit_calibration(buffer)
        log(f"[calibration] final live refit: T={calib['T']} buffer={len(buffer)}")
    return records, weights, calib, buffer


# ----------------------------------------------------------- aggregation ----
def _season_of(d: str) -> str:
    y, m = int(d[:4]), int(d[5:7])
    return f"{y}/{str(y + 1)[-2:]}" if m >= 7 else f"{y - 1}/{str(y)[-2:]}"


def candidate_market_audit(records: list[dict]) -> dict:
    """Descriptive OOS comparison of all six candidate markets; never selects a live pick."""
    markets = ("1x2", "dc", "ou15", "ou25", "ou35", "btts")
    totals = {market: {"n": 0, "hits": 0, "probability_sum": 0.0, "brier_sum": 0.0}
              for market in markets}
    paired_deltas = {market: [] for market in markets if market != "1x2"}
    for record in records:
        picks = pick_set(np.array(record["p"], dtype=float), record["cs"])
        outcomes = {}
        losses = {}
        for market in markets:
            pick, probability = picks[market]
            outcome = pick_hits(pick, int(record["hg"]), int(record["ag"]))
            if outcome is None:
                continue
            item = totals[market]
            hit = bool(outcome)
            prob = float(probability)
            loss = (prob - float(hit)) ** 2
            outcomes[market] = hit
            losses[market] = loss
            item["n"] += 1
            item["hits"] += int(hit)
            item["probability_sum"] += prob
            item["brier_sum"] += loss
        # Same-match paired loss differences reduce between-match noise.
        if "1x2" in losses:
            for market in paired_deltas:
                if market in losses:
                    paired_deltas[market].append(losses[market] - losses["1x2"])
    result = {}
    for market, item in totals.items():
        n = item["n"]
        if market == "1x2":
            paired = None
        else:
            deltas = paired_deltas[market]
            dn = len(deltas)
            mean_delta = float(np.mean(deltas)) if dn else None
            if dn >= 30:
                # Suppress a fragile normal-approximation interval for small samples.
                se = float(np.std(deltas, ddof=1) / math.sqrt(dn))
                interval = [round(mean_delta - 1.96 * se, 6), round(mean_delta + 1.96 * se, 6)]
            else:
                interval = None
            paired = {"n": dn, "mean_delta": round(mean_delta, 6) if mean_delta is not None else None,
                      "ci95": interval}
        result[market] = {
            "n": n,
            "hits": item["hits"],
            "hit_rate": round(item["hits"] / n, 6) if n else None,
            "hit_rate_wilson_95": ([round(value, 6) for value in wilson_interval(item["hits"], n)]
                                   if n else None),
            "mean_predicted_probability": round(item["probability_sum"] / n, 6) if n else None,
            "brier": round(item["brier_sum"] / n, 6) if n else None,
            "calibration_gap": round(abs(item["hits"] / n - item["probability_sum"] / n), 6) if n else None,
            "paired_brier_vs_1x2": paired,
        }
    return result



MIN_LEAGUE_SKILL_SAMPLE = 20


def league_skill_metrics(values: list) -> dict:
    """Return descriptive per-league scores; suppress skill claims below 20 fixtures."""
    n = int(values[0]) if values else 0
    if n <= 0:
        return {"baseline_logloss": None, "baseline_brier": None, "baseline_hit_rate": None,
                "prev12_logloss": None, "skill_vs_baseline": None, "skill_vs_prev12": None}
    model_ll = float(values[3]) / n
    baseline_ll = float(values[6]) / n
    prev12_ll = float(values[8]) / n
    eligible = n >= MIN_LEAGUE_SKILL_SAMPLE
    return {
        "baseline_logloss": round(baseline_ll, 4),
        "baseline_brier": round(float(values[7]) / n, 4),
        "baseline_hit_rate": round(int(values[9]) / n, 4),
        "prev12_logloss": round(prev12_ll, 4),
        "skill_vs_baseline": round(baseline_ll - model_ll, 4) if eligible else None,
        "skill_vs_prev12": round(prev12_ll - model_ll, 4) if eligible else None,
    }


def aggregate(records: list[dict], comps_meta: dict) -> dict:
    agg = {
        "n": 0, "brier": 0.0, "logloss": 0.0, "hit1x2": 0, "cs_hits": 0,
        "model_ll": [0.0] * len(MODEL_NAMES), "model_brier": [0.0] * len(MODEL_NAMES),
        "prev12_brier": 0.0, "prev12_ll": 0.0, "base_brier": 0.0, "base_ll": 0.0, "base_hit": 0,
        "markets": {k: [0, 0] for k in MARKET_ORDER},
        "league": {}, "season": {}, "month": {}, "bands": {}, "bands_safest": {},
        "bands_safest_by_market": {}, "thresholds_safest_by_market": {},
        "ece_safest_by_market": {},
        "value": {"n": 0, "wins": 0, "profit": 0.0, "staked": 0.0, "ev_sum": 0.0, "picks": [], "by_market": {},
                  "by_ev": {k: [0, 0, 0.0] for k in ("0.05", "0.08", "0.12", "0.20")},
                  "by_conf": {k: [0, 0, 0.0] for k in ("lt35", "35to50", "ge50")}},
        "thresholds": {f"{t:.2f}": [0, 0] for t in (0.60, 0.65, 0.70, 0.75, 0.80, 0.85)},
        "ece_1x2": 0.0,
    }
    n = len(records)
    if n == 0:
        agg["candidate_market_audit"] = candidate_market_audit(records)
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
            # Count each market forecast exactly once. The selected market
            # for "safest" is recorded under the separate safest key below.
            agg["markets"][mk][0] += pred_hit
            agg["markets"][mk][1] += 1
        # confidence band for 1X2 top pick, safest pick
        cp, ch = picks["1x2"][1], 1 if hit12 else 0
        b = min(int(cp * 10), 9)
        band = agg["bands"].setdefault(f"{b/10:.1f}", [0, 0, 0.0])
        band[0] += ch; band[1] += 1; band[2] += cp
        sp, sh = picks["safest"][2], 1 if pick_hits(picks["safest"][1], hg, ag) else 0
        b = min(int(sp * 10), 9)
        band = agg["bands_safest"].setdefault(f"{b/10:.1f}", [0, 0, 0.0])
        band[0] += sh; band[1] += 1; band[2] += sp
        # Safest selections span different market families. Keep a separate
        # reliability distribution for each selected family as well as the
        # legacy pooled view, so one market cannot conceal another's errors.
        safest_market = picks["safest"][0]
        market_bands = agg["bands_safest_by_market"].setdefault(safest_market, {})
        market_band = market_bands.setdefault(f"{b/10:.1f}", [0, 0, 0.0])
        market_band[0] += sh; market_band[1] += 1; market_band[2] += sp
        for t in agg["thresholds"]:
            if sp >= float(t):
                agg["thresholds"][t][0] += sh; agg["thresholds"][t][1] += 1
        market_thresholds = agg["thresholds_safest_by_market"].setdefault(
            safest_market, {f"{t:.2f}": [0, 0] for t in (0.60, 0.65, 0.70, 0.75, 0.80, 0.85)}
        )
        for t, counts in market_thresholds.items():
            if sp >= float(t):
                counts[0] += sh; counts[1] += 1
        # league
        # Per-league model and baseline scores share the same settled OOS fixtures.
        # Keep the prior league-frequency baseline and equal-weight model baseline
        # separate; neither may use same-day or future outcomes.
        c = agg["league"].setdefault(r["c"], [0, 0, 0.0, 0.0, 0, 0, 0.0, 0.0, 0.0, 0])
        c[0] += 1; c[1] += int(bool(hit12)); c[2] += brier; c[3] += ll; c[4] += sh; c[5] += 1
        c[6] += -math.log(max(float(bp[y]), 1e-9))
        c[7] += float(((np.asarray(bp, dtype=float) - onehot) ** 2).sum())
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
    ece_by_market = {}
    for market, market_bands in agg["bands_safest_by_market"].items():
        market_n = sum(band[1] for band in market_bands.values())
        market_ece = 0.0
        for hits, cnt, psum in market_bands.values():
            if cnt:
                market_ece += cnt / market_n * abs(hits / cnt - psum / cnt)
        ece_by_market[market] = market_ece if market_n else None
    agg["ece_safest_by_market"] = ece_by_market
    agg["candidate_market_audit"] = candidate_market_audit(records)
    return agg


# -------------------------------------------------------------- live --------
def _fair(p: float) -> float:
    return round(1.0 / max(p, 1e-6), 2)


def fixture_payload(fx: dict, eng: CompEngine | None, meta: dict, weights: np.ndarray, calib: dict, today_ord: int, now_utc: datetime | None = None) -> dict:
    """Build the JSON object for one fixture (rated or not).

    When a pipeline timestamp is supplied, selection eligibility is strictly
    pre-kickoff. This prevents a fixture first observed after kickoff from
    being added to the live forecast ledger as if it were a pre-match forecast.
    """
    kickoff_dt = None
    if fx.get("kickoff_utc"):
        try:
            kickoff_dt = datetime.strptime(
                fx["kickoff_utc"], "%Y-%m-%dT%H:%M:%SZ"
            ).replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            kickoff_dt = None
    before_kickoff = (
        now_utc is None or (
            kickoff_dt is not None
            and kickoff_dt > (now_utc.replace(tzinfo=timezone.utc)
                              if now_utc.tzinfo is None else now_utc.astimezone(timezone.utc))
        )
    )
    out = {
        "id": (
            f"{fx['comp']}-{fx.get('home_key')}-{fx.get('away_key')}"
            + (f"-{fx['identity_discriminator']}" if fx.get("identity_discriminator")
               else f"-{fx.get('date_eat')}")
        ),
        "comp": fx["comp"],
        "league_en": meta.get("name_en", fx["comp"]), "league_fr": meta.get("name_fr", fx["comp"]),
        "country_en": meta.get("country_en", ""), "country_fr": meta.get("country_fr", ""),
        "kickoff_utc": fx.get("kickoff_utc"), "kickoff_eat": fx.get("kickoff_eat"),
        "date_eat": fx.get("date_eat"), "time_tbc": fx.get("time_tbc", False),
        "home": fx.get("home") or fx.get("raw_home"), "away": fx.get("away") or fx.get("raw_away"),
        "raw_home": fx.get("raw_home"), "raw_away": fx.get("raw_away"),
        "sources": sorted(fx.get("sources", [])),
        "source_evidence": fx.get("source_evidence", []),
        "source_conflicts": fx.get("source_conflicts", []),
        "identity_status": fx.get("identity_status", "resolved" if fx.get("home") and fx.get("away") else "unresolved"),
        "identity_issues": fx.get("identity_issues", []),
        # Source count is descriptive evidence only; it must never recreate
        # verification when the reconciliation stage did not explicitly grant it.
        "source_agreement": bool(fx.get("verified") is True or len(fx.get("sources", [])) >= 2),
        "verified": fx.get("verified") is True
                    and fx.get("identity_status", "resolved" if fx.get("home") and fx.get("away") else "unresolved") == "resolved"
                    and not fx.get("source_conflicts"),
        "selection_eligible": fx.get("verified") is True
                              and not fx.get("source_conflicts")
                              and fx.get("identity_status", "resolved" if fx.get("home") and fx.get("away") else "unresolved") == "resolved"
                              and bool(fx.get("kickoff_utc"))
                              and not fx.get("time_tbc", False)
                              and before_kickoff,
        "odds_provenance": odds_provenance(fx),
        "rated": False,
    }
    bks = fx.get("bookmakers") or {}
    books = []
    for key in ("b365", "bf", "bv", "bw", "pp", "skb", "avg", "max"):
        od = bks.get(key)
        if valid_decimal_odds(od, 3):
            inv = [1.0 / o for o in od]
            s = sum(inv)
            books.append({"key": key, "name": BOOK_NAMES[key], "odds": od,
                          "implied": [round(x / s, 4) for x in inv], "overround": round(s - 1.0, 4)})
    out["books"] = books
    ou = fx.get("ou25") or {}
    ou_out = {}
    for key in ("b365", "avg", "max"):
        od = ou.get(key)
        if valid_decimal_odds(od, 2):
            inv = [1.0 / o for o in od]; s = sum(inv)
            ou_out[key] = {"odds": od, "implied": [round(x / s, 4) for x in inv], "overround": round(s - 1.0, 4)}
    out["ou25_odds"] = ou_out

    if eng is None or not fx.get("home") or not fx.get("away") or fx["home"] not in eng.tidx or fx["away"] not in eng.tidx:
        out["reason"] = "outside_rated_coverage"
        return out
    if not eng.fit_for(today_ord, force=False):
        out["reason"] = "insufficient_history"
        return out
    if not eng.has_minimum_team_history(fx["home"], fx["away"], today_ord):
        out["reason"] = "insufficient_team_history"
        return out
    T = eng.total_goals(today_ord)
    S, raw, p, lams, T, mats = make_prediction(eng, fx["home"], fx["away"], today_ord, weights, calib, T)
    cs = top_scores(S, 6)
    picks = pick_set(p, cs)
    h, d_, a = float(p[0]), float(p[1]), float(p[2])
    model_probs = {}
    for name, m in zip(MODEL_NAMES, mats):
        mh, md, ma = implied_1x2(m)
        model_probs[name] = [round(mh, 4), round(md, 4), round(ma, 4)]
    out.update({
        "rated": True,
        "model_1x2": model_probs,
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
                   "fair": _fair(picks["safest"][2]),
                   "qualified": picks["safest"][2] >= C.SAFEST_MIN_CONF},
        "picks": {k: [v[0], round(v[1], 4)] for k, v in picks.items() if k != "safest"},
        "ratings": {"elo_home": round(eng.elo.dr(fx["home"], fx["away"], date.fromordinal(today_ord)) - C.ELO["home"] + 1500 + 0, 1),
                    "elo_diff": round(eng.elo.dr(fx["home"], fx["away"], date.fromordinal(today_ord)), 1),
                    "form_home": round(eng.form.att.get(fx["home"], 1.0), 3),
                    "form_away": round(eng.form.att.get(fx["away"], 1.0), 3)},
    })
    # value board: calibrated probability vs best available price
    vals = []
    ox = bks.get("max") if valid_decimal_odds(bks.get("max"), 3) else bks.get("avg")
    if (out["selection_eligible"] and out["odds_provenance"]["eligible"]
            and valid_decimal_odds(ox, 3)):
        for i, (lab, pr) in enumerate((("1", h), ("X", d_), ("2", a))):
            ev = pr * ox[i] - 1.0
            if ev > 0.005:
                vals.append({"market": "1x2", "pick": lab, "p": round(pr, 4), "odds": ox[i],
                             "book": "Market maximum", "ev": round(ev, 4), "fair": _fair(pr)})
    omx = ou.get("max") if valid_decimal_odds(ou.get("max"), 2) else ou.get("avg")
    if (out["selection_eligible"] and out["odds_provenance"]["eligible"]
            and valid_decimal_odds(omx, 2)):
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
