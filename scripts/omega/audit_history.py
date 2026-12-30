"""Read-only audit of OMEGA's locally cached football-data history snapshots.

This utility never downloads data and never writes to the cache. It parses only
existing .cache/hist_<season>_<division>.csv and .cache/extra_<country>.csv
snapshots, then reports duplicate fixture identities, score disagreements,
cross-season repeats, and model-eligibility outcomes.
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
import json
from pathlib import Path

from . import config as C
from .fetch import (
    TeamResolver,
    _deduplicate_history_records,
    _parse_fd_extra,
    _parse_fd_season,
    _parse_openfootball_result_season,
    _parse_openligadb_season,
    _validate_fd_csv_schema,
)
from .validation import eligible_result_records, reconcile_result_records, result_provenance_summary


def _fixture_key(row: dict) -> tuple[str, str, str, str]:
    return tuple(str(row.get(key) or "").strip()
                 for key in ("comp", "date", "home", "away"))


def _score_key(row: dict) -> tuple[int | None, int | None]:
    return row.get("hg"), row.get("ag")


def audit_secondary_provider_cache(
    cache_dir: str | Path,
    primary_rows: list[dict],
    *,
    openligadb_seasons: list[int] | None = None,
    openfootball_files: dict | None = None,
) -> dict:
    """Inspect cached independent result feeds and reconcile them without network access."""
    root = Path(cache_dir)
    seasons = sorted(
        {int("20" + code[:2]) for code in C.SEASONS}
        if openligadb_seasons is None else openligadb_seasons
    )
    football_files = C.OPENFOOTBALL if openfootball_files is None else openfootball_files
    reconciled = _deduplicate_history_records([dict(row) for row in primary_rows])
    resolver = TeamResolver(reconciled)
    provider_reports = []
    secondary_totals = {}

    sources = [
        ("OpenLigaDB", [
            (f"openligadb_bl1_{season}.json", season, None)
            for season in seasons
        ]),
        ("OpenFootball", [
            (f"openfootball_results_{C.OPENFOOTBALL_SEASON}_{filename}.json", filename, comp)
            for filename, (comp, _tz) in football_files.items()
        ]),
    ]
    for provider, expected in sources:
        found, parsed, errors, records = [], [], [], []
        for filename, identity, competition in expected:
            path = root / filename
            if not path.is_file():
                continue
            found.append(filename)
            try:
                payload = path.read_text(encoding="utf-8")
                decoded = json.loads(payload)
                if provider == "OpenLigaDB":
                    if not isinstance(decoded, list):
                        raise ValueError("expected a JSON match list")
                    rows = _parse_openligadb_season(payload, resolver)
                else:
                    if not isinstance(decoded, dict) or not isinstance(decoded.get("matches"), list):
                        raise ValueError("expected a season document with a matches list")
                    rows = _parse_openfootball_result_season(payload, resolver, competition)
                records.extend(rows)
                parsed.append({"file": filename, "records": len(rows)})
            except (OSError, UnicodeError, ValueError, TypeError) as exc:
                errors.append({"file": filename, "error": str(exc)[:200]})
        reconciled = reconcile_result_records(reconciled, records)
        secondary_totals[provider] = len(records)
        provider_reports.append({
            "provider": provider,
            "files_expected": len(expected),
            "files_found": len(found),
            "files_missing": len(expected) - len(found),
            "files": parsed,
            "secondary_results_parsed": len(records),
            "parse_errors": errors,
        })

    provenance = result_provenance_summary(reconciled)
    return {
        "audit_mode": "offline_read_only",
        "providers": provider_reports,
        "secondary_results_total": sum(secondary_totals.values()),
        "reconciled_primary_rows": len(reconciled),
        "provenance": provenance,
        "warning": (
            "Only cached provider records are counted. Missing cache files mean "
            "coverage is unknown, not zero; source agreement does not establish "
            "that either provider's original record is error-free."
        ),
    }


def audit_cache_directory(
    cache_dir: str | Path,
    *,
    seasons: list[str] | None = None,
    main_leagues: dict | None = None,
    extra_countries: dict | None = None,
) -> dict:
    """Audit existing source snapshots without network access or cache writes."""
    root = Path(cache_dir)
    season_codes = list(C.SEASONS if seasons is None else seasons)
    leagues = C.MAIN_LEAGUES if main_leagues is None else main_leagues
    countries = C.EXTRA_COUNTRIES if extra_countries is None else extra_countries

    expected_files = [
        (f"hist_{season}_{code}.csv", "main", code, season)
        for code in leagues for season in season_codes
    ] + [
        (f"extra_{code}.csv", "extra", code, "all")
        for code in countries
    ]
    rows: list[dict] = []
    found_files: list[str] = []
    missing_files: list[str] = []
    parse_errors: list[dict] = []

    for filename, kind, code, season in expected_files:
        path = root / filename
        if not path.is_file():
            missing_files.append(filename)
            continue
        found_files.append(filename)
        try:
            payload = path.read_text(encoding="utf-8-sig")
            if kind == "main":
                _validate_fd_csv_schema(
                    payload, ("Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"),
                    filename,
                )
                parsed = _parse_fd_season(payload, code)
            else:
                _validate_fd_csv_schema(
                    payload, ("Date", "Home", "Away", "HG", "AG", "League"),
                    filename,
                )
                parsed = _parse_fd_extra(payload, code)
            for row in parsed:
                item = dict(row)
                item["_audit_source_file"] = filename
                item["_audit_season_file"] = season
                rows.append(item)
        except (OSError, UnicodeError, ValueError, csv.Error) as exc:
            parse_errors.append({"file": filename, "error": str(exc)})

    identity_groups: dict[tuple, list[dict]] = defaultdict(list)
    scored_groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        identity = _fixture_key(row)
        if not all(identity):
            continue
        identity_groups[identity].append(row)
        scored_groups[(identity, _score_key(row))].append(row)

    repeated = [
        {"competition": key[0], "date": key[1], "home": key[2], "away": key[3],
         "observations": len(group),
         "source_files": sorted({r["_audit_source_file"] for r in group}),
         "scores": sorted({f"{r.get('hg')}-{r.get('ag')}" for r in group})}
        for key, group in identity_groups.items() if len(group) > 1
    ]
    score_conflicts = [item for item in repeated if len(item["scores"]) > 1]
    exact_repeats = [
        {"competition": key[0][0], "date": key[0][1],
         "home": key[0][2], "away": key[0][3],
         "score": f"{key[1][0]}-{key[1][1]}",
         "observations": len(group),
         "source_files": sorted({r["_audit_source_file"] for r in group})}
        for key, group in scored_groups.items() if len(group) > 1
    ]
    cross_season_repeats = [
        item for item in exact_repeats
        if len({r["_audit_season_file"] for r in scored_groups[
            ((item["competition"], item["date"], item["home"], item["away"]),
             tuple(int(v) for v in item["score"].split("-")))
        ] if r["_audit_season_file"] != "all"}) > 1
    ]

    # Work on copies: the production ingestion function mutates its records.
    reconciled = _deduplicate_history_records([dict(row) for row in rows])
    statuses = Counter(
        str(row.get("_result_verification") or "unclassified")
        for row in reconciled
    )
    eligible = eligible_result_records(reconciled)
    conflict_reasons = Counter(
        str(row.get("_result_conflict_reason") or "unspecified")
        for row in reconciled if row.get("_result_verification") == "conflict"
    )

    return {
        "audit_mode": "offline_read_only",
        "cache_directory": str(root),
        "files_expected": len(expected_files),
        "files_found": len(found_files),
        "files_missing": len(missing_files),
        "missing_files": missing_files,
        "parse_errors": parse_errors,
        "raw_rows_parsed": len(rows),
        "unique_fixture_identities": len(identity_groups),
        "repeated_fixture_identity_groups": len(repeated),
        "exact_score_repeat_groups": len(exact_repeats),
        "score_conflict_groups": len(score_conflicts),
        "cross_season_exact_repeat_groups": len(cross_season_repeats),
        "deduplicated_rows": len(reconciled),
        "model_eligible_rows": len(eligible),
        "excluded_rows": len(reconciled) - len(eligible),
        "verification_status_counts": dict(sorted(statuses.items())),
        "conflict_reason_counts": dict(sorted(conflict_reasons.items())),
        "secondary_provider_audit": audit_secondary_provider_cache(root, reconciled),
        "examples": {
            "repeated_fixture_identities": repeated[:50],
            "score_conflicts": score_conflicts[:50],
            "cross_season_exact_repeats": cross_season_repeats[:50],
        },
        "complete_snapshot_set": not missing_files and not parse_errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit existing OMEGA historical CSV cache files (offline/read-only)."
    )
    parser.add_argument(
        "--cache-dir", type=Path, default=C.CACHE_DIR,
        help="existing cache directory; no files are downloaded or modified",
    )
    parser.add_argument(
        "--output", type=Path,
        help="optional JSON report path; parent directory must already exist",
    )
    args = parser.parse_args(argv)
    report = audit_cache_directory(args.cache_dir)
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if report["complete_snapshot_set"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
