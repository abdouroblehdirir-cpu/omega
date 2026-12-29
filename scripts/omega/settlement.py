"""Auditable, conservative live-forecast settlement helpers."""
from __future__ import annotations

from datetime import date
from collections import defaultdict
import re

from .fetch import TeamResolver
from .validation import provider_key


_SCORE_TEXT = re.compile(r"(?:0|[1-9][0-9]*)\Z", re.ASCII)


def _validated_score(value):
    """Accept non-negative integer scores, never truncate floats or coerce booleans."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, str) and _SCORE_TEXT.fullmatch(value):
        return int(value)
    return None


def build_result_index(matches: list[dict]) -> dict:
    """Index results by competition; keep all candidates for ambiguity checks."""
    index = defaultdict(list)
    # Keep explicitly disputed records in the index so resolution can report
    # an ambiguous provenance conflict instead of disguising it as no result.
    # Unknown and secondary-only records are not valid settlement candidates.
    indexable = {"independently_verified", "conflict",
                 "unresolved_duplicate_secondary", "unresolved_duplicate_primary"}
    for row in matches:
        if not isinstance(row, dict) or row.get("_result_verification") not in indexable:
            continue
        required = ("comp", "date", "home", "away")
        if any(row.get(k) in (None, "") for k in required):
            continue
        try:
            date.fromisoformat(str(row["date"]))
        except (TypeError, ValueError):
            continue
        hg, ag = _validated_score(row.get("hg")), _validated_score(row.get("ag"))
        verification = row.get("_result_verification")
        unsafe_provenance = {
            "conflict", "unresolved_duplicate_secondary", "unresolved_duplicate_primary",
        }
        # Keep identity-valid disputed rows visible even when their score is
        # malformed; otherwise an old forecast can be mislabeled as having no
        # result and automatically voided instead of remaining under review.
        if (hg is None or ag is None) and verification not in unsafe_provenance:
            continue
        index[str(row["comp"])].append(row)
    return dict(index)


def resolve_result(entry: dict, index: dict, resolver: TeamResolver,
                   max_date_days: int = 2,
                   today_eat: date | None = None) -> dict:
    """Resolve only results that could have occurred by today; never settle future forecasts."""
    comp = str(entry.get("comp", ""))
    target_text = entry.get("date_eat")
    try:
        target = date.fromisoformat(str(target_text))
    except (TypeError, ValueError):
        return {"status": "not_found", "reason": "invalid_forecast_date"}
    if today_eat is not None and target > today_eat:
        return {"status": "not_found", "reason": "forecast_not_due"}
    home = resolver.resolve(comp, str(entry.get("home", "")))
    away = resolver.resolve(comp, str(entry.get("away", "")))
    if not home or not away:
        return {"status": "not_found", "reason": "team_identity_unresolved"}
    # Exact provider-scoped event IDs are stronger than date proximity. Use
    # them only when both the forecast and an independently verified result
    # carry the same provider ID; team orientation and competition still apply.
    forecast_event_id_values = defaultdict(set)
    for evidence in entry.get("source_evidence", []):
        if not isinstance(evidence, dict):
            continue
        provider = provider_key(evidence.get("provider") or evidence.get("source"))
        event_id = str(evidence.get("provider_event_id") or "").strip()
        if provider and event_id:
            forecast_event_id_values[provider].add(event_id)
    if any(len(values) > 1 for values in forecast_event_id_values.values()):
        return {"status": "ambiguous", "reason": "forecast_provider_event_identity_conflict"}
    forecast_event_ids = {
        provider: next(iter(values))
        for provider, values in forecast_event_id_values.items() if values
    }
    # Several independent providers may identify the same result row. Count
    # unique result records, not provider-ID matches, when testing uniqueness.
    event_matches = {}
    event_identity_conflict = False
    for row in index.get(comp, []):
        result_event_ids = {
            provider_key(provider): str(event_id).strip()
            for provider, event_id in (row.get("_provider_event_ids") or {}).items()
            if provider_key(provider) and str(event_id).strip()
        }
        conflicted_providers = {
            provider_key(provider)
            for provider in (row.get("_provider_event_id_conflicts") or [])
            if provider_key(provider)
        }
        for provider, event_id in forecast_event_ids.items():
            if provider in conflicted_providers:
                event_identity_conflict = True
                continue
            if str(result_event_ids.get(provider) or "").strip() == event_id:
                match = event_matches.setdefault(id(row), {"row": row, "providers": set()})
                match["providers"].add(provider)
    if event_identity_conflict:
        return {"status": "ambiguous", "reason": "provider_event_identity_conflict"}
    if event_matches:
        if len(event_matches) != 1:
            matched_rows = [match["row"] for match in event_matches.values()]
            return {
                "status": "ambiguous", "reason": "provider_event_id_not_unique",
                "candidate_count": len(matched_rows),
                "candidate_dates": sorted({str(row.get("date")) for row in matched_rows}),
            }
        match = next(iter(event_matches.values()))
        row = match["row"]
        provider = ",".join(sorted(match["providers"]))
        row_home = resolver.resolve(comp, str(row.get("home", "")))
        row_away = resolver.resolve(comp, str(row.get("away", "")))
        if row_home != home or row_away != away:
            return {"status": "ambiguous", "reason": "provider_event_team_mismatch"}
        if row.get("_result_verification") != "independently_verified":
            return {"status": "ambiguous", "reason": "provider_event_result_unverified"}
        try:
            match_date = date.fromisoformat(str(row["date"]))
        except (TypeError, ValueError):
            return {"status": "ambiguous", "reason": "provider_event_result_date_invalid"}
        if today_eat is not None and match_date > today_eat:
            return {"status": "not_found", "reason": "forecast_not_due"}
        return {
            "status": "settled", "date": match_date.isoformat(),
            "score": [int(row["hg"]), int(row["ag"])],
            "source": row.get("_result_source", "unclassified"),
            "verification": row.get("_result_verification", "unclassified"),
            "candidate_count": 1,
            "identity_match": "provider_event_id",
            "identity_provider": provider,
        }

    candidates = []
    later_outside_window = []
    for row in index.get(comp, []):
        if resolver.resolve(comp, str(row.get("home", ""))) != home:
            continue
        if resolver.resolve(comp, str(row.get("away", ""))) != away:
            continue
        try:
            match_date = date.fromisoformat(str(row["date"]))
        except (TypeError, ValueError):
            continue
        if today_eat is not None and match_date > today_eat:
            continue
        delta_days = (match_date - target).days
        if abs(delta_days) <= max_date_days:
            candidates.append(row)
        elif delta_days > max_date_days:
            # A later same-team result may be postponed, or a separate meeting.
            # Keep it for review; never widen the automatic settlement window.
            later_outside_window.append(row)
    if not candidates:
        if later_outside_window:
            return {
                "status": "ambiguous",
                "reason": "possible_reschedule_outside_window",
                "candidate_count": len(later_outside_window),
                "candidate_dates": sorted({str(row["date"]) for row in later_outside_window}),
            }
        return {"status": "not_found", "reason": "no_matching_result"}

    # If an in-window result and a later result share the same provider-scoped
    # event ID, they are observations of the same fixture, not two separate
    # meetings. Without a forecast event ID, do not settle the stale date row.
    def scoped_event_ids(row):
        return {
            (provider_key(provider), str(event_id).strip())
            for provider, event_id in (row.get("_provider_event_ids") or {}).items()
            if provider_key(provider) and str(event_id or "").strip()
        }

    candidate_ids = set().union(*(scoped_event_ids(row) for row in candidates))
    rescheduled_rows = [
        row for row in later_outside_window
        if candidate_ids & scoped_event_ids(row)
    ]
    if rescheduled_rows:
        return {
            "status": "ambiguous",
            "reason": "rescheduled_event_has_competing_dates",
            "candidate_count": len(candidates) + len(rescheduled_rows),
            "candidate_dates": sorted({
                str(row["date"]) for row in candidates + rescheduled_rows
            }),
        }

    # A matching score is not sufficient when its source reconciliation has
    # already identified a conflict or unresolved duplicate provider record.
    unsafe_provenance = {
        "conflict", "unresolved_duplicate_secondary", "unresolved_duplicate_primary",
    }
    if any(
        r.get("_result_verification") in unsafe_provenance
        or bool(r.get("_provider_event_id_conflicts"))
        for r in candidates
    ):
        return {
            "status": "ambiguous", "reason": "result_provenance_conflict",
            "candidate_count": len(candidates),
            "candidate_scores": sorted([
                list(x) for x in {
                    (_validated_score(r.get("hg")), _validated_score(r.get("ag")))
                    for r in candidates
                    if _validated_score(r.get("hg")) is not None
                    and _validated_score(r.get("ag")) is not None
                }
            ]),
            "invalid_score_candidate_count": sum(
                _validated_score(r.get("hg")) is None
                or _validated_score(r.get("ag")) is None
                for r in candidates
            ),
        }
    # Distinct IDs from the same provider prove that same-day/same-score
    # candidates are separate events, not duplicate observations. Without a
    # forecast event ID, never choose between those double-header candidates.
    provider_event_ids = defaultdict(set)
    for candidate in candidates:
        for provider, event_id in (candidate.get("_provider_event_ids") or {}).items():
            provider = provider_key(provider)
            event_id = str(event_id or "").strip()
            if provider and event_id:
                provider_event_ids[provider].add(event_id)
    if any(len(event_ids) > 1 for event_ids in provider_event_ids.values()):
        return {
            "status": "ambiguous", "reason": "multiple_result_event_identities",
            "candidate_count": len(candidates),
            "candidate_dates": sorted({str(row["date"]) for row in candidates}),
        }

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


def build_settlement_diagnostics(live: list[dict], index: dict, resolver: TeamResolver,
                                 max_date_days: int = 2, today_eat: date | None = None) -> dict:
    """Explain every pending ledger entry against the currently available result index.

    This is diagnostic only: it never changes ledger state or invents a score.
    """
    entries = []
    reason_counts = defaultdict(int)
    status_counts = defaultdict(int)
    lifecycle_counts = defaultdict(int)
    for entry in live:
        if entry.get("status") != "pending":
            continue
        outcome = resolve_result(
            entry, index, resolver, max_date_days=max_date_days,
            today_eat=today_eat,
        )
        status = outcome.get("status", "not_found")
        reason = outcome.get("reason", "unknown")
        status_counts[status] += 1
        if reason:
            reason_counts[reason] += 1

        comp = str(entry.get("comp", ""))
        home = resolver.resolve(comp, str(entry.get("home", "")))
        away = resolver.resolve(comp, str(entry.get("away", "")))
        try:
            target = date.fromisoformat(str(entry.get("date_eat", "")))
        except (TypeError, ValueError):
            target = None
        age_days = (today_eat - target).days if today_eat and target else None
        if target is None:
            lifecycle = "invalid_date"
        elif age_days is None:
            lifecycle = "age_unknown"
        elif age_days < 0:
            lifecycle = "upcoming"
        elif age_days == 0:
            lifecycle = "scheduled_today"
        elif age_days <= max_date_days:
            lifecycle = "awaiting_result"
        elif age_days <= 7:
            lifecycle = "delayed"
        else:
            lifecycle = "overdue"
        if status == "ambiguous":
            lifecycle = "ambiguous_review"
        elif reason == "team_identity_unresolved":
            lifecycle = "identity_review"
        lifecycle_counts[lifecycle] += 1

        candidates = []
        if home and away and target and not (today_eat is not None and target > today_eat):
            for row in index.get(comp, []):
                if resolver.resolve(comp, str(row.get("home", ""))) != home:
                    continue
                if resolver.resolve(comp, str(row.get("away", ""))) != away:
                    continue
                try:
                    result_date = date.fromisoformat(str(row.get("date", "")))
                    delta = (result_date - target).days
                except (TypeError, ValueError):
                    continue
                if today_eat is not None and result_date > today_eat:
                    continue
                if abs(delta) <= max_date_days or delta > max_date_days:
                    candidates.append({
                        "date": result_date.isoformat(),
                        "date_delta_days": delta,
                        "outside_matching_window": abs(delta) > max_date_days,
                        "score": [int(row["hg"]), int(row["ag"])],
                        "source": row.get("_result_source", "unclassified"),
                        "verification": row.get("_result_verification", "unclassified"),
                    })

        entries.append({
            "id": entry.get("id"),
            "comp": comp,
            "date_eat": entry.get("date_eat"),
            "home": entry.get("home"),
            "away": entry.get("away"),
            "status": status,
            "reason": reason,
            "age_days": age_days,
            "lifecycle": lifecycle,
            "candidate_count": len(candidates),
            "candidates": sorted(candidates, key=lambda x: (x["date"], x["source"], x["score"])),
        })

    total = len(entries)
    return {
        "schema": 1,
        "matching_window_days": max_date_days,
        "total_pending_checked": total,
        "would_settle": status_counts.get("settled", 0),
        "ambiguous": status_counts.get("ambiguous", 0),
        "not_found": status_counts.get("not_found", 0),
        "lifecycle_counts": dict(sorted(lifecycle_counts.items())),
        "delayed_or_overdue": lifecycle_counts.get("delayed", 0) + lifecycle_counts.get("overdue", 0),
        "needs_review": (lifecycle_counts.get("ambiguous_review", 0)
                         + lifecycle_counts.get("identity_review", 0)
                         + lifecycle_counts.get("invalid_date", 0)),
        "reason_counts": dict(sorted(reason_counts.items())),
        "entries": entries,
        "warning": "Diagnostic only. Scores are candidates from the current historical dataset; no score is asserted unless the settlement resolver uniquely accepts it.",
    }
