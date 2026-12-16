# OMEGA — Football Intelligence

A free, independent, bilingual (EN / FR) football intelligence website: evidence-led fixtures, a transparent self-calibrating quantitative model ensemble, a walk-forward backtest, and a public record of every miss.

**Live sites**

- GitHub Pages: https://abdouroblehdirir-cpu.github.io/omega/
- Mirror (Cloudflare): https://omega-football-intelligence-zc6pa1.freebuff.site/

> OMEGA is free forever. No ads, no accounts, no bookmaker links, no "guaranteed" picks.

## What is real here

| Piece | Source / method |
| --- | --- |
| Results, half-time scores, corners, yellow cards, shots, closing odds | [football-data.co.uk](https://www.football-data.co.uk/englandm.php), seasons 2023/24 → 2026/27, 8 leagues |
| xG (2026/27) and shots-on-target proxy (`0.33 × SoT`) for older seasons | football-data.co.uk |
| 2026/27 fixture calendar | [openfootball/football.json](https://github.com/openfootball/football.json) |
| Kickoff date/time verification | [TheSportsDB](https://www.thesportsdb.com/free_sports_api) free feed (optional) |
| Models | 10 quantitative models: 3× Dixon-Coles Poisson (420/150/60-day memory), venue-split Poisson, Elo, momentum form, xG, negative binomial, league baseline, Bradley-Terry-Davidson |
| Calibration | Online ensemble weights from recent composite log-loss + online temperature scaling of 1X2 |
| Corners & cards | Venue-split, shrunk team rates from four seasons with a 50/50 Poisson / negative-binomial mixture |
| Halves | Real half-time scoring shares, shrunk toward the league share |
| Backtest | Strict walk-forward over 2025/26 + 2026/27 (4,140 matches, 76,678 candidate selections) |

## What is NOT claimed

- **No LLM ensemble.** The pipeline makes zero LLM API calls. There is no "20 frontier AI models" layer — simulating one would be fake.
- **No 100 models.** Ten distinct models, each scored individually.
- **No guaranteed hit rates.** Probabilities are estimates.
- **No live odds for upcoming fixtures.** "Value" is only tested in the backtest against real closing odds (and it lost money there — this is published).
- **Not global.** Eight European leagues with reliable free data. No first-half corner/card markets (the free sources do not publish those splits), no injuries/lineups/weather.
- **No betting facilitation.** 18+. No bookmaker links.

## Stack

- **Data pipeline:** Python 3.12 + NumPy (`scripts/build_data.py`) → `public/data/omega.json` (versioned snapshot with SHA-256).
- **Frontend:** React 19 + TypeScript + Vite, custom CSS design system, self-hosted Fraunces / Manrope / JetBrains Mono, custom canvas + SVG motion, hash routing for static hosting.
- **Automation:** GitHub Actions (`.github/workflows/refresh.yml`) refreshes data, reruns the backtest and redeploys daily at 06:00 UTC and on every push to `main`.
- **Design:** obsidian black, burnished gold, clay / umber / olive / sand earth tones.

## Run locally

```bash
# 1. Python dependencies
pip install numpy

# 2. Fetch real data, fit models, run the backtest (~90 s) → public/data/omega.json
python3 scripts/build_data.py

# 3. Web dependencies + dev server (http://localhost:3000)
npm install
npm run dev

# Production build
npm run build
```

## Project layout

```
scripts/build_data.py       data fetch, models, walk-forward backtest, snapshot writer
scripts/fetch_fonts.sh      restores the self-hosted fonts (CI / clean checkout)
src/lib/data.ts             types + data loader
src/lib/markets.ts          client-side market derivation, picks, reasons, bilingual labels
src/lib/i18n.tsx            EN / FR context
src/components/             chrome (loader, cursor, canvas, header, footer), UI atoms, match panel
src/pages/                  Home, Fixtures, Intelligence, Methodology, About, FAQ
src/styles/                 design system (base, chrome, home, fixtures, pages)
data/raw/                   cached public source files (git-ignored)
public/data/omega.json      generated data snapshot (served statically)
```

## Pages

- **Home** — immersive identity, next fixtures, method, real performance snapshot, top picks, coverage.
- **Fixtures & Predictions** — all 1,692 remaining 2026/27 fixtures with probabilities, picks, risk, filters, and a full match dossier: 1X2, double chance, totals, team goals, BTTS, both halves, correct scores, corners, yellow cards, ten-model breakdown, season evidence.
- **Intelligence & Performance** — walk-forward ledger: accuracy, log-loss vs closing market, calibration, model weights, backtest snapshots, rule tests, settled predictions.
- **Verification & Methodology** — sources, data flow, formulas, calibration rules, explicit limits, reproducibility hash.
- **About** & **FAQ** — principles and straight answers.

## Reproducibility

`omega.json.meta.data_sha256` is the SHA-256 of the serialized dataset before the hash field is inserted. Every build prints it and it also appears in the site footer. Live refreshes re-fetch the public sources, so values can move slightly between builds; the walk-forward metrics are stable.

## License

Code: MIT. Data: subject to the terms of the public sources listed above. OMEGA is not affiliated with any bookmaker or league.
