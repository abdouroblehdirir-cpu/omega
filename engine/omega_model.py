"""Ω OMEGA · statistical model: twelve views, blend, markets, calibration, backtest.

Pure Python (standard library only). Imported by omega_engine.py.
"""
import math
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone


RHO = -0.05  # Dixon-Coles low-score correlation


def log(*a):
    print("[omega]", *a, flush=True)


def poisson_pmf(k, lam):
    return math.exp(-lam) * lam ** k / math.factorial(k)


def negbin_pmf(k, lam, r=10.0):
    p = r / (r + lam)
    return math.exp(math.lgamma(k + r) - math.lgamma(r) - math.lgamma(k + 1) + r * math.log(p) + k * math.log(1 - p))


def make_matrix(lh, la, rho=RHO, nb=False):
    lh = min(max(lh, 0.12), 5.5)
    la = min(max(la, 0.12), 5.5)
    m = [[0.0] * 11 for _ in range(11)]
    ph = [negbin_pmf(i, lh) if nb else poisson_pmf(i, lh) for i in range(11)]
    pa = [negbin_pmf(j, la) if nb else poisson_pmf(j, la) for j in range(11)]
    for i in range(11):
        for j in range(11):
            p = ph[i] * pa[j]
            if not nb and rho:
                if i == 0 and j == 0:
                    p *= 1 - lh * la * rho
                elif i == 0 and j == 1:
                    p *= 1 + lh * rho
                elif i == 1 and j == 0:
                    p *= 1 + la * rho
                elif i == 1 and j == 1:
                    p *= 1 - rho
            m[i][j] = max(p, 0.0)
    s = sum(sum(r) for r in m) or 1.0
    for i in range(11):
        for j in range(11):
            m[i][j] /= s
    return m


def blend(mats, weights):
    out = [[0.0] * 11 for _ in range(11)]
    tw = sum(weights) or 1.0
    for m, w in zip(mats, weights):
        if not w:
            continue
        f = w / tw
        for i in range(11):
            row, orow = m[i], out[i]
            for j in range(11):
                orow[j] += row[j] * f
    return out


MK_CODES = ["1", "X", "2", "1X", "12", "X2", "DNB1", "DNB2", "BTTS_Y", "BTTS_N",
            "O1.5", "U1.5", "O2.5", "U2.5", "O3.5", "U3.5", "TG_0_1", "TG_2_3", "TG_4P"]
PICK_CODES = ["1", "X", "2", "1X", "12", "X2", "BTTS_Y", "BTTS_N", "O1.5", "U1.5", "O2.5", "U2.5", "O3.5", "U3.5"]


def markets_from_matrix(m, temp=1.0):
    p1 = px = p2 = 0.0
    btts = 0.0
    over = {1.5: 0.0, 2.5: 0.0, 3.5: 0.0}
    tg = {"TG_0_1": 0.0, "TG_2_3": 0.0, "TG_4P": 0.0}
    cs = []
    for i in range(11):
        for j in range(11):
            p = m[i][j]
            if i > j:
                p1 += p
            elif i == j:
                px += p
            else:
                p2 += p
            if i >= 1 and j >= 1:
                btts += p
            t = i + j
            for line in over:
                if t > line:
                    over[line] += p
            if t <= 1:
                tg["TG_0_1"] += p
            elif t <= 3:
                tg["TG_2_3"] += p
            else:
                tg["TG_4P"] += p
            if i <= 5 and j <= 5:
                cs.append((p, f"{i}-{j}"))
    s = p1 + px + p2
    p1, px, p2 = p1 / s, px / s, p2 / s
    raw = {
        "1": p1, "X": px, "2": p2,
        "1X": p1 + px, "12": p1 + p2, "X2": px + p2,
        "DNB1": p1 / (p1 + p2) if p1 + p2 else 0.5,
        "DNB2": p2 / (p1 + p2) if p1 + p2 else 0.5,
        "BTTS_Y": btts, "BTTS_N": 1 - btts,
        "O1.5": over[1.5], "U1.5": 1 - over[1.5],
        "O2.5": over[2.5], "U2.5": 1 - over[2.5],
        "O3.5": over[3.5], "U3.5": 1 - over[3.5],
        "TG_0_1": tg["TG_0_1"], "TG_2_3": tg["TG_2_3"], "TG_4P": tg["TG_4P"],
    }
    if temp != 1.0:
        # 1X2 multinomial temperature, binary markets logistic temperature
        a = [max(raw[k], 1e-9) ** (1.0 / temp) for k in ("1", "X", "2")]
        sa = sum(a)
        p1, px, p2 = a[0] / sa, a[1] / sa, a[2] / sa
        raw["1"], raw["X"], raw["2"] = p1, px, p2
        raw["1X"], raw["12"], raw["X2"] = p1 + px, p1 + p2, px + p2
        raw["DNB1"], raw["DNB2"] = p1 / (p1 + p2), p2 / (p1 + p2)
        for k in ("BTTS_Y", "O1.5", "O2.5", "O3.5", "TG_0_1", "TG_2_3", "TG_4P"):
            p = min(max(raw[k], 1e-9), 1 - 1e-9)
            q = p ** (1.0 / temp)
            r = (1 - p) ** (1.0 / temp)
            raw[k] = q / (q + r)
        raw["BTTS_N"] = 1 - raw["BTTS_Y"]
        for k, ok in (("O1.5", "U1.5"), ("O2.5", "U2.5"), ("O3.5", "U3.5")):
            raw[ok] = 1 - raw[k]
        # tg bands were adjusted independently; renormalise to 1
        stg = raw["TG_0_1"] + raw["TG_2_3"] + raw["TG_4P"]
        raw["TG_0_1"] /= stg
        raw["TG_2_3"] /= stg
        raw["TG_4P"] /= stg
    mk = {k: round(raw[k], 3) for k in MK_CODES}
    top = sorted(cs, reverse=True)[:6]
    return mk, [[name, round(p, 3)] for p, name in top]


def pick_from_mk(mk):
    best = max(PICK_CODES, key=lambda k: mk[k])
    return [best, mk[best]]


def outcome_1x2(hs, as_):
    return 0 if hs > as_ else (1 if hs == as_ else 2)


def pick_hit(code, hs, as_):
    """Return True (hit), False (miss), or None (void/push)."""
    tot = hs + as_
    if code == "1":
        return hs > as_
    if code == "X":
        return hs == as_
    if code == "2":
        return as_ > hs
    if code == "1X":
        return hs >= as_
    if code == "12":
        return hs != as_
    if code == "X2":
        return as_ >= hs
    if code == "DNB1":
        return None if hs == as_ else hs > as_
    if code == "DNB2":
        return None if hs == as_ else as_ > hs
    if code == "BTTS_Y":
        return hs > 0 and as_ > 0
    if code == "BTTS_N":
        return hs == 0 or as_ == 0
    if code == "O1.5":
        return tot >= 2
    if code == "U1.5":
        return tot <= 1
    if code == "O2.5":
        return tot >= 3
    if code == "U2.5":
        return tot <= 2
    if code == "O3.5":
        return tot >= 4
    if code == "U3.5":
        return tot <= 3
    if code == "TG_0_1":
        return tot <= 1
    if code == "TG_2_3":
        return 2 <= tot <= 3
    if code == "TG_4P":
        return tot >= 4
    return None


def family_of(code):
    if code in ("1", "X", "2"):
        return "1x2"
    if code in ("1X", "12", "X2"):
        return "dc"
    if code.startswith("DNB"):
        return "dnb"
    if code.startswith("BTTS"):
        return "btts"
    if code.startswith(("O", "U")):
        return "ou"
    return "tg"


def logloss_1x2(probs, y):
    p = max(probs[y], 1e-9)
    return -math.log(p)


# ------------------------------------------------------------------ comp fits

PRIOR_H, PRIOR_A = 1.45, 1.15
K_SHRINK = 3.5


def _base_rates(ms, hl_days, ref_ts):
    num_h = num_a = sw = 0.0
    for ts, h, a, hg, ag in ms:
        age = max(0.0, (ref_ts - ts) / 86400.0)
        w = 0.5 ** (age / hl_days)
        num_h += w * hg
        num_a += w * ag
        sw += w
    bh = (num_h + 8 * PRIOR_H) / (sw + 8)
    ba = (num_a + 8 * PRIOR_A) / (sw + 8)
    return bh, ba


def fit_poisson(comp, hl_days, ref_ts, iters=10):
    ms = comp["train"] if isinstance(comp, dict) else comp
    bh, ba = _base_rates(ms, hl_days, ref_ts)
    ws = []
    cnt = Counter()
    for ts, h, a, hg, ag in ms:
        age = max(0.0, (ref_ts - ts) / 86400.0)
        ws.append(0.5 ** (age / hl_days))
        cnt[h] += 1
        cnt[a] += 1
    att = defaultdict(lambda: 1.0)
    dfn = defaultdict(lambda: 1.0)
    for _ in range(iters):
        na, da, nd, dd = defaultdict(float), defaultdict(float), defaultdict(float), defaultdict(float)
        for (ts, h, a, hg, ag), w in zip(ms, ws):
            eh = bh * att[h] * dfn[a]
            ea = ba * att[a] * dfn[h]
            na[h] += w * hg
            da[h] += w * eh
            na[a] += w * ag
            da[a] += w * ea
            nd[a] += w * hg
            dd[a] += w * eh
            nd[h] += w * ag
            dd[h] += w * ea
        teams = set(cnt)
        for t in teams:
            att[t] = min(4.0, max(0.25, (na[t] + K_SHRINK) / (da[t] + K_SHRINK)))
            dfn[t] = min(4.0, max(0.25, (nd[t] + K_SHRINK) / (dd[t] + K_SHRINK)))
    return {"att": dict(att), "dfn": dict(dfn), "bh": bh, "ba": ba, "cnt": dict(cnt)}


def fit_venue(comp, hl_days, ref_ts, iters=10):
    ms = comp["train"] if isinstance(comp, dict) else comp
    bh, ba = _base_rates(ms, hl_days, ref_ts)
    ws = []
    ch = Counter()
    ca = Counter()
    for ts, h, a, hg, ag in ms:
        age = max(0.0, (ref_ts - ts) / 86400.0)
        ws.append(0.5 ** (age / hl_days))
        ch[h] += 1
        ca[a] += 1
    ah = defaultdict(lambda: 1.0)   # home attack
    dh = defaultdict(lambda: 1.0)   # home defence (goals conceded at home)
    aa = defaultdict(lambda: 1.0)   # away attack
    da = defaultdict(lambda: 1.0)   # away defence (goals conceded away)
    for _ in range(iters):
        n_ah, d_ah, n_dh, d_dh = defaultdict(float), defaultdict(float), defaultdict(float), defaultdict(float)
        n_aa, d_aa, n_da, d_da = defaultdict(float), defaultdict(float), defaultdict(float), defaultdict(float)
        for (ts, h, a, hg, ag), w in zip(ms, ws):
            eh = bh * ah[h] * da[a]
            ea = ba * aa[a] * dh[h]
            n_ah[h] += w * hg
            d_ah[h] += w * eh
            n_dh[h] += w * ag
            d_dh[h] += w * ea
            n_aa[a] += w * ag
            d_aa[a] += w * ea
            n_da[a] += w * hg
            d_da[a] += w * eh
        for t in ch:
            ah[t] = min(4.0, max(0.25, (n_ah[t] + K_SHRINK) / (d_ah[t] + K_SHRINK)))
            dh[t] = min(4.0, max(0.25, (n_dh[t] + K_SHRINK) / (d_dh[t] + K_SHRINK)))
        for t in ca:
            aa[t] = min(4.0, max(0.25, (n_aa[t] + K_SHRINK) / (d_aa[t] + K_SHRINK)))
            da[t] = min(4.0, max(0.25, (n_da[t] + K_SHRINK) / (d_da[t] + K_SHRINK)))
    return {"ah": dict(ah), "dh": dict(dh), "aa": dict(aa), "da": dict(da), "bh": bh, "ba": ba, "cnt": dict(ch)}


# weight presets: evaluated on holdout, the best one is used in production
VIEW_KEYS = ["dc45", "dc90", "dc180", "dc360", "dc720", "venue", "form", "attack", "defence", "elo", "nb", "base"]
PRESETS = {
    "balanced": [1.0, 1.3, 1.3, 1.0, 0.6, 0.9, 0.8, 0.5, 0.5, 0.9, 0.5, 0.15],
    "equal": [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    "memory": [1.2, 1.4, 1.2, 0.9, 0.9, 0.8, 0.6, 0.4, 0.4, 0.6, 0.5, 0.1],
    "elo_heavy": [0.6, 0.8, 0.8, 0.7, 0.5, 0.6, 0.5, 0.3, 0.3, 2.4, 0.4, 0.2],
    "venue_heavy": [0.6, 0.9, 0.9, 0.7, 0.4, 2.4, 0.7, 0.3, 0.3, 0.7, 0.4, 0.1],
    "form_heavy": [0.8, 1.0, 1.0, 0.7, 0.4, 0.8, 2.2, 0.3, 0.3, 0.8, 0.4, 0.1],
    "long_memory": [0.5, 0.8, 1.2, 1.4, 1.2, 0.8, 0.6, 0.4, 0.4, 0.9, 0.5, 0.2],
    "shrink": [0.6, 0.9, 1.0, 0.9, 0.7, 0.7, 0.6, 0.3, 0.3, 0.8, 0.4, 0.5],
}
TEMP_GRID = [0.80, 0.85, 0.90, 0.95, 1.00, 1.05, 1.10, 1.15, 1.20, 1.25, 1.30, 1.35, 1.40, 1.45, 1.50, 1.60]


class Model:
    def __init__(self, matches, ref_ts):
        """matches: list of (ts, key, country, comp, home, away, hg, ag) finished, sorted by ts."""
        self.ref = ref_ts
        self.matches = matches
        self.comps = defaultdict(lambda: {"train": [], "teams": Counter()})
        # Elo (global, chronological)
        elo = defaultdict(lambda: 1500.0)
        for ts, key, c, l, h, a, hg, ag in matches:
            comp = self.comps[key]
            comp["train"].append((ts, h, a, hg, ag))
            comp["teams"][h] += 1
            comp["teams"][a] += 1
            rh, ra = elo[h], elo[a]
            eh = 1.0 / (1.0 + 10 ** (-(rh + 55 - ra) / 400.0))
            sh = 1.0 if hg > ag else (0.5 if hg == ag else 0.0)
            gd = abs(hg - ag)
            mult = 1.0 if gd <= 1 else (1.5 if gd == 2 else (1.75 + (gd - 3) / 8.0))
            k = 20.0 * mult
            elo[h] = rh + k * (sh - eh)
            elo[a] = ra + k * ((1 - sh) - (1 - eh))
        self.elo = elo
        # global base rates (last 120 days)
        recent = [(ts, h, a, hg, ag) for (ts, key, c, l, h, a, hg, ag) in matches
                  if ts >= ref_ts - 120 * 86400]
        if len(recent) < 50:
            recent = [(ts, h, a, hg, ag) for (ts, key, c, l, h, a, hg, ag) in matches]
        self.gbh, self.gba = _base_rates(recent, 180, ref_ts) if recent else (PRIOR_H, PRIOR_A)
        # global team appearance totals + primary comp
        self.team_total = Counter()
        self.team_comp = {}
        for (ts, key, c, l, h, a, hg, ag) in matches:
            for t in (h, a):
                self.team_total[t] += 1
                self.team_comp.setdefault(t, Counter())[key] += 1
        self.team_primary = {t: cc.most_common(1)[0][0] for t, cc in self.team_comp.items()}
        self._fits = {}
        self._forms = {}
        self._profiles = {}

    # ---- fitting helpers
    def fit(self, key, kind, hl=180):
        ck = (key, kind, hl)
        if ck in self._fits:
            return self._fits[ck]
        comp = self.comps.get(key)
        res = None
        if comp and len(comp["train"]) >= 6:
            if kind == "dc":
                res = fit_poisson(comp["train"], hl, self.ref)
            elif kind == "venue":
                res = fit_venue(comp["train"], hl, self.ref)
            elif kind == "form":
                res = self._fit_form(comp["train"])
        self._fits[ck] = res
        return res

    def _fit_form(self, ms):
        by_team = defaultdict(list)
        for ts, h, a, hg, ag in ms:
            by_team[h].append((ts, hg, ag))
            by_team[a].append((ts, ag, hg))
        bh, ba = _base_rates(ms, 180, self.ref)
        L = (bh + ba) / 2.0
        att, dfn = {}, {}
        for t, rows in by_team.items():
            rows.sort(reverse=True)
            last = rows[:6]
            n = len(last)
            gf = sum(r[1] for r in last)
            ga = sum(r[2] for r in last)
            att[t] = min(3.0, max(0.3, (gf + 3 * L) / (n * L + 3 * L)))
            dfn[t] = min(3.0, max(0.3, (ga + 3 * L) / (n * L + 3 * L)))
        return {"att": att, "dfn": dfn, "bh": bh, "ba": ba}

    def profile(self, team):
        """Team multipliers from its primary competition (hl=180), cached."""
        if team in self._profiles:
            return self._profiles[team]
        key = self.team_primary.get(team)
        prof = None
        if key is not None:
            f = self.fit(key, "dc", 180)
            if f and team in f["att"]:
                prof = (f["att"][team], f["dfn"][team])
        self._profiles[team] = prof
        return prof

    def team_mult(self, key, fit, team):
        """Attack/defence multipliers for team in competition fit, with cross-competition fallback."""
        if fit and team in fit["att"]:
            return fit["att"][team], fit["dfn"][team]
        if fit and team in fit.get("cnt", {}):
            return fit["att"].get(team, 1.0), fit["dfn"].get(team, 1.0)
        prof = self.profile(team)
        if prof:
            return prof
        return 1.0, 1.0

    # ---- the 12 views
    def view_lambdas(self, key, h, a):
        """Return list of (lh, la, nb) for the 12 views."""
        elo_h, elo_a = self.elo.get(h, 1500.0), self.elo.get(a, 1500.0)
        dcs = {hl: self.fit(key, "dc", hl) for hl in (45, 90, 180, 360, 720)}
        vfit = self.fit(key, "venue", 180)
        ffit = self.fit(key, "form", 180)
        comp = self.comps.get(key)
        if comp and len(comp["train"]) >= 6:
            bh, ba = dcs[90]["bh"], dcs[90]["ba"]
        else:
            bh, ba = self.gbh, self.gba
        out = []
        for hl in (45, 90, 180, 360, 720):
            f = dcs[hl]
            if f:
                ah, dh = self.team_mult(key, f, h)
                aa, da = self.team_mult(key, f, a)
                lh, la = f["bh"] * ah * da, f["ba"] * aa * dh
            else:
                ph, pa = self.profile(h), self.profile(a)
                ah, dh = ph if ph else (1.0, 1.0)
                aa, da = pa if pa else (1.0, 1.0)
                lh, la = self.gbh * ah * da, self.gba * aa * dh
            out.append((lh, la, False))
        # venue
        if vfit:
            ah = vfit["ah"].get(h) or self.team_mult(key, None, h)[0]
            dh = vfit["dh"].get(h) or self.team_mult(key, None, h)[1]
            aa = vfit["aa"].get(a) or self.team_mult(key, None, a)[0]
            da = vfit["da"].get(a) or self.team_mult(key, None, a)[1]
            out.append((vfit["bh"] * ah * da, vfit["ba"] * aa * dh, False))
        else:
            ph, pa = self.profile(h), self.profile(a)
            ah, dh = ph if ph else (1.0, 1.0)
            aa, da = pa if pa else (1.0, 1.0)
            out.append((self.gbh * ah * da, self.gba * aa * dh, False))
        # form
        if ffit and h in ffit["att"] and a in ffit["att"]:
            out.append((ffit["bh"] * ffit["att"][h] * ffit["dfn"][a], ffit["ba"] * ffit["att"][a] * ffit["dfn"][h], False))
        else:
            out.append((out[2][0], out[2][1], False))
        # attack only (hl=180)
        f180 = dcs[180]
        if f180:
            ah, dh = self.team_mult(key, f180, h)
            aa, da = self.team_mult(key, f180, a)
            out.append((f180["bh"] * ah, f180["ba"] * aa, False))
            out.append((f180["bh"] * da, f180["ba"] * dh, False))
        else:
            out.append((out[2][0], out[2][1], False))
            out.append((out[2][0], out[2][1], False))
        # Elo-Poisson
        total = max(1.9, min(4.2, bh + ba))
        e = 1.0 / (1.0 + 10 ** (-(elo_h + 55 - elo_a) / 400.0))
        share = 0.5 + (e - 0.5) * 0.92
        out.append((total * share * 1.03, total * (1 - share) * 0.97, False))
        # negative binomial from dc90
        out.append((out[1][0], out[1][1], True))
        # league baseline
        out.append((bh, ba, False))
        return out

    def predict(self, key, h, a, weights, temp):
        lams = self.view_lambdas(key, h, a)
        mats = [make_matrix(lh, la, RHO, nb) for lh, la, nb in lams]
        m = blend(mats, weights)
        mk, cs = markets_from_matrix(m, temp)
        # expected goals: blended lambdas
        tw = sum(weights) or 1.0
        xh = sum(w * v[0] for w, v in zip(weights, lams)) / tw
        xa = sum(w * v[1] for w, v in zip(weights, lams)) / tw
        return mk, cs, xh, xa

    def predict_1x2_views(self, key, h, a):
        lams = self.view_lambdas(key, h, a)
        res = []
        for lh, la, nb in lams:
            m = make_matrix(lh, la, RHO, nb)
            p1 = sum(m[i][j] for i in range(11) for j in range(11) if i > j)
            px = sum(m[i][i] for i in range(11))
            p2 = max(0.0, 1 - p1 - px)
            s = p1 + px + p2
            res.append((p1 / s, px / s, p2 / s))
        return res


def calibrate_1x2(vec, T):
    if T == 1.0:
        return vec
    a = [max(x, 1e-9) ** (1.0 / T) for x in vec]
    s = sum(a)
    return tuple(x / s for x in a)


def run_holdout(matches):
    """Out-of-sample holdout: train on everything before the last 30 days, test on the last 30 days."""
    if len(matches) < 2000:
        return None, None, None
    latest = matches[-1][0]
    cutoff = latest - 30 * 86400
    train = [m for m in matches if m[0] < cutoff]
    test = [m for m in matches if m[0] >= cutoff]
    model = Model(train, cutoff)
    # eligible test matches: both teams have >= 3 train matches in that comp, comp has >= 30 train matches
    elig = []
    for (ts, key, c, l, h, a, hg, ag) in test:
        comp = model.comps.get(key)
        if not comp or len(comp["train"]) < 30:
            continue
        if comp["teams"].get(h, 0) < 3 or comp["teams"].get(a, 0) < 3:
            continue
        elig.append((ts, key, c, l, h, a, hg, ag))
    if len(elig) < 100:
        return None, None, None
    # deterministic sample cap
    cap = 2200
    if len(elig) > cap:
        step = len(elig) / cap
        elig = [elig[int(i * step)] for i in range(cap)]
    view_cache = []
    for (ts, key, c, l, h, a, hg, ag) in elig:
        view_cache.append((model.predict_1x2_views(key, h, a), outcome_1x2(hg, ag)))
    best = None
    per_preset = {}
    for pname, weights in PRESETS.items():
        for T in TEMP_GRID:
            ll = 0.0
            hits = 0
            for views, y in view_cache:
                tw = sum(weights)
                mix = [sum(w * v[k] for w, v in zip(weights, views)) / tw for k in range(3)]
                pr = calibrate_1x2(mix, T)
                ll += logloss_1x2(pr, y)
                hits += 1 if pr.index(max(pr)) == y else 0
            n = len(view_cache)
            rec = {"ll": ll / n, "acc": hits / n, "T": T}
            if pname not in per_preset or rec["ll"] < per_preset[pname]["ll"]:
                per_preset[pname] = rec
            if best is None or rec["ll"] < best["ll"]:
                best = {"preset": pname, "T": T, "ll": ll / n, "acc": hits / n}
    # full backtest for the best preset: all markets + top pick
    weights = PRESETS[best["preset"]]
    T = best["T"]
    n = len(view_cache)
    hit_cnt = 0
    n_pick = 0
    fam = defaultdict(lambda: [0, 0])
    conf_sum = 0.0
    brier = 0.0
    buckets = defaultdict(lambda: [0, 0.0, 0])
    for (ts, key, c, l, h, a, hg, ag) in elig:
        mk, cs, xh, xa = model.predict(key, h, a, weights, T)
        code, p = pick_from_mk(mk)
        res = pick_hit(code, hg, ag)
        f = family_of(code)
        fam[f][1] += 1
        if res is not None:
            n_pick += 1
            conf_sum += p
            hit_cnt += 1 if res else 0
            if res:
                fam[f][0] += 1
            b = min(9, int(p * 10))
            buckets[b][0] += 1
            buckets[b][1] += p
            buckets[b][2] += 1 if res else 0
        for k, pr in enumerate(calibrate_1x2([mk["1"], mk["X"], mk["2"]], 1.0)):
            brier += (pr - (1 if outcome_1x2(hg, ag) == k else 0)) ** 2
    by_market = []
    for f, (hh, tt) in sorted(fam.items()):
        by_market.append({"f": f, "n": tt, "hits": hh, "rate": round(hh / tt, 4) if tt else None})
    calib = []
    for b in sorted(buckets):
        cnt, psum, hsum = buckets[b]
        if cnt:
            calib.append({"lo": b / 10, "hi": (b + 1) / 10, "n": cnt,
                          "pred": round(psum / cnt, 4), "actual": round(hsum / cnt, 4)})
    result = {
        "preset": best["preset"], "T": T, "n": n,
        "logLoss": round(best["ll"], 4), "accuracy": round(best["acc"], 4),
        "brier": round(brier / (n * 3), 4),
        "topPick": {"n": n_pick, "hits": hit_cnt, "rate": round(hit_cnt / n_pick, 4) if n_pick else None,
                    "avgConf": round(conf_sum / n_pick, 4) if n_pick else None},
        "byMarket": by_market, "calibration": calib,
        "window": {"from": datetime.fromtimestamp(cutoff, timezone.utc).strftime("%Y-%m-%d"),
                   "to": datetime.fromtimestamp(latest, timezone.utc).strftime("%Y-%m-%d")},
        "presets": {k: {"logLoss": round(v["ll"], 4), "accuracy": round(v["acc"], 4), "T": v["T"]}
                    for k, v in per_preset.items()},
    }
    return result, best["preset"], T
