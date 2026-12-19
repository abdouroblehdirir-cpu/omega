# Ω OMEGA - 2026

A colorful, pixelated ASCII 3D football match engine, built as a free static site for GitHub Pages.

## Pages

- **Home** (`index.html`) — animated Ω opening, 3D ASCII cube, today's counts (Matches, Fixtures, Hit, Miss), expandable Safest Picks, expandable match news with source and EAT time for each headline.
- **Prediction Center** (`prediction-center.html`) — 3D ASCII pitch, calendar, competition filter, instant fixture search (team, country, league or fixture ID), Safest Picks filter, live board with the feed's live score and match minute, news feed, today's individual fixtures and a modelled match card with every market for every sourced fixture.
- **Performance & Methodology** (`performance.html`) — model telemetry, confidence distribution, coverage by competition, cumulative accuracy, accuracy over time, calibration (settled hit rate with the stated band midpoint marked), transparency ledger, hit rate by market, recent results, the math engine and the limits.

`methodology.html` and `about.html` are redirects kept for old links. `404.html` is the fallback page.

The interface is bilingual (English / French), uses East Africa Time (UTC+3), and needs no accounts, keys, cookies or paid services. All animation, type, layout and scripts run from free static files.

## Visual system

- Full-viewport, blurred, low-density ASCII film on a canvas (numbers, math symbols, letters) that runs without controls.
- Color pixel and ASCII 3D scenes: a rotating ASCII cube on Home, a tilted 3D ASCII pitch on Prediction Center, and 3D ASCII bars on Performance.
- 3D tilt on match cards and telemetry cards, animated counters, bars, chart, tickers, reveals and a 30-minute refresh countdown.
- Match cards show a compact 1X2 distribution bar (home, draw, away) built from the model grid, plus the expandable full market panel.
- Days, settlement stats and the accuracy chart use East Africa Time dates, so a late kickoff counts on the same day the site displays.
- Users who prefer reduced motion get a calm version automatically.

## Data and automation

A GitHub Actions workflow runs every 30 minutes:

1. Fetch public fixtures, live status and final scores from the LiveScore public match feed.
2. Fetch football headlines from BBC Sport, Sky Sports and The Guardian RSS feeds.
3. Build team attack/defence rates from the last 180 days of completed matches.
4. Average 12 deterministic statistical views (6 lookback windows × 2 venue treatments).
5. Build a 0–10 Poisson scoreline grid for every sourced pre-match fixture.
6. Read 24 markets and the three most likely scorelines from that grid.
7. Publish data, commit it, stage the static site and deploy GitHub Pages.

Every sourced pre-match fixture gets a forecast. A card is marked **Both teams · all markets** only when both teams have at least five overall matches and at least two venue-specific matches in the 180-day window. Otherwise it is marked **Baseline model** and is not eligible for Safest Picks.

The engine runs **one transparent statistical model**. It does not claim 12 frontier AI systems, 1,000 black-box models, risk-free picks or guaranteed accuracy. It reads no bookmaker odds, so it makes no value or profit claim.

The footnote's **Always on** toggle is on by default. It shows the countdown to the next 30-minute refresh and reloads the published data when the countdown reaches zero. Turning it off pauses auto-refresh.

## Local run

```bash
python3 scripts/build_data.py
python3 -m http.server 8000
```

Open `http://localhost:8000`.

## Notes

- The published archive starts at the first genuinely published forecast. Past dates are never backfilled.
- The ledger stores each forecast with its first publication time and settles market by market from final scores.
- A single public data source is not independent verification. Feeds can change or become unavailable.
- This project is not betting advice. If you gamble, gamble only what you can lose.

## GitHub Pages

Repository Settings → Pages → Source: **GitHub Actions**. The workflow runs on pushes, manual dispatch and a 30-minute schedule.
