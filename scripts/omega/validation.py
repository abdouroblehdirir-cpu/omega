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


def _parse_kickoff(value: str | None) -> datetime | None:
    if not value or "T" not in value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
