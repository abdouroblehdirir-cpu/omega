# Ω OMEGA — Football Intelligence

A dependency-light, bilingual (English/French) football statistics website designed for GitHub Pages.

## Pages
- Home — daily sourced/modelled counts, expandable statistical picks and football news.
- Prediction Center — date and competition filters, modelled fixtures and market probabilities.
- Performance — outcome ledger and validation fields.
- Methodology — source, statistical ensemble, thresholds and limitations.
- About — project principles and disclosures.

## Data and automation
A GitHub Actions workflow refreshes the public fixture feed every 30 minutes and deploys the site. It uses a public LiveScore match feed and public RSS news feeds. A single source is not independent verification; source coverage can be incomplete or change without notice.

The Python data builder retains a 180-day prediction archive and reconciles published forecasts against later results. It does not backfill forecasts for matches that were never published pre-kickoff. The Python data builder trains no opaque AI models. It uses twelve deterministic statistical views (lookback and venue variants) of historical team goal data, Poisson scoreline distributions, and empirical-Bayes shrinkage. Both teams must have at least five overall matches and at least two venue-specific matches in the 180-day history window to appear in the modelled calendar. Other fixtures are counted as unmodelled and are never assigned fabricated probabilities.

No bookmaker odds feed is included, so expected value is not calculated. The site does not claim a risk-free pick, guaranteed accuracy, or a consensus of frontier AI systems. Results and performance should only be presented as validated when a durable pre-kickoff prediction ledger and post-match reconciliation are implemented.

## Run locally
```bash
python3 scripts/build_data.py
python3 -m http.server 8000
```
Open http://localhost:8000.

## GitHub Pages
Repository Settings → Pages → Source: GitHub Actions. Workflow runs on pushes, manual dispatch, and a 30-minute schedule (GitHub may delay scheduled runs).
