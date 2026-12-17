# OMEGA — Football Intelligence

A free, independent, bilingual (EN / FR) football intelligence website: evidence-led fixtures, a transparent self-calibrating quantitative model ensemble, a walk-forward backtest, and a public record of every miss.

**Live project:** https://github.com/abdouroblehdirir-cpu/omega

> OMEGA is free forever. No ads, no accounts, no bookmaker links, no "guaranteed" picks.

## What is real here

| Piece | Source / method |
| --- | --- |
| Results, half-time scores, corners, yellow cards, shots, closing odds | [football-data.co.uk](https://www.football-data.co.uk/englandm.php) + its extra-country files: 22 main divisions + 16 country leagues = 38 competitions, 27 countries, seasons 2023/24 → 2026/27 (4 season years) |
| xG (2026/27) and shots-on-target proxy (`0.33 × SoT`) for older seasons | football-data.co.uk |
| 2026/27 fixture calendar | [openfootball/football.json](https://github.com/openfootball/football.json) (8 leagues) |
| Global daily match feed: fixtures, kickoff times, live minutes, scores | Free public [LiveScore](https://www.livescore.com/) JSON feed (all listed matches per day, worldwide) |
| Daily news | Public RSS feeds: BBC Sport, Sky Sports, The Guardian, 90min |
| Models | 20 quantitative models: Dixon-Coles Poisson at 5 memory windows (800/420/300/150/60 days) plus 4 regularised variants (ridge 4 / 9 / 16, 150- and 480-day memory), venue-split Poisson, Elo, plain Elo, momentum form, xG, xG venue-split, negative binomial, negative-binomial tail, league baseline, Bradley-Terry-Davidson |
| Calibration | Online ensemble weights from recent composite log-loss + online temperature scaling of 1X2 |
| Corners & cards | Venue-split, shrunk team rates from four seasons with a 50/50 Poisson / negative-binomial mixture |
| Halves | Real half-time scoring shares, shrunk toward the league share |
| Backtest | Strict walk-forward over 2025/26 + 2026/27 (about 9,100 matches, about 190,000 candidate selections); extra leagues are scored on 2026 |
| Live & daily ledger | Every listed match of the day; picks graded hit/miss after full time from the safest pre-match pick |

## What is NOT claimed

- **No LLM ensemble.** The pipeline makes zero LLM API calls. There is no "20 frontier AI models" layer — simulating one would be fake.
- **No 100 models.** Twenty distinct models, each scored individually.
- **No guaranteed hit rates.** Probabilities are estimates.
- **No live odds for upcoming fixtures.** "Value" is only tested in the backtest against real closing odds (and it lost money there — this is published).
- **Not every match is modelled.** 38 competitions have team history and model probabilities. Other matches from the global feed are listed with live score and result, marked "No model coverage". No first-half corner/card markets (the free sources do not publish those splits), no injuries/lineups/weather.
- **No in-play model.** Live probabilities are pre-match estimates and do not update with the current score.
- **Live scores can lag.** The site polls for a new data snapshot; the workflow rebuilds every 30 minutes, so live scores can trail the source by a few minutes.
- **No betting facilitation.** 18+. No bookmaker links.

## Stack

- **Data pipeline:** Python 3.12 + NumPy (`scripts/build_data.py`) → `public/data/omega.json` (core snapshot with SHA-256) and `public/data/fixtures.json` (full fixture list).
- **Frontend:** React 19 + TypeScript + Vite, custom CSS design system, self-hosted Fraunces / Manrope / JetBrains Mono, custom canvas + SVG motion, hash routing for static hosting.
- **Automation:** GitHub Actions (`.github/workflows/refresh.yml`) refreshes data, reruns the backtest and redeploys every 30 minutes and on every push to `main`. The client checks the snapshot hash every 60 seconds and reloads when a new edition is published.
- **Design:** obsidian black, burnished gold, clay / umber / olive / sand earth tones.

## Run locally

```bash
# 1. Python dependencies
pip install numpy

# 2. Fetch real data, fit models, run the backtest (~5 min) → public/data/
python3 scripts/build_data.py

# 3. Web dependencies + dev server (http://localhost:3000)
npm install
npm run dev

# Production build
npm run build
```

Fonts are committed under `src/assets/fonts`. If you start from a checkout without them, run `bash scripts/fetch_fonts.sh`.

## Project layout

```
scripts/build_data.py       entry point (imports the modules below)
scripts/omega_data.py       constants, leagues, model list, fetch helpers, football-data loader
scripts/omega_teams.py      openfootball, team resolver, LiveScore feed, RSS news
scripts/omega_core.py       model math, state fitting, predictions, grading
scripts/omega_run.py        walk-forward backtest, prediction assembly, snapshot writer
scripts/fetch_fonts.sh      restores the self-hosted fonts (CI / clean checkout)
src/lib/data.ts             types + data loader
src/lib/markets.ts          client-side market derivation, picks, reasons, bilingual labels
src/lib/i18n.tsx            EN / FR context
src/components/             chrome (loader, cursor, canvas, header, footer), UI atoms, match panel
src/pages/                  Home, Fixtures (match centre with Live / News toggles), Intelligence, Methodology, About, FAQ
src/styles/                 design system (base, chrome, home, fixtures, pages, upgrade, toggles)
data/raw/                   cached public source files (git-ignored)
public/data/               generated snapshots: omega.json, fixtures.json, omega.meta.json (served statically)
```

## Pages

- **Home** — immersive identity, live board preview, daily hit/miss ledger, next fixtures, method, real performance snapshot, top picks, news preview, coverage.
- **Match centre (Fixtures)** — every listed match in the feed, grouped by day. A calendar toggle picks any match day (with match counts per day) and shows every prediction for that day; previous / next day arrows and an “All days” view are included. All 1,500+ modelled fixtures show probabilities, picks, risk and a full match dossier: 1X2, double chance, totals, team goals, BTTS, both halves, correct scores, corners, yellow cards, 20-model breakdown, season evidence. Unmodelled matches stay listed with score and result.
  - **Live toggle** — every match of the day from the global feed with live minute and score, model probabilities where covered, plus the daily ledger of which safest picks hit and which missed.
  - **News toggle** — daily football headlines from BBC Sport, Sky Sports, The Guardian and 90min (original language, links to the publisher).
  - Old `/live` and `/news` links redirect to the matching toggle on the Match centre.
- **Intelligence & Performance** — walk-forward ledger: accuracy, log-loss vs closing market, calibration, model weights, backtest snapshots, rule tests, settled predictions.
- **Verification & Methodology** — sources, data flow, formulas, calibration rules, explicit limits, reproducibility hash.
- **About** & **FAQ** — principles and straight answers.

## Reproducibility

`omega.json.meta.data_sha256` is the SHA-256 of the serialized dataset before the hash field is inserted. Every build prints it and it also appears in the site footer.

## License

Code: MIT. Data: subject to the terms of the public sources listed above. OMEGA is not affiliated with any bookmaker or league.
