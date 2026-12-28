"""OMEGA configuration: competitions, sources, model and calibration settings."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
CACHE_DIR = ROOT / ".cache"

SITE_URL = "https://abdouroblehdirir-cpu.github.io/omega"
REPO = "abdouroblehdirir-cpu/omega"

# ---------------------------------------------------------------- history ----
# football-data.co.uk season codes (2013-14 .. 2026-27)
SEASONS = [
    "1314", "1415", "1516", "1617", "1718", "1819", "1920",
    "2021", "2122", "2223", "2324", "2425", "2526", "2627",
]
CURRENT_SEASON = "2627"

# Main football-data.co.uk divisions: code -> (EN name, FR name, country EN, country FR)
MAIN_LEAGUES = {
    "E0": ("Premier League", "Premier League", "England", "Angleterre"),
    "E1": ("Championship", "Championship", "England", "Angleterre"),
    "E2": ("League One", "League One", "England", "Angleterre"),
    "E3": ("League Two", "League Two", "England", "Angleterre"),
    "EC": ("National League", "National League", "England", "Angleterre"),
    "SC0": ("Scottish Premiership", "Premiership écossais", "Scotland", "Écosse"),
    "SC1": ("Scottish Championship", "Championship écossais", "Scotland", "Écosse"),
    "SC2": ("Scottish League One", "League One écossais", "Scotland", "Écosse"),
    "SC3": ("Scottish League Two", "League Two écossais", "Scotland", "Écosse"),
    "D1": ("Bundesliga", "Bundesliga", "Germany", "Allemagne"),
    "D2": ("2. Bundesliga", "2. Bundesliga", "Germany", "Allemagne"),
    "I1": ("Serie A", "Serie A", "Italy", "Italie"),
    "I2": ("Serie B", "Serie B", "Italy", "Italie"),
    "N1": ("Eredivisie", "Eredivisie", "Netherlands", "Pays-Bas"),
    "B1": ("Belgian Pro League", "Pro League belge", "Belgium", "Belgique"),
    "P1": ("Primeira Liga", "Liga Portugal", "Portugal", "Portugal"),
    "T1": ("Süper Lig", "Süper Lig", "Türkiye", "Turquie"),
    "G1": ("Greek Super League", "Super League grecque", "Greece", "Grèce"),
    "SP1": ("LaLiga", "Liga espagnole", "Spain", "Espagne"),
    "SP2": ("Segunda División", "Segunda División", "Spain", "Espagne"),
    "F1": ("Ligue 1", "Ligue 1", "France", "France"),
    "F2": ("Ligue 2", "Ligue 2", "France", "France"),
}

# Extra football-data.co.uk country files (all seasons in one file)
EXTRA_COUNTRIES = {
    "ARG": ("Argentina", "Argentine"),
    "AUT": ("Austria", "Autriche"),
    "BRA": ("Brazil", "Brésil"),
    "CHN": ("China", "Chine"),
    "DNK": ("Denmark", "Danemark"),
    "FIN": ("Finland", "Finlande"),
    "IRL": ("Ireland", "Irlande"),
    "JPN": ("Japan", "Japon"),
    "MEX": ("Mexico", "Mexique"),
    "NOR": ("Norway", "Norvège"),
    "POL": ("Poland", "Pologne"),
    "ROU": ("Romania", "Roumanie"),
    "RUS": ("Russia", "Russie"),
    "SWE": ("Sweden", "Suède"),
    "SWZ": ("Switzerland", "Suisse"),
    "USA": ("USA", "États-Unis"),
}

# OpenFootball public JSON (free, no key) -> competition code, time zone of kick-off times
OPENFOOTBALL = {
    "en.1": ("E0", "Europe/London"),
    "en.2": ("E1", "Europe/London"),
    "es.1": ("SP1", "Europe/Madrid"),
    "de.1": ("D1", "Europe/Berlin"),
    "it.1": ("I1", "Europe/Rome"),
    "fr.1": ("F1", "Europe/Paris"),
    "nl.1": ("N1", "Europe/Amsterdam"),
    "pt.1": ("P1", "Europe/Lisbon"),
}
OPENFOOTBALL_SEASON = "2026-27"

# TheSportsDB free key (free tier returns a few events per day). Used as a
# supplementary "other competitions" feed and as an independent check.
TSDB_KEY = "123"
TSDB_DAYS_AHEAD = 2

USER_AGENT = "OMEGA-Prediction-Engine/1.0 (+https://abdouroblehdirir-cpu.github.io/omega/)"
EAT = "Africa/Nairobi"
UK_TZ = "Europe/London"

# --------------------------------------------------------------- fixtures ----
FIXTURE_HORIZON_DAYS = 12     # show / predict fixtures in the next N days
MIN_COMPETITION_HISTORY_MATCHES = 120  # minimum eligible results before a competition enters walk-forward
MIN_TEAM_HISTORY_MATCHES = 5  # each side must have this many recent prior league matches to be rated
TEAM_HISTORY_MAX_AGE_DAYS = 540  # ignore and reset team state after 18 months outside a competition

# ------------------------------------------------------------ backtest -------
BACKTEST_START_MAIN = "2024-08-01"    # walk-forward window, main divisions
BACKTEST_START_EXTRA = "2025-01-01"   # walk-forward window, extra leagues
BACKTEST_MAX_GOALS = 10                # score matrix 0..10

# --------------------------------------------------------- model settings ----
HALF_LIFE = {"poisson": 900.0, "dc": 240.0, "bp": 400.0}   # days
RIDGE = {"poisson": 0.30, "dc": 0.25, "bp": 0.25}
DC_RHO_GRID = [round(-0.18 + 0.02 * i, 2) for i in range(19)]
ELO = {"start": 1500.0, "k": 22.0, "home": 62.0, "regress_days": 100, "regress": 0.22}
TS = {"mu0": 0.0, "sigma0": 0.55, "home": 0.32, "beta": 0.55, "eps": 0.40, "scale": 0.25}
FORM = {"alpha": 0.11, "league_alpha": 0.025, "xg_w": 0.5}

# Ensemble / calibration
HEDGE_ETA = 22.0          # learning rate of online ensemble weights
CALIB_MIN_SAMPLES = 250   # below this, calibration is identity

# Safest picks & value
SAFEST_MIN_CONF = 0.70
VALUE_MIN_EV = 0.03
