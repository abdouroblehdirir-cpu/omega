#!/usr/bin/env python3
"""
OMEGA — Football Intelligence data pipeline.

Fetches real public data, fits a self-calibrating quantitative model ensemble,
runs a walk-forward backtest, and writes public/data/omega.json.

Sources (all free, no API key):
  - football-data.co.uk  (results, half-time scores, shots, corners, yellow cards, xG, closing odds)
  - openfootball/football.json on GitHub  (2026/27 fixture calendar)
  - TheSportsDB free key  (verified kickoff dates/times for some rounds, optional)

This script does NOT call any LLM and does NOT invent data. Every number in the
output is computed from the fetched sources, or is an explicit model estimate.
"""
import bisect
import csv
import difflib
import hashlib
import json
import math
import re
import sys
import time
import unicodedata
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "public" / "data" / "omega.json"
FD_DIR = RAW / "football-data"
OF_DIR = RAW / "openfootball"
TS_DIR = RAW / "tsdb"

SEASONS = ["2324", "2425", "2526", "2627"]
BACKTEST_SEASONS = ["2526", "2627"]
CURRENT_SEASON = "2627"
REFRESH = "--refresh" in sys.argv
SNAPSHOT_DT = datetime.now(timezone.utc)
SNAPSHOT_DATE = SNAPSHOT_DT.strftime("%Y-%m-%d")
SNAPSHOT_ORD = SNAPSHOT_DT.date().toordinal()
RHO = -0.06  # Dixon-Coles low-score dependence used by the ensemble matrix

LEAGUES = [
    {"code": "E0", "of": "en.1", "name_en": "Premier League", "name_fr": "Premier League", "country_en": "England", "country_fr": "Angleterre"},
    {"code": "E1", "of": "en.2", "name_en": "Championship", "name_fr": "Championship (D2)", "country_en": "England", "country_fr": "Angleterre"},
    {"code": "SP1", "of": "es.1", "name_en": "La Liga", "name_fr": "Liga", "country_en": "Spain", "country_fr": "Espagne"},
    {"code": "I1", "of": "it.1", "name_en": "Serie A", "name_fr": "Serie A", "country_en": "Italy", "country_fr": "Italie"},
    {"code": "D1", "of": "de.1", "name_en": "Bundesliga", "name_fr": "Bundesliga", "country_en": "Germany", "country_fr": "Allemagne"},
    {"code": "F1", "of": "fr.1", "name_en": "Ligue 1", "name_fr": "Ligue 1", "country_en": "France", "country_fr": "France"},
    {"code": "N1", "of": "nl.1", "name_en": "Eredivisie", "name_fr": "Eredivisie", "country_en": "Netherlands", "country_fr": "Pays-Bas"},
    {"code": "P1", "of": "pt.1", "name_en": "Primeira Liga", "name_fr": "Liga Portugal", "country_en": "Portugal", "country_fr": "Portugal"},
]
LG_CODES = [l["code"] for l in LEAGUES]

# openfootball club name -> football-data club name (current 2026/27 squads)
ALIASES = {
    "E0": {
        "AFC Bournemouth": "Bournemouth", "Arsenal FC": "Arsenal", "Aston Villa FC": "Aston Villa",
        "Brentford FC": "Brentford", "Brighton & Hove Albion FC": "Brighton", "Chelsea FC": "Chelsea",
        "Coventry City FC": "Coventry", "Crystal Palace FC": "Crystal Palace", "Everton FC": "Everton",
        "Fulham FC": "Fulham", "Hull City AFC": "Hull", "Ipswich Town FC": "Ipswich",
        "Leeds United FC": "Leeds", "Liverpool FC": "Liverpool", "Manchester City FC": "Man City",
        "Manchester United FC": "Man United", "Newcastle United FC": "Newcastle",
        "Nottingham Forest FC": "Nott'm Forest", "Sunderland AFC": "Sunderland",
        "Tottenham Hotspur FC": "Tottenham",
    },
    "E1": {
        "Birmingham City FC": "Birmingham", "Blackburn Rovers FC": "Blackburn", "Bolton Wanderers FC": "Bolton",
        "Bristol City FC": "Bristol City", "Burnley FC": "Burnley", "Cardiff City FC": "Cardiff",
        "Charlton Athletic FC": "Charlton", "Derby County FC": "Derby", "Lincoln City FC": "Lincoln",
        "Middlesbrough FC": "Middlesbrough", "Millwall FC": "Millwall", "Norwich City FC": "Norwich",
        "Portsmouth FC": "Portsmouth", "Preston North End FC": "Preston", "Queens Park Rangers FC": "QPR",
        "Sheffield United FC": "Sheffield United", "Southampton FC": "Southampton", "Stoke City FC": "Stoke",
        "Swansea City AFC": "Swansea", "Watford FC": "Watford", "West Bromwich Albion FC": "West Brom",
        "West Ham United FC": "West Ham", "Wolverhampton Wanderers FC": "Wolves", "Wrexham AFC": "Wrexham",
    },
    "SP1": {
        "Athletic Club": "Ath Bilbao", "CA Osasuna": "Osasuna", "Club Atlético de Madrid": "Ath Madrid",
        "Deportivo Alavés": "Alaves", "Elche CF": "Elche", "FC Barcelona": "Barcelona", "Getafe CF": "Getafe",
        "Levante UD": "Levante", "Málaga CF": "Malaga", "RC Celta de Vigo": "Celta",
        "RC Deportivo La Coruña": "La Coruna", "RCD Espanyol de Barcelona": "Espanol",
        "Rayo Vallecano de Madrid": "Vallecano", "Real Betis Balompié": "Betis", "Real Madrid CF": "Real Madrid",
        "Real Racing Club de Santander": "Santander", "Real Sociedad de Fútbol": "Sociedad",
        "Sevilla FC": "Sevilla", "Valencia CF": "Valencia", "Villarreal CF": "Villarreal",
    },
    "I1": {
        "AC Milan": "Milan", "AC Monza": "Monza", "ACF Fiorentina": "Fiorentina", "AS Roma": "Roma",
        "Atalanta BC": "Atalanta", "Bologna FC 1909": "Bologna", "Cagliari Calcio": "Cagliari",
        "Como 1907": "Como", "FC Internazionale Milano": "Inter", "Frosinone Calcio": "Frosinone",
        "Genoa CFC": "Genoa", "Juventus FC": "Juventus", "Parma Calcio 1913": "Parma", "SS Lazio": "Lazio",
        "SSC Napoli": "Napoli", "Torino FC": "Torino", "US Lecce": "Lecce",
        "US Sassuolo Calcio": "Sassuolo", "Udinese Calcio": "Udinese", "Venezia FC": "Venezia",
    },
    "D1": {
        "1. FC Köln": "FC Koln", "1. FC Union Berlin": "Union Berlin", "1. FSV Mainz 05": "Mainz",
        "Bayer 04 Leverkusen": "Leverkusen", "Borussia Dortmund": "Dortmund",
        "Borussia Mönchengladbach": "M'gladbach", "Eintracht Frankfurt": "Ein Frankfurt",
        "FC Augsburg": "Augsburg", "FC Bayern München": "Bayern Munich", "FC Schalke 04": "Schalke 04",
        "Hamburger SV": "Hamburg", "RB Leipzig": "RB Leipzig", "SC Freiburg": "Freiburg",
        "SC Paderborn 07": "Paderborn", "SV 07 Elversberg": "Elversberg",
        "SV Werder Bremen": "Werder Bremen", "TSG 1899 Hoffenheim": "Hoffenheim", "VfB Stuttgart": "Stuttgart",
    },
    "F1": {
        "AJ Auxerre": "Auxerre", "Angers SCO": "Angers", "AS Monaco FC": "Monaco", "ES Troyes AC": "Troyes",
        "FC Lorient": "Lorient", "Le Havre AC": "Le Havre", "Le Mans FC": "Le Mans", "Lille OSC": "Lille",
        "OGC Nice": "Nice", "Olympique Lyonnais": "Lyon", "Olympique de Marseille": "Marseille",
        "Paris FC": "Paris FC", "Paris Saint-Germain FC": "Paris SG", "RC Strasbourg Alsace": "Strasbourg",
        "Racing Club de Lens": "Lens", "Stade Brestois 29": "Brest", "Stade Rennais FC 1901": "Rennes",
        "Toulouse FC": "Toulouse",
    },
    "N1": {
        "ADO Den Haag": "Den Haag", "AFC Ajax": "Ajax", "AZ": "AZ Alkmaar", "FC Groningen": "Groningen",
        "FC Twente '65": "Twente", "FC Utrecht": "Utrecht", "Feyenoord Rotterdam": "Feyenoord",
        "Fortuna Sittard": "For Sittard", "Go Ahead Eagles": "Go Ahead Eagles", "NEC": "Nijmegen",
        "PEC Zwolle": "Zwolle", "PSV": "PSV Eindhoven", "SBV Excelsior": "Excelsior",
        "SC Cambuur-Leeuwarden": "Cambuur", "SC Heerenveen": "Heerenveen",
        "Sparta Rotterdam": "Sparta Rotterdam", "Telstar 1963": "Telstar", "Willem II Tilburg": "Willem II",
    },
    "P1": {
        "Académico de Viseu FC": "Academico Viseu", "CD Nacional": "Nacional", "CD Santa Clara": "Santa Clara",
        "CF Estrela da Amadora": "Estrela", "CS Marítimo": "Maritimo", "Casa Pia AC": "Casa Pia",
        "FC Alverca": "Alverca", "FC Arouca": "Arouca", "FC Famalicão": "Famalicao", "FC Porto": "Porto",
        "GD Estoril Praia": "Estoril", "Gil Vicente FC": "Gil Vicente", "Moreirense FC": "Moreirense",
        "Rio Ave FC": "Rio Ave", "Sport Lisboa e Benfica": "Benfica", "Sporting Clube de Braga": "Sp Braga",
        "Sporting Clube de Portugal": "Sp Lisbon", "Vitória Guimarães": "Guimaraes",
    },
}

MODELS = [
    {"id": "dc_long", "family": "dixon_coles", "name_en": "Dixon-Coles Poisson · 420d memory", "name_fr": "Poisson Dixon-Coles · mémoire 420 j",
     "desc_en": "Time-decayed attack/defence Poisson fit with a low-score correction and a long 420-day half-life.", "desc_fr": "Poisson attaque/défense pondéré dans le temps, correction des petits scores, demi-vie longue de 420 jours."},
    {"id": "dc_mid", "family": "dixon_coles", "name_en": "Dixon-Coles Poisson · 150d memory", "name_fr": "Poisson Dixon-Coles · mémoire 150 j",
     "desc_en": "Same fit with a 150-day half-life: balances current form against squad stability.", "desc_fr": "Même ajustement avec une demi-vie de 150 jours : équilibre entre forme actuelle et stabilité."},
    {"id": "dc_short", "family": "dixon_coles", "name_en": "Dixon-Coles Poisson · 60d memory", "name_fr": "Poisson Dixon-Coles · mémoire 60 j",
     "desc_en": "Fast-reacting 60-day fit that tracks injuries, rotations and momentum.", "desc_fr": "Ajustement rapide sur 60 jours qui suit blessures, rotations et dynamique."},
    {"id": "venue", "family": "venue_split", "name_en": "Home / away split Poisson", "name_fr": "Poisson domicile / extérieur",
     "desc_en": "Separate home and away scoring and conceding rates, shrunk toward league averages.", "desc_fr": "Taux de buts marqués et encaissés séparés à domicile et à l'extérieur, ramenés vers la moyenne."},
    {"id": "elo", "family": "rating", "name_en": "Elo goal-margin rating", "name_fr": "Elo avec marge de buts",
     "desc_en": "Sequential Elo ratings (home advantage 65, K=22, margin multiplier) mapped to scoring rates.", "desc_fr": "Notes Elo séquentielles (avantage terrain 65, K=22, multiplicateur de marge) converties en taux de buts."},
    {"id": "form", "family": "form", "name_en": "Momentum form model", "name_fr": "Modèle de dynamique",
     "desc_en": "Short 45-day half-life on goals scored and conceded per team.", "desc_fr": "Demi-vie courte de 45 jours sur les buts marqués et encaissés."},
    {"id": "xg", "family": "expected_goals", "name_en": "Expected goals (xG / SoT)", "name_fr": "Buts attendus (xG / tirs cadrés)",
     "desc_en": "Rolling xG created and conceded; shots on target proxy (0.33 × SoT) for seasons without xG.", "desc_fr": "xG créés et concédés glissants ; approximation par tirs cadrés (0,33 × TC) pour les saisons sans xG."},
    {"id": "negbin", "family": "overdispersion", "name_en": "Negative-binomial overdispersion", "name_fr": "Surdispersion binomiale négative",
     "desc_en": "Dixon-Coles means with a negative-binomial score distribution (r = 7) to price fat tails.", "desc_fr": "Moyennes Dixon-Coles avec loi binomiale négative (r = 7) pour capter les queues épaisses."},
    {"id": "baseline", "family": "prior", "name_en": "League baseline prior", "name_fr": "A priori moyenne de ligue",
     "desc_en": "League average home and away scoring only. The reference used to measure edge.", "desc_fr": "Moyennes de buts domicile/extérieur de la ligue uniquement. Référence pour mesurer l'écart."},
    {"id": "davidson", "family": "pairwise", "name_en": "Bradley-Terry-Davidson", "name_fr": "Bradley-Terry-Davidson",
     "desc_en": "Pairwise strength model with an explicit draw parameter, mapped onto a score matrix.", "desc_fr": "Modèle de force par paires avec paramètre de nul explicite, projeté sur une matrice de scores."},
]
MODEL_IDS = [m["id"] for m in MODELS]
NM = len(MODELS)


def log(msg):
    print(f"[omega] {msg}", flush=True)


def fetch(url, dest: Path, refresh=False, tries=3):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 200 and not refresh:
        return True
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; OMEGA-data-pipeline/1.0)"})
            with urllib.request.urlopen(req, timeout=45) as r:
                data = r.read()
            if len(data) > 100:
                dest.write_bytes(data)
                return True
        except Exception as e:
            log(f"fetch failed ({i+1}/{tries}) {url}: {e}")
            time.sleep(1.5 * (i + 1))
    return False


def fnum(v):
    try:
        if v is None or v == "":
            return None
        x = float(v)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def norm_name(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return " ".join(s.split())


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def parse_date(s):
    return datetime.strptime(s.strip(), "%d/%m/%Y").date()


def r4(x):
    return round(float(x), 4)


# ---------------------------------------------------------------- load data

def load_football_data():
    all_matches = []
    for season in SEASONS:
        for lg in LG_CODES:
            url = f"https://football-data.co.uk/mmz4281/{season}/{lg}.csv"
            dest = FD_DIR / f"{season}_{lg}.csv"
            if REFRESH or not dest.exists() or dest.stat().st_size < 5000:
                if not fetch(url, dest, refresh=True):
                    raise RuntimeError(f"Could not fetch {url}")
            with open(dest, encoding="utf-8-sig", newline="") as fh:
                rows = list(csv.DictReader(fh))
            for r in rows:
                hg, ag = fnum(r.get("FTHG")), fnum(r.get("FTAG"))
                if hg is None or ag is None or not r.get("Date") or not r.get("HomeTeam"):
                    continue
                try:
                    d = parse_date(r["Date"])
                except Exception:
                    continue
                h, a = r["HomeTeam"].strip(), r["AwayTeam"].strip()
                if not h or not a:
                    continue
                hthg, htag = fnum(r.get("HTHG")), fnum(r.get("HTAG"))
                hst, ast = fnum(r.get("HST")), fnum(r.get("AST"))
                hs, as_ = fnum(r.get("HS")), fnum(r.get("AS"))
                hxg, axg = fnum(r.get("HxG")), fnum(r.get("AxG"))
                hx = hxg if hxg is not None else (0.33 * hst if hst is not None else (0.10 * hs if hs is not None else hg))
                ax = axg if axg is not None else (0.33 * ast if ast is not None else (0.10 * as_ if as_ is not None else ag))
                odds = [fnum(r.get("AvgH")), fnum(r.get("AvgD")), fnum(r.get("AvgA"))]
                if any(o is None or o <= 1.0 for o in odds):
                    odds = [fnum(r.get("B365H")), fnum(r.get("B365D")), fnum(r.get("B365A"))]
                if any(o is None or o <= 1.0 for o in odds):
                    odds = [None, None, None]
                over25 = fnum(r.get("Avg>2.5")) or fnum(r.get("B365>2.5"))
                under25 = fnum(r.get("Avg<2.5")) or fnum(r.get("B365<2.5"))
                all_matches.append({
                    "season": season, "lg": lg, "date": d.isoformat(), "ord": d.toordinal(),
                    "home": h, "away": a, "hg": int(hg), "ag": int(ag),
                    "hthg": None if hthg is None else int(hthg), "htag": None if htag is None else int(htag),
                    "hc": fnum(r.get("HC")), "ac": fnum(r.get("AC")),
                    "hy": fnum(r.get("HY")), "ay": fnum(r.get("AY")),
                    "hxg": hx, "axg": ax, "xg_real": hxg is not None,
                    "odds": odds, "over25": over25, "under25": under25,
                })
    all_matches.sort(key=lambda m: (m["ord"], m["lg"], m["home"]))
    log(f"football-data: {len(all_matches)} matches ({len(SEASONS)} seasons × {len(LG_CODES)} leagues)")
    return all_matches


def load_openfootball():
    fixtures = []
    for lg in LEAGUES:
        code, of = lg["code"], lg["of"]
        url = f"https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/{of}.json"
        dest = OF_DIR / f"2026-27_{of}.json"
        if REFRESH or not dest.exists() or dest.stat().st_size < 2000:
            if not fetch(url, dest, refresh=True):
                raise RuntimeError(f"Could not fetch {url}")
        d = json.loads(dest.read_text(encoding="utf-8"))
        for m in d.get("matches", []):
            date_s = m.get("date")
            if not date_s or date_s < SNAPSHOT_DATE:
                continue
            if m.get("score") and m["score"].get("ft"):
                continue
            h_raw, a_raw = m.get("team1", ""), m.get("team2", "")
            h = ALIASES.get(code, {}).get(h_raw, h_raw)
            a = ALIASES.get(code, {}).get(a_raw, a_raw)
            mr = re.search(r"(\d+)", m.get("round", "") or "")
            fixtures.append({
                "lg": code, "r": int(mr.group(1)) if mr else None, "d": date_s,
                "t": (m.get("time") or "").strip(), "h": h, "a": a,
                "h_raw": h_raw, "a_raw": a_raw, "src": "openfootball", "tz": "local",
            })
    log(f"openfootball: {len(fixtures)} upcoming fixtures")
    return fixtures


def load_tsdb():
    rounds = {}
    if not TS_DIR.exists():
        return rounds
    for fp in sorted(TS_DIR.glob("rounds_epl.json")):
        try:
            for blk in json.loads(fp.read_text()):
                rounds.setdefault(blk["league"], {}).setdefault(blk["round"], []).extend(blk.get("events", []))
        except Exception:
            pass
    for fp in sorted(TS_DIR.glob("round_*.json")):
        m = re.match(r"round_([A-Z0-9]+)_(\d+)\.json", fp.name)
        if not m:
            continue
        try:
            evs = json.loads(fp.read_text())
            rounds.setdefault(m.group(1), {}).setdefault(int(m.group(2)), []).extend(evs)
        except Exception:
            pass
    n = sum(len(v) for lg in rounds.values() for v in lg.values())
    log(f"TheSportsDB: {n} kickoff records across {len(rounds)} leagues")
    return rounds


def merge_tsdb(fixtures, tsdb):
    matched = 0
    for f in fixtures:
        evs = tsdb.get(f["lg"], {}).get(f["r"], [])
        if not evs:
            continue
        target = norm_name(f["h"] + " " + f["a"])
        best, best_s = None, 0.0
        for e in evs:
            cand = norm_name((e.get("strHomeTeam") or "") + " " + (e.get("strAwayTeam") or ""))
            s = difflib.SequenceMatcher(None, target, cand).ratio()
            to, co = set(target.split()), set(cand.split())
            ov = len(to & co) / max(1, len(to | co))
            s = max(s, ov)
            if s > best_s:
                best, best_s = e, s
        if best is not None and best_s >= 0.6:
            ts = (best.get("strTimestamp") or "").strip()
            if len(ts) >= 16:
                f["d"] = ts[:10]
                f["t"] = ts[11:16]
                f["src"] = "thesportsdb"
                f["tz"] = "UTC"
                matched += 1
    log(f"kickoff merge: {matched} fixtures verified by TheSportsDB")
    return fixtures


# ---------------------------------------------------------------- model math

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


def compute_elo_sequence(matches):
    ratings = {}
    H, KF = 65.0, 22.0
    pre = []
    for m in matches:
        rh = ratings.get(m["home"], 1500.0)
        ra = ratings.get(m["away"], 1500.0)
        pre.append((rh, ra))
        eh = 1.0 / (1.0 + 10 ** (-(rh + H - ra) / 400.0))
        sh = 1.0 if m["hg"] > m["ag"] else (0.5 if m["hg"] == m["ag"] else 0.0)
        gd = abs(m["hg"] - m["ag"])
        mult = 1.0 if gd <= 1 else 1.0 + 0.5 * math.log1p(gd - 1)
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

    for key, hl in [("dc_long", 420.0), ("dc_mid", 150.0), ("dc_short", 60.0)]:
        setattr(st, key, fit_dc(hi, ai, hg, ag, w_hl(days, hl), n))

    st.venue = venue_params(hi, ai, hg, ag, w_hl(days, 300.0), n)
    wf = w_hl(days, 45.0) * (days <= 200)
    if wf.sum() < 1e-6:
        wf = w_hl(days, 120.0)
    st.form = draft_params(hi, ai, hg, ag, wf, n, (st.g_home + st.g_away) / 2, shrink=5.0)
    wx = w_hl(days, 90.0) * (days <= 300)
    if wx.sum() < 1e-6:
        wx = w_hl(days, 240.0)
    st.xg = draft_params(hi, ai, D.hxg[:cut], D.axg[:cut], wx, n, (st.g_home + st.g_away) / 2, shrink=6.0)

    outcome = np.where(hg > ag, 0, np.where(hg == ag, 1, 2))
    st.dav_th, st.dav_nu = fit_davidson(hi, ai, outcome, w_hl(days, 240.0), n)
    st.elo_final = elo or {}

    # corners
    hcn = np.array([x["hc"] is not None and x["ac"] is not None for x in D.m[:cut]])
    wc = w_hl(days, 240.0) * hcn
    if hcn.sum() > 30 and wc.sum() > 0:
        st.corners = venue_params(hi, ai, D.hcn[:cut], D.acn[:cut], wc, n, shrink=6.0)
    else:
        st.corners = None
    # yellow cards
    hyn = np.array([x["hy"] is not None and x["ay"] is not None for x in D.m[:cut]])
    wy = w_hl(days, 240.0) * hyn
    if hyn.sum() > 30 and wy.sum() > 0:
        st.cards = venue_params(hi, ai, D.hyn[:cut], D.ayn[:cut], wy, n, shrink=6.0)
    else:
        st.cards = None

    # half-time scoring shares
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


def predict_models(st, h, a, elo_h=None, elo_a=None):
    """Returns (models: dict id -> (lh, la, M), aux dict)."""
    ih, ia = st.team_idx.get(h, -1), st.team_idx.get(a, -1)
    out = {}
    ex = {"ih": ih, "ia": ia}

    for key in ("dc_long", "dc_mid", "dc_short"):
        p = getattr(st, key)
        lh = math.exp(p["mu"] + p["gam"] + _g(p["att"], ih) + _g(p["dfn"], ia))
        la = math.exp(p["mu"] + _g(p["att"], ia) + _g(p["dfn"], ih))
        lh, la = min(max(lh, 0.2), 4.5), min(max(la, 0.2), 4.5)
        out[key] = (lh, la, score_matrix(lh, la, RHO))

    v = st.venue
    lh = v["gh"] * (_g(v["ha"], ih) / v["gh"]) ** 0.9 * (_g(v["ad"], ia) / v["gh"]) ** 0.9
    la = v["ga"] * (_g(v["aa"], ia) / v["ga"]) ** 0.9 * (_g(v["hd"], ih) / v["ga"]) ** 0.9
    lh, la = min(max(lh, 0.2), 4.5), min(max(la, 0.2), 4.5)
    out["venue"] = (lh, la, score_matrix(lh, la, RHO))

    rh = st.elo_final.get(h, 1500.0) if elo_h is None else elo_h
    ra = st.elo_final.get(a, 1500.0) if elo_a is None else elo_a
    diff = ((rh + 65.0) - ra) / 400.0
    lh = min(max(st.g_home * math.exp(0.34 * diff), 0.2), 4.5)
    la = min(max(st.g_away * math.exp(-0.34 * diff), 0.2), 4.5)
    out["elo"] = (lh, la, score_matrix(lh, la, RHO))

    fa, fd = st.form
    lh = st.g_home * (_g(fa, ih) / st.g_home) ** 0.9 * (_g(fd, ia) / st.g_home) ** 0.9
    la = st.g_away * (_g(fa, ia) / st.g_away) ** 0.9 * (_g(fd, ih) / st.g_away) ** 0.9
    lh, la = min(max(lh, 0.2), 4.5), min(max(la, 0.2), 4.5)
    out["form"] = (lh, la, score_matrix(lh, la, RHO))

    xa, xd = st.xg
    lh = min(max(0.5 * (_g(xa, ih) + _g(xd, ia)) * 1.07, 0.25), 4.2)
    la = min(max(0.5 * (_g(xa, ia) + _g(xd, ih)) * 0.95, 0.25), 4.2)
    out["xg"] = (lh, la, score_matrix(lh, la, RHO))

    mh, ma, _ = out["dc_mid"]
    out["negbin"] = (mh, ma, nb_matrix(mh, ma, 7.0))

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

    # auxiliary rates (corners / cards)
    if st.corners is not None:
        c = st.corners
        ch = min(max(c["gh"] * (_g(c["ha"], ih) / c["gh"]) ** 0.9 * (_g(c["ad"], ia) / c["gh"]) ** 0.9, 0.5), 12.0)
        ca = min(max(c["ga"] * (_g(c["aa"], ia) / c["ga"]) ** 0.9 * (_g(c["hd"], ih) / c["ga"]) ** 0.9, 0.5), 12.0)
        ex["corners"] = (ch, ca, c["gh"], c["ga"])
    else:
        ex["corners"] = None
    if st.cards is not None:
        y = st.cards
        yh = min(max(y["gh"] * (_g(y["ha"], ih) / y["gh"]) ** 0.9 * (_g(y["ad"], ia) / y["gh"]) ** 0.9, 0.2), 6.0)
        ya = min(max(y["ga"] * (_g(y["aa"], ia) / y["ga"]) ** 0.9 * (_g(y["hd"], ih) / y["ga"]) ** 0.9, 0.2), 6.0)
        ex["cards"] = (yh, ya, y["gh"], y["ga"])
    else:
        ex["cards"] = None

    # half-time lambdas
    hsh = 0.5 * (_g(st.ht_scored, ih) + _g(st.ht_conceded, ia))
    ash = 0.5 * (_g(st.ht_scored, ia) + _g(st.ht_conceded, ih))
    hsh = min(max(hsh, 0.30), 0.60)
    ash = min(max(ash, 0.30), 0.60)
    ex["ht_shares"] = (hsh, ash)
    return out, ex


def half_matrices(st, M, ex):
    lh, la = expected_goals(M)
    hs, as_ = ex["ht_shares"]
    lh1, la1 = lh * hs, la * as_
    hM = score_matrix(lh1, la1)
    sM = score_matrix(max(lh - lh1, 0.08), max(la - la1, 0.08))
    return hM, sM, (lh1, la1)


def aux_market_probs(ex):
    """Corner / yellow-card over probabilities for selected lines."""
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
        # baseline dist from league averages
        bdist = conv_total(mix_vec(v[2], r), mix_vec(v[3], r))
        for line in lines:
            over = p_over_dist(bdist, line)
            sk = f"{name}_{str(line).replace('.', '')}"
            out["base_" + sk + "_over"] = over
            out["base_" + sk + "_under"] = 1.0 - over
    return out


def candidate_probs(M, hM, sM, ex, calibrated_1x2=None):
    """Flatten all candidate selections -> list of (key, market, side, p, base)."""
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

    # halves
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
    if market in ("th05", "th15", "ta05", "ta15"):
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
        if m["hc"] is None or m["ac"] is None:
            return None
        line = _line_of(market)
        tot = m["hc"] + m["ac"]
        return (tot > line) if side == "over" else (tot < line)
    if market.startswith("yc_ou"):
        if m["hy"] is None or m["ay"] is None:
            return None
        line = _line_of(market)
        tot = m["hy"] + m["ay"]
        return (tot > line) if side == "over" else (tot < line)
    return None


# ---------------------------------------------------------------- league container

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

    def rebuild_slices(self):
        pass


def extend_ex_for_baseline(st, ex, M_ens, lam_h, lam_a, lg_share):
    """Add baseline-derived helpers + half baselines needed by candidate_probs."""
    ex["lg_ht_share"] = getattr(st, "lg_ht_share", 0.45)
    bm = ex["baseline_matrix"]
    ex["base_ht_matrix"] = score_matrix(st.g_home * ex["lg_ht_share"], st.g_away * ex["lg_ht_share"])
    ex["base_sh_matrix"] = score_matrix(st.g_home * (1 - ex["lg_ht_share"]), st.g_away * (1 - ex["lg_ht_share"]))
    return ex


# ---------------------------------------------------------------- backtest

def run_backtest(league_data, all_matches):
    log("preparing Elo sequence...")
    elo_pre, final_elo = compute_elo_sequence(all_matches)
    for m, e in zip(all_matches, elo_pre):
        m["elo"] = e

    weights = np.full(NM, 1.0 / NM)
    ema = np.full(NM, 1.0)
    T = 1.0
    eta, dec, burn = 16.0, 0.997, 120

    model_stat = [{"ll": 0.0, "n": 0, "hit": 0} for _ in range(NM)]
    cand_rows = []  # (p, hit, market)
    agg = {"n": 0, "acc": 0, "ll": 0.0, "brier": 0.0, "ou_acc": 0, "ou_n": 0, "btts_acc": 0, "btts_n": 0,
           "mk_ll": 0.0, "mk_n": 0, "mk_acc": 0, "ou_ll": 0.0}
    by_league = {lg: {"n": 0, "acc": 0, "ll": 0.0, "brier": 0.0} for lg in LG_CODES}
    by_season = {s: {"n": 0, "acc": 0, "ll": 0.0, "brier": 0.0} for s in BACKTEST_SEASONS}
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
        idx = [i for i, m in enumerate(D.m) if m["season"] in BACKTEST_SEASONS]
        dates = sorted({D.date[i] for i in idx})
        league_dates[lg] = (idx, dates)

    t0 = time.time()
    # iterate globally by (date, league)
    all_dates = sorted({d for lg in LG_CODES for d in league_dates[lg][1]})
    lg_objs = {lg["code"]: lg for lg in LEAGUES}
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
                if m["season"] not in BACKTEST_SEASONS:
                    continue
                models, ex = predict_models(st, m["home"], m["away"], elo_h=m["elo"][0], elo_a=m["elo"][1])
                mats = [models[mid][2] for mid in MODEL_IDS]
                ens = np.zeros((GRID, GRID))
                for w, M in zip(weights, mats):
                    ens += w * M
                ph, pd_, pa = mkt_1x2(ens)
                raw = np.array([ph, pd_, pa])
                # temperature calibration for 1X2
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
                for coll, key in [(agg, None), (by_league[lg], None), (by_season[m["season"]], None)]:
                    if coll is agg:
                        continue
                    coll["n"] += 1; coll["acc"] += hit; coll["ll"] += ll; coll["brier"] += brier
                bucket["n"] += 1; bucket["ll"] += ll; bucket["hit"] += hit
                tb = min(9, max(0, int((pick_p - 0.3) / 0.05)))
                bins_top[tb]["n"] += 1; bins_top[tb]["sp"] += pick_p; bins_top[tb]["hit"] += hit

                # model losses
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

                # temperature gradient step
                logp = np.log(np.clip(raw, 1e-9, 1))
                q = np.exp(T * logp); q = q / q.sum()
                grad_T = -logp[y] + float((q * logp).sum())
                T = float(min(max(T - 0.0015 * grad_T, 0.65), 1.6))

                # market benchmark (closing average odds)
                if m["odds"][0] is not None:
                    imp = np.array([1.0 / o for o in m["odds"]])
                    imp = imp / imp.sum()
                    mll = -math.log(max(imp[y], 1e-9))
                    agg["mk_ll"] += mll; agg["mk_n"] += 1
                    agg["mk_acc"] += int(int(np.argmax(imp)) == y)
                    bucket["mk_ll"] += mll; bucket["mk_n"] += 1

                # over 2.5 / btts pick accuracy
                cdict = {c[0]: c for c in cands}
                if float(ens[1:, 1:].sum()) >= 0.5:
                    agg["btts_n"] += 1; agg["btts_acc"] += btts
                else:
                    agg["btts_n"] += 1; agg["btts_acc"] += 1 - btts
                over_p = cdict["ou25:over"][3]
                agg["ou_n"] += 1; agg["ou_acc"] += int((over_p >= 0.5) == bool(tot_over))

                # candidate-level stats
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
                    # value vs closing odds (singles with real prices)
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

                if bucket["n"] >= 150:
                    series.append({"n": agg["n"], "ll": r4(bucket["ll"] / bucket["n"]),
                                   "mk": r4(bucket["mk_ll"] / bucket["mk_n"]) if bucket["mk_n"] else None,
                                   "acc": r4(bucket["hit"] / bucket["n"])})
                    bucket = {"n": 0, "ll": 0.0, "mk_ll": 0.0, "mk_n": 0, "acc": 0, "hit": 0}
                if agg["n"] % 300 == 0:
                    snaps.append({"n": agg["n"], "T": r4(T), "w": [r4(x) for x in weights],
                                  "acc": r4(agg["acc"] / agg["n"])})
        if di % 20 == 0:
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
            "matches": n, "seasons": BACKTEST_SEASONS, "leagues": len(LG_CODES),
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
    }, {"weights": weights, "T": T, "final_elo": final_elo}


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


# ---------------------------------------------------------------- fixtures

def build_fixtures(league_data, weights, T, final_elo, league_meta):
    fixtures = []
    for lg in LEAGUES:
        code = lg["code"]
        D = league_data[code]
        fx = league_meta[code]
        if not fx:
            continue
        st = build_state(D, len(D.m), SNAPSHOT_ORD)
        for f in fx:
            h, a = f["h"], f["a"]
            if h not in D.idx or a not in D.idx:
                continue
            models, ex = predict_models(st, h, a, elo_h=final_elo.get(h, 1500.0), elo_a=final_elo.get(a, 1500.0))
            mats = [models[mid][2] for mid in MODEL_IDS]
            ens = np.zeros((GRID, GRID))
            for w, M in zip(weights, mats):
                ens += w * M
            ph, pd_, pa = mkt_1x2(ens)
            raw = np.array([ph, pd_, pa])
            cal = np.power(raw, T); cal = cal / cal.sum()
            lam_h, lam_a = expected_goals(ens)
            hM, sM, (lh1, la1) = half_matrices(st, ens, ex)
            cn = ex["corners"]; yc = ex["cards"]
            md = []
            for Mx in mats:
                x, y, z = mkt_1x2(Mx)
                md.append([r4(x), r4(y), r4(z)])
            fid = f"{code.lower()}-{f['d'].replace('-', '')}-{slug(h)[:14]}-{slug(a)[:14]}"
            fixtures.append({
                "id": fid, "d": f["d"], "t": f["t"], "tz": f.get("tz", "local"), "src": f["src"],
                "lg": code, "r": f["r"], "h": h, "a": a,
                "p": [r4(cal[0]), r4(cal[1]), r4(cal[2])],
                "lam": [r4(lam_h), r4(lam_a)],
                "ht": [r4(lh1), r4(la1)],
                "cn": [r4(cn[0]), r4(cn[1])] if cn else None,
                "yc": [r4(yc[0]), r4(yc[1])] if yc else None,
                "md": md,
            })
    fixtures.sort(key=lambda x: (x["d"], x["t"], x["lg"], x["h"]))
    return fixtures


# ---------------------------------------------------------------- main

def main():
    t0 = time.time()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    matches = load_football_data()
    raw_fixtures = load_openfootball()
    tsdb = load_tsdb()
    raw_fixtures = merge_tsdb(raw_fixtures, tsdb)
    raw_fixtures = [f for f in raw_fixtures if f["d"] >= SNAPSHOT_DATE]

    league_data = {lg: LgData(lg, [m for m in matches if m["lg"] == lg]) for lg in LG_CODES}
    team_stats = build_team_stats(league_data)

    bt, final = run_backtest(league_data, matches)
    weights, T, final_elo = final["weights"], final["T"], final["final_elo"]

    fx_by_lg = {lg: [f for f in raw_fixtures if f["lg"] == lg] for lg in LG_CODES}
    fixtures = build_fixtures(league_data, weights, T, final_elo, fx_by_lg)

    # league metadata + baselines (for client-side markets)
    league_meta_out = []
    for lg in LEAGUES:
        code = lg["code"]
        D = league_data[code]
        st = build_state(D, len(D.m), SNAPSHOT_ORD)
        league_meta_out.append({
            "code": code, "name_en": lg["name_en"], "name_fr": lg["name_fr"],
            "country_en": lg["country_en"], "country_fr": lg["country_fr"],
            "teams": len(team_stats[code]), "upcoming": len(fx_by_lg[code]),
            "bl": [r4(st.g_home), r4(st.g_away)],
            "cnb": [r4(st.corners["gh"]), r4(st.corners["ga"])] if st.corners else None,
            "ycb": [r4(st.cards["gh"]), r4(st.cards["ga"])] if st.cards else None,
            "hts": r4(st.lg_ht_share),
        })

    # sources meta
    source_counts = {}
    for s in SEASONS:
        for lg in LG_CODES:
            p = FD_DIR / f"{s}_{lg}.csv"
            source_counts[p.name] = p.stat().st_size if p.exists() else 0
    sources = [
        {"name": "football-data.co.uk", "url": "https://www.football-data.co.uk/englandm.php",
         "detail_en": f"Results, half-time scores, corners, cards, xG and closing odds for {len(SEASONS)} seasons × {len(LG_CODES)} leagues.",
         "detail_fr": f"Résultats, scores à la mi-temps, corners, cartons, xG et cotes de clôture pour {len(SEASONS)} saisons × {len(LG_CODES)} ligues.",
         "count": len(matches)},
        {"name": "openfootball/football.json", "url": "https://github.com/openfootball/football.json",
         "detail_en": f"2026/27 fixture calendar for {len(LG_CODES)} leagues ({len(fixtures)} upcoming fixtures retained).",
         "detail_fr": f"Calendrier 2026/27 pour {len(LG_CODES)} ligues ({len(fixtures)} rencontres à venir retenues).",
         "count": len(fixtures)},
        {"name": "TheSportsDB", "url": "https://www.thesportsdb.com/free_sports_api",
         "detail_en": "Kickoff date/time verification for rounds where the free feed returned data.",
         "detail_fr": "Vérification des dates et heures de coup d'envoi pour les journées disponibles via l'API gratuite.",
         "count": sum(1 for f in fixtures if f["src"] == "thesportsdb")},
    ]

    core = {
        "meta": {
            "generated_at": SNAPSHOT_DT.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "snapshot_date": SNAPSHOT_DATE,
            "seasons": SEASONS,
            "backtest_seasons": BACKTEST_SEASONS,
            "current_season": CURRENT_SEASON,
            "leagues": LG_CODES,
            "models": NM,
            "fixture_count": len(fixtures),
            "team_count": sum(len(v) for v in team_stats.values()),
            "rl": "This site is free, has no bookmaker links, and records its mistakes. It cannot guarantee outcomes.",
            "sources": sources,
        },
        "leagues": league_meta_out,
        "teams": team_stats,
        "fixtures": fixtures,
        "models": MODELS,
        "backtest": bt,
    }
    payload = json.dumps(core, ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    core["meta"]["data_sha256"] = digest
    final_payload = json.dumps(core, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(final_payload, encoding="utf-8")
    # small human readable meta file with hash
    (OUT.parent / "omega.meta.json").write_text(json.dumps({
        "generated_at": core["meta"]["generated_at"], "data_sha256": digest, "bytes": len(final_payload),
        "fixtures": len(fixtures), "models": NM, "backtest_matches": bt["summary"]["matches"],
    }, indent=2), encoding="utf-8")
    log(f"wrote {OUT} · {len(final_payload)/1024:.0f} KB · {len(fixtures)} fixtures · hash {digest[:12]}")
    log(f"backtest summary: {json.dumps(bt['summary'])}")
    log(f"rules: {json.dumps(bt['rules'])}")
    log(f"total time {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
