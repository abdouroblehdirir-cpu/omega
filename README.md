# Ω OMEGA — 3D ASCII Match Prediction Engine

A free, static, bilingual (EN / FR) football match prediction and analytics site, published on
GitHub Pages at <https://abdouroblehdirir-cpu.github.io/omega>.
Every 30 minutes a GitHub Actions workflow fetches real public data, re-runs the full
walk-forward audit and re-publishes the site. No subscription, no ads, no paid API key.

## Pages

| Page | File | What it shows |
| --- | --- | --- |
| Home | `index.html` | Daily summary, daily top safest picks (accordion), verified upcoming fixtures, generated match news, the six model families and their live weights. |
| Prediction Center | `prediction-center.html` | Date picker, competition dropdown (every rated competition), kick-off window dropdown, Safest & value board toggle, Live board toggle, fixture cards with xG, top pick, all markets in four drawers and bookmaker odds / value. |
| Performance & Methodology | `performance.html` | Live ledger, current-season walk-forward record, production-validation gate, walk-forward backtest, calibration bands, model weights and calibration parameters, hit rate per market and per competition, value ROI, bookmaker margins, coverage and verification, transparency ledger and raw JSON links, methodology and disclaimer. |

## How the engine works

1. **Data (free, public):**
   - `football-data.co.uk` — 22 European divisions (2013/14 → 2026/27) and 16 more countries
     (all seasons since 2012) with results, shots and bookmaker odds. Around 168,000 real matches.
   - Fixtures: `football-data.co.uk/fixtures.csv` (with bookmaker odds), `fixturedownload.com`
     public JSON feeds, `openfootball` public JSON, `OpenLigaDB`, `TheSportsDB` free tier.
     A fixture is marked **verified** only when two or more independent sources agree on its date.
   - TheSportsDB daily feed adds other competitions (shown without a forecast when outside rated coverage).
2. **Six model families** (each outputs a full score matrix):
   Poisson attack/defence, Dixon-Coles (with fitted low-score correlation rho),
   bivariate Poisson (shared goal component fitted to the league draw rate), Elo ratings,
   a TrueSkill-style Gaussian filter (expectation propagation with a draw margin), and a
   form model with a shot-based xG proxy.
3. **Ensemble:** weighted average of the six score matrices. Weights follow an online
   exponential-weights rule driven by each family's realised 1X2 log loss.
4. **Calibration:** 1X2 temperature scaling and Platt scaling for binary markets, refitted
   monthly during the backtest using only earlier out-of-sample forecasts.
5. **Markets:** 1X2, double chance, draw no bet, over/under 1.5, 2.5 and 3.5 goals, both teams
   to score, correct score (top 6) and specials (team over 0.5, win to nil, even/odd) — all read
   from the same ensemble score matrix, so they never contradict each other.
6. **Walk-forward audit:** matches from `2024-08-01` (main divisions) / `2025-01-01` (other
   leagues) are replayed in chronological order. Before each match the models only see earlier
   matches. The audit reports Brier score, log loss, calibration bands, per-market and
   per-competition hit rates, value-bet paper ROI and comparisons with an uncalibrated
   12-view baseline and league base frequencies. A production-validation gate summarises the
   checks.
7. **Ledger:** every published forecast is stored before kick-off and settled automatically
   when the real result arrives (next 30-minute run). Entries with no result after 7 days
   are marked VOID and never count as a win or a loss.

## Honest limits

- Forecasts are probabilities, not betting advice. A 78 % pick still loses about once in five.
- No lineups, injuries, transfers or shot-level xG feed are invented or claimed. The xG shown
  on cards is the model's own expected-goals estimate.
- The value-bet paper ROI is reported as measured, even when it is negative.
- Leagues or fixtures outside the data coverage are shown without a forecast, never with a
  guessed one.

## Repository layout

```
index.html, prediction-center.html, performance.html   static pages
assets/css/omega.css                                    pixel / 3D / animation styles
assets/js/i18n.js                                       EN + FR strings
assets/js/core.js                                       background canvas, chrome, data loader, refresh timer
assets/js/home.js, prediction.js, performance.js        page renderers
scripts/omega/config.py                                 competitions, sources, model settings
scripts/omega/fetch.py                                  free data sources + team-name resolver
scripts/omega/models.py                                 the six model families + score matrices
scripts/omega/engine.py                                 walk-forward, online weights, calibration, markets, ledger
scripts/omega/update.py                                 pipeline entry point (writes data/*.json)
data/*.json                                             generated data consumed by the site
.github/workflows/omega.yml                             cron (*/30) + deploy + failure monitor
```

## Run locally

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python scripts/omega/update.py            # ~5 minutes, writes data/*.json
python -m http.server 8000                # then open http://localhost:8000/
```

## Deploy

Push to `main`. The workflow runs on every push, every 30 minutes, and on manual dispatch.
In the repository settings, GitHub Pages must use **Source: GitHub Actions** (the workflow tries
to enable it automatically). `data/*.json` commits made by the workflow do not re-trigger it.
