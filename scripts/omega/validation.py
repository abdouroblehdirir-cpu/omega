"""Pure validation helpers shared by the OMEGA update pipeline and tests."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone


def source_contributed(status: dict) -> bool:
    """Return True only when a successful feed supplied usable fixture records."""
    count = status.get("resolved", status.get("matched", status.get("fixtures", 0)))
    try:
        return bool(status.get("ok")) and int(count or 0) > 0
    except (TypeError, ValueError):
        return False


def _provider_key(source_name: str) -> str:
    """Collapse multiple endpoints from one provider into one independent source."""
    aliases = {
        "thesportsdb_next": "thesportsdb",
    }
    return aliases.get(source_name, source_name)


def independent_source_count(source_statuses: dict[str, dict]) -> int:
    """Count successful fixture providers, not endpoints, in pipeline status."""
    providers = {
        _provider_key(name)
        for name, status in source_statuses.items()
        if source_contributed(status)
    }
    return len(providers)


def agreeing_sources(source_values: dict[str, str], max_date_days: int = 1,
                     max_kickoff_hours: int = 6) -> list[str]:
    """Keep independent sources agreeing with the first source on date and available kickoff times.

    A date-only feed can confirm the fixture date, but it cannot contradict a
    kickoff time it does not publish. Times are expected in UTC ISO format.
    Multiple endpoints belonging to the same provider count only once.
    """
    if not source_values:
        return []

    _, primary_value = next(iter(source_values.items()))
    primary_date = (primary_value or "")[:10]
    if not primary_date:
        return []

    primary_kickoff = _parse_kickoff(primary_value)
    agree = []
    accepted_kickoffs = []
    seen_providers = set()
    for name, value in source_values.items():
        provider = _provider_key(name)
        if provider in seen_providers:
            continue
        source_date = (value or "")[:10]
        if not source_date:
            continue
        try:
            date_diff = abs((date.fromisoformat(source_date) -
                             date.fromisoformat(primary_date)).days)
        except ValueError:
            continue
        if date_diff > max_date_days:
            continue

        source_kickoff = _parse_kickoff(value)
        if source_kickoff and any(
            abs(source_kickoff - accepted) > timedelta(hours=max_kickoff_hours)
            for accepted in accepted_kickoffs
        ):
            continue
        agree.append(name)
        seen_providers.add(provider)
        if source_kickoff:
            accepted_kickoffs.append(source_kickoff)
    return agree



def reconcile_fixture_sources(source_values: dict[str, str], max_date_days: int = 1,
                              max_kickoff_hours: int = 6) -> dict:
    """Return independent corroboration and explicit conflicts for fixture observations.

    Each provider contributes at most once. A date-only observation can corroborate
    the date but cannot establish or contradict a kickoff time.
    """
    if not source_values:
        return {"agreeing": [], "conflicts": []}
    first_name, first_value = next(iter(source_values.items()))
    primary_date = (first_value or "")[:10]
    try:
        date.fromisoformat(primary_date)
    except (TypeError, ValueError):
        return {"agreeing": [], "conflicts": []}

    agreeing = [first_name]
    accepted_kickoffs = []
    primary_kickoff = _parse_kickoff(first_value)
    if primary_kickoff:
        accepted_kickoffs.append(primary_kickoff)
    seen_providers = {_provider_key(first_name)}
    conflicts = []

    for name, value in list(source_values.items())[1:]:
        provider = _provider_key(name)
        if provider in seen_providers:
            continue
        source_date = (value or "")[:10]
        try:
            date_diff = abs((date.fromisoformat(source_date) -
                             date.fromisoformat(primary_date)).days)
        except (TypeError, ValueError):
            conflicts.append({"source": name, "provider": provider,
                              "reason": "invalid_date", "observed": value})
            continue
        if date_diff > max_date_days:
            conflicts.append({"source": name, "provider": provider,
                              "reason": "date_mismatch", "observed": value})
            continue

        source_kickoff = _parse_kickoff(value)
        if source_kickoff and any(
            abs(source_kickoff - accepted) > timedelta(hours=max_kickoff_hours)
            for accepted in accepted_kickoffs
        ):
            conflicts.append({"source": name, "provider": provider,
                              "reason": "kickoff_mismatch", "observed": value})
            continue
        agreeing.append(name)
        seen_providers.add(provider)
        if source_kickoff:
            accepted_kickoffs.append(source_kickoff)

    return {"agreeing": agreeing, "conflicts": conflicts}

def _parse_kickoff(value: str | None) -> datetime | None:
    if not value or "T" not in value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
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
            provider = str(other.get("_result_source") or "OpenLigaDB")
            sources.add(provider)
            try:
                same_score = (int(row["hg"]), int(row["ag"])) == (
                    int(other["hg"]), int(other["ag"]))
            except (KeyError, TypeError, ValueError):
                same_score = False
            row["_result_verification"] = (
                "conflict" if not same_score or previous == "conflict"
                else "independently_verified"
            )
            if same_score and row["_result_verification"] == "independently_verified":
                row["_result_source"] = "+".join(sorted(sources))
        elif len(candidates) > 1:
            providers = sorted({str(item.get("_result_source") or "OpenLigaDB")
                                for item in candidates})
            row["_result_ambiguous_sources"] = providers
            if previous != "independently_verified":
                row["_result_verification"] = "unresolved_duplicate_secondary"

        row["_result_sources"] = sorted(sources)
        reconciled.append(row)
    return reconciled

def result_provenance_summary(matches: list[dict]) -> dict:
    """Summarize score provenance without treating a single feed as independent verification."""
    total = len(matches)
    providers = sorted({source for m in matches for source in (m.get("_result_sources") or [m.get("_result_source") or "unknown"])})
    verified = sum(1 for m in matches if m.get("_result_verification") == "independently_verified")
    conflicts = sum(1 for m in matches if m.get("_result_verification") == "conflict")
    duplicate = sum(1 for m in matches if m.get("_result_verification") == "unresolved_duplicate_secondary")
    unknown = sum(1 for m in matches if m.get("_result_verification") not in
                  {"single_source", "independently_verified", "conflict", "unresolved_duplicate_secondary"})
    return {
        "total": total,
        "independently_verified": verified,
        "single_source": sum(1 for m in matches if m.get("_result_verification") == "single_source"),
        "conflicts": conflicts,
        "unresolved_duplicate_secondary": duplicate,
        "unclassified": unknown,
        "providers": providers,
        "status": "single_source" if total and verified == 0 else ("mixed" if verified < total else "independently_verified"),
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
