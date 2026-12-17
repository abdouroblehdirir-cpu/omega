#!/usr/bin/env python3
"""
OMEGA — Football Intelligence data pipeline (v2).

Fetches real public data, fits a self-calibrating quantitative model ensemble,
runs a walk-forward backtest, and writes:
  public/data/omega.json     core: meta, leagues, teams, models, backtest, matchday (live + daily ledger), news
  public/data/fixtures.json  upcoming fixtures with predictions (all competitions in the daily feed)
  public/data/omega.meta.json small status file used by the browser for auto-refresh

Sources (all free, no API key):
  - football-data.co.uk  (main 22 divisions + 16 extra countries; results, HT scores, shots, corners, cards, xG, closing odds)
  - openfootball/football.json on GitHub  (2026/27 fixture calendar for 8 leagues)
  - LiveScore public JSON feed  (all soccer matches per day worldwide: kickoff, live minute, score, half-time score)
  - RSS news feeds: BBC Sport, Sky Sports, The Guardian, 90min

No LLM API is called. Every number is computed from fetched data or is an explicit model estimate.
"""
import bisect
import csv
import difflib
import hashlib
import html
import json
import math
import re
import sys
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT_DIR = ROOT / "public" / "data"
OUT = OUT_DIR / "omega.json"
OUT_FX = OUT_DIR / "fixtures.json"
FD_DIR = RAW / "football-data"
OF_DIR = RAW / "openfootball"
LS_DIR = RAW / "livescore"

REFRESH = "--refresh" in sys.argv
SNAPSHOT_DT = datetime.now(timezone.utc)
SNAPSHOT_DATE = SNAPSHOT_DT.strftime("%Y-%m-%d")
SNAPSHOT_ORD = SNAPSHOT_DT.date().toordinal()
RHO = -0.06

MAIN_SEASONS = ["2324", "2425", "2526", "2627"]
MAIN_SEASON_NORM = {"2324": "2023", "2425": "2024", "2526": "2025", "2627": "2026"}
CURRENT_SEASON = "2026"
BACKTEST_CORE = ["2025", "2026"]
BACKTEST_EXTRA = ["2026"]
LIVE_DAYS_BACK = 2      # daily ledger: today-2, today-1
LIVE_DAYS_AHEAD = 6     # fixtures from LiveScore: today .. today+6

LEAGUES = [
    # ----- football-data.co.uk main files (mmz4281) -----
    {"code": "E0", "kind": "main", "of": "en.1", "name_en": "Premier League", "name_fr": "Premier League", "country_en": "England", "country_fr": "Angleterre"},
    {"code": "E1", "kind": "main", "name_en": "Championship", "name_fr": "Championship (D2)", "country_en": "England", "country_fr": "Angleterre"},
    {"code": "E2", "kind": "main", "name_en": "League One", "name_fr": "League One (D3)", "country_en": "England", "country_fr": "Angleterre"},
    {"code": "E3", "kind": "main", "name_en": "League Two", "name_fr": "League Two (D4)", "country_en": "England", "country_fr": "Angleterre"},
    {"code": "EC", "kind": "main", "name_en": "National League", "name_fr": "National League (D5)", "country_en": "England", "country_fr": "Angleterre"},
    {"code": "SC0", "kind": "main", "name_en": "Scottish Premiership", "name_fr": "Premiership écossais", "country_en": "Scotland", "country_fr": "Écosse"},
    {"code": "SC1", "kind": "main", "name_en": "Scottish Championship", "name_fr": "Championship écossais", "country_en": "Scotland", "country_fr": "Écosse"},
    {"code": "SC2", "kind": "main", "name_en": "Scottish League One", "name_fr": "League One écossais", "country_en": "Scotland", "country_fr": "Écosse"},
    {"code": "SC3", "kind": "main", "name_en": "Scottish League Two", "name_fr": "League Two écossais", "country_en": "Scotland", "country_fr": "Écosse"},
    {"code": "SP1", "kind": "main", "of": "es.1", "name_en": "La Liga", "name_fr": "Liga", "country_en": "Spain", "country_fr": "Espagne"},
    {"code": "SP2", "kind": "main", "name_en": "Segunda División", "name_fr": "Segunda División", "country_en": "Spain", "country_fr": "Espagne"},
    {"code": "I1", "kind": "main", "of": "it.1", "name_en": "Serie A", "name_fr": "Serie A", "country_en": "Italy", "country_fr": "Italie"},
    {"code": "I2", "kind": "main", "name_en": "Serie B", "name_fr": "Serie B", "country_en": "Italy", "country_fr": "Italie"},
    {"code": "D1", "kind": "main", "of": "de.1", "name_en": "Bundesliga", "name_fr": "Bundesliga", "country_en": "Germany", "country_fr": "Allemagne"},
    {"code": "D2", "kind": "main", "name_en": "2. Bundesliga", "name_fr": "2. Bundesliga", "country_en": "Germany", "country_fr": "Allemagne"},
    {"code": "F1", "kind": "main", "of": "fr.1", "name_en": "Ligue 1", "name_fr": "Ligue 1", "country_en": "France", "country_fr": "France"},
    {"code": "F2", "kind": "main", "name_en": "Ligue 2", "name_fr": "Ligue 2", "country_en": "France", "country_fr": "France"},
    {"code": "N1", "kind": "main", "of": "nl.1", "name_en": "Eredivisie", "name_fr": "Eredivisie", "country_en": "Netherlands", "country_fr": "Pays-Bas"},
    {"code": "B1", "kind": "main", "name_en": "Belgian Pro League", "name_fr": "Pro League belge", "country_en": "Belgium", "country_fr": "Belgique"},
    {"code": "P1", "kind": "main", "of": "pt.1", "name_en": "Primeira Liga", "name_fr": "Liga Portugal", "country_en": "Portugal", "country_fr": "Portugal"},
    {"code": "T1", "kind": "main", "name_en": "Süper Lig", "name_fr": "Süper Lig", "country_en": "Türkiye", "country_fr": "Turquie"},
    {"code": "G1", "kind": "main", "name_en": "Super League Greece", "name_fr": "Super League grecque", "country_en": "Greece", "country_fr": "Grèce"},
    # ----- football-data.co.uk new-league files -----
    {"code": "ARG", "kind": "new", "name_en": "Liga Profesional", "name_fr": "Liga Profesional", "country_en": "Argentina", "country_fr": "Argentine"},
    {"code": "AUT", "kind": "new", "name_en": "Austrian Bundesliga", "name_fr": "Bundesliga autrichienne", "country_en": "Austria", "country_fr": "Autriche"},
    {"code": "BRA", "kind": "new", "name_en": "Brasileirão Série A", "name_fr": "Brasileirão Série A", "country_en": "Brazil", "country_fr": "Brésil"},
    {"code": "CHN", "kind": "new", "name_en": "Chinese Super League", "name_fr": "Super League chinoise", "country_en": "China", "country_fr": "Chine"},
    {"code": "DNK", "kind": "new", "name_en": "Danish Superliga", "name_fr": "Superliga danoise", "country_en": "Denmark", "country_fr": "Danemark"},
    {"code": "FIN", "kind": "new", "name_en": "Veikkausliiga", "name_fr": "Veikkausliiga", "country_en": "Finland", "country_fr": "Finlande"},
    {"code": "IRL", "kind": "new", "name_en": "League of Ireland Premier Division", "name_fr": "Premier Division irlandaise", "country_en": "Ireland", "country_fr": "Irlande"},
    {"code": "JPN", "kind": "new", "name_en": "J1 League", "name_fr": "J1 League", "country_en": "Japan", "country_fr": "Japon"},
    {"code": "MEX", "kind": "new", "name_en": "Liga MX", "name_fr": "Liga MX", "country_en": "Mexico", "country_fr": "Mexique"},
    {"code": "NOR", "kind": "new", "name_en": "Eliteserien", "name_fr": "Eliteserien", "country_en": "Norway", "country_fr": "Norvège"},
    {"code": "POL", "kind": "new", "name_en": "Ekstraklasa", "name_fr": "Ekstraklasa", "country_en": "Poland", "country_fr": "Pologne"},
    {"code": "ROU", "kind": "new", "name_en": "SuperLiga", "name_fr": "SuperLiga", "country_en": "Romania", "country_fr": "Roumanie"},
    {"code": "RUS", "kind": "new", "name_en": "Russian Premier League", "name_fr": "Premier League russe", "country_en": "Russia", "country_fr": "Russie"},
    {"code": "SWE", "kind": "new", "name_en": "Allsvenskan", "name_fr": "Allsvenskan", "country_en": "Sweden", "country_fr": "Suède"},
    {"code": "SWZ", "kind": "new", "name_en": "Swiss Super League", "name_fr": "Super League suisse", "country_en": "Switzerland", "country_fr": "Suisse"},
    {"code": "USA", "kind": "new", "name_en": "Major League Soccer", "name_fr": "Major League Soccer", "country_en": "United States", "country_fr": "États-Unis"},
]
LG_CODES = [l["code"] for l in LEAGUES]
LEAGUE_BY_CODE = {l["code"]: l for l in LEAGUES}
CORE_CODES = {l["code"] for l in LEAGUES if l["kind"] == "main" and "of" in l}

# openfootball club name -> football-data club name (8 leagues with an openfootball calendar)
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
    {"id": "dc_vlong", "family": "dixon_coles", "name_en": "Dixon-Coles Poisson · 800d memory", "name_fr": "Poisson Dixon-Coles · mémoire 800 j",
     "desc_en": "Very long 800-day half-life: a stable structural prior that changes slowly.", "desc_fr": "Demi-vie très longue de 800 jours : un a priori structurel stable qui évolue lentement."},
    {"id": "dc_reg", "family": "dixon_coles", "name_en": "Dixon-Coles · regularised", "name_fr": "Dixon-Coles · régularisé",
     "desc_en": "150-day fit with heavy ridge shrinkage (4.0) so small samples stay close to the league mean.", "desc_fr": "Ajustement 150 jours avec forte régularisation (4,0) pour que les petits échantillons restent proches de la moyenne."},
    {"id": "dc_reg_long", "family": "dixon_coles", "name_en": "Dixon-Coles · regularised long memory", "name_fr": "Dixon-Coles · régularisé longue mémoire",
     "desc_en": "480-day fit with ridge shrinkage (4.0): a stable regularised profile that blends long memory with strong shrinkage.", "desc_fr": "Ajustement 480 jours avec régularisation (4,0) : un profil stable qui combine longue mémoire et forte régularisation."},
    {"id": "dc_reg_strong", "family": "dixon_coles", "name_en": "Dixon-Coles · heavy shrinkage", "name_fr": "Dixon-Coles · régularisation forte",
     "desc_en": "150-day fit with very heavy ridge shrinkage (9.0): close to the league-average prior, which helps teams with few matches.", "desc_fr": "Ajustement 150 jours avec régularisation très forte (9,0) : proche de la moyenne de ligue, utile pour les équipes avec peu de matchs."},
    {"id": "dc_reg_strong_long", "family": "dixon_coles", "name_en": "Dixon-Coles · heavy shrinkage, long memory", "name_fr": "Dixon-Coles · régularisation forte, longue mémoire",
     "desc_en": "480-day fit with heavy ridge shrinkage (9.0): a slow, strongly shrunk profile that is hard to overfit.", "desc_fr": "Ajustement 480 jours avec régularisation forte (9,0) : un profil lent et fortement ramené vers la moyenne, difficile à surajuster."},
    {"id": "dc_reg_ultra", "family": "dixon_coles", "name_en": "Dixon-Coles · ultra shrinkage", "name_fr": "Dixon-Coles · régularisation extrême",
     "desc_en": "150-day fit with ultra-heavy ridge shrinkage (16.0): almost a league-average prior, a safe anchor for the ensemble.", "desc_fr": "Ajustement 150 jours avec régularisation extrême (16,0) : presque la moyenne de ligue, un ancrage sûr pour l'ensemble."},
    {"id": "venue", "family": "venue_split", "name_en": "Home / away split Poisson", "name_fr": "Poisson domicile / extérieur",
     "desc_en": "Separate home and away scoring and conceding rates, shrunk toward league averages.", "desc_fr": "Taux de buts marqués et encaissés séparés à domicile et à l'extérieur, ramenés vers la moyenne."},
    {"id": "elo", "family": "rating", "name_en": "Elo goal-margin rating", "name_fr": "Elo avec marge de buts",
     "desc_en": "Sequential Elo ratings (home advantage 65, K=22, margin multiplier) mapped to scoring rates.", "desc_fr": "Notes Elo séquentielles (avantage terrain 65, K=22, multiplicateur de marge) converties en taux de buts."},
    {"id": "elo_plain", "family": "rating", "name_en": "Elo results-only rating", "name_fr": "Elo résultats seuls",
     "desc_en": "Plain Elo on win/draw/loss only (K=20, home advantage 60), without score-margin inflation.", "desc_fr": "Elo simple sur victoire/nul/défaite (K=20, avantage terrain 60), sans amplification par la marge."},
    {"id": "form", "family": "form", "name_en": "Momentum form model", "name_fr": "Modèle de dynamique",
     "desc_en": "Short 45-day half-life on goals scored and conceded per team.", "desc_fr": "Demi-vie courte de 45 jours sur les buts marqués et encaissés par équipe."},
    {"id": "xg", "family": "expected_goals", "name_en": "Expected goals (xG / SoT)", "name_fr": "Buts attendus (xG / tirs cadrés)",
     "desc_en": "Rolling xG created and conceded; shots-on-target proxy (0.33 × SoT) for seasons without xG, 90-day memory.", "desc_fr": "xG créés et concédés glissants ; approximation par tirs cadrés (0,33 × TC) sans xG, mémoire 90 jours."},
    {"id": "xg_long", "family": "expected_goals", "name_en": "Expected goals · 300d memory", "name_fr": "Buts attendus · mémoire 300 j",
     "desc_en": "Slower xG profile with a 300-day half-life and stronger shrinkage for stability.", "desc_fr": "Profil xG plus lent (demi-vie 300 jours) et régularisation renforcée pour la stabilité."},
    {"id": "xg_venue", "family": "expected_goals", "name_en": "Expected goals · home / away split", "name_fr": "Buts attendus · domicile / extérieur",
     "desc_en": "Home and away xG created / conceded splits, shrunk toward league averages (90-day memory).", "desc_fr": "xG créés / concédés séparés domicile et extérieur, ramenés vers la moyenne de ligue (mémoire 90 jours)."},
    {"id": "negbin", "family": "overdispersion", "name_en": "Negative-binomial overdispersion", "name_fr": "Surdispersion binomiale négative",
     "desc_en": "Dixon-Coles means with a negative-binomial score distribution (r = 7) to price fat tails.", "desc_fr": "Moyennes Dixon-Coles avec loi binomiale négative (r = 7) pour capter les queues épaisses."},
    {"id": "negbin_tail", "family": "overdispersion", "name_en": "Heavy-tail negative binomial (r = 4)", "name_fr": "Binomiale négative queue lourde (r = 4)",
     "desc_en": "Long-memory means with stronger overdispersion (r = 4): more probability on high-scoring games.", "desc_fr": "Moyennes longue mémoire avec surdispersion renforcée (r = 4) : plus de probabilité aux matchs à buts."},
    {"id": "baseline", "family": "prior", "name_en": "League baseline prior", "name_fr": "A priori moyenne de ligue",
     "desc_en": "League average home and away scoring only. The reference used to measure edge.", "desc_fr": "Moyennes de buts domicile/extérieur de la ligue uniquement. Référence pour mesurer l'écart."},
    {"id": "davidson", "family": "pairwise", "name_en": "Bradley-Terry-Davidson", "name_fr": "Bradley-Terry-Davidson",
     "desc_en": "Pairwise strength model with an explicit draw parameter, mapped onto a score matrix.", "desc_fr": "Modèle de force par paires avec paramètre de nul explicite, projeté sur une matrice de scores."},
]
MODEL_IDS = [m["id"] for m in MODELS]
NM = len(MODELS)

NEWS_FEEDS = [
    ("bbc", "BBC Sport", "https://feeds.bbci.co.uk/sport/football/rss.xml"),
    ("sky", "Sky Sports", "https://www.skysports.com/rss/11095"),
    ("guardian", "The Guardian", "https://www.theguardian.com/football/rss"),
    ("ninety", "90min", "https://www.90min.com/posts.rss"),
]


def log(msg):
    print(f"[omega] {msg}", flush=True)


def fetch(url, dest: Path, refresh=False, tries=3, headers=None, timeout=40):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 200 and not refresh:
        return True
    hdr = {"User-Agent": "Mozilla/5.0 (compatible; OMEGA-data-pipeline/2.0)"}
    if headers:
        hdr.update(headers)
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=hdr)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            if len(data) > 100:
                dest.write_bytes(data)
                return True
        except Exception as e:
            log(f"fetch failed ({i+1}/{tries}) {url}: {e}")
            time.sleep(1.5 * (i + 1))
    return False


def fetch_bytes(url, tries=2, headers=None, timeout=30):
    hdr = {"User-Agent": "Mozilla/5.0 (compatible; OMEGA-data-pipeline/2.0)"}
    if headers:
        hdr.update(headers)
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=hdr)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:
            log(f"fetch failed ({i+1}/{tries}) {url}: {e}")
            time.sleep(1.2 * (i + 1))
    return None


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


def r3(x):
    return round(float(x), 3)


# ---------------------------------------------------------------- load football-data

def load_football_data():
    all_matches = []
    for lg in LEAGUES:
        code = lg["code"]
        if lg["kind"] == "main":
            for season in MAIN_SEASONS:
                url = f"https://football-data.co.uk/mmz4281/{season}/{code}.csv"
                dest = FD_DIR / f"{season}_{code}.csv"
                # always refresh the current season; older seasons are cached
                must = REFRESH and season == "2627"
                if must or not dest.exists() or dest.stat().st_size < 2000:
                    if not fetch(url, dest, refresh=True):
                        if not dest.exists():
                            log(f"skip {code} {season}: download failed")
                            continue
                with open(dest, encoding="utf-8-sig", newline="") as fh:
                    rows = list(csv.DictReader(fh))
                snorm = MAIN_SEASON_NORM[season]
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
                        "season": snorm, "lg": code, "date": d.isoformat(), "ord": d.toordinal(),
                        "home": h, "away": a, "hg": int(hg), "ag": int(ag),
                        "hthg": None if hthg is None else int(hthg), "htag": None if htag is None else int(htag),
                        "hc": fnum(r.get("HC")), "ac": fnum(r.get("AC")),
                        "hy": fnum(r.get("HY")), "ay": fnum(r.get("AY")),
                        "hxg": hx, "axg": ax, "xg_real": hxg is not None,
                        "odds": odds, "over25": over25, "under25": under25,
                    })
        else:
            url = f"https://www.football-data.co.uk/new/{code}.csv"
            dest = FD_DIR / f"new_{code}.csv"
            if REFRESH or not dest.exists() or dest.stat().st_size < 5000:
                if not fetch(url, dest, refresh=True):
                    if not dest.exists():
                        log(f"skip {code}: download failed")
                        continue
            with open(dest, encoding="utf-8-sig", newline="") as fh:
                rows = list(csv.DictReader(fh))
            for r in rows:
                hg, ag = fnum(r.get("HG")), fnum(r.get("AG"))
                if hg is None or ag is None or not r.get("Date") or not r.get("Home"):
                    continue
                season_raw = (r.get("Season") or "").strip()
                sy = season_raw[:4]
                if not sy.isdigit() or int(sy) < 2023:
                    continue
                try:
                    d = parse_date(r["Date"])
                except Exception:
                    continue
                h, a = r["Home"].strip(), r["Away"].strip()
                if not h or not a:
                    continue
                odds = [fnum(r.get("AvgCH")), fnum(r.get("AvgCD")), fnum(r.get("AvgCA"))]
                if any(o is None or o <= 1.0 for o in odds):
                    odds = [fnum(r.get("B365CH")), fnum(r.get("B365CD")), fnum(r.get("B365CA"))]
                if any(o is None or o <= 1.0 for o in odds):
                    odds = [fnum(r.get("PSCH")), fnum(r.get("PSCD")), fnum(r.get("PSCA"))]
                if any(o is None or o <= 1.0 for o in odds):
                    odds = [None, None, None]
                all_matches.append({
                    "season": sy, "lg": code, "date": d.isoformat(), "ord": d.toordinal(),
                    "home": h, "away": a, "hg": int(hg), "ag": int(ag),
                    "hthg": None, "htag": None,
                    "hc": None, "ac": None, "hy": None, "ay": None,
                    "hxg": hg, "axg": ag, "xg_real": False,
                    "odds": odds, "over25": None, "under25": None,
                })
    all_matches.sort(key=lambda m: (m["ord"], m["lg"], m["home"]))
    by_lg = {}
    for m in all_matches:
        by_lg[m["lg"]] = by_lg.get(m["lg"], 0) + 1
    log(f"football-data: {len(all_matches)} matches across {len(by_lg)} competitions, {len(set(m['date'][:4] for m in all_matches))} years")
    return all_matches
