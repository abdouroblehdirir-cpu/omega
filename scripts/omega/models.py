"""OMEGA model families.

1. Poisson attack/defence (long memory, penalised Newton fit)
2. Dixon-Coles (short memory time-decay + low-score correlation rho)
3. Bivariate Poisson (shared goal component lambda_C fitted to draw rate)
4. Elo (chronological, goal-difference aware, mapped to goal supremacy)
5. TrueSkill-style Gaussian filter (EP updates, draw margin, mapped to supremacy)
6. Form / xG-proxy (exponentially weighted attack/defence with opponent adjustment)
"""
from __future__ import annotations

import math

import numpy as np

from . import config as C

KMAX = C.BACKTEST_MAX_GOALS
_KS = np.arange(KMAX + 1)
_LOG_FACT = np.array([math.lgamma(k + 1) for k in _KS])
MODEL_NAMES = ["poisson", "dixon_coles", "bivariate_poisson", "elo", "trueskill", "form"]


# ------------------------------------------------------------ score matrices --
def pmf(lam: float) -> np.ndarray:
    lam = float(min(max(lam, 1e-4), 14.0))
    return np.exp(_KS * math.log(lam) - lam - _LOG_FACT)


def _shifted_pmf(lam: float, shift: int) -> np.ndarray:
    lam = float(min(max(lam, 1e-5), 14.0))
    out = np.zeros(KMAX + 1)
    for k in range(0, KMAX + 1 - shift):
        out[k + shift] = math.exp(k * math.log(lam) - lam - math.lgamma(k + 1))
    return out


def matrix_poisson(lh: float, la: float) -> np.ndarray:
    m = np.outer(pmf(lh), pmf(la))
    return m / m.sum()


def matrix_dc(lh: float, la: float, rho: float) -> np.ndarray:
    m = np.outer(pmf(lh), pmf(la))
    m[0, 0] *= max(1e-6, 1.0 - lh * la * rho)
    m[0, 1] *= max(1e-6, 1.0 + lh * rho)
    m[1, 0] *= max(1e-6, 1.0 + la * rho)
    m[1, 1] *= max(1e-6, 1.0 - rho)
    m = np.clip(m, 0.0, None)
    return m / m.sum()


def matrix_bp(lh: float, la: float, lc: float) -> np.ndarray:
    lc = float(min(max(lc, 0.0), 0.9 * min(lh, la)))
    l1, l2 = max(lh - lc, 1e-5), max(la - lc, 1e-5)
    m = np.zeros((KMAX + 1, KMAX + 1))
    for k in range(0, KMAX + 1):
        pk = math.exp(k * math.log(lc) - lc - math.lgamma(k + 1)) if lc > 0 else (1.0 if k == 0 else 0.0)
        if pk <= 0:
            continue
        sh1 = _shifted_pmf(l1, k) if k > 0 else pmf(l1)
        sh2 = _shifted_pmf(l2, k) if k > 0 else pmf(l2)
        m += pk * np.outer(sh1, sh2)
    return m / m.sum()


def bp_draw_prob(lh: float, la: float, lc: float) -> float:
    lc = float(min(max(lc, 0.0), 0.9 * min(lh, la)))
    l1, l2 = max(lh - lc, 1e-5), max(la - lc, 1e-5)
    s = 0.0
    for k in range(0, 9):
        pk = math.exp(k * math.log(lc) - lc - math.lgamma(k + 1)) if lc > 0 else (1.0 if k == 0 else 0.0)
        s += pk * math.exp(k * math.log(l1) - l1 - math.lgamma(k + 1)) * math.exp(k * math.log(l2) - l2 - math.lgamma(k + 1))
    return s


def implied_1x2(m: np.ndarray):
    h = float(np.tril(m, -1).sum())
    d = float(np.trace(m))
    a = float(np.triu(m, 1).sum())
    return h, d, a


# ------------------------------------------------------- parametric fitting --
class PoissonFit:
    """Penalised Poisson attack/defence regression fitted by sparse Newton steps."""

    def __init__(self, n_teams: int, iters: int = 7, ridge: float = 3.0, half_life: float = 400.0):
        self.n = n_teams
        self.iters = iters
        self.ridge = ridge
        self.half_life = half_life
        self.theta = np.zeros(2 + 2 * n_teams)
        self.theta[0] = 0.1          # baseline log goals
        self.theta[1] = 0.25         # home advantage
        self.fitted = False
        self.rho = 0.0
        self.lc = 0.05
        self.last_fit_date: str | None = None

    def fit(self, hi, ai, hg, ag, days, ref_day: int, iters: int | None = None) -> None:
        n = self.n
        hi = np.asarray(hi, dtype=int)
        ai = np.asarray(ai, dtype=int)
        hg = np.asarray(hg, dtype=float)
        ag = np.asarray(ag, dtype=float)
        days = np.asarray(days, dtype=float)
        w = np.power(0.5, np.maximum(ref_day - days, 0.0) / self.half_life)
        it = self.iters if iters is None else iters
        if not self.fitted:
            self.theta[:] = 0.0
            self.theta[0] = 0.1
            self.theta[1] = 0.25
            it = max(it, 10)
        th = self.theta
        p = len(th)
        idx_att, idx_dfn = 2, 2 + n
        m = len(hi)
        rows = np.arange(m)
        Xh = np.zeros((m, p))
        Xa = np.zeros((m, p))
        Xh[rows, 0] = 1.0
        Xh[rows, 1] = 1.0
        Xh[rows, idx_att + hi] = 1.0
        Xh[rows, idx_dfn + ai] = -1.0
        Xa[rows, 0] = 1.0
        Xa[rows, idx_att + ai] = 1.0
        Xa[rows, idx_dfn + hi] = -1.0
        ridge_diag = np.zeros(p)
        ridge_diag[2:] = self.ridge
        for _ in range(it):
            eta_h = np.clip(Xh @ th, -6, 4)
            eta_a = np.clip(Xa @ th, -6, 4)
            lh, la = np.exp(eta_h), np.exp(eta_a)
            g = Xh.T @ (w * (hg - lh)) + Xa.T @ (w * (ag - la)) - ridge_diag * th
            H = Xh.T @ (Xh * (w * lh)[:, None]) + Xa.T @ (Xa * (w * la)[:, None])
            H[np.arange(p), np.arange(p)] += ridge_diag + 1e-6
            try:
                step = np.linalg.solve(H, g)
            except np.linalg.LinAlgError:
                step = np.linalg.lstsq(H, g, rcond=None)[0]
            step = np.clip(step, -2.0, 2.0)
            th += step
            if np.max(np.abs(step)) < 1e-4:
                break
        self.theta = th
        self.fitted = True
        self.last_fit_date = ref_day
        # Dixon-Coles low-score correlation rho (weighted grid MLE, vectorised)
        att, dfn = th[idx_att:idx_dfn], th[idx_dfn:]
        lh = np.exp(np.clip(th[0] + th[1] + att[hi] - dfn[ai], -6, 4))
        la = np.exp(np.clip(th[0] + att[ai] - dfn[hi], -6, 4))
        hi_i, ag_i = hg.astype(int), ag.astype(int)
        rhos = np.array(C.DC_RHO_GRID)[None, :]
        val = np.zeros(len(C.DC_RHO_GRID))
        groups = (
            ((hi_i == 0) & (ag_i == 0), -lh * la), ((hi_i == 0) & (ag_i == 1), lh),
            ((hi_i == 1) & (ag_i == 0), la), ((hi_i == 1) & (ag_i == 1), None),
        )
        for mask, coef in groups:
            if not mask.any():
                continue
            if coef is None:
                term = 1.0 - rhos
            else:
                term = 1.0 + coef[mask][:, None] * rhos
            val += (w[mask][:, None] * np.log(np.clip(term, 1e-6, None))).sum(axis=0)
        self.rho = float(C.DC_RHO_GRID[int(np.argmax(val))])
        # Bivariate Poisson shared component: match the weighted draw rate
        p_draw = np.where(hg == ag, 1.0, 0.0)
        target = float((w * p_draw).sum() / w.sum())
        lgk = np.array([math.lgamma(k + 1) for k in range(8)])
        kk = np.arange(8, dtype=float)[:, None]
        lh_c = np.clip(lh, 1e-4, None)[None, :]
        la_c = np.clip(la, 1e-4, None)[None, :]

        def mean_draw_prob(mid: float) -> float:
            l1 = np.clip(lh_c - mid, 1e-5, None)
            l2 = np.clip(la_c - mid, 1e-5, None)
            pk = np.exp(kk * math.log(mid) - mid - lgk[:, None]) if mid > 0 else (kk == 0).astype(float)
            dp = (pk * np.exp(kk * np.log(l1) - l1 - lgk[:, None]) * np.exp(kk * np.log(l2) - l2 - lgk[:, None])).sum(axis=0)
            return float((w * dp).sum() / w.sum())

        lo, hi_ = 0.0, float(max(0.05, 0.6 * np.minimum(lh, la).mean()))
        for _ in range(12):
            mid = 0.5 * (lo + hi_)
            if mean_draw_prob(mid) < target:
                lo = mid
            else:
                hi_ = mid
        self.lc = float(0.5 * (lo + hi_))

    def lambdas(self, h: int, a: int):
        n = self.n
        th = self.theta
        att, dfn = th[2:2 + n], th[2 + n:]
        lh = math.exp(min(max(th[0] + th[1] + att[h] - dfn[a], -5), 3.5))
        la = math.exp(min(max(th[0] + att[a] - dfn[h], -5), 3.5))
        return float(np.clip(lh, 0.12, 5.0)), float(np.clip(la, 0.12, 5.0))


# ------------------------------------------------------------ Elo ------------
def _phi(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def _Phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


class EloState:
    def __init__(self):
        self.r: dict[str, float] = {}
        self.last: dict[str, object] = {}
        self.hist: list[tuple[object, float, int]] = []   # (date, dr, goal diff)
        self.a, self.b = 0.035, 0.0

    def _prep(self, team: str, date):
        r = self.r.get(team, C.ELO["start"])
        last = self.last.get(team)
        if last is not None and (date - last).days > C.ELO["regress_days"]:
            r = r + C.ELO["regress"] * (C.ELO["start"] - r)
        return r

    def dr(self, home: str, away: str, date) -> float:
        return self._prep(home, date) + C.ELO["home"] - self._prep(away, date)

    def update(self, home: str, away: str, hg: int, ag: int, date) -> None:
        rh, ra = self._prep(home, date), self._prep(away, date)
        dr = rh + C.ELO["home"] - ra
        e = 1.0 / (1.0 + 10.0 ** (-dr / 400.0))
        s = 1.0 if hg > ag else (0.5 if hg == ag else 0.0)
        gd = hg - ag
        mult = 1.0 if gd == 0 else 1.0 + 0.5 * min(math.log(abs(gd) + 1.0), 1.2)
        k = C.ELO["k"] * mult
        self.r[home] = rh + k * (s - e)
        self.r[away] = ra - k * (s - e)
        self.last[home] = date
        self.last[away] = date
        self.hist.append((date, dr, gd))

    def fit_mapping(self, ref) -> None:
        if len(self.hist) < 60:
            return
        arr = self.hist[-4000:]
        days = np.array([(ref - d).days for d, _, _ in arr], dtype=float)
        w = np.power(0.5, np.maximum(days, 0.0) / 420.0)
        x = np.array([dr for _, dr, _ in arr], dtype=float)
        y = np.array([gd for _, _, gd in arr], dtype=float)
        sw = w.sum()
        mx, my = (w * x).sum() / sw, (w * y).sum() / sw
        den = (w * (x - mx) ** 2).sum()
        if den > 1e-9:
            self.a = float((w * (x - mx) * (y - my)).sum() / den)
            self.b = float(my - self.a * mx)

    def lambdas(self, home: str, away: str, date, total: float):
        dr = self.dr(home, away, date)
        sup = float(np.clip(self.a * dr + self.b, -3.0, 3.0))
        lh = (total + sup) / 2.0
        la = (total - sup) / 2.0
        return float(np.clip(lh, 0.12, 5.0)), float(np.clip(la, 0.12, 5.0))


# ------------------------------------------------------ TrueSkill-style ------
class GaussianState:
    """TrueSkill-style Gaussian ratings updated with expectation propagation."""

    def __init__(self):
        self.mu: dict[str, float] = {}
        self.var: dict[str, float] = {}
        self.last: dict[str, object] = {}

    def _get(self, team: str):
        return self.mu.get(team, C.TS["mu0"]), self.var.get(team, C.TS["sigma0"] ** 2)

    def lambdas(self, home: str, away: str, total: float):
        mh, _ = self._get(home)
        ma, _ = self._get(away)
        d = (mh - ma + C.TS["home"]) * C.TS["scale"]
        return float(np.clip((total + d) / 2.0, 0.12, 5.0)), float(np.clip((total - d) / 2.0, 0.12, 5.0))

    def _update_one(self, win_mu, win_var, lose_mu, lose_var, m, c):
        eps, beta = C.TS["eps"], C.TS["beta"]
        z = (m - eps) / c
        tail = max(1.0 - _Phi(z), 1e-9)
        v = _phi(z) / tail
        w = v * (v + z)
        win_mu += win_var / c * v
        lose_mu -= lose_var / c * v
        win_var *= max(0.2, 1.0 - win_var / (c * c) * w)
        lose_var *= max(0.2, 1.0 - lose_var / (c * c) * w)
        return win_mu, win_var, lose_mu, lose_var

    def update(self, home: str, away: str, hg: int, ag: int, date) -> None:
        mh, vh = self._get(home)
        ma, va = self._get(away)
        H, beta, eps = C.TS["home"], C.TS["beta"], C.TS["eps"]
        c2 = 2.0 * beta * beta + vh + va
        c = math.sqrt(c2)
        m = mh - ma + H
        if hg > ag:
            mh, vh, ma, va = self._update_one(mh, vh, ma, va, m, c)
        elif ag > hg:
            ma, va, mh, vh = self._update_one(ma, va, mh, vh, -m, c)
        else:
            a, b = (-eps - m) / c, (eps - m) / c
            Z = max(_Phi(b) - _Phi(a), 1e-9)
            v = (_phi(a) - _phi(b)) / Z
            w = v * v + (b * _phi(b) - a * _phi(a)) / Z
            mh += vh / c * v
            ma -= va / c * v
            vh *= max(0.2, 1.0 - vh / c2 * w)
            va *= max(0.2, 1.0 - va / c2 * w)
        self.mu[home] = min(max(mh, -2.2), 2.2)
        self.mu[away] = min(max(ma, -2.2), 2.2)
        self.var[home] = min(max(vh, 0.08), 1.2)
        self.var[away] = min(max(va, 0.08), 1.2)
        self.last[home] = date
        self.last[away] = date


# ------------------------------------------------------ Form / xG-proxy ------
def _xgb(goals: int, shots, sot) -> float:
    if shots is None or sot is None:
        return float(goals)
    on = max(0, min(int(sot), int(shots)))
    off = max(0, int(shots) - on)
    xg = 0.30 * on + 0.03 * off
    xg = min(max(xg, 0.0), 5.0)
    w = C.FORM["xg_w"]
    return (1 - w) * goals + w * xg


class FormState:
    def __init__(self):
        self.att: dict[str, float] = {}
        self.dfn: dict[str, float] = {}
        self.home_avg = 1.50
        self.away_avg = 1.15
        self.n = 0

    def lambdas(self, home: str, away: str):
        ah, dh = self.att.get(home, 1.0), self.dfn.get(home, 1.0)
        aa, da = self.att.get(away, 1.0), self.dfn.get(away, 1.0)
        lh = self.home_avg * ah * da
        la = self.away_avg * aa * dh
        return float(np.clip(lh, 0.12, 5.0)), float(np.clip(la, 0.12, 5.0))

    def update(self, home: str, away: str, hg: int, ag: int, hs=None, as_=None, hst=None, ast=None) -> None:
        alpha = C.FORM["alpha"]
        avg = max((self.home_avg + self.away_avg) / 2.0, 0.5)
        oh = _xgb(hg, hs, hst)
        oa = _xgb(ag, as_, ast)
        ah, dh = self.att.get(home, 1.0), self.dfn.get(home, 1.0)
        aa, da = self.att.get(away, 1.0), self.dfn.get(away, 1.0)
        nah = (1 - alpha) * ah + alpha * (oh / max(avg * da, 0.35))
        nda = (1 - alpha) * da + alpha * (oa / max(avg * aa, 0.35))
        naa = (1 - alpha) * aa + alpha * (oa / max(avg * dh, 0.35))
        ndh = (1 - alpha) * dh + alpha * (oh / max(avg * ah, 0.35))
        self.att[home] = min(max(nah, 0.35), 2.4)
        self.dfn[home] = min(max(ndh, 0.35), 2.4)
        self.att[away] = min(max(naa, 0.35), 2.4)
        self.dfn[away] = min(max(nda, 0.35), 2.4)
        la = C.FORM["league_alpha"]
        self.home_avg = min(max((1 - la) * self.home_avg + la * hg, 0.5), 3.0)
        self.away_avg = min(max((1 - la) * self.away_avg + la * ag, 0.4), 3.0)
        self.n += 1
