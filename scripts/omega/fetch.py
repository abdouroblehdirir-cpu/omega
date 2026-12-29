"""OMEGA data layer: free public football data sources (no API keys, no fees).

Sources
-------
* football-data.co.uk  : historical results + odds (22 European divisions, 2013-2027)
                         and all-season result/odds files for 16 more countries.
* football-data.co.uk  : fixtures.csv (upcoming fixtures with bookmaker odds).
* openfootball (GitHub): free public JSON season fixtures (8 top divisions).
* TheSportsDB (free key): daily soccer events for other competitions.
* OpenLigaDB (free)    : Bundesliga fixtures, used only to verify D1 fixtures.
"""
from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import tempfile
import threading
import time
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import config as C
from .validation import provider_key, reconcile_result_records

EAT = ZoneInfo(C.EAT)
UK = ZoneInfo(C.UK_TZ)

_local = threading.local()


def _opener():
    if not hasattr(_local, "opener"):
        _local.opener = urllib.request.build_opener()
    return _local.opener


def http_get(url: str, timeout: int = 30, retries: int = 2) -> str:
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": C.USER_AGENT, "Accept": "*/*"})
            with _opener().open(req, timeout=timeout) as r:
                raw = r.read()
            return raw.decode("utf-8-sig", errors="replace")
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(0.6 * (attempt + 1))
    raise RuntimeError(f"GET failed {url}: {last}")


def cached_get(url: str, cache_name: str, max_age_h: float = 12.0, fresh: bool = False) -> str:
    """Read only a readable, non-future cache entry; refresh atomically otherwise."""
    path = C.CACHE_DIR / cache_name
    if not fresh:
        try:
            age_h = (time.time() - path.stat().st_mtime) / 3600.0
            if 0 <= age_h <= max_age_h:
                return path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            # Missing, unreadable, or concurrently replaced cache: fetch a new copy.
            pass

    # A failed request raises; stale cache is deliberately never used as a fallback.
    txt = http_get(url)
    temp_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as cache_file:
            temp_path = cache_file.name
            cache_file.write(txt)
            cache_file.flush()
            os.fsync(cache_file.fileno())
        os.replace(temp_path, path)
    except OSError:
        # Cache persistence is best-effort; the successfully fetched payload remains usable.
        if temp_path:
            try:
                os.unlink(temp_path)
            except OSError:
                pass
    return txt


# --------------------------------------------------------------- helpers -----
def _num(row: dict, keys, minimum: float = 1.0):
    """Return a finite numeric value strictly above the supplied lower bound."""
    for k in keys:
        v = row.get(k)
        if v is None:
            continue
        v = str(v).strip()
        if not v:
            continue
        try:
            x = float(v)
        except (TypeError, ValueError):
            continue
        if math.isfinite(x) and x > minimum:
            return round(x, 4)
    return None


def _odds_triplet(row: dict, families: tuple[tuple[str, str, str], ...]) -> list[float | None]:
    """Select one complete 1X2 odds family; never mix columns or bookmakers."""
    for family in families:
        values = [_num(row, (column,)) for column in family]
        if all(value is not None for value in values):
            return values
    return [None, None, None]


def _ddmmyyyy(s: str) -> str | None:
    s = (s or "").strip()
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def to_utc(date_str: str, time_str: str | None, tz_name: str) -> str | None:
    """Convert an unambiguous local kickoff to UTC; reject DST gaps/folds."""
    if not date_str or not time_str:
        return None
    try:
        local_date = datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
        clock = time_str.strip()
        if not re.fullmatch(r"(?:[01]?\d|2[0-3]):[0-5]\d", clock):
            return None
        hh, mm = (int(part) for part in clock.split(":"))
        naive = datetime.combine(local_date, datetime.min.time()).replace(hour=hh, minute=mm)
        zone = ZoneInfo(tz_name)
        candidates = []
        for fold in (0, 1):
            local = naive.replace(tzinfo=zone, fold=fold)
            utc = local.astimezone(timezone.utc)
            # A round trip detects nonexistent wall times; distinct valid offsets
            # detect ambiguous wall times. Neither case is safe to guess.
            if utc.astimezone(zone).replace(tzinfo=None) == naive:
                candidates.append(utc)
        unique = {candidate for candidate in candidates}
        if len(unique) != 1:
            return None
        return next(iter(unique)).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError, KeyError):
        return None


# --------------------------------------------------------------- history -----
def _validate_fd_csv_schema(text: str, required: tuple[str, ...], source: str) -> None:
    """Reject HTTP-success payloads that are not the expected football-data CSV schema."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"{source}: empty CSV response")
    reader = csv.DictReader(io.StringIO(text.lstrip(chr(0xFEFF))))
    headers = [str(name).strip() for name in (reader.fieldnames or []) if name is not None]
    if not headers:
        raise ValueError(f"{source}: missing CSV header")
    missing = [name for name in required if name not in headers]
    if missing:
        raise ValueError(f"{source}: invalid CSV schema; missing columns: {', '.join(missing)}")

def _goal_count(value: object) -> int | None:
    """Parse a canonical non-negative integer score without numeric coercion."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, str) and re.fullmatch(r"(?:0|[1-9][0-9]*)", value, flags=re.ASCII):
        return int(value)
    return None


def _optional_count(value: object) -> int | None:
    """Parse optional non-negative count statistics; malformed values stay missing."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, str):
        raw = value.strip()
        if re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.0+)?", raw, flags=re.ASCII):
            return int(raw.split(".", 1)[0])
    return None


def _consistent_shot_pair(shots: int | None, on_target: int | None) -> tuple[int | None, int | None]:
    """Reject a shot pair when on-target attempts exceed total attempts."""
    if shots is not None and on_target is not None and on_target > shots:
        return None, None
    return shots, on_target


def _parse_fd_season(text: str, code: str) -> list[dict]:
    name_en, name_fr, c_en, c_fr = C.MAIN_LEAGUES[code]
    out = []
    for row in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))):
        d = _ddmmyyyy(row.get("Date", ""))
        hg_i, ag_i = _goal_count(row.get("FTHG")), _goal_count(row.get("FTAG"))
        home, away = (row.get("HomeTeam") or "").strip(), (row.get("AwayTeam") or "").strip()
        if not _valid_fixture_fields(d, home, away) or hg_i is None or ag_i is None:
            continue
        hs = row.get("HS", "")
        as_ = row.get("AS", "")
        hst = row.get("HST", "")
        ast = row.get("AST", "")
        hs, hst = _consistent_shot_pair(_optional_count(hs), _optional_count(hst))
        as_, ast = _consistent_shot_pair(_optional_count(as_), _optional_count(ast))
        out.append({
            "comp": code, "date": d, "home": home, "away": away, "hg": hg_i, "ag": ag_i,
            "_result_source": "football-data.co.uk", "_result_verification": "single_source",
            "hs": hs,
            "as": as_,
            "hst": hst,
            "ast": ast,
            "odd_h": _odds_triplet(row, (("AvgH", "AvgD", "AvgA"), ("BbAvH", "BbAvD", "BbAvA"), ("AvgCH", "AvgCD", "AvgCA")))[0],
            "odd_d": _odds_triplet(row, (("AvgH", "AvgD", "AvgA"), ("BbAvH", "BbAvD", "BbAvA"), ("AvgCH", "AvgCD", "AvgCA")))[1],
            "odd_a": _odds_triplet(row, (("AvgH", "AvgD", "AvgA"), ("BbAvH", "BbAvD", "BbAvA"), ("AvgCH", "AvgCD", "AvgCA")))[2],
            "max_h": _odds_triplet(row, (("MaxH", "MaxD", "MaxA"), ("BbMxH", "BbMxD", "BbMxA"), ("MaxCH", "MaxCD", "MaxCA")))[0],
            "max_d": _odds_triplet(row, (("MaxH", "MaxD", "MaxA"), ("BbMxH", "BbMxD", "BbMxA"), ("MaxCH", "MaxCD", "MaxCA")))[1],
            "max_a": _odds_triplet(row, (("MaxH", "MaxD", "MaxA"), ("BbMxH", "BbMxD", "BbMxA"), ("MaxCH", "MaxCD", "MaxCA")))[2],
            "b365_h": _odds_triplet(row, (("B365H", "B365D", "B365A"), ("B365CH", "B365CD", "B365CA")))[0],
            "b365_d": _odds_triplet(row, (("B365H", "B365D", "B365A"), ("B365CH", "B365CD", "B365CA")))[1],
            "b365_a": _odds_triplet(row, (("B365H", "B365D", "B365A"), ("B365CH", "B365CD", "B365CA")))[2],
            "odd_over": _num(row, ["Avg>2.5", "BbAv>2.5", "AvgC>2.5", "B365>2.5", "B365C>2.5"]),
            "odd_under": _num(row, ["Avg<2.5", "BbAv<2.5", "AvgC<2.5", "B365<2.5", "B365C<2.5"]),
        })
    return out


def _parse_fd_extra(text: str, code: str, diagnostics: dict | None = None) -> list[dict]:
    c_en, c_fr = C.EXTRA_COUNTRIES[code]
    out = []
    rows = list(csv.DictReader(io.StringIO(text.lstrip("\ufeff"))))
    # Competition IDs are derived from slugs; quarantine collisions rather than
    # silently merging distinct leagues into one historical competition.
    league_names_by_slug: dict[str, set[str]] = {}
    for row in rows:
        league = (row.get("League") or "").strip()
        league_slug = slug(league)
        if league_slug:
            league_names_by_slug.setdefault(league_slug, set()).add(league.casefold())
    colliding_slugs = {
        league_slug for league_slug, names in league_names_by_slug.items() if len(names) > 1
    }
    rejected = {
        "invalid_fixture": 0, "invalid_league_slug": 0,
        "competition_slug_collision": 0, "invalid_score": 0,
    }
    for row in rows:
        d = _ddmmyyyy(row.get("Date", ""))
        home, away = (row.get("Home") or "").strip(), (row.get("Away") or "").strip()
        hg_i, ag_i = _goal_count(row.get("HG")), _goal_count(row.get("AG"))
        league = (row.get("League") or "").strip()
        league_slug = slug(league)
        # Count each rejected row once, using a stable first-failure reason.
        if not _valid_fixture_fields(d, home, away):
            rejected["invalid_fixture"] += 1
            continue
        if not league_slug:
            rejected["invalid_league_slug"] += 1
            continue
        if league_slug in colliding_slugs:
            rejected["competition_slug_collision"] += 1
            continue
        if hg_i is None or ag_i is None:
            rejected["invalid_score"] += 1
            continue
        key = f"X-{code}-{league_slug}"
        out.append({
            "comp": key, "date": d, "home": home, "away": away, "hg": hg_i, "ag": ag_i,
            "_result_source": "football-data.co.uk", "_result_verification": "single_source",
            "hs": None, "as": None, "hst": None, "ast": None,
            "odd_h": _odds_triplet(row, (("AvgCH", "AvgCD", "AvgCA"), ("AvgH", "AvgD", "AvgA"), ("B365CH", "B365CD", "B365CA")))[0],
            "odd_d": _odds_triplet(row, (("AvgCH", "AvgCD", "AvgCA"), ("AvgH", "AvgD", "AvgA"), ("B365CH", "B365CD", "B365CA")))[1],
            "odd_a": _odds_triplet(row, (("AvgCH", "AvgCD", "AvgCA"), ("AvgH", "AvgD", "AvgA"), ("B365CH", "B365CD", "B365CA")))[2],
            "max_h": _odds_triplet(row, (("MaxCH", "MaxCD", "MaxCA"), ("MaxH", "MaxD", "MaxA")))[0],
            "max_d": _odds_triplet(row, (("MaxCH", "MaxCD", "MaxCA"), ("MaxH", "MaxD", "MaxA")))[1],
            "max_a": _odds_triplet(row, (("MaxCH", "MaxCD", "MaxCA"), ("MaxH", "MaxD", "MaxA")))[2],
            "b365_h": _odds_triplet(row, (("B365CH", "B365CD", "B365CA"), ("B365H", "B365D", "B365A")))[0],
            "b365_d": _odds_triplet(row, (("B365CH", "B365CD", "B365CA"), ("B365H", "B365D", "B365A")))[1],
            "b365_a": _odds_triplet(row, (("B365CH", "B365CD", "B365CA"), ("B365H", "B365D", "B365A")))[2],
            "odd_over": None, "odd_under": None,
            "_league": league, "_country_en": c_en, "_country_fr": c_fr,
        })
    if diagnostics is not None:
        diagnostics.clear()
        diagnostics.update({
            "country_code": code,
            "rows_received": len(rows),
            "rows_accepted": len(out),
            "rows_rejected": sum(rejected.values()),
            "rejected_by_reason": rejected,
            "colliding_competition_slugs": len(colliding_slugs),
        })
    return out



def _parse_openligadb_season(payload: str, resolver: "TeamResolver", comp: str = "D1") -> list[dict]:
    """Parse only completed Bundesliga matches with an explicit regulation-time result."""
    try:
        matches = json.loads(payload)
    except (TypeError, json.JSONDecodeError):
        return []
    if not isinstance(matches, list):
        return []

    out = []
    for match in matches:
        if not isinstance(match, dict) or match.get("matchIsFinished") is not True:
            continue
        team1_obj, team2_obj = match.get("team1"), match.get("team2")
        if not isinstance(team1_obj, dict) or not isinstance(team2_obj, dict):
            continue
        team1 = team1_obj.get("teamName") or ""
        team2 = team2_obj.get("teamName") or ""
        if not isinstance(team1, str) or not isinstance(team2, str) or not team1.strip() or not team2.strip():
            continue
        home, away = resolver.resolve(comp, team1), resolver.resolve(comp, team2)
        # Alias resolution must never turn a real fixture into a self-match.
        if not home or not away or home == away:
            continue

        results = match.get("matchResults")
        if not isinstance(results, list):
            continue
        results = [r for r in results if isinstance(r, dict)]
        finals = [r for r in results if
                  (r.get("resultTypeKind") or r.get("kind")) == "After90Minutes"]
        if not finals:
            # Legacy OpenLigaDB records: accept an explicit full-time label only.
            finals = [r for r in results if
                      (r.get("resultName") or "").strip().casefold() in
                      {"endergebnis", "end result", "full time", "full-time"}]
        # Multiple full-time candidates are ambiguous; never select one arbitrarily.
        if len(finals) != 1:
            continue
        try:
            raw_hg, raw_ag = finals[0]["pointsTeam1"], finals[0]["pointsTeam2"]
            hg, ag = _goal_count(raw_hg), _goal_count(raw_ag)
            if hg is None or ag is None:
                continue
        except (KeyError, TypeError, ValueError):
            continue

        kickoff = match.get("matchDateTime") or ""
        if not isinstance(kickoff, str):
            continue
        if not kickoff or kickoff.startswith("0001-"):
            kickoff = match.get("matchDateTimeUTC") or ""
        if not isinstance(kickoff, str):
            continue
        match_date = kickoff[:10]
        try:
            datetime.strptime(match_date, "%Y-%m-%d")
        except (TypeError, ValueError):
            continue
        match_id = match.get("matchID")
        event_id = (
            str(match_id).strip()
            if isinstance(match_id, (str, int)) and not isinstance(match_id, bool)
            and str(match_id).strip()
            else None
        )
        out.append({
            "comp": comp, "date": match_date, "home": home, "away": away,
            "hg": hg, "ag": ag, "_result_source": "OpenLigaDB",
            "_result_verification": "secondary_candidate",
            "_provider_event_ids": ({"openligadb": event_id} if event_id else {}),
        })
    return out


def _parse_openfootball_result_season(payload: str, resolver: "TeamResolver",
                                         comp: str) -> list[dict]:
    """Parse only explicit full-time scores from OpenFootball's public-domain JSON."""
    try:
        decoded = json.loads(payload)
    except (TypeError, json.JSONDecodeError):
        return []
    if isinstance(decoded, list):
        decoded = decoded[0] if decoded else {}
    if not isinstance(decoded, dict) or not isinstance(decoded.get("matches"), list):
        return []

    out = []
    for match in decoded["matches"]:
        if not isinstance(match, dict):
            continue
        if str(match.get("status", "")).strip().casefold() in {
            "postponed", "cancelled", "canceled", "abandoned", "suspended"
        }:
            continue
        score = match.get("score")
        if not isinstance(score, dict):
            continue
        ft = score.get("ft")
        if not isinstance(ft, list) or len(ft) != 2:
            continue
        if any(isinstance(value, bool) or not isinstance(value, int) or value < 0
               for value in ft):
            continue
        raw_home = str(match.get("team1") or "").strip()
        raw_away = str(match.get("team2") or "").strip()
        if not raw_home or not raw_away:
            continue
        home = resolver.resolve(comp, raw_home)
        away = resolver.resolve(comp, raw_away)
        if not home or not away or home == away:
            continue
        match_date = str(match.get("date") or "").strip()
        try:
            datetime.strptime(match_date, "%Y-%m-%d")
        except ValueError:
            continue
        out.append({
            "comp": comp, "date": match_date, "home": home, "away": away,
            "hg": ft[0], "ag": ft[1], "_result_source": "OpenFootball",
            "_result_verification": "secondary_candidate",
        })
    return out


def reconcile_openfootball_history(primary_matches: list[dict], force_fresh: bool = False,
                                   log=print) -> tuple[list[dict], dict]:
    """Cross-check supported current-season results against OpenFootball's public-domain data."""
    resolver = TeamResolver(primary_matches)
    secondary, errors, fetched, season_details = [], [], 0, []
    season = C.OPENFOOTBALL_SEASON

    for filename, (comp, _tz) in C.OPENFOOTBALL.items():
        url = (f"https://raw.githubusercontent.com/openfootball/football.json/master/"
               f"{season}/{filename}.json")
        try:
            payload = cached_get(url, f"openfootball_results_{season}_{filename}.json",
                                 max_age_h=12, fresh=force_fresh)
            decoded = json.loads(payload)
            if not isinstance(decoded, dict) or not isinstance(decoded.get("matches"), list):
                raise ValueError("response is not a valid season match document")
            rows = _parse_openfootball_result_season(payload, resolver, comp)
            secondary.extend(rows)
            fetched += 1
            season_details.append({
                "competition": comp, "file": filename, "status": "ok",
                "records_received": len(decoded["matches"]), "parsed_results": len(rows),
            })
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{filename}: {exc}")
            season_details.append({
                "competition": comp, "file": filename, "status": "error",
                "records_received": 0, "parsed_results": 0, "error": str(exc)[:200],
            })

    reconciled = reconcile_result_records(primary_matches, secondary)
    verified = sum(1 for row in reconciled
                   if row.get("_result_verification") == "independently_verified")
    conflicts = sum(1 for row in reconciled if row.get("_result_verification") == "conflict")
    latest_result_date = max((row["date"] for row in secondary), default=None)
    freshness_days = None
    if latest_result_date:
        freshness_days = (datetime.now(timezone.utc).date()
                          - datetime.strptime(latest_result_date, "%Y-%m-%d").date()).days
    status = {
        "provider": "OpenFootball", "season": season,
        "competitions_requested": len(C.OPENFOOTBALL), "competitions_fetched": fetched,
        "secondary_results": len(secondary), "latest_result_date": latest_result_date,
        "freshness_days": freshness_days,
        "current_results_fresh_within_3_days": (
            freshness_days is not None and 0 <= freshness_days <= 3
        ),
        "independently_verified_total": verified,
        "conflicts_total": conflicts, "competition_details": season_details,
        "errors": errors[:8],
        "license": "Public domain; https://github.com/openfootball/football.json",
        "warning": "Freshness is measured from the latest explicit full-time score, not the repository commit or file fetch time.",
    }
    log(f"[result-check] OpenFootball: {len(secondary)} current-season results; "
        f"latest score date={latest_result_date}; fresh={status['current_results_fresh_within_3_days']}; "
        f"{verified} total independently verified after reconciliation; errors={len(errors)}")
    return reconciled, status


def reconcile_openligadb_history(primary_matches: list[dict], force_fresh: bool = False,
                                  log=print) -> tuple[list[dict], dict]:
    """Reconcile Bundesliga historical scores against OpenLigaDB, preserving unmatched rows."""
    resolver = TeamResolver(primary_matches)
    seasons = sorted({int("20" + code[:2]) for code in C.SEASONS})
    secondary, errors, fetched, seasons_with_results = [], [], 0, 0
    season_details = []

    for season in seasons:
        url = f"https://api.openligadb.de/getmatchdata/bl1/{season}"
        # Completed historical seasons are effectively immutable; refresh the current season daily.
        age_hours = 24 if season == datetime.now(timezone.utc).year else 24 * 365
        try:
            payload = cached_get(url, f"openligadb_bl1_{season}.json",
                                 max_age_h=age_hours, fresh=force_fresh)
            decoded = json.loads(payload)
            if not isinstance(decoded, list) or not decoded:
                raise ValueError("response is not a non-empty JSON match list")
            structured = [
                match for match in decoded
                if isinstance(match, dict)
                and isinstance(match.get("team1"), dict)
                and isinstance(match.get("team2"), dict)
                and isinstance(match.get("matchResults"), list)
            ]
            if not structured:
                raise ValueError("response contains no structurally usable match records")
            rows = _parse_openligadb_season(payload, resolver)
            secondary.extend(rows)
            fetched += 1
            if rows:
                seasons_with_results += 1
            finished_count = sum(1 for match in structured if match.get("matchIsFinished") is True)
            season_details.append({
                "season": season, "status": "ok" if rows else "fetched_no_usable_results",
                "records_received": len(decoded), "structured_records": len(structured),
                "finished_records": finished_count,
                "unfinished_records": len(structured) - finished_count,
                "parsed_results": len(rows),
                "rejected_or_unresolved_finished": max(0, finished_count - len(rows)),
            })
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{season}: {exc}")
            season_details.append({
                "season": season, "status": "error", "records_received": 0,
                "structured_records": 0, "finished_records": 0,
                "parsed_results": 0, "unfinished_records": 0, "rejected_or_unresolved_finished": 0,
                "error": str(exc)[:240],
            })

    reconciled = reconcile_result_records(primary_matches, secondary)
    bundesliga_rows = [row for row in reconciled if row.get("comp") == "D1"]
    verified = sum(1 for row in bundesliga_rows if row.get("_result_verification") == "independently_verified")
    conflicts = sum(1 for row in bundesliga_rows if row.get("_result_verification") == "conflict")
    duplicate = sum(1 for row in bundesliga_rows if row.get("_result_verification") == "unresolved_duplicate_secondary")
    matched = verified + conflicts
    status = {
        "provider": "OpenLigaDB", "league": "bl1", "seasons_requested": len(seasons),
        "seasons_fetched": fetched, "seasons_with_results": seasons_with_results,
        "season_details": season_details, "secondary_results": len(secondary),
        "primary_bundesliga_records": len(bundesliga_rows),
        "independently_verified": verified, "conflicts": conflicts,
        "unresolved_duplicates": duplicate, "unmatched_or_unresolved": len(bundesliga_rows) - matched,
        "verification_pct": round(100.0 * verified / len(bundesliga_rows), 2) if bundesliga_rows else None,
        "reconciled_or_conflicting": matched, "errors": errors[:5],
    }
    log(f"[result-check] OpenLigaDB: {len(secondary)} regulation-time results; "
        f"{matched} Bundesliga records reconciled/conflicting; errors={len(errors)}")
    return reconciled, status


def _deduplicate_history_records(matches: list[dict]) -> list[dict]:
    """Deduplicate exact result observations without collapsing distinct event IDs."""
    grouped: dict[tuple, list[dict]] = {}

    def event_ids(row: dict) -> dict[str, str]:
        grouped: dict[str, set[str]] = {}
        storage_keys: dict[str, str] = {}
        for raw_provider, raw_event_id in (row.get("_provider_event_ids") or {}).items():
            provider = provider_key(raw_provider)
            event_id = str(raw_event_id or "").strip()
            # Canonicalize known endpoint aliases, but preserve opaque provider
            # identifiers (for example "provider-a") as their original keys.
            storage_provider = (
                provider if provider in {"openligadb", "thesportsdb", "fixturedownload"}
                else str(raw_provider or "").strip()
            )
            if provider and storage_provider and event_id:
                grouped.setdefault(provider, set()).add(event_id)
                storage_keys.setdefault(provider, storage_provider)

        conflicts = {
            provider_key(provider)
            for provider in (row.get("_provider_event_id_conflicts") or [])
            if provider_key(provider)
        }
        conflicts.update(provider for provider, values in grouped.items() if len(values) > 1)
        normalized = {
            storage_keys.get(provider, provider): next(iter(values))
            for provider, values in grouped.items()
            if len(values) == 1 and provider not in conflicts
        }
        row["_provider_event_ids"] = dict(sorted(normalized.items()))
        if conflicts:
            row["_provider_event_id_conflicts"] = sorted(conflicts)
            row["_result_verification"] = "conflict"
            row["_result_conflict_reason"] = "provider_event_id_conflict"
        return normalized

    # Different feeds can spell the same club differently. Exact-string
    # grouping alone would then train the same dated fixture twice. Treat
    # normalized-team collisions as review-only unless provider event identity
    # can safely establish that the observations are the same event.
    normalized_fixture_rows: dict[tuple, list[dict]] = {}
    for observation in matches:
        comp = str(observation.get("comp") or "").strip()
        day = str(observation.get("date") or "").strip()
        home = str(observation.get("home") or "").strip()
        away = str(observation.get("away") or "").strip()
        if not all((comp, day, home, away)):
            continue
        normalized_key = (comp, day, norm_team(home), norm_team(away))
        normalized_fixture_rows.setdefault(normalized_key, []).append(observation)

    normalized_alias_conflicts: dict[tuple, list[dict]] = {}
    for normalized_key, observations in normalized_fixture_rows.items():
        raw_pairs = {(str(row.get("home") or ""), str(row.get("away") or ""))
                     for row in observations}
        if len(raw_pairs) < 2:
            continue
        # Distinct IDs from the same provider are evidence of distinct events;
        # do not collapse or quarantine that explicit distinction.
        provider_ids: dict[str, set[str]] = {}
        for observation in observations:
            for provider, event_id in event_ids(dict(observation)).items():
                provider_ids.setdefault(provider, set()).add(event_id)
        if any(len(ids) > 1 for ids in provider_ids.values()):
            continue
        score_pairs = {
            (_goal_count(row.get("hg")), _goal_count(row.get("ag")))
            for row in observations
        }
        if len(score_pairs) != 1 or None in next(iter(score_pairs)):
            continue
        normalized_alias_conflicts[normalized_key] = sorted(
            [{"home": home, "away": away} for home, away in raw_pairs],
            key=lambda item: (item["home"], item["away"]),
        )

    # A stable provider event ID can reveal that the same fixture was
    # published under competing dates. Keep each observation, but quarantine
    # every row for that identity so a date correction cannot become two
    # separately trainable historical matches.
    event_dates: dict[tuple, set[str]] = {}
    event_signatures: dict[tuple, set[tuple]] = {}
    for observation in matches:
        observation_copy = dict(observation)
        for provider, event_id in event_ids(observation_copy).items():
            identity = (
                observation.get("comp"), observation.get("home"),
                observation.get("away"), provider, event_id,
            )
            provider_identity = (provider, event_id)
            signature = (
                str(observation.get("comp") or ""),
                str(observation.get("home") or ""),
                str(observation.get("away") or ""),
            )
            event_signatures.setdefault(provider_identity, set()).add(signature)
            observed_date = str(observation.get("date") or "").strip()
            if observed_date:
                event_dates.setdefault(identity, set()).add(observed_date)

    conflicted_event_dates = {
        identity: sorted(dates)
        for identity, dates in event_dates.items()
        if len(dates) > 1
    }
    # Provider event IDs are expected to identify one event within that
    # provider's namespace. Reuse across a different competition or oriented
    # team pairing is an identity collision; retain but quarantine all rows.
    conflicted_event_signatures = {
        identity for identity, signatures in event_signatures.items()
        if len(signatures) > 1
    }

    for original in sorted(matches, key=lambda row: (
        row.get("date", ""), row.get("comp", ""), row.get("home", ""), row.get("away", ""),
        str(row.get("_result_source", "")), str(row.get("hg", "")), str(row.get("ag", "")),
    )):
        row = dict(original)
        key = (row.get("comp"), row.get("date"), row.get("home"), row.get("away"))
        if not all(key):
            continue
        bucket = grouped.setdefault(key, [])
        incoming_ids = event_ids(row)
        normalized_key = (
            str(row.get("comp") or "").strip(),
            str(row.get("date") or "").strip(),
            norm_team(str(row.get("home") or "")),
            norm_team(str(row.get("away") or "")),
        )
        alias_conflicts = normalized_alias_conflicts.get(normalized_key)
        if alias_conflicts:
            row["_result_verification"] = "conflict"
            row["_result_conflict_reason"] = "normalized_team_identity_collision"
            row["_normalized_team_identity_candidates"] = alias_conflicts
        date_conflicts = []
        identity_conflicts = []
        for provider, event_id in incoming_ids.items():
            identity = (row.get("comp"), row.get("home"), row.get("away"), provider, event_id)
            dates = conflicted_event_dates.get(identity)
            if dates:
                date_conflicts.append({"provider": provider, "event_id": event_id, "dates": dates})
            if (provider, event_id) in conflicted_event_signatures:
                identity_conflicts.append({
                    "provider": provider, "event_id": event_id,
                    "competition": row.get("comp"), "home": row.get("home"),
                    "away": row.get("away"),
                })
        if date_conflicts or identity_conflicts:
            row["_result_verification"] = "conflict"
            if identity_conflicts:
                row["_result_conflict_reason"] = "provider_event_identity_collision"
                row["_provider_event_identity_conflicts"] = identity_conflicts
            else:
                row["_result_conflict_reason"] = "provider_event_date_conflict"
                row["_provider_event_date_conflicts"] = date_conflicts
        compatible = []
        for candidate in bucket:
            candidate_ids = event_ids(candidate)
            if any(
                provider in candidate_ids and candidate_ids[provider] != event_id
                for provider, event_id in incoming_ids.items()
            ):
                # Different IDs from the same provider establish distinct
                # event identities even when competition/date/teams coincide.
                continue
            compatible.append(candidate)

        if not compatible:
            bucket.append(row)
            continue
        if len(compatible) > 1:
            # A row without enough identity evidence must not be attached to
            # one of several same-key event records.
            row["_result_verification"] = "unresolved_duplicate_primary"
            row["_result_conflict_reason"] = "multiple_event_identity_candidates"
            bucket.append(row)
            continue

        existing = compatible[0]
        sources = set(existing.get("_result_sources") or
                      [existing.get("_result_source", "unknown")])
        incoming_sources = set(row.get("_result_sources") or
                               [row.get("_result_source", "unknown")])
        sources.update(incoming_sources)
        existing_ids = event_ids(existing)
        shared_event_id = any(
            provider in existing_ids and existing_ids[provider] == event_id
            for provider, event_id in incoming_ids.items()
        )
        existing_providers = {
            provider_key(source)
            for source in (existing.get("_result_sources") or
                           [existing.get("_result_source", "unknown")])
            if provider_key(source)
        }
        incoming_providers = {
            provider_key(source)
            for source in (row.get("_result_sources") or
                           [row.get("_result_source", "unknown")])
            if provider_key(source)
        }
        # Endpoint aliases are not independent feeds. Treat repeated rows
        # from the same canonical provider as unresolved unless a shared event
        # ID proves they are the same event.
        same_source_repeat = bool(existing_providers & incoming_providers) and not shared_event_id

        existing_score = (_goal_count(existing.get("hg")), _goal_count(existing.get("ag")))
        incoming_score = (_goal_count(row.get("hg")), _goal_count(row.get("ag")))
        valid_scores = None not in existing_score and None not in incoming_score
        same_score = valid_scores and existing_score == incoming_score
        if not same_score:
            observations = existing.setdefault("_duplicate_score_observations", [{
                "hg": existing.get("hg"), "ag": existing.get("ag"),
                "source": existing.get("_result_source", "unknown"),
            }])
            observation = {"hg": row.get("hg"), "ag": row.get("ag"),
                           "source": row.get("_result_source", "unknown")}
            if observation not in observations:
                observations.append(observation)
            existing["_result_verification"] = "conflict"
            existing["_result_conflict_reason"] = (
                "duplicate_fixture_score_disagreement" if valid_scores
                else "invalid_duplicate_score"
            )
        elif same_source_repeat and existing.get("_result_verification") != "conflict":
            # Repeated rows from one feed may be duplicate records or a genuine
            # same-day double-header. Without a shared provider event ID, those
            # cases cannot be distinguished safely; exclude the collapsed row.
            observations = existing.setdefault("_duplicate_score_observations", [{
                "hg": existing.get("hg"), "ag": existing.get("ag"),
                "source": existing.get("_result_source", "unknown"),
            }])
            observation = {"hg": row.get("hg"), "ag": row.get("ag"),
                           "source": row.get("_result_source", "unknown")}
            if observation not in observations:
                observations.append(observation)
            existing["_result_verification"] = "unresolved_duplicate_primary"
            existing["_result_conflict_reason"] = "same_provider_duplicate_identity_unresolved"

        # Retain all provider IDs when the same event is corroborated by
        # different sources; never overwrite a conflicting provider identity.
        merged_ids = dict(existing_ids)
        id_conflicts = (
            set(existing.get("_provider_event_id_conflicts") or [])
            | set(row.get("_provider_event_id_conflicts") or [])
        )
        for provider, event_id in incoming_ids.items():
            previous_id = merged_ids.get(provider)
            if previous_id is not None and previous_id != event_id:
                merged_ids.pop(provider, None)
                id_conflicts.add(provider)
            elif provider not in id_conflicts:
                merged_ids[provider] = event_id
        if merged_ids:
            existing["_provider_event_ids"] = dict(sorted(merged_ids.items()))
        if id_conflicts:
            existing["_provider_event_id_conflicts"] = sorted(id_conflicts)
            if existing.get("_result_verification") not in {"conflict"}:
                existing["_result_verification"] = "conflict"
                existing["_result_conflict_reason"] = "provider_event_id_conflict"

        existing["_result_sources"] = sorted(sources)
        if existing.get("_result_verification") not in {
            "conflict", "unresolved_duplicate_primary"
        }:
            # Count normalized upstream providers, not endpoint aliases.
            independent_providers = {
                provider_key(source) for source in sources if provider_key(source)
            }
            existing["_result_verification"] = (
                "single_source" if len(independent_providers) <= 1
                else "independently_verified"
            )

    return [row for bucket in grouped.values() for row in bucket]

def fetch_history(force_fresh: bool = False, log=print):
    """Download + parse all historical results. Returns (matches, competitions, status)."""
    jobs = []
    for code in C.MAIN_LEAGUES:
        for season in C.SEASONS:
            jobs.append(("main", code, season))
    for code in C.EXTRA_COUNTRIES:
        jobs.append(("extra", code, "all"))

    def run(job):
        kind, code, season = job
        if kind == "main":
            url = f"https://football-data.co.uk/mmz4281/{season}/{code}.csv"
            txt = cached_get(url, f"hist_{season}_{code}.csv", max_age_h=10, fresh=force_fresh)
            _validate_fd_csv_schema(txt, ("Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"), f"football-data.co.uk {season}/{code}")
            return _parse_fd_season(txt, code), None
        url = f"https://football-data.co.uk/new/{code}.csv"
        txt = cached_get(url, f"extra_{code}.csv", max_age_h=10, fresh=force_fresh)
        _validate_fd_csv_schema(txt, ("Date", "Home", "Away", "HG", "AG", "League"), f"football-data.co.uk extra/{code}")
        diagnostics = {}
        rows = _parse_fd_extra(txt, code, diagnostics)
        return rows, diagnostics

    matches, errors, comps_seen, extra_ingestion = [], [], {}, []
    with ThreadPoolExecutor(max_workers=10) as ex:
        futs = {ex.submit(run, j): j for j in jobs}
        for fut in as_completed(futs):
            job = futs[fut]
            try:
                rows, diagnostics = fut.result()
                matches.extend(rows)
                if diagnostics is not None:
                    extra_ingestion.append(diagnostics)
                if rows:
                    k = (job[0], job[1], rows[0]["comp"], job[2])
                    comps_seen[k] = len(rows)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{job}: {exc}")

    # Preserve identical observations; quarantine conflicting scores instead of first-wins.
    uniq = _deduplicate_history_records(matches)

    uniq, result_reconciliation = reconcile_openligadb_history(uniq, force_fresh=force_fresh, log=log)
    uniq, openfootball_reconciliation = reconcile_openfootball_history(
        uniq, force_fresh=force_fresh, log=log
    )
    competitions = build_competitions(uniq)
    status = {"ok": len(jobs) - len(errors), "total": len(jobs), "errors": errors[:6],
              "extra_ingestion": {
                  "countries": extra_ingestion,
                  "rows_received": sum(item["rows_received"] for item in extra_ingestion),
                  "rows_accepted": sum(item["rows_accepted"] for item in extra_ingestion),
                  "rows_rejected": sum(item["rows_rejected"] for item in extra_ingestion),
                  "rejected_by_reason": {
                      reason: sum(item["rejected_by_reason"][reason] for item in extra_ingestion)
                      for reason in ("invalid_fixture", "invalid_league_slug",
                                     "competition_slug_collision", "invalid_score")
                  },
              },
              "result_reconciliation": result_reconciliation,
              "openfootball_reconciliation": openfootball_reconciliation}
    log(f"[history] {len(uniq)} matches, {len(competitions)} competitions, errors={len(errors)}")
    return uniq, competitions, status


def build_competitions(matches: list[dict]) -> dict:
    comps: dict[str, dict] = {}
    for m in matches:
        c = m["comp"]
        if c in comps:
            comps[c]["matches"] += 1
            continue
        if c in C.MAIN_LEAGUES:
            en, fr, ce, cf = C.MAIN_LEAGUES[c]
            comps[c] = {"key": c, "name_en": en, "name_fr": fr, "country_en": ce, "country_fr": cf,
                        "group": "main", "matches": 1}
        else:
            code = c.split("-")[1]
            league = m.get("_league") or c
            ce, cf = C.EXTRA_COUNTRIES[code]
            comps[c] = {"key": c, "name_en": f"{ce} · {league}", "name_fr": f"{cf} · {league}",
                        "country_en": ce, "country_fr": cf, "group": "extra", "matches": 1}
    return comps


# --------------------------------------------------------------- team names ---
_SUFFIX_TOKENS = {
    "fc", "afc", "cf", "ac", "sc", "bc", "ud", "cd", "ca", "cfc", "sv", "vfl", "vfb", "tsg",
    "spvgg", "fsv", "bv", "bsc", "rcd", "ssc", "as", "ss", "us", "uc", "rc", "ogc", "aj", "asm",
    "sm", "calcio", "club", "football", "de", "and", "the", "ea", "es", "osc", "hsc", "af", "sco",
    "foot", "sport", "sports", "cs", "cska", "sk", "fk", "nk", "gnk", "bk", "if", "aik", "ik",
}

ALIASES = {
    # England
    "manchesterunited": "Man United", "manutd": "Man United", "manchesterutd": "Man United",
    "manchestercity": "Man City", "mancity": "Man City", "wolverhamptonwanderers": "Wolves",
    "wolverhampton": "Wolves", "queensparkrangers": "QPR", "qpr": "QPR",
    "brightonandhovealbion": "Brighton", "brightonhovealbion": "Brighton",
    "tottenhamhotspur": "Tottenham", "newcastleunited": "Newcastle", "westhamunited": "West Ham",
    "leedsunited": "Leeds", "sheffieldunited": "Sheffield United", "sheffieldwednesday": "Sheffield Wednesday",
    "westbromwichalbion": "West Brom", "prestonnorthend": "Preston", "norwichcity": "Norwich",
    "hullcity": "Hull", "swanseacity": "Swansea", "cardiffcity": "Cardiff", "stokecity": "Stoke",
    "derbycounty": "Derby", "bristolcity": "Bristol City", "coventrycity": "Coventry",
    "ipswichtown": "Ipswich", "plymouthargyle": "Plymouth", "oxfordunited": "Oxford",
    "charltonathletic": "Charlton", "birminghamcity": "Birmingham", "blackburnrovers": "Blackburn",
    "boltonwanderers": "Bolton", "lutontown": "Luton", "leicestercity": "Leicester",
    "southamptonfc": "Southampton", "burtonalbion": "Burton", "doncasterrovers": "Doncaster",
    "huddersfieldtown": "Huddersfield", "lincolncity": "Lincoln", "peterboroughunited": "Peterborough",
    "rotherhamunited": "Rotherham", "stockportcounty": "Stockport", "wiganathletic": "Wigan",
    "wycombewanderers": "Wycombe", "mansfieldtown": "Mansfield", "northamptontown": "Northampton",
    "exetercity": "Exeter", "leytonorient": "Leyton Orient", "portvale": "Port Vale",
    "bradfordcity": "Bradford", "cambridgeunited": "Cambridge", "carlisleunited": "Carlisle",
    "colchesterunited": "Colchester", "crewealexandra": "Crewe", "gillingham": "Gillingham",
    "grimsbytown": "Grimsby", "harrogate": "Harrogate", "miltonkeynesdons": "Milton Keynes Dons",
    "newportcounty": "Newport County", "nottscounty": "Notts County", "salfordcity": "Salford City",
    "swindontown": "Swindon", "tranmererovers": "Tranmere", "walsallfc": "Walsall",
    "accringtonstanley": "Accrington", "barrowafc": "Barrow", "bromley": "Bromley",
    "cheltenham": "Cheltenham", "chesterfield": "Chesterfield", "fleetwoodtown": "Fleetwood",
    "oldhamathletic": "Oldham", "shrewsburytown": "Shrewsbury", "suttonunited": "Sutton",
    "yeovil": "Yeovil", "aldershot": "Aldershot", "altrincham": "Altrincham", "barnet": "Barnet",
    "bostonunited": "Boston", "braintree": "Braintree", "dagenham": "Dagenham",
    "halifax": "Halifax", "hartlepool": "Hartlepool", "rochdaleafc": "Rochdale", "solihull": "Solihull",
    "southend": "Southend", "tamworth": "Tamworth", "woking": "Woking", "yorkcity": "York",
    "forestgreen": "Forest Green", "gateshead": "Gateshead", "maidenhead": "Maidenhead",
    "morecambe": "Morecambe", "scunthorpe": "Scunthorpe", "torquay": "Torquay", "wealdstone": "Wealdstone",
    "worthing": "Worthing", "salisbury": "Salisbury", "truro": "Truro", "hornchurch": "Hornchurch",
    # Spain
    "atleticomadrid": "Ath Madrid", "atleticodemadrid": "Ath Madrid", "atletico": "Ath Madrid",
    "athleticclub": "Ath Bilbao", "athleticbilbao": "Ath Bilbao", "realbetis": "Betis",
    "realbetisbalompie": "Betis", "rcdmallorca": "Mallorca", "deportivoalaves": "Alaves",
    "realsociedad": "Real Sociedad", "realsociedaddefutbol": "Real Sociedad", "rcdespanyol": "Espanyol",
    "rcdespanyoldebarcelona": "Espanyol", "celta": "Celta", "celtadevigo": "Celta",
    "rayovallecano": "Vallecano", "rayovallecanodemadrid": "Vallecano", "realracingclub": "Santander",
    "realracingclubdesantander": "Santander", "realmadrid": "Real Madrid", "fcbarcelona": "Barcelona",
    "realsporting": "Sp Gijon", "realsportingdegijon": "Sp Gijon", "realzaragoza": "Zaragoza",
    "realoviedo": "Oviedo", "udlaspalmas": "Las Palmas", "realsociedadb": "Real Sociedad B",
    "realmadridcastilla": "Real Madrid B", "deportivolacoruna": "La Coruna", "deportivo": "La Coruna",
    # Germany
    "bayernmunchen": "Bayern Munich", "bayernmunich": "Bayern Munich", "fCBayernMunchen".lower(): "Bayern Munich",
    "borussiamonchengladbach": "M'gladbach", "monchengladbach": "M'gladbach",
    "bayer04leverkusen": "Leverkusen", "bayerleverkusen": "Leverkusen",
    "eintrachtfrankfurt": "Ein Frankfurt", "eintracht": "Ein Frankfurt",
    "vfbstuttgart": "Stuttgart", "scfreiburg": "Freiburg", "tsg1899hoffenheim": "Hoffenheim",
    "tsghoffenheim": "Hoffenheim", "1fcunionberlin": "Union Berlin", "unionberlin": "Union Berlin",
    "svwerderbremen": "Werder Bremen", "werderbremen": "Werder Bremen", "fcaugsburg": "Augsburg",
    "1fsvmainz05": "Mainz", "fsvmainz05": "Mainz", "mainz05": "Mainz", "vflwolfsburg": "Wolfsburg",
    "1fcheidenheim1846": "Heidenheim", "fcheidenheim": "Heidenheim", "fcstpauli": "St Pauli",
    "1fckoln": "FC Koln", "fckoln": "FC Koln", "koln": "FC Koln", "hamburgersv": "Hamburg",
    "svdarmstadt98": "Darmstadt", "darmstadt98": "Darmstadt", "holsteinkiel": "Holstein Kiel",
    "vflbochum": "Bochum", "fcs04": "Schalke 04", "fchansarostock": "Hansa Rostock",
    "1fckaiserslautern": "Kaiserslautern", "fckaiserslautern": "Kaiserslautern",
    "spvgggreutherfurth": "Greuther Furth", "greutherfurth": "Greuther Furth",
    "herthaberlin": "Hertha Berlin", "herthabsc": "Hertha Berlin", "unionberlinfc": "Union Berlin",
    "1fcnuernberg": "Nurnberg", "fcnurnberg": "Nurnberg", "nurnberg": "Nurnberg",
    "hannover96": "Hannover", "svhannover96": "Hannover", "scpaderborn07": "Paderborn",
    "paderborn07": "Paderborn", "sv09elversberg": "Elversberg", "elversberg": "Elversberg",
    "preussenmunster": "Preussen Munster", "scpreussenmunster": "Preussen Munster",
    "eintrachtbraunschweig": "Braunschweig", "braunschweig": "Braunschweig",
    "1fcmagdeburg": "Magdeburg", "fcmagdeburg": "Magdeburg", "karlsruher": "Karlsruher SC",
    "karlsruhersc": "Karlsruher SC", "ssvjahnregensburg": "Regensburg", "jahnregensburg": "Regensburg",
    "svsandhausen": "Sandhausen", "svwehen": "Wehen", "svwehenwiesbaden": "Wehen",
    "arminabili": "Bielefeld", "dscarminabili": "Bielefeld", "vflosnabruck": "Osnabruck",
    "fcstpauli1910": "St Pauli", "hansarostock": "Hansa Rostock", "dynamodresden": "Dresden",
    "sgdynamodresden": "Dresden", "alemanniaaachen": "Aachen", "rotweisses": "Rot-Weiss Essen",
    "rotweissessen": "Rot-Weiss Essen", "msvduisburg": "Duisburg", "tsv1860munchen": "Munich 1860",
    "1860munchen": "Munich 1860", "svwaldhofmannheim": "Mannheim", "waldhofmannheim": "Mannheim",
    "fcviktoriakoln": "Viktoria Koln", "viktoriakoln": "Viktoria Koln", "scverl": "Verl",
    "svmeppen": "Meppen", "energiecottbus": "Cottbus", "fccottbus": "Cottbus", "fcosnabruck": "Osnabruck",
    "svsandershausen": "Sandhausen", "ssvulm1846": "Ulm", "ulm1846": "Ulm", "tsvhavelse": "Havelse",
    # fixturedownload / other feeds
    "nottinghamforest": "Nott'm Forest", "nottmforest": "Nott'm Forest", "internazionale": "Inter",
    "heartofmidlothian": "Hearts", "athletic": "Ath Bilbao", "rracing": "Santander", "havreatheletic": "Le Havre",
    "havreathletic": "Le Havre", "saintetienne": "St Etienne", "vitoria": "Guimaraes", "racinglens": "Lens",
    "sportingclubebraga": "Sp Braga", "sportingclubedeBraga".lower(): "Sp Braga",
    "sportingclubeportugal": "Sp Lisbon", "sportingclubedePortugal".lower(): "Sp Lisbon",
    "manutd": "Man United", "mancity": "Man City", "wolves": "Wolves", "spurs": "Tottenham",
    "olympiquelyonnais": "Lyon", "racingclubdelens": "Lens", "staderennais": "Rennes",
        "stadebrestois": "Brest", "stadebrestois29": "Brest", "parissaintgermain": "Paris SG",
    "olympiquedemarseille": "Marseille", "asmonaco": "Monaco", "losc": "Lille",
    "staderennaisfc": "Rennes", "staderennaisfc1901": "Rennes",
    "fortunasittard": "For Sittard", "nec": "Nijmegen", "necnijmegen": "Nijmegen",
    "sportingclubedeportugal": "Sp Lisbon", "sportingcp": "Sp Lisbon", "sportingclubedebraga": "Sp Braga",
    "braga": "Sp Braga", "atleticomadrid": "Ath Madrid", "atleticodemadrid": "Ath Madrid",
    "athleticbilbao": "Ath Bilbao", "athleticclub": "Ath Bilbao", "realbetis": "Betis",
    "realsociedad": "Real Sociedad", "rcdespanyol": "Espanyol", "rayovallecano": "Vallecano",
    "celta": "Celta", "mallorca": "Mallorca", "osasuna": "Osasuna", "alaves": "Alaves",
    "getafe": "Getafe", "girona": "Girona", "elche": "Elche", "levante": "Levante",
    "sevilla": "Sevilla", "valencia": "Valencia", "villarreal": "Villarreal",
    "bayernmunchen": "Bayern Munich", "bayernmunich": "Bayern Munich", "dortmund": "Dortmund",
    "monchengladbach": "M'gladbach", "borussiamonchengladbach": "M'gladbach", "leverkusen": "Leverkusen",
    "frankfurt": "Ein Frankfurt", "eintrachtfrankfurt": "Ein Frankfurt", "stuttgart": "Stuttgart",
    "freiburg": "Freiburg", "hoffenheim": "Hoffenheim", "unionberlin": "Union Berlin",
    "werderbremen": "Werder Bremen", "wolfsburg": "Wolfsburg", "augsburg": "Augsburg",
    "mainz": "Mainz", "stpauli": "St Pauli", "koln": "FC Koln", "hamburg": "Hamburg",
    "darmstadt": "Darmstadt", "kiel": "Holstein Kiel", "bochum": "Bochum", "schalke04": "Schalke 04",
    "heidenheim": "Heidenheim", "karlsruher": "Karlsruher SC", "nurnberg": "Nurnberg",
    "hannover": "Hannover", "paderborn": "Paderborn", "dusseldorf": "Fortuna Dusseldorf",
    "fortunadusseldorf": "Fortuna Dusseldorf", "bielefeld": "Bielefeld", "braunschweig": "Braunschweig",
    "magdeburg": "Magdeburg", "elversberg": "Elversberg", "regensburg": "Regensburg",
    "furth": "Greuther Furth", "hertha": "Hertha Berlin", "herthaberlin": "Hertha Berlin",
    "karlsruhe": "Karlsruher SC", "rostock": "Hansa Rostock", "dresden": "Dresden",
    "duisburg": "Duisburg", "essen": "Rot-Weiss Essen", "munchen1860": "Munich 1860",
    "mannheim": "Mannheim", "verl": "Verl", "ulm": "Ulm", "cottbus": "Cottbus", "aachen": "Aachen",
    "trabzonspor": "Trabzonspor", "galatasaray": "Galatasaray", "fenerbahce": "Fenerbahce",
    "besiktas": "Besiktas", "basaksehir": "Buyuksehir Bld", "istanbulbasaksehir": "Buyuksehir Bld",
    "kasimpasa": "Kasimpasa", "konyaspor": "Konyaspor", "sivasspor": "Sivasspor",
    "antalyaspor": "Antalyaspor", "alanyaspor": "Alanyaspor", "kayserispor": "Kayserispor",
    "gaziantep": "Gaziantepspor", "gaziantepfk": "Gaziantepspor", "rizespor": "Rizespor",
    "samsunspor": "Samsunspor", "goztepe": "Goztepe", "bodrumspor": "Bodrumspor",
    "eyupspor": "Eyupspor", "karagumruk": "Karagumruk", "hatayspor": "Hatayspor",
    "intermiami": "Inter Miami CF", "intermiamicf": "Inter Miami CF", "lafc": "Los Angeles FC",
    "lagalaxy": "Los Angeles Galaxy", "newyorkredbulls": "New York Red Bulls",
    "nyredbulls": "New York Red Bulls", "newyorkcity": "New York City", "newyorkcityfc": "New York City",
    "philadelphiaunion": "Philadelphia Union", "atlantaunited": "Atlanta United", "seattlesounders": "Seattle Sounders",
    "portlandtimbers": "Portland Timbers", "vancouverwhitecaps": "Vancouver Whitecaps",
    "columbuscrew": "Columbus Crew", "fccincinnati": "FC Cincinnati", "chicagofire": "Chicago Fire",
    "torontofc": "Toronto FC", "dcunited": "DC United", "houstonDynamo": "Houston Dynamo",
    "houston": "Houston Dynamo", "sportingkansascity": "Sporting KC", "realsaltlake": "Real Salt Lake",
    "coloradorapids": "Colorado Rapids", "minnesotaunited": "Minnesota United", "fcdallas": "FC Dallas", "austinfc": "Austin FC",
    "charlottefc": "Charlotte", "nashvillesc": "Nashville SC", "orlandocity": "Orlando City",
    "newenglandrevolution": "New England Revolution", "cfmontreal": "Montreal", "montrealimpact": "Montreal",
    "sanjoseearthquakes": "San Jose Earthquakes", "stlouiscity": "St Louis City", "stlouiscitysc": "St Louis City",
}


def norm_team(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " and ").replace("'", "").replace("`", "")
    toks = re.sub(r"[^a-z0-9]+", " ", s).split()
    toks = [t for t in toks if t not in _SUFFIX_TOKENS and not re.fullmatch(r"(18|19|20)\d\d", t) and t not in {"1", "2", "04", "05", "07", "09", "29", "38", "96", "97", "98", "99", "02", "03", "11", "46", "60"}]
    return "".join(toks)


def _valid_fixture_fields(date_value: str, home: str, away: str) -> bool:
    """Reject invalid calendar dates, blank teams, and self-fixtures at ingestion."""
    if not all(isinstance(v, str) and v.strip() for v in (date_value, home, away)):
        return False
    try:
        parsed = datetime.strptime(date_value.strip(), "%Y-%m-%d")
    except ValueError:
        return False
    if parsed.strftime("%Y-%m-%d") != date_value.strip():
        return False
    return norm_team(home) != norm_team(away)


def _valid_utc_timestamp(value: str) -> bool:
    """Accept only an explicit, parseable UTC timestamp in the pipeline's canonical format."""
    if not isinstance(value, str) or len(value) != 20 or not value.endswith("Z"):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
        return True
    except ValueError:
        return False


# Short names that can refer to multiple clubs across leagues/seasons.
# They are deliberately not accepted as identity evidence without an exact or
# normalized canonical-name match in the competition.
AMBIGUOUS_TEAM_ALIASES = {
    "athletic", "atletico", "deportivo", "eintracht", "frankfurt",
    "essen", "rostock", "dresden", "duisburg", "aachen", "hamburg",
}

class TeamResolver:
    """Maps free-text team names from other sources to canonical football-data names."""

    def __init__(self, matches: list[dict]):
        self.teams: dict[str, list[str]] = {}
        for m in matches:
            for t in (m["home"], m["away"]):
                self.teams.setdefault(m["comp"], set()).add(t)
        self.teams = {k: sorted(v) for k, v in self.teams.items()}
        self._norm_index = {}
        for comp, ts in self.teams.items():
            idx = {}
            for t in ts:
                idx.setdefault(norm_team(t), []).append(t)
            self._norm_index[comp] = idx
        self._cache = {}

    def resolve_detail(self, comp: str, raw: str) -> dict:
        """Resolve a team without hiding whether a miss is ambiguous or unknown."""
        canon = self.teams.get(comp)
        if not isinstance(raw, str) or not raw.strip():
            return {"status": "unresolved", "team": None, "reason": "empty_name"}
        if not canon:
            return {"status": "unresolved", "team": None, "reason": "competition_unmapped"}
        if raw in canon:
            return {"status": "resolved", "team": raw, "reason": "exact"}
        n = norm_team(raw)
        if not n:
            return {"status": "unresolved", "team": None, "reason": "empty_normalized_name"}
        matches = self._norm_index[comp].get(n, [])
        if len(matches) > 1:
            return {"status": "ambiguous", "team": None, "reason": "normalized_name_collision"}
        if len(matches) == 1:
            return {"status": "resolved", "team": matches[0], "reason": "normalized"}
        if n in AMBIGUOUS_TEAM_ALIASES:
            return {"status": "ambiguous", "team": None, "reason": "generic_alias_requires_exact_identity"}
        alias = ALIASES.get(n)
        if alias in canon:
            return {"status": "resolved", "team": alias, "reason": "explicit_alias"}
        return {"status": "unresolved", "team": None, "reason": "no_exact_identity_match"}

    def resolve(self, comp: str, raw: str) -> str | None:
        """Compatibility wrapper: return a canonical name only for resolved identities."""
        return self.resolve_detail(comp, raw)["team"]


# --------------------------------------------------------------- fixtures ----
def parse_fd_fixtures(text: str) -> list[dict]:
    out = []
    for row in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))):
        div = (row.get("Div") or "").strip()
        if div not in C.MAIN_LEAGUES:
            continue
        d = _ddmmyyyy(row.get("Date", ""))
        home, away = (row.get("HomeTeam") or "").strip(), (row.get("AwayTeam") or "").strip()
        if not d or not home or not away:
            continue
        t = (row.get("Time") or "").strip()
        kick = to_utc(d, t, C.UK_TZ) if re.match(r"^\d{1,2}:\d{2}$", t) else None
        bk = {
            "b365": [_num(row, ["B365H"]), _num(row, ["B365D"]), _num(row, ["B365A"])],
            "bf": [_num(row, ["BFDH"]), _num(row, ["BFDD"]), _num(row, ["BFDA"])],
            "bv": [_num(row, ["BVH"]), _num(row, ["BVD"]), _num(row, ["BVA"])],
            "bw": [_num(row, ["BWH"]), _num(row, ["BWD"]), _num(row, ["BWA"])],
            "pp": [_num(row, ["PPH"]), _num(row, ["PPD"]), _num(row, ["PPA"])],
            "skb": [_num(row, ["SKBH"]), _num(row, ["SKBD"]), _num(row, ["SKBA"])],
            "max": [_num(row, ["MaxH"]), _num(row, ["MaxD"]), _num(row, ["MaxA"])],
            "avg": [_num(row, ["AvgH"]), _num(row, ["AvgD"]), _num(row, ["AvgA"])],
        }
        out.append({
            "comp": div, "date": d, "kickoff_utc": kick, "home": home, "away": away,
            "source": "football-data", "time_tbc": kick is None, "bookmakers": bk,
            "ou25": {
                "b365": [_num(row, ["B365>2.5"]), _num(row, ["B365<2.5"])],
                "avg": [_num(row, ["Avg>2.5"]), _num(row, ["Avg<2.5"])],
                "max": [_num(row, ["Max>2.5"]), _num(row, ["Max<2.5"])],
            },
            "ah": {"line": _num(row, ["AHh"], minimum=-100), "b365": [_num(row, ["B365AHH"]), _num(row, ["B365AHA"])]},
            "raw_home": home, "raw_away": away,
        })
    return out


def fetch_fd_fixtures() -> list[dict]:
    txt = http_get("https://football-data.co.uk/fixtures.csv")
    retrieved_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    # HTTP 200 is not proof that the provider returned its fixture dataset:
    # reject HTML error pages, empty bodies, and schema drift before parsing.
    _validate_fd_csv_schema(txt, ("Div", "Date", "HomeTeam", "AwayTeam"), "football-data fixtures")
    fixtures = parse_fd_fixtures(txt)
    for fixture in fixtures:
        has_odds = any(
            isinstance(values, list) and any(value is not None for value in values)
            for values in (fixture.get("bookmakers") or {}).values()
        ) or any(
            isinstance(values, list) and any(value is not None for value in values)
            for values in (fixture.get("ou25") or {}).values()
        )
        if has_odds:
            # This is OMEGA's retrieval time, not the bookmaker's quote timestamp.
            fixture["odds_retrieved_at_utc"] = retrieved_at
            fixture["odds_source"] = "football-data.co.uk"
    return fixtures


def fetch_openfootball(audit: dict | None = None) -> list[dict]:
    out = []
    stats = {"attempted": 0, "succeeded": 0, "failed": 0, "records_seen": 0, "fixtures_emitted": 0}
    for fname, (comp, tz) in C.OPENFOOTBALL.items():
        url = f"https://raw.githubusercontent.com/openfootball/football.json/master/{C.OPENFOOTBALL_SEASON}/{fname}.json"
        stats["attempted"] += 1
        try:
            d = json.loads(http_get(url))
            if isinstance(d, list):
                d = d[0] if d else {}
            if not isinstance(d, dict) or not isinstance(d.get("matches"), list):
                raise ValueError("feed must contain a matches list")
            if not all(isinstance(m, dict) for m in d["matches"]):
                raise ValueError("matches list contains an invalid record")
            stats["succeeded"] += 1
        except Exception:  # noqa: BLE001
            stats["failed"] += 1
            continue
        for m in d["matches"]:
            stats["records_seen"] += 1
            sc = m.get("score")
            if isinstance(sc, dict) and sc.get("ft"):
                continue
            date = (m.get("date") or "").strip()
            home = (m.get("team1") or "").strip()
            away = (m.get("team2") or "").strip()
            if not _valid_fixture_fields(date, home, away):
                continue
            t = (m.get("time") or "").strip()
            kick = to_utc(date, t, tz) if re.match(r"^\d{1,2}:\d{2}$", t) else None
            out.append({
                "comp": comp, "date": date, "kickoff_utc": kick,
                "raw_home": home, "raw_away": away,
                "source": "openfootball", "time_tbc": kick is None, "bookmakers": {}, "ou25": {}, "ah": {},
            })
            stats["fixtures_emitted"] += 1
    if audit is not None:
        audit.update(stats)
    return out


FIXTUREDOWNLOAD = {
    "epl": "E0", "championship": "E1", "scottish-premiership": "SC0", "la-liga": "SP1",
    "serie-a": "I1", "bundesliga": "D1", "ligue-1": "F1", "ligue-2": "F2",
    "eredivisie": "N1", "primeira-liga": "P1", "super-lig": "T1", "mls": "X-USA-mls",
}
TSDB_NEXT_LEAGUES = {"4328": "E0", "4329": "E1", "4335": "SP1", "4332": "I1", "4331": "D1", "4334": "F1", "4337": "N1", "4344": "P1"}


def fetch_fixturedownload(year: int = 2026, audit: dict | None = None) -> list[dict]:
    """fixturedownload.com public JSON feeds (free, no key)."""
    out = []
    stats = {"attempted": 0, "succeeded": 0, "failed": 0, "records_seen": 0, "fixtures_emitted": 0}
    for slug_, comp in FIXTUREDOWNLOAD.items():
        stats["attempted"] += 1
        try:
            d = json.loads(http_get(f"https://fixturedownload.com/feed/json/{slug_}-{year}"))
            if not isinstance(d, list) or not all(isinstance(m, dict) for m in d):
                raise ValueError("feed must be a list of match objects")
            stats["succeeded"] += 1
        except Exception:  # noqa: BLE001
            stats["failed"] += 1
            continue
        for m in d:
            stats["records_seen"] += 1
            if m.get("HomeTeamScore") not in (None, "") or m.get("Winner"):
                continue
            utc = (m.get("DateUtc") or "").strip()
            home = (m.get("HomeTeam") or "").strip()
            away = (m.get("AwayTeam") or "").strip()
            if len(utc) < 19 or not _valid_fixture_fields(utc[:10], home, away):
                continue
            clock = utc[11:19]
            tbc = clock == "00:00:00"
            kickoff = None if tbc else f"{utc[:10]}T{clock}Z"
            if kickoff is not None and not _valid_utc_timestamp(kickoff):
                continue
            out.append({
                "comp": comp, "date": utc[:10], "kickoff_utc": kickoff,
                "raw_home": home, "raw_away": away,
                "source": "fixturedownload", "time_tbc": tbc, "bookmakers": {}, "ou25": {}, "ah": {},
            })
            stats["fixtures_emitted"] += 1
    if audit is not None:
        audit.update(stats)
    return out


def fetch_tsdb_next(audit: dict | None = None) -> list[dict]:
    """TheSportsDB free tier: next listed event for 8 tracked leagues (verification)."""
    out = []
    stats = {"attempted": 0, "succeeded": 0, "failed": 0, "records_seen": 0, "fixtures_emitted": 0}
    for lid, comp in TSDB_NEXT_LEAGUES.items():
        stats["attempted"] += 1
        try:
            d = json.loads(http_get(f"https://www.thesportsdb.com/api/v1/json/{C.TSDB_KEY}/eventsnextleague.php?id={lid}"))
            if not isinstance(d, dict):
                raise ValueError("feed is not a JSON object")
            events = d.get("events")
            if events is not None and (not isinstance(events, list) or not all(isinstance(e, dict) for e in events)):
                raise ValueError("events must be a list of event objects or null")
            stats["succeeded"] += 1
        except Exception:  # noqa: BLE001
            stats["failed"] += 1
            continue
        for e in events or []:
            stats["records_seen"] += 1
            home, away = (e.get("strHomeTeam") or "").strip(), (e.get("strAwayTeam") or "").strip()
            ts = (e.get("strTimestamp") or "").strip()
            kickoff = f"{ts[:10]}T{ts[11:19]}Z" if len(ts) >= 19 else ""
            if not _valid_fixture_fields(ts[:10], home, away) or not _valid_utc_timestamp(kickoff):
                continue
            out.append({
                "comp": comp, "date": ts[:10], "kickoff_utc": kickoff,
                "raw_home": home, "raw_away": away, "source": "thesportsdb", "provider_event_id": str(e.get("idEvent") or "").strip() or None, "time_tbc": False,
                "bookmakers": {}, "ou25": {}, "ah": {},
            })
            stats["fixtures_emitted"] += 1
    if audit is not None:
        audit.update(stats)
    return out


def fetch_tsdb(today_eat: datetime, audit: dict | None = None) -> list[dict]:
    """TheSportsDB free tier: daily soccer events for other competitions (unrated)."""
    out = []
    stats = {"attempted": 0, "succeeded": 0, "failed": 0, "records_seen": 0, "fixtures_emitted": 0}
    for i in range(0, C.TSDB_DAYS_AHEAD + 1):
        day = (today_eat + timedelta(days=i)).strftime("%Y-%m-%d")
        url = f"https://www.thesportsdb.com/api/v1/json/{C.TSDB_KEY}/eventsday.php?d={day}&s=Soccer"
        stats["attempted"] += 1
        try:
            d = json.loads(http_get(url))
            if not isinstance(d, dict):
                raise ValueError("feed is not a JSON object")
            events = d.get("events")
            if events is not None and (not isinstance(events, list) or not all(isinstance(e, dict) for e in events)):
                raise ValueError("events must be a list of event objects or null")
            stats["succeeded"] += 1
        except Exception:  # noqa: BLE001
            stats["failed"] += 1
            continue
        for e in events or []:
            stats["records_seen"] += 1
            league = (e.get("strLeague") or "").strip()
            home, away = (e.get("strHomeTeam") or "").strip(), (e.get("strAwayTeam") or "").strip()
            ts = (e.get("strTimestamp") or "").strip()
            if not league or not _valid_fixture_fields(ts[:10], home, away):
                continue
            kick = None
            try:
                kick = datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            except ValueError:
                pass
            out.append({
                "comp": f"TS-{slug(league)}", "date": ts[:10], "kickoff_utc": kick,
                "raw_home": home, "raw_away": away, "source": "thesportsdb",
                "provider_event_id": str(e.get("idEvent") or "").strip() or None,
                "league": league, "time_tbc": kick is None, "bookmakers": {}, "ou25": {}, "ah": {},
            })
            stats["fixtures_emitted"] += 1
    if audit is not None:
        audit.update(stats)
    return out


def fetch_openligadb() -> list[dict]:
    """Bundesliga fixtures with UTC timestamps, cached to respect OpenLigaDB fair use."""
    out = []
    try:
        cur_payload = cached_get(
            "https://api.openligadb.de/getmatchdata/bl1",
            "openligadb_current_bl1.json",
            max_age_h=12,
        )
        cur = json.loads(cur_payload)
    except Exception:  # noqa: BLE001
        return out
    orders = sorted({int((m.get("group") or {}).get("groupOrderID") or 0) for m in cur})
    year = int(cur[0]["matchDateTimeUTC"][:4]) if cur and cur[0].get("matchDateTimeUTC") else datetime.now(timezone.utc).year
    start = (orders[-1] + 1) if orders and orders[-1] > 0 else 1
    for wk in range(start, start + 3):
        try:
            url = f"https://api.openligadb.de/getmatchdata/bl1/{year}/{wk}"
            payload = cached_get(
                url,
                f"openligadb_fixtures_bl1_{year}_{wk}.json",
                max_age_h=12,
            )
            d = json.loads(payload)
        except Exception:  # noqa: BLE001
            continue
        for m in d:
            if m.get("matchIsFinished"):
                continue
            t1 = (m.get("team1") or {}).get("teamName") or ""
            t2 = (m.get("team2") or {}).get("teamName") or ""
            utc = m.get("matchDateTimeUTC") or ""
            if not t1 or not t2 or not utc:
                continue
            out.append({"comp": "D1", "kickoff_utc": utc, "date": utc[:10],
                        "raw_home": t1, "raw_away": t2, "source": "openligadb",
                        "provider_event_id": str(m.get("matchID") or "").strip() or None})
    return out
