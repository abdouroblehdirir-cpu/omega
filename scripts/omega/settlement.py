"""Auditable, conservative live-forecast settlement helpers."""
from __future__ import annotations

from datetime import date
from collections import defaultdict

from .fetch import TeamResolver


def build_result_index(matches: list[dict]) -> dict:
    """Index results by competition; keep all candidates for ambiguity checks."""
    index = defaultdict(list)
    for row in matches:
        if not isinstance(row, dict):
            continue
        required = ("comp", "date", "home", "away", "hg", "ag")
        if any(row.get(k) in (None, "") for k in required):
            continue
        try:
            date.fromisoformat(str(row["date"]))
            hg, ag = int(row["hg"]), int(row["ag"])
        except (TypeError, ValueError):
            continue
        if hg < 0 or ag < 0:
            continue
        index[str(row["comp"])].append(row)
    return dict(index)


def resolve_result(entry: dict, index: dict, resolver: TeamResolver,
                   max_date_days: int = 2) -> dict:
    """Return settled/ambiguous/not_found; never choose between conflicting candidates."""
    comp = str(entry.get("comp", ""))
    target_text = entry.get("date_eat")
    try:
        target = date.fromisoformat(str(target_text))
    except (TypeError, ValueError):
        return {"status": "not_found", "reason": "invalid_forecast_date"}
    home = resolver.resolve(comp, str(entry.get("home", "")))
    away = resolver.resolve(comp, str(entry.get("away", "")))
    if not home or not away:
        return {"status": "not_found", "reason": "team_identity_unresolved"}
    candidates = []
    for row in index.get(comp, []):
        if resolver.resolve(comp, str(row.get("home", ""))) != home:
            continue
        if resolver.resolve(comp, str(row.get("away", ""))) != away:
            continue
        try:
            match_date = date.fromisoformat(str(row["date"]))
        except (TypeError, ValueError):
            continue
        if abs((match_date - target).days) <= max_date_days:
            candidates.append(row)
    if not candidates:
        return {"status": "not_found", "reason": "no_matching_result"}
    signatures = {(str(r["date"]), int(r["hg"]), int(r["ag"])) for r in candidates}
    scores = {(int(r["hg"]), int(r["ag"])) for r in candidates}
    if len(signatures) != 1 or len(scores) != 1:
        return {
            "status": "ambiguous", "reason": "multiple_result_candidates",
            "candidate_count": len(candidates),
            "candidate_scores": sorted([list(x) for x in scores]),
        }
    row = candidates[0]
    return {
        "status": "settled", "date": str(row["date"]),
        "score": [int(row["hg"]), int(row["ag"])],
        "source": row.get("_result_source", "unclassified"),
        "verification": row.get("_result_verification", "unclassified"),
        "candidate_count": len(candidates),
    }
