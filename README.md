# Ω OMEGA — 2026

**The game, measured.** A free, independent, bilingual (EN / FR), black-and-white, pixel/ASCII football match prediction website.

Live: https://abdouroblehdirir-cpu.github.io/omega

## Pages

| Page | File | What it shows |
| --- | --- | --- |
| Home | `index.html` | Hero, today's statistics (Matches, Fixtures, Hit, Miss), today's Safest Picks, today's matches news, branding |
| Prediction Centre | `prediction-center.html` | Global calendar (past, present, future days), all leagues filter, safest picks, live board, news feed, every market per modelled match |
| Performance | `performance.html` | Public ledger: hit rate, 30-day chart, market families, calibration, recent settled picks, out-of-sample backtest |
| Methodology | `methodology.html` | Sources, pipeline, ratings, the 12 views, calibration, markets, limits, FAQ |
| About | `about.html` | Mission, values, credits, disclaimer |

## How it works

- **Front-end**: static HTML + CSS + vanilla JavaScript. No framework, no build step, no external requests.
- **Background**: a full-screen low-resolution canvas ASCII stream (letters, digits, math symbols) that never stops; blurred and pixel-scaled with CSS.
- **Languages**: English and French, stored in `localStorage`. All times are East Africa Time (EAT, UTC+3).
- **Data engine**: `engine/omega_engine.py` + `engine/omega_model.py` (Python 3 standard library only).
  - Fetches every soccer match of the day worldwide from the public LiveScore JSON feed, plus ~200 days of results as history.
  - Fits 12 statistical views per competition: Dixon-Coles Poisson at 5 memory windows, venue-split Poisson, form, attack-only, defence-only, Elo-Poisson, negative binomial, league baseline.
  - Picks blend weights and a temperature on an out-of-sample holdout (last 30 days) by 1X2 log-loss.
  - Reads 19 markets plus the six most likely scores from the blended score matrix.
  - Records every top pick before kickoff in `data/ledger.json` and settles it from the final score. Never backfills.
  - Fetches news headlines from BBC Sport, Sky Sports, The Guardian and 90min RSS feeds.
- **Automation**: `.github/workflows/refresh.yml` runs every 30 minutes, on every push to `main`, and on manual dispatch. It runs the engine, commits fresh `data/`, and deploys the static site to GitHub Pages.
- **Auto-update in the browser**: open pages poll `data/index.json` every minute and re-render when a newer snapshot exists.

## Honesty

- No LLM ensemble is called. The engine is a statistical ensemble, not a panel of chatbots.
- No guarantee. Probabilities are estimates, not promises.
- No odds, no bookmaker links, no betting advice.
- A match is modelled only when both teams have at least three recorded results. Unmodelled fixtures are counted, never predicted.
- The hit/miss ledger starts empty on first publication and only counts picks recorded before kickoff.

## Repository layout

```
index.html · prediction-center.html · performance.html · methodology.html · about.html
assets/css/omega.css
assets/js/omega-i18n.js (EN/FR dictionary) + omega.js (ASCII background, shared helpers) + home.js / predict.js / performance.js / methodology.js / about.js
assets/fonts/ (Silkscreen, VT323, JetBrains Mono — open source; fetched at build time by the workflow if absent)
engine/omega_engine.py (fetch, ledger, performance, publish) + engine/omega_model.py (12 views, markets, holdout backtest)
data/ (generated: index.json, days/*.json, news.json, ledger.json, performance.json)
.github/workflows/refresh.yml
```

## Notes for the repository owner

- The workflow commits refreshed data with the built-in `GITHUB_TOKEN`. If the commit step fails, enable **Settings → Actions → General → Workflow permissions → Read and write permissions**. The site still deploys with fresh data either way; commit persistence keeps the ledger across runs.
- Pages must be served from **Settings → Pages → Source: GitHub Actions**.
