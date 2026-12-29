"""Offline competition-history threshold experiment.

This command consumes an explicitly exported, reconciled OMEGA history bundle.
It does not fetch feeds, call update.main(), write public data/, or deploy Pages.

Bundle schema:
{
  "schema_version": 1,
  "dataset_kind": "omega_reconciled_history_export_v1",
  "history_reconciled": true,
  "matches": [...],       # records returned by fetch_history()
  "competitions": {...}   # metadata returned by fetch_history()
}
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from omega import config as C  # noqa: E402
from omega import update as U  # noqa: E402
from omega.validation import eligible_result_records, result_provenance_summary  # noqa: E402


def load_bundle(path: Path) -> tuple[dict, str]:
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    try:
        bundle = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"history bundle is not valid UTF-8 JSON: {exc}") from exc
    if not isinstance(bundle, dict) or bundle.get("schema_version") != 1:
        raise ValueError("unsupported history bundle schema_version (expected 1)")
    if bundle.get("dataset_kind") != "omega_reconciled_history_export_v1":
        raise ValueError("bundle must identify as omega_reconciled_history_export_v1")
    if bundle.get("history_reconciled") is not True:
        raise ValueError("history_reconciled must be true; raw/unreconciled feeds are not accepted")
    if not isinstance(bundle.get("matches"), list):
        raise ValueError("bundle.matches must be a list")
    if not isinstance(bundle.get("competitions"), dict):
        raise ValueError("bundle.competitions must be an object")
    return bundle, digest


def run_experiment(bundle: dict, digest: str, thresholds: tuple[int, ...]) -> dict:
    if not isinstance(bundle, dict):
        raise ValueError("history bundle must be an object")
    if not isinstance(thresholds, (list, tuple)) or not thresholds:
        raise ValueError("thresholds must contain positive integers")
    if any(isinstance(value, bool) or not isinstance(value, int) or value <= 0
           for value in thresholds):
        raise ValueError("thresholds must contain positive integers")
    matches = bundle.get("matches")
    comps = bundle.get("competitions")
    if not isinstance(matches, list):
        raise ValueError("bundle.matches must be a list")
    if not isinstance(comps, dict):
        raise ValueError("bundle.competitions must be an object")
    malformed_rows = [index for index, row in enumerate(matches)
                      if not isinstance(row, dict)]
    if malformed_rows:
        preview = ", ".join(str(index) for index in malformed_rows[:10])
        suffix = " ..." if len(malformed_rows) > 10 else ""
        raise ValueError("bundle.matches entries must be objects; invalid indices: "
                         + preview + suffix)
    malformed_metadata = sorted(
        str(comp) for comp, meta in comps.items() if not isinstance(meta, dict)
    )
    if malformed_metadata:
        raise ValueError("competition metadata must be objects for: "
                         + ", ".join(malformed_metadata))
    eligible = eligible_result_records(matches)
    by_comp: dict[str, list[dict]] = defaultdict(list)
    malformed_identity = 0
    for row in eligible:
        comp = row.get("comp")
        if not isinstance(comp, str) or not comp.strip():
            malformed_identity += 1
            continue
        by_comp[comp].append(row)

    starts = {}
    for comp, meta in comps.items():
        group = (meta or {}).get("group")
        if group == "main":
            starts[comp] = U.E.day_ord(C.BACKTEST_START_MAIN)
        elif group == "extra":
            starts[comp] = U.E.day_ord(C.BACKTEST_START_EXTRA)

    eligible_competitions, _ = U.competition_engine_eligibility(by_comp, comps, min(thresholds))
    missing_group = sorted(comp for comp in eligible_competitions if comp not in starts)
    if missing_group:
        raise ValueError("eligible competitions have unsupported/missing group metadata: "
                         + ", ".join(missing_group))

    provenance = result_provenance_summary(matches)
    verification = Counter(
        str(row.get("_result_verification") or "missing")
        for row in matches if isinstance(row, dict)
    )
    result = U.competition_threshold_sensitivity(
        by_comp, comps, starts, thresholds=thresholds
    )
    return {
        "schema_version": 1,
        "experiment": "competition_history_threshold_sensitivity",
        "input": {
            "sha256": digest,
            "records_total": len(matches),
            "records_model_eligible": len(eligible),
            "records_missing_competition_identity": malformed_identity,
            "verification_status_counts": dict(sorted(verification.items())),
            "provenance_summary": provenance,
            "competitions_in_metadata": len(comps),
            "competitions_with_eligible_history": len(by_comp),
        },
        "evaluation_policy": {
            "start_main": C.BACKTEST_START_MAIN,
            "start_extra": C.BACKTEST_START_EXTRA,
            "thresholds": sorted(set(thresholds)),
            "historical_odds_used": False,
            "live_refresh_called": False,
            "public_data_written": False,
            "deployment_triggered": False,
        },
        "results": result,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path,
                        help="path to a reconciled OMEGA history export JSON")
    parser.add_argument("--output", type=Path,
                        help="optional output JSON path; default prints to stdout")
    parser.add_argument("--thresholds", default="60,90,120,150",
                        help="comma-separated positive match thresholds")
    args = parser.parse_args(argv)
    try:
        thresholds = tuple(int(value.strip()) for value in args.thresholds.split(","))
        if not thresholds or any(value <= 0 for value in thresholds):
            raise ValueError("thresholds must be positive integers")
        bundle, digest = load_bundle(args.bundle)
        report = run_experiment(bundle, digest, thresholds)
        payload = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(payload, encoding="utf-8")
        else:
            sys.stdout.write(payload)
    except (OSError, ValueError, TypeError) as exc:
        print(f"[threshold-experiment] ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
