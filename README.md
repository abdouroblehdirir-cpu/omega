# Ω OMEGA - 2026

A black-and-white, pixel and ASCII football match engine, built as a free static site for GitHub Pages.

## Pages

- **Home** — opening screen, today's counts, expandable safest picks, expandable match news.
- **Prediction Center** — calendar, competition filter, safest-picks filter, live board, news feed and a match card for every sourced pre-match fixture.
- **Performance** — settled top-pick record, cumulative chart, hit rate by market, calibration and recent results.
- **Methodology** — source, history, 12 statistical views, Poisson grid, 24 markets, coverage, settlement and limits.
- **About** — what OMEGA is, the name, principles, how to read it and the not-advice notice.

The interface is bilingual (English / French), uses East Africa Time (UTC+3), and runs without accounts, keys, cookies or paid services.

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
