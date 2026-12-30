"""Pure validation helpers shared by the OMEGA update pipeline and tests."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import re

PREDICTIONS_SCHEMA_VERSION = 2
PREDICTION_IDENTITY_STATUSES = frozenset({"resolved", "ambiguous", "unresolved"})


def validate_predictions_payload_contract(payload: dict) -> None:
    """Reject newly generated snapshots that omit fixture eligibility provenance.

    Legacy committed snapshots remain readable by the frontend, but every
    snapshot emitted by the current writer is explicitly versioned and must
    satisfy this contract before it can replace the last good JSON file.
    """
    if not isinstance(payload, dict):
        raise ValueError("predictions payload must be an object")
    if payload.get("schema_version") != PREDICTIONS_SCHEMA_VERSION:
        raise ValueError("predictions payload has an unsupported schema_version")
    fixtures = payload.get("fixtures")
    if not isinstance(fixtures, list):
        raise ValueError("predictions payload fixtures must be a list")
    required = ("verified", "identity_status", "selection_eligible", "source_conflicts")
    for index, fixture in enumerate(fixtures):
        label = fixture.get("id") if isinstance(fixture, dict) else None
        prefix = f"fixture {label or index}"
        if not isinstance(fixture, dict):
            raise ValueError(f"{prefix} must be an object")
        missing = [key for key in required if key not in fixture]
        if missing:
            raise ValueError(f"{prefix} missing required fields: {', '.join(missing)}")
        for key in ("verified", "selection_eligible"):
            if not isinstance(fixture[key], bool):
                raise ValueError(f"{prefix} field {key} must be boolean")
        if fixture["identity_status"] not in PREDICTION_IDENTITY_STATUSES:
            raise ValueError(f"{prefix} has invalid identity_status")
        if not isinstance(fixture["source_conflicts"], list):
            raise ValueError(f"{prefix} field source_conflicts must be a list")


def fixture_identity_key(competition: str, fixture_date: str,
                        home: str, away: str) -> tuple[str, str, str, str]:
    """Identify one fixture by competition, calendar date and oriented teams."""
    return (str(competition or ""), str(fixture_date or ""),
            str(home or ""), str(away or ""))


def fixture_association_decision(observation: dict, fixtures: list[dict],
                                   max_date_days: int = 1,
                                   max_kickoff_hours: int = 6) -> dict:
    """Choose only a unique, evidence-compatible existing fixture candidate.

    Provider event IDs are compared only inside their provider namespace. If a
    provider has already contributed to a candidate but cannot prove that the
    incoming observation is the same event, the candidate is ambiguous rather
    than silently reused. This helper never mutates fixture records.
    """
    try:
        incoming_day = date.fromisoformat(str(observation.get("date") or ""))
    except ValueError:
        return {"status": "ambiguous", "candidate_indices": [],
                "reason": "invalid_observation_date"}

    source = str(observation.get("source") or "")
    provider = provider_key(source)
    event_id = str(observation.get("provider_event_id") or "").strip()
    incoming_kickoff = _parse_kickoff(observation.get("kickoff_utc"))
    candidates = []
    uncertain = []
    schedule_conflicts = []
    quarantined = []

    for index, fixture in enumerate(fixtures or []):
        if (str(fixture.get("comp") or "") != str(observation.get("comp") or "")
                or str(fixture.get("home") or "") != str(observation.get("home") or "")
                or str(fixture.get("away") or "") != str(observation.get("away") or "")):
            continue

        if fixture.get("identity_status", "resolved") != "resolved":
            # Never attach new observations to an identity already quarantined.
            try:
                fixture_day = date.fromisoformat(str(fixture.get("date") or ""))
            except ValueError:
                continue
            if abs((fixture_day - incoming_day).days) <= max_date_days:
                quarantined.append(index)
            continue

        same_provider_rows = [
            row for row in fixture.get("source_observations", [])
            if provider_key(row.get("source")) == provider
        ]
        existing_ids = {
            str(row.get("provider_event_id") or "").strip()
            for row in same_provider_rows
            if str(row.get("provider_event_id") or "").strip()
        }

        # A provider-scoped event ID is stronger identity evidence than a
        # changed schedule. Preserve the association as ambiguous when the
        # same event ID reappears outside the ordinary date/time tolerance;
        # otherwise a rescheduled event could become a second resolved fixture.
        if same_provider_rows and event_id and existing_ids == {event_id}:
            try:
                fixture_day = date.fromisoformat(str(fixture.get("date") or ""))
            except ValueError:
                schedule_conflicts.append(index)
                continue
            fixture_kickoff = _parse_kickoff(fixture.get("kickoff_utc"))
            date_mismatch = abs((fixture_day - incoming_day).days) > max_date_days
            kickoff_mismatch = (
                incoming_kickoff and fixture_kickoff
                and abs(incoming_kickoff - fixture_kickoff)
                > timedelta(hours=max_kickoff_hours)
            )
            if date_mismatch or kickoff_mismatch:
                schedule_conflicts.append(index)
            else:
                candidates.append(index)
            continue

        try:
            fixture_day = date.fromisoformat(str(fixture.get("date") or ""))
        except ValueError:
            continue
        if abs((fixture_day - incoming_day).days) > max_date_days:
            continue

        fixture_kickoff = _parse_kickoff(fixture.get("kickoff_utc"))
        if (incoming_kickoff and fixture_kickoff
                and abs(incoming_kickoff - fixture_kickoff) > timedelta(hours=max_kickoff_hours)):
            continue

        if same_provider_rows:
            if existing_ids and event_id and event_id not in existing_ids:
                # Different IDs from the same provider are distinct event evidence.
                continue
            # Missing IDs cannot establish whether this is a repeated feed
            # row or a second event. Quarantine rather than guess.
            uncertain.append(index)
            continue

        candidates.append(index)

    if quarantined:
        return {"status": "ambiguous",
                "candidate_indices": sorted(set(candidates + uncertain + schedule_conflicts + quarantined)),
                "reason": "candidate_identity_already_ambiguous"}
    if schedule_conflicts:
        return {"status": "ambiguous",
                "candidate_indices": sorted(set(candidates + uncertain + schedule_conflicts)),
                "reason": "same_provider_event_schedule_conflict"}
    plausible = sorted(set(candidates + uncertain))
    if uncertain:
        return {"status": "ambiguous", "candidate_indices": plausible,
                "reason": "same_provider_event_identity_unproven"}
    if len(candidates) > 1:
        return {"status": "ambiguous", "candidate_indices": sorted(candidates),
                "reason": "multiple_fixture_candidates"}
    if len(candidates) == 1:
        return {"status": "matched", "candidate_indices": candidates,
                "reason": "unique_fixture_candidate"}
    return {"status": "new", "candidate_indices": [],
            "reason": "no_compatible_fixture_candidate"}


def source_contributed(status: dict) -> bool:
    """Return True only when a successful feed supplied usable fixture records."""
    count = status.get("resolved", status.get("matched", status.get("fixtures", 0)))
    try:
        return bool(status.get("ok")) and int(count or 0) > 0
    except (TypeError, ValueError):
        return False


def provider_key(source_name: str) -> str:
    """Collapse aliases and endpoints belonging to one upstream provider."""
    name = str(source_name or "").strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "thesportsdb_next": "thesportsdb",
        "the_sports_db": "thesportsdb",
        "the_sports_db_next": "thesportsdb",
        "openligadb_verification": "openligadb",
        "fixturedownload_com": "fixturedownload",
    }
    return aliases.get(name, name)



def exclude_conflicted_provider_sources(source_values: dict[str, str],
                                        conflicts: list[dict]) -> dict[str, str]:
    """Remove a provider's corroboration vote when its own observations conflict."""
    conflicted = {str(item.get("provider") or "") for item in conflicts}
    return {
        name: observed for name, observed in source_values.items()
        if provider_key(name) not in conflicted
    }


def independent_source_count(source_statuses: dict[str, dict]) -> int:
    """Count successful fixture providers, not endpoints, in pipeline status."""
    providers = {
        provider_key(name)
        for name, status in source_statuses.items()
        if source_contributed(status)
    }
    return len(providers)


def agreeing_sources(source_values: dict[str, str], max_date_days: int = 1,
                     max_kickoff_hours: int = 6) -> list[str]:
    """Compatibility wrapper returning only agreeing independent providers."""
    return reconcile_fixture_sources(
        source_values, max_date_days=max_date_days,
        max_kickoff_hours=max_kickoff_hours
    )["agreeing"]


def reconcile_fixture_sources(source_values: dict[str, str], max_date_days: int = 1,
                               max_kickoff_hours: int = 6) -> dict:
    """Return independent corroboration and explicit invalid/conflicting observations.

    Each provider contributes at most once. Date-only observations can corroborate
    a date but cannot establish a kickoff time. Malformed timestamps are never
    silently downgraded to date-only evidence.
    """
    result = {"agreeing": [], "conflicts": []}
    if not source_values:
        return result

    # Mapping insertion order must not decide which provider becomes the
    # reconciliation anchor. Use a stable provider/source/value ordering.
    def source_order(item):
        name = str(item[0])
        # Preserve the explicit primary anchor convention, then use a stable
        # provider order. For duplicate endpoints, retain the preferred *_next
        # endpoint label used by the existing public evidence contract.
        # The collector's declared primary feed is named "football-data".
        # Recognize that canonical provider name as primary as well as explicit
        # legacy "*primary*" labels; otherwise fixturedownload sorts ahead of it.
        primary_rank = 0 if (
            "primary" in name.lower() or provider_key(name) == "football_data"
        ) else 1
        endpoint_rank = 0 if name.lower().endswith("_next") else 1
        return (primary_rank, provider_key(name), endpoint_rank, name, str(item[1] or ""))

    observations = sorted(source_values.items(), key=source_order)
    first_name, first_value = observations[0]
    first_value = first_value or ""
    primary_date = first_value[:10]
    try:
        primary_day = date.fromisoformat(primary_date)
    except (TypeError, ValueError):
        result["conflicts"].append({
            "source": first_name, "provider": provider_key(first_name),
            "reason": "invalid_date", "observed": first_value,
        })
        observations = observations[1:]
        if not observations:
            return result
        # Use the first valid date as the comparison anchor, but do not count
        # the malformed primary observation as corroborating evidence.
        anchor = None
        for name, value in observations:
            try:
                anchor = date.fromisoformat((value or "")[:10])
                break
            except (TypeError, ValueError):
                continue
        if anchor is None:
            for name, value in observations:
                result["conflicts"].append({
                    "source": name, "provider": provider_key(name),
                    "reason": "invalid_date", "observed": value,
                })
            return result
        primary_day = anchor
        primary_kickoff = None
        seen_providers = set()
    else:
        primary_kickoff = _parse_kickoff(first_value)
        if "T" in first_value and primary_kickoff is None:
            result["conflicts"].append({
                "source": first_name, "provider": provider_key(first_name),
                "reason": "invalid_kickoff", "observed": first_value,
            })
            primary_kickoff = None
            seen_providers = {provider_key(first_name)}
        else:
            result["agreeing"].append(first_name)
            seen_providers = {provider_key(first_name)}

    accepted_kickoffs = [primary_kickoff] if primary_kickoff else []
    for name, value in observations[1:] if observations[0][0] == first_name else observations:
        provider = provider_key(name)
        if not provider or provider in seen_providers:
            continue
        observed = value or ""
        try:
            source_day = date.fromisoformat(observed[:10])
        except (TypeError, ValueError):
            result["conflicts"].append({
                "source": name, "provider": provider,
                "reason": "invalid_date", "observed": value,
            })
            continue
        if abs((source_day - primary_day).days) > max_date_days:
            result["conflicts"].append({
                "source": name, "provider": provider,
                "reason": "date_mismatch", "observed": value,
            })
            continue
        source_kickoff = _parse_kickoff(observed)
        if "T" in observed and source_kickoff is None:
            result["conflicts"].append({
                "source": name, "provider": provider,
                "reason": "invalid_kickoff", "observed": value,
            })
            continue
        if source_kickoff and any(
            abs(source_kickoff - accepted) > timedelta(hours=max_kickoff_hours)
            for accepted in accepted_kickoffs
        ):
            result["conflicts"].append({
                "source": name, "provider": provider,
                "reason": "kickoff_mismatch", "observed": value,
            })
            continue
        result["agreeing"].append(name)
        seen_providers.add(provider)
        if source_kickoff:
            accepted_kickoffs.append(source_kickoff)
    return result


def fixture_identity_status_after_conflicts(identity_status: str,
                                            conflicts: list[dict]) -> str:
    """Quarantine fixture identity when one provider reports multiple event IDs."""
    if any(item.get("reason") == "provider_internal_event_id_conflict"
           for item in conflicts or []):
        return "ambiguous"
    return identity_status


def provider_observation_conflicts(observations: list[dict], max_date_days: int = 1,
                                   max_kickoff_hours: int = 6) -> list[dict]:
    """Flag contradictory dates/times published by the same upstream provider.

    Repeated identical observations are harmless. Date-only and timed records
    on the same date can coexist; two published kickoff times must be compatible.
    A provider with any internal conflict is excluded from fixture corroboration.
    """
    grouped: dict[str, list[dict]] = {}
    for item in observations or []:
        provider = provider_key(item.get("source"))
        if provider:
            grouped.setdefault(provider, []).append(item)

    conflicts = []
    for provider in sorted(grouped):
        rows = sorted(
            grouped[provider],
            key=lambda row: (
                str(row.get("observed") or ""),
                str(row.get("source") or ""),
                str(row.get("provider_event_id") or ""),
            ),
        )
        valid = []
        for row in rows:
            observed = str(row.get("observed") or "")
            try:
                day = date.fromisoformat(observed[:10])
            except (TypeError, ValueError):
                conflicts.append({
                    "source": row.get("source"), "provider": provider,
                    "reason": "provider_internal_invalid_date", "observed": observed,
                })
                continue
            kickoff = _parse_kickoff(observed)
            if "T" in observed and kickoff is None:
                conflicts.append({
                    "source": row.get("source"), "provider": provider,
                    "reason": "provider_internal_invalid_kickoff", "observed": observed,
                })
                continue
            valid.append((row, day, kickoff))

        # Canonical order makes diagnostics stable even when feed rows arrive
        # in a different order. Date consistency is a range check, not an
        # anchor-row comparison: every pair must be within the allowed span.
        valid.sort(key=lambda item: (
            item[1], item[2] or datetime.min.replace(tzinfo=timezone.utc),
            str(item[0].get("source") or ""),
            str(item[0].get("provider_event_id") or ""),
        ))

        # Provider event IDs are namespaced to their upstream provider. If
        # one grouped fixture contains multiple distinct IDs from that provider,
        # do not let the provider cast a corroboration vote for this row.
        event_ids = {
            str(row.get("provider_event_id") or "").strip()
            for row, _, _ in valid
            if str(row.get("provider_event_id") or "").strip()
        }
        if len(event_ids) > 1:
            for row, _, _ in valid:
                conflicts.append({
                    "source": row.get("source"), "provider": provider,
                    "reason": "provider_internal_event_id_conflict",
                    "observed": row.get("observed"),
                })

        if len(valid) < 2:
            continue
        kickoffs = [item[2] for item in valid if item[2] is not None]
        date_conflict = (valid[-1][1] - valid[0][1]).days > max_date_days
        kickoff_conflict = any(
            abs(left - right) > timedelta(hours=max_kickoff_hours)
            for index, left in enumerate(kickoffs)
            for right in kickoffs[index + 1:]
        )
        if date_conflict or kickoff_conflict:
            reason = "provider_internal_date_conflict" if date_conflict else "provider_internal_kickoff_conflict"
            for row, _, _ in valid:
                conflicts.append({
                    "source": row.get("source"), "provider": provider,
                    "reason": reason, "observed": row.get("observed"),
                })
    return sorted(conflicts, key=lambda item: (
        str(item.get("provider") or ""),
        str(item.get("source") or ""),
        str(item.get("reason") or ""),
        str(item.get("observed") or ""),
    ))


def reversed_fixture_duplicate_candidates(fixtures: list[dict],
                                          max_kickoff_hours: int = 6) -> list[dict]:
    """Find same-competition/date fixtures with the same teams reversed.

    This is a review signal, not an instruction to merge: a genuine double-header
    or inconsistent competition metadata must remain distinguishable.
    """
    groups: dict[tuple, list[tuple[int, dict]]] = {}
    for index, fixture in enumerate(fixtures or []):
        comp = fixture.get("comp")
        day = fixture.get("date_eat") or fixture.get("date")
        home, away = fixture.get("home"), fixture.get("away")
        if not all(isinstance(value, str) and value.strip()
                   for value in (comp, day, home, away)):
            continue
        if home == away:
            continue
        pair = tuple(sorted((home, away)))
        groups.setdefault((comp, day, pair), []).append((index, fixture))

    candidates = []
    for (comp, day, _), rows in groups.items():
        for position, (left_index, left) in enumerate(rows):
            for right_index, right in rows[position + 1:]:
                if left.get("home") != right.get("away") or left.get("away") != right.get("home"):
                    continue
                left_kickoff = _parse_kickoff(left.get("kickoff_utc"))
                right_kickoff = _parse_kickoff(right.get("kickoff_utc"))
                if (left_kickoff and right_kickoff
                        and abs(left_kickoff - right_kickoff) > timedelta(hours=max_kickoff_hours)):
                    continue
                candidates.append({
                    "left_index": left_index, "right_index": right_index,
                    "competition": comp, "date": day,
                    "reason": "reversed_home_away_duplicate_review",
                })
    return candidates

def _parse_kickoff(value: str | None) -> datetime | None:
    if not value or "T" not in value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def confirmed_fixture_kickoff(source_values: dict[str, str], agreeing: list[str]) -> str | None:
    """Choose a kickoff only from providers accepted by fixture reconciliation."""
    accepted = set(agreeing or [])
    for source, observed in sorted(
        source_values.items(),
        key=lambda item: (
            0 if (
                "primary" in str(item[0]).lower()
                or provider_key(item[0]) == "football_data"
            ) else 1,
            provider_key(item[0]),
            0 if str(item[0]).lower().endswith("_next") else 1,
            str(item[0]),
            str(item[1] or ""),
        ),
    ):
        if source in accepted and _parse_kickoff(observed):
            return observed
    return None




_SCORE_TEXT = re.compile(r"(?:0|[1-9][0-9]*)\Z", re.ASCII)


def _result_score(value):
    """Parse a canonical non-negative score without truncating or coercing booleans."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, str) and _SCORE_TEXT.fullmatch(value):
        return int(value)
    return None


def reconcile_result_records(primary_matches: list[dict], secondary_matches: list[dict]) -> list[dict]:
    """Attach exact-match verification from one or more independent result providers.

    Records must already use canonical competition/team names and ISO dates.
    Existing verification is preserved when a later provider has no matching row.
    """
    index: dict[tuple, list[dict]] = {}
    for row in secondary_matches:
        key = (row.get("comp"), row.get("date"), row.get("home"), row.get("away"))
        if all(key):
            index.setdefault(key, []).append(row)

    reconciled = []
    for original in primary_matches:
        row = dict(original)
        key = (row.get("comp"), row.get("date"), row.get("home"), row.get("away"))
        candidates = index.get(key, [])
        sources = set(row.get("_result_sources") or
                      [row.get("_result_source") or "unknown"])
        previous = row.get("_result_verification", "single_source")

        if len(candidates) == 1:
            other = candidates[0]
            # Preserve provider-scoped event identity only when the exact
            # competition/date/team result row has one unambiguous counterpart.
            event_ids = {}
            event_id_conflicts = {
                provider_key(provider)
                for provider in (row.get("_provider_event_id_conflicts") or [])
                if provider_key(provider)
            }
            # Normalize the primary record before reconciliation. Provider
            # aliases are one identity namespace; retaining raw alias keys can
            # otherwise hide conflicting IDs or overwrite one nondeterministically.
            for raw_provider, raw_event_id in (row.get("_provider_event_ids") or {}).items():
                provider = provider_key(raw_provider)
                event_id = str(raw_event_id or "").strip()
                if not provider or not event_id or provider in event_id_conflicts:
                    continue
                previous_id = event_ids.get(provider)
                if previous_id is not None and previous_id != event_id:
                    event_ids.pop(provider, None)
                    event_id_conflicts.add(provider)
                else:
                    event_ids[provider] = event_id
            for provider, event_id in (other.get("_provider_event_ids") or {}).items():
                provider = provider_key(provider)
                event_id = str(event_id).strip()
                if not provider or not event_id:
                    continue
                previous_id = event_ids.get(provider)
                if previous_id is not None and str(previous_id) != event_id:
                    event_ids.pop(provider, None)
                    event_id_conflicts.add(provider)
                elif provider not in event_id_conflicts:
                    event_ids[provider] = event_id
            row["_provider_event_ids"] = dict(sorted(event_ids.items()))
            if event_id_conflicts:
                row["_provider_event_id_conflicts"] = sorted(event_id_conflicts)
            other_sources = set(other.get("_result_sources") or
                                [other.get("_result_source") or "OpenLigaDB"])
            sources.update(other_sources)
            # Aliases and endpoints from the same upstream provider are not
            # independent corroboration. Count normalized provider identities,
            # not raw source labels, before upgrading provenance.
            providers = {provider_key(source) for source in sources if provider_key(source)}
            primary_score = (_result_score(row.get("hg")), _result_score(row.get("ag")))
            secondary_score = (_result_score(other.get("hg")), _result_score(other.get("ag")))
            same_score = (
                None not in primary_score
                and None not in secondary_score
                and primary_score == secondary_score
            )
            if not same_score or previous == "conflict" or event_id_conflicts:
                row["_result_verification"] = "conflict"
                if event_id_conflicts and previous != "conflict":
                    row["_result_conflict_reason"] = "provider_event_id_conflict"
            elif len(providers) >= 2:
                row["_result_verification"] = "independently_verified"
                row["_result_source"] = "+".join(sorted(sources))
        elif len(candidates) > 1:
            providers = sorted({str(item.get("_result_source") or "OpenLigaDB")
                                for item in candidates})
            row["_result_ambiguous_sources"] = providers
            candidate_scores = [
                (_result_score(item.get("hg")), _result_score(item.get("ag")))
                for item in candidates
            ]
            if any(None in score for score in candidate_scores):
                if previous != "conflict":
                    row["_result_verification"] = "conflict"
                    row["_result_conflict_reason"] = "ambiguous_secondary_invalid_score"
            elif len(set(candidate_scores)) > 1:
                # Even when an earlier provider corroborated the primary score,
                # a later provider's internally contradictory rows are material
                # evidence and must not be hidden by the earlier verified state.
                if previous != "conflict":
                    row["_result_verification"] = "conflict"
                    row["_result_conflict_reason"] = "ambiguous_secondary_score_disagreement"
            elif previous != "independently_verified" and previous != "conflict":
                row["_result_verification"] = "unresolved_duplicate_secondary"

        row["_result_sources"] = sorted(sources)
        reconciled.append(row)
    return reconciled

def eligible_result_records(matches: list[dict]) -> list[dict]:
    """Return only provenance-acceptable records with strictly valid full-time scores.

    Single-source records remain usable but explicitly unverified; independently
    corroborated records are also eligible. Conflicted, duplicate-ambiguous,
    secondary-only, unclassified, or malformed-score records are retained
    elsewhere for audit, but must not train models or settle live forecasts.
    """
    allowed = {"single_source", "independently_verified"}
    return [
        row for row in matches
        if (
            isinstance(row, dict)
            and row.get("_result_verification") in allowed
            and _result_score(row.get("hg")) is not None
            and _result_score(row.get("ag")) is not None
        )
    ]


def result_provenance_summary(matches: list[dict]) -> dict:
    """Summarize score provenance without treating a single feed as independent verification."""
    total = len(matches)
    providers = sorted({source for m in matches for source in (m.get("_result_sources") or [m.get("_result_source") or "unknown"])})
    verified = sum(
        1 for m in matches
        if m.get("_result_verification") == "independently_verified"
        and _result_score(m.get("hg")) is not None
        and _result_score(m.get("ag")) is not None
    )
    conflicts = sum(1 for m in matches if m.get("_result_verification") == "conflict")
    invalid_scores = sum(
        1 for m in matches
        if _result_score(m.get("hg")) is None or _result_score(m.get("ag")) is None
    )
    model_eligible = len(eligible_result_records(matches))
    duplicate = sum(1 for m in matches if m.get("_result_verification") == "unresolved_duplicate_secondary")
    duplicate_primary = sum(1 for m in matches if m.get("_result_verification") == "unresolved_duplicate_primary")
    unknown = sum(1 for m in matches if m.get("_result_verification") not in
                  {"single_source", "independently_verified", "conflict",
                   "unresolved_duplicate_secondary", "unresolved_duplicate_primary"})
    single_source = sum(
        1 for m in matches if m.get("_result_verification") == "single_source"
    )
    status = (
        "unavailable" if total == 0
        else "independently_verified" if verified == total
        else "mixed" if verified > 0
        else "single_source" if single_source == total
        else "unverified"
    )
    return {
        "total": total,
        "model_eligible": model_eligible,
        "excluded_from_model_use": total - model_eligible,
        "invalid_score_records": invalid_scores,
        "independently_verified": verified,
        "single_source": single_source,
        "conflicts": conflicts,
        "unresolved_duplicate_secondary": duplicate,
        "unresolved_duplicate_primary": duplicate_primary,
        "unclassified": unknown,
        "providers": providers,
        "status": status,
        "coverage_pct": round(100.0 * verified / total, 2) if total else None,
        "warning": "Only exact competition/date/home/away matches with a matching regulation-time score are independently verified. Unmatched and ambiguous records remain unverified.",
        "attribution": "Contains information from OpenLigaDB (ODbL v1.0) and, where listed, OpenFootball (public domain).",
        "licenses": {"OpenLigaDB": "https://opendatacommons.org/licenses/odbl/1-0/", "OpenFootball": "https://github.com/openfootball/football.json"}
    }


def wilson_interval(successes: int, total: int, z: float = 1.959963984540054):
    """Return a two-sided Wilson score interval for a binomial proportion.

    Returns None when the sample is empty or counts are invalid.
    """
    try:
        successes, total, z = int(successes), int(total), float(z)
    except (TypeError, ValueError):
        return None
    if total <= 0 or successes < 0 or successes > total or z <= 0:
        return None
    p = successes / total
    z2 = z * z
    denom = 1.0 + z2 / total
    center = (p + z2 / (2.0 * total)) / denom
    margin = z * ((p * (1.0 - p) / total + z2 / (4.0 * total * total)) ** 0.5) / denom
    lower, upper = center - margin, center + margin
    return [0.0 if lower <= 1e-12 else max(0.0, lower),
            1.0 if upper >= 1.0 - 1e-12 else min(1.0, upper)]
