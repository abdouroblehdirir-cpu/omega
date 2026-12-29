"""OMEGA automated update: fetch -> predict -> walk-forward audit -> write site data.

Runs free of charge with free public data. Writes JSON files into ./data and
prints a compact summary. Exit code 1 on fatal errors (the workflow then opens
an issue so failures are monitored).
"""
from __future__ import annotations

import json
import math
import os
import tempfile
import sys
import time
import traceback
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from omega import config as C          # noqa: E402
from omega import engine as E          # noqa: E402
from omega import fetch as F           # noqa: E402
from omega.validation import validate_predictions_payload_contract, fixture_identity_status_after_conflicts, confirmed_fixture_kickoff, exclude_conflicted_provider_sources, independent_source_count, provider_observation_conflicts, reconcile_fixture_sources, result_provenance_summary, eligible_result_records, reversed_fixture_duplicate_candidates, source_contributed, wilson_interval, fixture_identity_key, fixture_association_decision, provider_key  # noqa: E402
from omega.models import MODEL_NAMES   # noqa: E402
from omega.settlement import build_result_index, build_settlement_diagnostics, resolve_result  # noqa: E402

EAT = ZoneInfo(C.EAT)
UTC = timezone.utc
TODAY = datetime.now(UTC)


def log(*a):
    print(*a, flush=True)


def rnd(x, nd=4):
    return round(float(x), nd)


def source_audit_fields(cache_max_age_hours: float | None = None, available: bool = True) -> dict:
    """Describe provider freshness without confusing pipeline generation with source retrieval."""
    checked = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    if not available:
        return {"checked_at": checked, "freshness": "unavailable", "freshness_basis": "request_failed"}
    # Retrieval success and cache policy do not reveal when the provider last
    # published or changed the underlying data. Keep upstream age unknown.
    if cache_max_age_hours is None:
        return {"checked_at": checked, "freshness": "unknown", "freshness_basis": "network_request"}
    return {"checked_at": checked, "freshness": "unknown", "freshness_basis": "cache_policy",
            "max_cache_age_hours": cache_max_age_hours}


def feed_audit_fields(stats: dict) -> dict:
    """Expose per-feed request completeness separately from upstream data freshness."""
    attempted = int(stats.get("attempted", 0))
    succeeded = int(stats.get("succeeded", 0))
    failed = int(stats.get("failed", 0))
    if attempted == 0 or succeeded == 0:
        status = "unavailable"
    elif failed:
        status = "partial"
    else:
        status = "complete"
    records_seen = int(stats.get("records_seen", 0))
    fixtures_emitted = int(stats.get("fixtures_emitted", 0))
    return {"feed_status": status, "feeds_attempted": attempted,
            "feeds_succeeded": succeeded, "feeds_failed": failed,
            "records_seen": records_seen, "fixtures_emitted": fixtures_emitted}


def competition_engine_eligibility(by_comp: dict, comps: dict,
                                    minimum: int | None = None) -> tuple[set[str], dict]:
    """Make the history threshold explicit and report every known competition, including zero-row cases."""
    threshold = C.MIN_COMPETITION_HISTORY_MATCHES if minimum is None else int(minimum)
    eligible = set()
    eligible_details = []
    excluded = []
    # Include metadata-only competitions: otherwise leagues with no eligible
    # results vanish from the coverage report instead of being counted as zero.
    for comp in sorted(set(by_comp) | set(comps)):
        rows = by_comp.get(comp) or []
        reasons = []
        if len(rows) < threshold:
            reasons.append("below_minimum_history")
        if comp not in comps:
            reasons.append("competition_metadata_missing")
        if reasons:
            excluded.append({"competition": comp, "eligible_matches": len(rows), "reasons": reasons})
        else:
            eligible.add(comp)
            eligible_details.append({"competition": comp, "eligible_matches": len(rows)})
    known_competitions = sorted(set(by_comp) | set(comps))
    history_buckets = {
        "zero": 0, "1_29": 0, "30_59": 0, "60_89": 0,
        "90_119": 0, "120_plus": 0,
    }
    group_coverage = {}
    for comp in known_competitions:
        count = len(by_comp.get(comp) or [])
        bucket = ("zero" if count == 0 else "1_29" if count < 30 else
                  "30_59" if count < 60 else "60_89" if count < 90 else
                  "90_119" if count < 120 else "120_plus")
        history_buckets[bucket] += 1
        group = (comps.get(comp) or {}).get("group") or "unknown"
        group_coverage.setdefault(group, {"competitions": 0, "modelled": 0, "excluded": 0})
        group_coverage[group]["competitions"] += 1
        if comp in eligible:
            group_coverage[group]["modelled"] += 1
        else:
            group_coverage[group]["excluded"] += 1
    return eligible, {
        "minimum_eligible_matches": threshold,
        "competitions_in_metadata": len(comps),
        "competitions_with_eligible_history": sum(bool(rows) for rows in by_comp.values()),
        "competitions_with_zero_eligible_history": sum(
            not bool(by_comp.get(comp)) for comp in comps
        ),
        "competitions_modelled": len(eligible),
        "competitions_excluded": len(excluded),
        "history_count_buckets": history_buckets,
        "coverage_by_group": group_coverage,
        "eligible": eligible_details,
        "excluded": excluded,
    }



MIN_BOOTSTRAP_DATE_CLUSTERS = 20
MIN_BOOTSTRAP_STRATUM_DATE_CLUSTERS = 20


def walkforward_cluster_bootstrap(records: list[dict], samples: int = 1000,
                                  seed: int = 20261229) -> dict:
    """Paired percentile intervals, resampling whole match dates (not individual games).

    Model and league-baseline losses are resampled together, preserving their
    pairing. Date-cluster resampling partially accounts for same-day dependence.
    This is descriptive uncertainty, not a causal test of threshold policy.
    """
    if isinstance(samples, bool) or not isinstance(samples, int) or samples < 100:
        raise ValueError("bootstrap samples must be an integer of at least 100")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("bootstrap seed must be an integer")
    if not isinstance(records, list):
        raise ValueError("walk-forward records must be a list")
    if not records:
        return {"method": "paired_match_date_cluster_percentile_bootstrap",
                "samples": samples, "date_clusters": 0, "walkforward_matches": 0,
                "confidence_level": 0.95, "intervals": None}
    clusters = defaultdict(list)
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(f"walk-forward record at index {index} must be an object")
        day = record.get("d")
        if not isinstance(day, str):
            raise ValueError(f"walk-forward record at index {index} has an invalid date key 'd'")
        try:
            parsed_day = datetime.strptime(day, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError(f"walk-forward record at index {index} has an invalid ISO date") from exc
        if parsed_day.strftime("%Y-%m-%d") != day:
            raise ValueError(f"walk-forward record at index {index} has a non-canonical ISO date")
        try:
            p = np.asarray(record["p"][:3], dtype=float)
            base = np.asarray(record["base"][:3], dtype=float)
            raw_hg, raw_ag = record["hg"], record["ag"]
            if (isinstance(raw_hg, bool) or isinstance(raw_ag, bool)
                    or not isinstance(raw_hg, (int, float))
                    or not isinstance(raw_ag, (int, float))
                    or not math.isfinite(raw_hg) or not math.isfinite(raw_ag)
                    or raw_hg < 0 or raw_ag < 0
                    or not float(raw_hg).is_integer() or not float(raw_ag).is_integer()):
                raise ValueError("scores must be finite non-negative integers")
            hg, ag = int(raw_hg), int(raw_ag)
        except (KeyError, TypeError, ValueError, IndexError, OverflowError) as exc:
            raise ValueError(f"invalid walk-forward record at index {index}") from exc
        if p.shape != (3,) or base.shape != (3,) or not np.all(np.isfinite(p)) or not np.all(np.isfinite(base)):
            raise ValueError(f"invalid probability vector at walk-forward record {index}")
        if np.any(p < 0) or np.any(base < 0) or not np.isclose(p.sum(), 1.0) or not np.isclose(base.sum(), 1.0):
            raise ValueError(f"probability vectors must be normalized at walk-forward record {index}")
        if hg < 0 or ag < 0:
            raise ValueError(f"invalid score at walk-forward record {index}")
        outcome = 0 if hg > ag else (1 if hg == ag else 2)
        onehot = np.zeros(3, dtype=float)
        onehot[outcome] = 1.0
        clusters[day].append((
            -math.log(max(float(p[outcome]), 1e-9)),
            -math.log(max(float(base[outcome]), 1e-9)),
            float(np.square(p - onehot).sum()),
            float(np.square(base - onehot).sum()),
        ))
    days = sorted(clusters)
    if len(days) < MIN_BOOTSTRAP_DATE_CLUSTERS:
        return {
            "method": "paired_match_date_cluster_percentile_bootstrap",
            "samples": samples, "seed": seed, "date_clusters": len(days),
            "walkforward_matches": len(records), "confidence_level": 0.95,
            "intervals": None,
            "reason": "insufficient_match_date_clusters",
            "minimum_date_clusters": MIN_BOOTSTRAP_DATE_CLUSTERS,
            "interpretation": (
                "A date-cluster interval is not estimated with fewer than "
                f"{MIN_BOOTSTRAP_DATE_CLUSTERS} distinct match dates; small-cluster "
                "bootstrap intervals can be severely unstable."
            ),
        }
    daily = np.asarray([
        np.sum(np.asarray(clusters[day], dtype=float), axis=0) for day in days
    ], dtype=float)
    daily_n = np.asarray([len(clusters[day]) for day in days], dtype=float)
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(days), size=(samples, len(days)))
    sums = daily[draws].sum(axis=1)
    counts = daily_n[draws].sum(axis=1)
    values = np.column_stack((
        sums[:, 0] / counts, sums[:, 1] / counts,
        sums[:, 2] / counts, sums[:, 3] / counts,
        (sums[:, 0] - sums[:, 1]) / counts,
        (sums[:, 2] - sums[:, 3]) / counts,
    ))
    names = ("model_logloss", "baseline_logloss", "model_brier",
             "baseline_brier", "paired_logloss_delta_model_minus_baseline",
             "paired_brier_delta_model_minus_baseline")
    intervals = {}
    for column, name in enumerate(names):
        low, high = np.quantile(values[:, column], [0.025, 0.975])
        intervals[name] = {"lower_95": round(float(low), 6),
                           "upper_95": round(float(high), 6)}
    return {
        "method": "paired_match_date_cluster_percentile_bootstrap",
        "samples": samples, "seed": seed, "date_clusters": len(days),
        "minimum_date_clusters": MIN_BOOTSTRAP_DATE_CLUSTERS,
        "walkforward_matches": len(records), "confidence_level": 0.95,
        "intervals": intervals,
        "interpretation": (
            "Descriptive percentile intervals resample match dates and preserve "
            "paired model/baseline losses. They do not establish causality or "
            "correct for serial dependence across dates, competitions, or seasons."
        ),
    }



def walkforward_moving_block_bootstrap(records: list[dict], samples: int = 1000,
                                       seed: int = 20261229, block_length: int = 3) -> dict:
    """Paired circular moving-block bootstrap over chronological match-date clusters.

    Each date remains an indivisible cluster. Consecutive observed match dates
    are sampled in overlapping blocks to retain short-range serial dependence.
    The sequence is ordered by observed match date (not calendar-day distance);
    this is a sensitivity analysis, not a correction for season or competition
    dependence. The caller should compare several block lengths.
    """
    if isinstance(block_length, bool) or not isinstance(block_length, int) or block_length < 2:
        raise ValueError("block length must be an integer of at least 2")
    if isinstance(samples, bool) or not isinstance(samples, int) or samples < 100:
        raise ValueError("bootstrap samples must be an integer of at least 100")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("bootstrap seed must be an integer")
    if not isinstance(records, list):
        raise ValueError("walk-forward records must be a list")
    clusters = defaultdict(list)
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(f"walk-forward record at index {index} must be an object")
        day = record.get("d")
        if not isinstance(day, str):
            raise ValueError(f"walk-forward record at index {index} has an invalid date key 'd'")
        try:
            parsed_day = datetime.strptime(day, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError(f"walk-forward record at index {index} has an invalid ISO date") from exc
        if parsed_day.strftime("%Y-%m-%d") != day:
            raise ValueError(f"walk-forward record at index {index} has a non-canonical ISO date")
        try:
            p = np.asarray(record["p"][:3], dtype=float)
            base = np.asarray(record["base"][:3], dtype=float)
            raw_hg, raw_ag = record["hg"], record["ag"]
            if (isinstance(raw_hg, bool) or isinstance(raw_ag, bool)
                    or not isinstance(raw_hg, (int, float))
                    or not isinstance(raw_ag, (int, float))
                    or not math.isfinite(raw_hg) or not math.isfinite(raw_ag)
                    or raw_hg < 0 or raw_ag < 0
                    or not float(raw_hg).is_integer() or not float(raw_ag).is_integer()):
                raise ValueError("scores must be finite non-negative integers")
            hg, ag = int(raw_hg), int(raw_ag)
        except (KeyError, TypeError, ValueError, IndexError, OverflowError) as exc:
            raise ValueError(f"invalid walk-forward record at index {index}") from exc
        if (p.shape != (3,) or base.shape != (3,) or not np.all(np.isfinite(p))
                or not np.all(np.isfinite(base)) or np.any(p < 0) or np.any(base < 0)
                or not np.isclose(p.sum(), 1.0) or not np.isclose(base.sum(), 1.0)):
            raise ValueError(f"invalid probability vector at walk-forward record {index}")
        outcome = 0 if hg > ag else (1 if hg == ag else 2)
        onehot = np.zeros(3, dtype=float)
        onehot[outcome] = 1.0
        clusters[day].append((
            -math.log(max(float(p[outcome]), 1e-9)),
            -math.log(max(float(base[outcome]), 1e-9)),
            float(np.square(p - onehot).sum()),
            float(np.square(base - onehot).sum()),
        ))
    days = sorted(clusters)
    n_days = len(days)
    common = {
        "method": "paired_circular_moving_match_date_block_percentile_bootstrap",
        "samples": samples, "seed": seed, "date_clusters": n_days,
        "walkforward_matches": len(records), "block_length_observed_match_dates": block_length,
        "confidence_level": 0.95,
    }
    if n_days < MIN_BOOTSTRAP_DATE_CLUSTERS:
        return {**common, "intervals": None,
                "reason": "insufficient_match_date_clusters",
                "minimum_date_clusters": MIN_BOOTSTRAP_DATE_CLUSTERS}
    if block_length > n_days:
        raise ValueError("block length cannot exceed the number of match-date clusters")
    daily = np.asarray([
        np.sum(np.asarray(clusters[day], dtype=float), axis=0) for day in days
    ], dtype=float)
    daily_n = np.asarray([len(clusters[day]) for day in days], dtype=float)
    rng = np.random.default_rng(seed)
    blocks_per_draw = math.ceil(n_days / block_length)
    starts = rng.integers(0, n_days, size=(samples, blocks_per_draw))
    offsets = np.arange(block_length)
    indices = ((starts[:, :, None] + offsets) % n_days).reshape(samples, -1)[:, :n_days]
    sums = daily[indices].sum(axis=1)
    counts = daily_n[indices].sum(axis=1)
    values = np.column_stack((
        sums[:, 0] / counts, sums[:, 1] / counts,
        sums[:, 2] / counts, sums[:, 3] / counts,
        (sums[:, 0] - sums[:, 1]) / counts,
        (sums[:, 2] - sums[:, 3]) / counts,
    ))
    names = ("model_logloss", "baseline_logloss", "model_brier",
             "baseline_brier", "paired_logloss_delta_model_minus_baseline",
             "paired_brier_delta_model_minus_baseline")
    intervals = {}
    for column, name in enumerate(names):
        low, high = np.quantile(values[:, column], [0.025, 0.975])
        intervals[name] = {"lower_95": round(float(low), 6),
                           "upper_95": round(float(high), 6)}
    return {
        **common, "minimum_date_clusters": MIN_BOOTSTRAP_DATE_CLUSTERS,
        "intervals": intervals,
        "interpretation": (
            "Descriptive paired intervals resample overlapping circular blocks "
            "of consecutive observed match dates, preserving within-date clusters "
            "and short-range sequence dependence. Blocks follow observed match-date "
            "order, not calendar-day adjacency. Results depend on block length and "
            "do not correct for cross-competition or season-level dependence."
        ),
    }



def walkforward_competition_season_block_bootstrap(
        records: list[dict], samples: int = 1000,
        seed: int = 20261229, block_length: int = 3) -> dict:
    """Paired moving-block intervals, resampling dates within each competition-season.

    The observed competition-season strata and their match-count weights are
    conditioned on. Blocks preserve within-stratum date order; cross-competition
    same-date dependence is not preserved by this stratified design.
    """
    if isinstance(block_length, bool) or not isinstance(block_length, int) or block_length < 2:
        raise ValueError("block length must be an integer of at least 2")
    if isinstance(samples, bool) or not isinstance(samples, int) or samples < 100:
        raise ValueError("bootstrap samples must be an integer of at least 100")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("bootstrap seed must be an integer")
    if not isinstance(records, list):
        raise ValueError("walk-forward records must be a list")

    strata = defaultdict(lambda: defaultdict(list))
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(f"walk-forward record at index {index} must be an object")
        day = record.get("d")
        comp = record.get("c")
        if not isinstance(day, str):
            raise ValueError(f"walk-forward record at index {index} has an invalid date key 'd'")
        if not isinstance(comp, str) or not comp.strip():
            raise ValueError(f"walk-forward record at index {index} has an invalid competition key 'c'")
        try:
            parsed_day = datetime.strptime(day, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError(f"walk-forward record at index {index} has an invalid ISO date") from exc
        if parsed_day.strftime("%Y-%m-%d") != day:
            raise ValueError(f"walk-forward record at index {index} has a non-canonical ISO date")
        try:
            p = np.asarray(record["p"][:3], dtype=float)
            base = np.asarray(record["base"][:3], dtype=float)
            raw_hg, raw_ag = record["hg"], record["ag"]
            if (isinstance(raw_hg, bool) or isinstance(raw_ag, bool)
                    or not isinstance(raw_hg, (int, float))
                    or not isinstance(raw_ag, (int, float))
                    or not math.isfinite(raw_hg) or not math.isfinite(raw_ag)
                    or raw_hg < 0 or raw_ag < 0
                    or not float(raw_hg).is_integer() or not float(raw_ag).is_integer()):
                raise ValueError("scores must be finite non-negative integers")
            hg, ag = int(raw_hg), int(raw_ag)
        except (KeyError, TypeError, ValueError, IndexError, OverflowError) as exc:
            raise ValueError(f"invalid walk-forward record at index {index}") from exc
        if (p.shape != (3,) or base.shape != (3,) or not np.all(np.isfinite(p))
                or not np.all(np.isfinite(base)) or np.any(p < 0) or np.any(base < 0)
                or not np.isclose(p.sum(), 1.0) or not np.isclose(base.sum(), 1.0)):
            raise ValueError(f"invalid probability vector at walk-forward record {index}")
        outcome = 0 if hg > ag else (1 if hg == ag else 2)
        onehot = np.zeros(3, dtype=float)
        onehot[outcome] = 1.0
        strata[(comp.strip(), E._season_of(day))][day].append((
            -math.log(max(float(p[outcome]), 1e-9)),
            -math.log(max(float(base[outcome]), 1e-9)),
            float(np.square(p - onehot).sum()),
            float(np.square(base - onehot).sum()),
        ))

    unique_match_dates = {day for days in strata.values() for day in days}
    date_clusters = len(unique_match_dates)
    competition_season_date_clusters = sum(len(days) for days in strata.values())
    stratum_summary = [
        {"competition": comp, "season": season, "date_clusters": len(days),
         "matches": sum(len(rows) for rows in days.values())}
        for (comp, season), days in sorted(strata.items())
    ]
    common = {
        "method": "paired_competition_season_stratified_circular_moving_block_percentile_bootstrap",
        "samples": samples, "seed": seed, "date_clusters": date_clusters,
        "competition_season_date_clusters": competition_season_date_clusters,
        "walkforward_matches": len(records), "strata": stratum_summary,
        "stratum_count": len(strata), "block_length_observed_match_dates": block_length,
        "confidence_level": 0.95,
        "conditioning": "observed competition-season strata and fixed original match-count weights",
        "stratum_weighting": "fixed_observed_match_count_share",
    }
    if date_clusters < MIN_BOOTSTRAP_DATE_CLUSTERS:
        return {**common, "intervals": None,
                "reason": "insufficient_unique_match_dates",
                "minimum_date_clusters": MIN_BOOTSTRAP_DATE_CLUSTERS}
    underpowered = [
        {"competition": comp, "season": season, "date_clusters": len(days)}
        for (comp, season), days in sorted(strata.items())
        if len(days) < max(block_length, MIN_BOOTSTRAP_STRATUM_DATE_CLUSTERS)
    ]
    if underpowered:
        return {**common, "intervals": None,
                "reason": "insufficient_dates_in_competition_season_stratum",
                "minimum_stratum_date_clusters": max(
                    block_length, MIN_BOOTSTRAP_STRATUM_DATE_CLUSTERS),
                "underpowered_strata": underpowered}

    prepared = []
    total_observed_matches = len(records)
    for key in sorted(strata):
        days = sorted(strata[key])
        daily = np.asarray([
            np.sum(np.asarray(strata[key][day], dtype=float), axis=0) for day in days
        ], dtype=float)
        daily_n = np.asarray([len(strata[key][day]) for day in days], dtype=float)
        observed_matches = int(daily_n.sum())
        prepared.append((daily, daily_n, len(days), observed_matches))

    # Resample dates within each stratum, but combine stratum means using
    # their original observed match shares. This conditions on the observed
    # competition-season composition rather than allowing sampled date counts
    # to change the stratum weights from draw to draw.
    rng = np.random.default_rng(seed)
    values = np.zeros((samples, 6), dtype=float)
    for daily, daily_n, n_days, observed_matches in prepared:
        blocks_per_draw = math.ceil(n_days / block_length)
        starts = rng.integers(0, n_days, size=(samples, blocks_per_draw))
        offsets = np.arange(block_length)
        indices = ((starts[:, :, None] + offsets) % n_days).reshape(samples, -1)[:, :n_days]
        sampled_sums = daily[indices].sum(axis=1)
        sampled_counts = daily_n[indices].sum(axis=1)
        stratum_rates = np.column_stack((
            sampled_sums[:, 0] / sampled_counts,
            sampled_sums[:, 1] / sampled_counts,
            sampled_sums[:, 2] / sampled_counts,
            sampled_sums[:, 3] / sampled_counts,
            (sampled_sums[:, 0] - sampled_sums[:, 1]) / sampled_counts,
            (sampled_sums[:, 2] - sampled_sums[:, 3]) / sampled_counts,
        ))
        values += stratum_rates * (observed_matches / total_observed_matches)
    names = ("model_logloss", "baseline_logloss", "model_brier",
             "baseline_brier", "paired_logloss_delta_model_minus_baseline",
             "paired_brier_delta_model_minus_baseline")
    intervals = {}
    for column, name in enumerate(names):
        low, high = np.quantile(values[:, column], [0.025, 0.975])
        intervals[name] = {"lower_95": round(float(low), 6),
                           "upper_95": round(float(high), 6)}
    return {
        **common, "minimum_date_clusters": MIN_BOOTSTRAP_DATE_CLUSTERS,
        "minimum_stratum_date_clusters": block_length, "intervals": intervals,
        "interpretation": (
            "Descriptive paired intervals resample overlapping circular blocks "
            "within each competition-season, preserving within-stratum date order. "
            "The observed competition-season mix and original match-count weights are fixed. "
            "Cross-competition same-date dependence is not preserved; the result "
            "does not represent uncertainty over a different competition mix."
        ),
    }


def competition_threshold_sensitivity(by_comp: dict, comps: dict, starts: dict,
                                       thresholds=(60, 90, 120, 150), log=print) -> dict:
    """Compare history thresholds and separately score their shared competition cohort.

    Each evaluation uses fresh engines and fresh walk-forward calibration state.
    The common-cohort result isolates the unchanged competitions; the full
    results show the real coverage/performance trade-off as eligibility expands.
    This is an offline diagnostic, not part of the production refresh path.
    """
    if not isinstance(thresholds, (list, tuple)) or not thresholds:
        raise ValueError("thresholds must contain positive integer match counts")
    if any(isinstance(value, bool) or not isinstance(value, int) or value <= 0
           for value in thresholds):
        raise ValueError("thresholds must contain positive integer match counts")
    values = sorted(set(thresholds))

    cohorts = {
        threshold: competition_engine_eligibility(by_comp, comps, threshold)[0]
        for threshold in values
    }
    common = set.intersection(*(set(cohorts[value]) for value in values))

    def evaluate(selected: set[str]) -> dict:
        missing_starts = sorted(selected - set(starts))
        if missing_starts:
            raise ValueError(f"missing forecast start ordinals for: {', '.join(missing_starts)}")
        engines = {
            comp: E.CompEngine(comp, by_comp[comp])
            for comp in sorted(selected)
        }
        run_starts = {comp: starts[comp] for comp in engines}
        records, _, _, _ = E.run_walkforward(engines, run_starts, log)
        metrics = E.aggregate(records, comps)
        uncertainty = walkforward_cluster_bootstrap(records)
        n = int(metrics.get("n") or 0)
        baseline_ll = metrics.get("base_ll")
        baseline_brier = metrics.get("base_brier")
        return {
            "competitions_modelled": len(selected),
            "walkforward_matches": n,
            "logloss": round(float(metrics["logloss"]) / n, 6) if n else None,
            "brier": round(float(metrics["brier"]) / n, 6) if n else None,
            "league_baseline_logloss": round(float(baseline_ll) / n, 6)
                if n and baseline_ll is not None else None,
            "league_baseline_brier": round(float(baseline_brier) / n, 6)
                if n and baseline_brier is not None else None,
            "uncertainty": uncertainty,
            "serial_dependence_sensitivity": {str(length): walkforward_moving_block_bootstrap(records, block_length=length) for length in (2, 3, 5)},
            "competition_season_dependence_sensitivity": {str(length): walkforward_competition_season_block_bootstrap(records, block_length=length) for length in (2, 3, 5)},
        }

    results = []
    for threshold in values:
        _, coverage = competition_engine_eligibility(by_comp, comps, threshold)
        results.append({
            "minimum_history_matches": threshold,
            **evaluate(cohorts[threshold]),
            "coverage": coverage,
        })
    matched = evaluate(common) if common else {
        "competitions_modelled": 0, "walkforward_matches": 0,
        "logloss": None, "brier": None,
        "league_baseline_logloss": None, "league_baseline_brier": None,
        "uncertainty": walkforward_cluster_bootstrap([]),
        "serial_dependence_sensitivity": {str(length): walkforward_moving_block_bootstrap([], block_length=length) for length in (2, 3, 5)},
        "competition_season_dependence_sensitivity": {str(length): walkforward_competition_season_block_bootstrap([], block_length=length) for length in (2, 3, 5)},
    }
    return {
        "method": "independent_fresh_engine_walkforward_per_threshold",
        "same_forecast_start_ordinals": True,
        "matched_cohort_competitions": sorted(common),
        "matched_cohort": matched,
        "matched_cohort_interpretation": (
            "Fixed reference cohort: every listed competition meets every tested "
            "history threshold. Its metrics describe performance on unchanged "
            "coverage; they are not a threshold-specific paired comparison. "
            "Use the full-cohort threshold results to assess coverage/performance "
            "trade-offs."
        ),
        "thresholds": results,
    }


def pipeline_quality(history_status: dict, fixture_status: dict, gate_ok: bool,
                    result_provenance: dict | None = None) -> dict:
    """Separate snapshot completion from feed, fixture, and historical-result quality."""
    issues = []
    extra = history_status.get("extra_ingestion") or {}
    rejected_rows = int(extra.get("rows_rejected", 0) or 0)
    excluded_results = int((result_provenance or {}).get("excluded_from_model_use", 0) or 0)
    if history_status.get("errors"):
        issues.append("historical_feed_errors")
    if history_status.get("ok", 0) < history_status.get("total", 0):
        issues.append("historical_feeds_incomplete")
    if rejected_rows:
        issues.append("historical_rows_quarantined")
    if excluded_results:
        issues.append("historical_results_quarantined")
    for name, status in fixture_status.items():
        if status.get("ok") is False or status.get("feed_status") in {"partial", "unavailable"}:
            issues.append(f"fixture_source:{name}")
    if not gate_ok:
        issues.append("model_or_fixture_gate_failed")
    return {"pipeline_status": "degraded" if issues else "healthy",
            "pipeline_issues": sorted(set(issues))}


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def write_json(path, obj, compact=True):
    """Atomically replace one JSON snapshot file after flushing its contents."""
    path.parent.mkdir(parents=True, exist_ok=True)
    txt = json.dumps(obj, ensure_ascii=False, separators=(",", ":") if compact else None)
    fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(txt)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, path)
        # Persist the directory entry where the platform supports directory fsync.
        try:
            directory_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError:
            pass
    finally:
        try:
            temporary_path.unlink()
        except FileNotFoundError:
            pass
    return len(txt)


# ------------------------------------------------------------ fixtures ------
def collect_fixtures(matches: list[dict], now: datetime, log=log):
    today_eat = now.astimezone(EAT).date()
    horizon = now + timedelta(days=C.FIXTURE_HORIZON_DAYS)
    resolver = F.TeamResolver(eligible_result_records(matches))
    sources = {}
    merged: dict[tuple, dict] = {}

    def observation_order(fixture):
        """Canonicalize feed-row processing so provider row order cannot decide associations."""
        return (
            str(fixture.get("comp") or ""),
            str(fixture.get("date") or ""),
            F.norm_team(fixture.get("raw_home") or fixture.get("home") or ""),
            F.norm_team(fixture.get("raw_away") or fixture.get("away") or ""),
            str(fixture.get("kickoff_utc") or ""),
            str(fixture.get("provider_event_id") or ""),
        )

    # Date is part of fixture identity: same teams in the same competition
    # on different dates are separate events, never merged by team tuple alone.
    def ensure(key, comp, home, away, raw_home, raw_away):
        if key not in merged:
            merged[key] = {
                "comp": comp, "home": home, "away": away, "raw_home": raw_home, "raw_away": raw_away,
                "home_key": F.slug(home or raw_home), "away_key": F.slug(away or raw_away),
                "date": None, "kickoff_utc": None, "sources": {}, "bookmakers": {}, "ou25": {}, "ah": {},
                "time_tbc": False, "source_conflicts": [], "source_evidence": [], "source_observations": [],
                "identity_status": "resolved", "identity_issues": [],
            }
        return merged[key]

    def ensure_observation(comp, fixture_date, home, away, raw_home, raw_away,
                           source, kickoff, provider_event_id=None):
        """Associate a resolved provider observation only when the match is unique."""
        observation = {
            "comp": comp, "date": fixture_date, "home": home, "away": away,
            "source": source, "kickoff_utc": kickoff,
            "provider_event_id": provider_event_id,
        }
        existing = list(merged.values())
        decision = fixture_association_decision(observation, existing)
        if decision["status"] == "matched":
            return existing[decision["candidate_indices"][0]]

        base_key = fixture_identity_key(comp, fixture_date, home, away)
        if decision["status"] == "ambiguous":
            # Existing plausible candidates are quarantined as well as the
            # incoming observation. Never let a partial association vote through.
            for index in decision.get("candidate_indices", []):
                candidate = existing[index]
                candidate["identity_status"] = "ambiguous"
                candidate.setdefault("identity_issues", []).append({
                    "status": "ambiguous",
                    "reason": decision["reason"],
                    "provider": provider_key(source),
                    "detail": "Provider observation has more than one plausible fixture association.",
                })
            suffix = str(provider_event_id or kickoff or fixture_date or "unknown")
            identity_status = "ambiguous"
            reason = decision["reason"]
        elif base_key not in merged:
            key = base_key
            identity_status = "resolved"
            reason = None
        else:
            # A distinct same-provider event ID, or incompatible kickoff,
            # must not overwrite an existing same-day team pairing.
            suffix = str(provider_event_id or kickoff or fixture_date or "unknown")
            identity_status = "resolved"
            reason = "distinct_provider_event_or_incompatible_kickoff"

        if decision["status"] == "ambiguous" or base_key in merged:
            key = base_key + ("association", provider_key(source), suffix)
        entry = ensure(key, comp, home, away, raw_home, raw_away)
        if key != base_key:
            # Persist the collector's distinct-event namespace. It is based on
            # provider-scoped event evidence, not kickoff, so rescheduling does
            # not silently mint a new fixture identity.
            entry["identity_discriminator"] = (
                provider_key(source) + "-" + F.slug(suffix)
            )
        if identity_status == "ambiguous":
            entry["identity_status"] = "ambiguous"
            entry.setdefault("identity_issues", []).append({
                "status": "ambiguous", "reason": reason,
                "provider": provider_key(source),
                "detail": "Incoming observation was retained separately because association was not unique.",
            })
        return entry

    def add_source(entry, name, d, kickoff, raw_home=None, raw_away=None, provider_event_id=None):
        observed = kickoff or d
        entry["sources"][name] = observed
        entry.setdefault("source_observations", []).append({
            "source": name, "observed": observed,
            "raw_home": raw_home, "raw_away": raw_away,
            "provider_event_id": str(provider_event_id).strip() if provider_event_id not in (None, "") else None,
        })
        if kickoff and not entry["kickoff_utc"]:
            entry["kickoff_utc"] = kickoff
        if d and (not entry["date"] or d < entry["date"]):
            entry["date"] = d

    def add_unresolved_fixture(provider, fixture):
        """Retain provider observations whose team identity cannot be resolved safely."""
        comp = fixture["comp"]
        raw_home, raw_away = fixture["raw_home"], fixture["raw_away"]
        details = (
            ("home", resolver.resolve_detail(comp, raw_home)),
            ("away", resolver.resolve_detail(comp, raw_away)),
        )
        key = fixture_identity_key(comp, fixture["date"], "?" + F.norm_team(raw_home), "?" + F.norm_team(raw_away))
        entry = ensure(key, comp, None, None, raw_home, raw_away)
        entry["identity_status"] = (
            "ambiguous" if any(item["status"] == "ambiguous" for _, item in details)
            else "unresolved"
        )
        entry["identity_issues"] = [
            {"side": side, "status": item["status"], "reason": item["reason"],
             "raw_name": raw_home if side == "home" else raw_away}
            for side, item in details if item["status"] != "resolved"
        ]
        add_source(entry, provider, fixture["date"], fixture.get("kickoff_utc"), raw_home, raw_away, fixture.get("provider_event_id"))
        entry["time_tbc"] = fixture.get("kickoff_utc") is None
        return entry

    # 1) football-data.co.uk fixtures (primary: bookmaker odds + kick-off times)
    try:
        fds = F.fetch_fd_fixtures()
        for f in sorted(fds, key=observation_order):
            if not f["kickoff_utc"]:
                continue
            k = fixture_identity_key(f["comp"], f["date"], f["home"], f["away"])
            e = ensure_observation(f["comp"], f["date"], f["home"], f["away"], f["home"], f["away"], "football-data", f["kickoff_utc"])
            add_source(e, "football-data", f["date"], f["kickoff_utc"], f["home"], f["away"])
            if f["bookmakers"] and not e["bookmakers"]:
                e["bookmakers"] = f["bookmakers"]
                e["ou25"] = f["ou25"]
                e["ah"] = f["ah"]
                e["odds_retrieved_at_utc"] = f.get("odds_retrieved_at_utc")
                e["odds_source"] = f.get("odds_source")
                e["time_tbc"] = False
        sources["football-data"] = {"ok": True, "fixtures": len(fds), **source_audit_fields()}
    except Exception as exc:  # noqa: BLE001
        sources["football-data"] = {"ok": False, "fixtures": 0, "error": str(exc)[:160], **source_audit_fields(available=False)}
        log("[fixtures] football-data failed:", exc)

    # 1b) fixturedownload.com public feeds (independent fixture source, UTC times)
    try:
        feed_stats = {}
        fdl = F.fetch_fixturedownload(int(C.OPENFOOTBALL_SEASON[:4]), audit=feed_stats)
        n_ok = 0
        for f in sorted(fdl, key=observation_order):
            home = resolver.resolve(f["comp"], f["raw_home"])
            away = resolver.resolve(f["comp"], f["raw_away"])
            if home and away:
                k = fixture_identity_key(f["comp"], f["date"], home, away)
                e = ensure_observation(f["comp"], f["date"], home, away, f["raw_home"], f["raw_away"], "fixturedownload", f["kickoff_utc"], f.get("provider_event_id"))
                add_source(e, "fixturedownload", f["date"], f["kickoff_utc"], f["raw_home"], f["raw_away"], f.get("provider_event_id"))
                if not f["kickoff_utc"]:
                    e["time_tbc"] = True
                n_ok += 1
            else:
                add_unresolved_fixture("fixturedownload", f)
        sources["fixturedownload"] = {"ok": feed_stats.get("succeeded", 0) > 0, "fixtures": len(fdl), "resolved": n_ok, **feed_audit_fields(feed_stats), **source_audit_fields()}
    except Exception as exc:  # noqa: BLE001
        sources["fixturedownload"] = {"ok": False, "fixtures": 0, "error": str(exc)[:160], **source_audit_fields(available=False)}
        log("[fixtures] fixturedownload failed:", exc)

    # 2) openfootball public JSON (fixtures for 8 top divisions)
    try:
        feed_stats = {}
        ofs = F.fetch_openfootball(audit=feed_stats)
        n_ok = 0
        for f in sorted(ofs, key=observation_order):
            home = resolver.resolve(f["comp"], f["raw_home"])
            away = resolver.resolve(f["comp"], f["raw_away"])
            if home and away:
                k = fixture_identity_key(f["comp"], f["date"], home, away)
                e = ensure_observation(f["comp"], f["date"], home, away, f["raw_home"], f["raw_away"], "openfootball", f["kickoff_utc"], f.get("provider_event_id"))
                add_source(e, "openfootball", f["date"], f["kickoff_utc"], f["raw_home"], f["raw_away"], f.get("provider_event_id"))
                if not f["kickoff_utc"]:
                    e["time_tbc"] = True
                n_ok += 1
            else:
                add_unresolved_fixture("openfootball", f)
        sources["openfootball"] = {"ok": feed_stats.get("succeeded", 0) > 0, "fixtures": len(ofs), "resolved": n_ok, **feed_audit_fields(feed_stats), **source_audit_fields()}
    except Exception as exc:  # noqa: BLE001
        sources["openfootball"] = {"ok": False, "fixtures": 0, "error": str(exc)[:160], **source_audit_fields(available=False)}
        log("[fixtures] openfootball failed:", exc)

    # 2b) TheSportsDB next-listed event per tracked league (verification only)
    try:
        feed_stats = {}
        tnx = F.fetch_tsdb_next(audit=feed_stats)
        n_ok = 0
        for f in sorted(tnx, key=observation_order):
            home = resolver.resolve(f["comp"], f["raw_home"])
            away = resolver.resolve(f["comp"], f["raw_away"])
            if home and away:
                k = fixture_identity_key(f["comp"], f["date"], home, away)
                e = ensure_observation(f["comp"], f["date"], home, away, f["raw_home"], f["raw_away"], "thesportsdb", f["kickoff_utc"], f.get("provider_event_id"))
                add_source(e, "thesportsdb", f["date"], f["kickoff_utc"], f["raw_home"], f["raw_away"], f.get("provider_event_id"))
                n_ok += 1
            else:
                add_unresolved_fixture("thesportsdb", f)
        sources["thesportsdb_next"] = {"ok": feed_stats.get("succeeded", 0) > 0, "fixtures": len(tnx), "resolved": n_ok, **feed_audit_fields(feed_stats), **source_audit_fields()}
    except Exception as exc:  # noqa: BLE001
        sources["thesportsdb_next"] = {"ok": False, "fixtures": 0, "error": str(exc)[:160], **source_audit_fields(available=False)}
        log("[fixtures] thesportsdb next failed:", exc)

    # 3) OpenLigaDB (verification only)
    try:
        ols = F.fetch_openligadb()
        n_add = 0
        for f in sorted(ols, key=observation_order):
            home = resolver.resolve("D1", f["raw_home"])
            away = resolver.resolve("D1", f["raw_away"])
            if not (home and away):
                add_unresolved_fixture("openligadb", {"comp": "D1", **f})
                continue
            e = ensure_observation("D1", f["date"], home, away, f["raw_home"], f["raw_away"], "openligadb", f["kickoff_utc"], f.get("provider_event_id"))
            add_source(e, "openligadb", f["date"], f["kickoff_utc"], f["raw_home"], f["raw_away"], f.get("provider_event_id"))
            e["time_tbc"] = f["kickoff_utc"] is None
            n_add += 1
        sources["openligadb"] = {"ok": True, "fixtures": len(ols), "matched": n_add, **source_audit_fields(12)}
    except Exception as exc:  # noqa: BLE001
        sources["openligadb"] = {"ok": False, "fixtures": 0, "error": str(exc)[:160], **source_audit_fields(available=False)}
        log("[fixtures] openligadb failed:", exc)

    # 4) TheSportsDB daily events (other competitions, unrated)
    try:
        feed_stats = {}
        tss = F.fetch_tsdb(now.astimezone(EAT), audit=feed_stats)
        for f in sorted(tss, key=observation_order):
            k = fixture_identity_key(f["comp"], f["date"], "?" + F.norm_team(f["raw_home"]), "?" + F.norm_team(f["raw_away"]))
            e = ensure(k, f["comp"], None, None, f["raw_home"], f["raw_away"])
            e["identity_status"] = "unresolved"
            e["identity_issues"] = [
                {"side": "home", "status": "unresolved", "reason": "no_competition_scoped_resolution",
                 "raw_name": f["raw_home"]},
                {"side": "away", "status": "unresolved", "reason": "no_competition_scoped_resolution",
                 "raw_name": f["raw_away"]},
            ]
            add_source(e, "thesportsdb", f["date"], f["kickoff_utc"], provider_event_id=f.get("provider_event_id"))
            e["ts_league"] = f.get("league")
        sources["thesportsdb"] = {"ok": feed_stats.get("succeeded", 0) > 0, "fixtures": len(tss), **feed_audit_fields(feed_stats), **source_audit_fields()}
    except Exception as exc:  # noqa: BLE001
        sources["thesportsdb"] = {"ok": False, "fixtures": 0, "error": str(exc)[:160], **source_audit_fields(available=False)}
        log("[fixtures] thesportsdb failed:", exc)

    out = []
    for e in merged.values():
        kick = e["kickoff_utc"]
        if kick:
            dt = datetime.strptime(kick, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
            if dt < now - timedelta(hours=2, minutes=45) or dt > horizon:
                continue
            eat = dt.astimezone(EAT)
            e["kickoff_eat"] = eat.strftime("%Y-%m-%d %H:%M")
            e["date_eat"] = eat.strftime("%Y-%m-%d")
        else:
            if not e["date"] or e["date"] < today_eat.strftime("%Y-%m-%d") or e["date"] > horizon.astimezone(EAT).strftime("%Y-%m-%d"):
                continue
            e["kickoff_eat"] = None
            e["date_eat"] = e["date"]
            e["time_tbc"] = True
        # Canonicalize raw evidence before conflict evaluation and serialization.
        # Feed row order must not change audit output or provider-conflict ordering.
        e["source_observations"] = sorted(
            e.get("source_observations", []),
            key=lambda item: (
                str(item.get("source") or ""),
                str(item.get("observed") or ""),
                str(item.get("raw_home") or ""),
                str(item.get("raw_away") or ""),
                str(item.get("provider_event_id") or ""),
            ),
        )
        # First reject providers whose own repeated observations disagree.
        # A provider contributes at most one independent vote per fixture.
        internal_conflicts = provider_observation_conflicts(e.get("source_observations", []))
        source_values = exclude_conflicted_provider_sources(
            e["sources"], internal_conflicts
        )
        # Verification then requires independent providers to agree on date and,
        # when both publish them, compatible UTC kick-off times.
        reconciliation = reconcile_fixture_sources(source_values)
        agree = sorted(reconciliation["agreeing"])
        e["source_evidence"] = [
            {"source": item["source"], "provider": item["source"].removesuffix("_next"),
             "observed": item["observed"], "raw_home": item.get("raw_home"),
             "raw_away": item.get("raw_away"),
             "provider_event_id": item.get("provider_event_id")}
            for item in e.get("source_observations", [])
        ]
        e["source_evidence"].sort(key=lambda item: (
            str(item.get("provider") or ""),
            str(item.get("observed") or ""),
            str(item.get("raw_home") or ""),
            str(item.get("raw_away") or ""),
            str(item.get("provider_event_id") or ""),
        ))
        e["source_conflicts"] = sorted(
            internal_conflicts + reconciliation["conflicts"],
            key=lambda item: json.dumps(item, ensure_ascii=False, sort_keys=True, default=str),
        )
        e["identity_status"] = fixture_identity_status_after_conflicts(
            e.get("identity_status", "unresolved"), internal_conflicts
        )
        if e["identity_status"] == "ambiguous" and any(
            item.get("reason") == "provider_internal_event_id_conflict"
            for item in internal_conflicts
        ):
            e.setdefault("identity_issues", []).append({
                "status": "ambiguous",
                "reason": "provider_internal_event_id_conflict",
                "detail": "One provider assigned multiple event IDs to observations grouped as one fixture.",
            })
        e["identity_issues"] = sorted(
            e.get("identity_issues", []),
            key=lambda item: json.dumps(item, ensure_ascii=False, sort_keys=True, default=str),
        )
        e["sources"] = agree
        # Never retain a kickoff copied from a provider that failed reconciliation.
        # Date-only evidence can corroborate the fixture date, not its kickoff.
        e["kickoff_utc"] = confirmed_fixture_kickoff(source_values, agree)
        e["time_tbc"] = e["kickoff_utc"] is None
        e["verified"] = (
            len(agree) >= 2
            and e.get("identity_status") == "resolved"
            and not e["source_conflicts"]
        )
        e["date"] = e["date_eat"]
        out.append(e)
    # Establish canonical fixture indices before recording cross-fixture references.
    # Otherwise counterpart_index would depend on the order providers were processed.
    out.sort(key=lambda x: (
        x.get("kickoff_utc") or (x.get("date_eat") or "") + "T23:59:59Z",
        str(x.get("comp") or ""),
        str(x.get("home") or ""),
        str(x.get("away") or ""),
        str(x.get("raw_home") or ""),
        str(x.get("raw_away") or ""),
        str(x.get("identity_status") or ""),
        json.dumps(x.get("source_evidence", []), ensure_ascii=False, sort_keys=True, default=str),
    ))
    # Flag reversed home/away duplicates without merging or suppressing either row.
    for candidate in reversed_fixture_duplicate_candidates(out):
        for index in (candidate["left_index"], candidate["right_index"]):
            fixture = out[index]
            fixture.setdefault("source_conflicts", []).append({
                "source": "cross_fixture_check",
                "provider": "cross_fixture_check",
                "reason": candidate["reason"],
                "observed": candidate["date"],
                "counterpart_index": (
                    candidate["right_index"] if index == candidate["left_index"]
                    else candidate["left_index"]
                ),
            })
            fixture["verified"] = False
    for fixture in out:
        fixture["source_conflicts"] = sorted(
            fixture.get("source_conflicts", []),
            key=lambda item: json.dumps(item, ensure_ascii=False, sort_keys=True, default=str),
        )
    log(f"[fixtures] {len(out)} upcoming fixtures, {sum(1 for x in out if x['verified'])} verified")
    return out, sources


def assert_unique_fixture_ids(fixtures: list[dict]) -> None:
    """Fail the refresh before publishing cards or ledger rows with colliding IDs."""
    seen = set()
    duplicates = set()
    for fixture in fixtures:
        fixture_id = fixture.get("id") if isinstance(fixture, dict) else None
        if not isinstance(fixture_id, str) or not fixture_id.strip():
            raise ValueError("Fixture payload contains a missing or invalid public ID")
        if fixture_id in seen:
            duplicates.add(fixture_id)
        seen.add(fixture_id)
    if duplicates:
        raise ValueError(
            "Fixture payload contains duplicate public IDs: "
            + ", ".join(sorted(duplicates))
        )


# ---------------------------------------------------------- ledger ----------
LEDGER_EXPIRE_DAYS = 14  # only unmatched results age out; ambiguity and identity failures require review

def build_live_entry(fixture: dict, now: datetime) -> dict:
    """Capture an immutable pre-match forecast with explicit lifecycle timestamps."""
    snapshot_utc = now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    average = next((book for book in fixture.get("books", []) if book.get("key") == "avg"), None)
    return {
        "id": fixture["id"],
        # Keep added_utc for existing consumers; snapshot_utc states its meaning.
        "added_utc": snapshot_utc,
        "forecast_snapshot_utc": snapshot_utc,
        # This is the scheduled kickoff boundary, not a claim that a refresh
        # observed the match starting at precisely this instant.
        "scheduled_freeze_utc": fixture.get("kickoff_utc"),
        "date_eat": fixture["date_eat"],
        "kickoff_eat": fixture["kickoff_eat"],
        "kickoff_utc": fixture.get("kickoff_utc"),
        "comp": fixture["comp"],
        "league_en": fixture["league_en"],
        "league_fr": fixture["league_fr"],
        "home": fixture["home"],
        "away": fixture["away"],
        # Retain the provider-scoped IDs captured at forecast time so a later
        # independently verified result can be linked without fuzzy team/date matching.
        "source_evidence": fixture.get("source_evidence", []),
        "selection_eligible": True,
        "top_pick": fixture["top_pick"],
        "safest": fixture["safest"],
        "p1x2": fixture["probs"]["1x2"],
        "odds_avg": average["odds"] if average else None,
        "status": "pending",
    }


def add_new_live_forecasts(live: list[dict], rated: list[dict], now: datetime) -> list[dict]:
    """Append eligible fixture IDs once; never refresh an existing forecast snapshot."""
    existing = {entry.get("id") for entry in live}
    for fixture in rated:
        fixture_id = fixture.get("id")
        if fixture.get("selection_eligible") is not True or fixture_id in existing:
            continue
        live.append(build_live_entry(fixture, now))
        existing.add(fixture_id)
    return live



def settle_ledger(live: list[dict], results_index: dict, resolver, today_eat: date, now: datetime) -> list[dict]:
    """Settle only unique, identity-resolved result candidates; retain audit metadata."""
    for entry in live:
        if entry.get("status") != "pending":
            continue
        # Legacy or explicitly ineligible forecasts remain audit-only; do not
        # settle them as part of the public live-prediction record.
        if entry.get("selection_eligible") is not True:
            continue
        try:
            forecast_date = date.fromisoformat(str(entry.get("date_eat", "")))
            age_days = (today_eat - forecast_date).days
        except (TypeError, ValueError):
            forecast_date = None
            age_days = None

        # A result must not settle a pre-match forecast before its scheduled
        # kickoff. New entries carry canonical UTC kickoff; legacy entries
        # without it fail closed for the remainder of their scheduled EAT day.
        kickoff_text = entry.get("kickoff_utc")
        kickoff_dt = None
        kickoff_valid = False
        if isinstance(kickoff_text, str):
            try:
                kickoff_dt = datetime.strptime(kickoff_text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
                kickoff_valid = kickoff_dt.strftime("%Y-%m-%dT%H:%M:%SZ") == kickoff_text
            except ValueError:
                pass
        if kickoff_valid and now.astimezone(UTC) <= kickoff_dt:
            outcome = {"status": "not_found", "reason": "forecast_not_due_kickoff", "candidate_count": 0}
        elif not kickoff_valid and forecast_date is not None and today_eat <= forecast_date:
            outcome = {"status": "not_found", "reason": "kickoff_time_unverified", "candidate_count": 0}
        else:
            outcome = resolve_result(entry, results_index, resolver, today_eat=today_eat)

        entry["settlement_audit"] = {
            "checked_utc": now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "status": outcome["status"],
            "reason": outcome.get("reason"),
            "candidate_count": outcome.get("candidate_count", 0),
            "candidate_dates": outcome.get("candidate_dates", []),
            "age_days": age_days,
            "kickoff_utc": kickoff_text if kickoff_valid else None,
        }
        if outcome["status"] != "settled":
            # Never auto-void ambiguous scores or unresolved team identities:
            # those require explicit data review, not silent removal.
            if (outcome.get("reason") == "no_matching_result"
                    and age_days is not None and age_days > LEDGER_EXPIRE_DAYS):
                entry["status"] = "void"
                entry["void_reason"] = "no_result_after_14_days"
                entry["settled_utc"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
            continue
        entry["status"] = "settled"
        hg, ag = outcome["score"]
        entry["status"] = "settled"
        entry["score"] = [hg, ag]
        entry["settled_utc"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        entry["settlement_source"] = outcome["source"]
        entry["settlement_verification"] = outcome["verification"]
        entry["settlement_match_date"] = outcome["date"]
        tk = entry["top_pick"]["pick"]
        sk = entry["safest"]["pick"]
        th = E.pick_hits(tk, hg, ag)
        sh = E.pick_hits(sk, hg, ag)
        y = 0 if hg > ag else (1 if hg == ag else 2)
        p = entry["p1x2"]
        onehot = [1.0 if i == y else 0.0 for i in range(3)]
        entry["top_hit"] = bool(th)
        entry["safest_hit"] = None if sh is None else bool(sh)
        entry["brier"] = rnd(sum((p[i] - onehot[i]) ** 2 for i in range(3)))
        entry["logloss"] = rnd(-math.log(max(p[y], 1e-9)))
    return live


def _settled_window(settled: list[dict]) -> dict:
    n = len(settled)
    if n == 0:
        return {"settled": 0, "hits": 0, "hit_rate": None, "brier": None, "logloss": None,
                "safest_settled": 0, "safest_hits": 0, "safest_hit_rate": None}
    hits = sum(1 for e in settled if e.get("top_hit"))
    safest = [e for e in settled if e.get("safest_hit") is not None]
    sh = sum(1 for e in safest if e["safest_hit"])
    return {"settled": n, "hits": hits, "hit_rate": rnd(hits / n),
            "brier": rnd(sum(e["brier"] for e in settled) / n),
            "logloss": rnd(sum(e["logloss"] for e in settled) / n),
            "safest_settled": len(safest), "safest_hits": sh,
            "safest_hit_rate": rnd(sh / len(safest)) if safest else None}


def _valid_settled_live_entry(entry: dict) -> bool:
    """Accept only complete, provenance-labelled settlements in public metrics."""
    if not isinstance(entry, dict) or entry.get("status") != "settled":
        return False
    if entry.get("selection_eligible") is not True:
        return False
    if entry.get("settlement_verification") != "independently_verified":
        return False
    try:
        date_text = entry.get("date_eat")
        if not isinstance(date_text, str) or date.fromisoformat(date_text).isoformat() != date_text:
            return False
        score = entry.get("score")
        probs = entry.get("p1x2")
        raw_brier, raw_logloss = entry.get("brier"), entry.get("logloss")
        if (isinstance(raw_brier, bool) or not isinstance(raw_brier, (int, float))
                or isinstance(raw_logloss, bool) or not isinstance(raw_logloss, (int, float))):
            return False
        brier, logloss = float(raw_brier), float(raw_logloss)
        if (not isinstance(score, list) or len(score) != 2
                or any(type(x) is not int or x < 0 for x in score)):
            return False
        if (not isinstance(probs, list) or len(probs) != 3
                or any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)) for x in probs)):
            return False
        if any(float(x) < 0 or float(x) > 1 for x in probs):
            return False
        if abs(sum(float(x) for x in probs) - 1.0) > 0.02:
            return False
        if not (math.isfinite(brier) and 0 <= brier <= 2 and math.isfinite(logloss) and logloss >= 0):
            return False
        if type(entry.get("top_hit")) is not bool:
            return False
        if entry.get("safest_hit") is not None and type(entry.get("safest_hit")) is not bool:
            return False
    except (TypeError, ValueError, OverflowError):
        return False
    return True


def live_record(live: list[dict], today_eat: date | None = None) -> dict:
    # Legacy ledger entries without an explicit eligibility flag are audit-only.
    eligible = [e for e in live if e.get("selection_eligible") is True]
    settled = [e for e in eligible if _valid_settled_live_entry(e)]
    n = len(settled)
    void = sum(1 for e in eligible if e.get("status") == "void")
    pending = sum(1 for e in eligible if e.get("status") == "pending")
    # Rolling live windows measured on the match date (never on the backtest).
    ref = today_eat or max((date.fromisoformat(e["date_eat"]) for e in settled if e.get("date_eat")), default=None)
    rolling = {}
    for key, days in (("d30", 30), ("d90", 90)):
        if ref is None:
            rolling[key] = _settled_window([])
        else:
            cut = (ref - timedelta(days=days)).strftime("%Y-%m-%d")
            rolling[key] = _settled_window([e for e in settled if (e.get("date_eat") or "") >= cut])
    base = {"void": void, "pending": pending, "rolling": rolling, "metrics_validated": True}
    if n == 0:
        base.update({"settled": 0, "hits": 0, "misses": 0, "hit_rate": None, "brier": None, "logloss": None,
                     "safest_settled": 0, "safest_hits": 0, "safest_hit_rate": None})
        return base
    hits = sum(1 for e in settled if e.get("top_hit"))
    safest = [e for e in settled if e.get("safest_hit") is not None]
    base.update({
        "settled": n, "hits": hits, "misses": n - hits, "hit_rate": rnd(hits / n),
        "brier": rnd(sum(e["brier"] for e in settled) / n),
        "logloss": rnd(sum(e["logloss"] for e in settled) / n),
        "safest_settled": len(safest), "safest_hits": sum(1 for e in safest if e["safest_hit"]),
        "safest_hit_rate": rnd(sum(1 for e in safest if e["safest_hit"]) / len(safest)) if safest else None,
    })
    return base


# ------------------------------------------------------------ news ----------
def walkforward_record(r: dict) -> dict:
    """Serialize one settled OOS forecast, retaining every candidate for counterfactual audits."""
    picks = E.pick_set(np.array(r["p"]), r["cs"])
    hit = E.pick_hits(picks["1x2"][0], r["hg"], r["ag"])
    sh = E.pick_hits(picks["safest"][1], r["hg"], r["ag"])
    y = 0 if r["hg"] > r["ag"] else (1 if r["hg"] == r["ag"] else 2)
    candidate_markets = ("1x2", "dc", "ou15", "ou25", "ou35", "btts")
    candidate_picks = []
    for market in candidate_markets:
        pick, probability = picks[market]
        outcome = E.pick_hits(pick, r["hg"], r["ag"])
        candidate_picks.append({
            "market": market, "pick": pick, "p": round(float(probability), 4),
            "hit": None if outcome is None else bool(outcome),
        })
    return {
        "d": r["d"], "c": r["c"], "h": r["h"], "a": r["a"], "score": f"{r['hg']}-{r['ag']}",
        "p1x2": [round(x, 3) for x in r["p"][:3]], "pick": picks["1x2"][0], "p_pick": round(picks["1x2"][1], 4),
        "hit": bool(hit), "safest": picks["safest"][1], "p_safest": round(picks["safest"][2], 4),
        "safest_market": picks["safest"][0], "safest_hit": None if sh is None else bool(sh),
        "candidate_picks": candidate_picks,
        "brier": rnd(sum(((r["p"][i] - (1.0 if i == y else 0.0)) ** 2) for i in range(3))),
        "logloss": rnd(-math.log(max(r["p"][y], 1e-9))),
    }


def pick_label(pick: str, lang: str) -> str:
    en = {"1": "Home win", "X": "Draw", "2": "Away win", "H": "Home (draw no bet)", "A": "Away (draw no bet)",
          "1X": "Home or draw (1X)", "X2": "Draw or away (X2)", "12": "Home or away (12)",
          "O1.5": "Over 1.5 goals", "U1.5": "Under 1.5 goals", "O2.5": "Over 2.5 goals", "U2.5": "Under 2.5 goals",
          "O3.5": "Over 3.5 goals", "U3.5": "Under 3.5 goals", "BTTS": "Both teams to score", "NOBTTS": "Not both teams to score"}
    fr = {"1": "Victoire domicile", "X": "Match nul", "2": "Victoire extérieur", "H": "Domicile (remboursé si nul)",
          "A": "Extérieur (remboursé si nul)", "1X": "Domicile ou nul (1X)", "X2": "Nul ou extérieur (X2)",
          "12": "Domicile ou extérieur (12)", "O1.5": "Plus de 1,5 but", "U1.5": "Moins de 1,5 but",
          "O2.5": "Plus de 2,5 buts", "U2.5": "Moins de 2,5 buts", "O3.5": "Plus de 3,5 buts", "U3.5": "Moins de 3,5 buts",
          "BTTS": "Les deux équipes marquent", "NOBTTS": "Les deux équipes ne marquent pas"}
    if pick in en:
        return (en if lang == "en" else fr)[pick]
    if "-" in pick:
        return f"Score exact {pick}" if lang == "fr" else f"Correct score {pick}"
    return pick


def pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def build_news(predictions: list[dict], perf: dict, meta: dict, gate: dict) -> list[dict]:
    rated = [f for f in predictions if f.get("rated") and f.get("selection_eligible") is True]
    news = []
    if not rated:
        return news

    def add(kind, date_eat, comp, en, fr):
        news.append({"id": f"n{len(news)+1}", "kind": kind, "date": date_eat, "comp": comp, "en": en, "fr": fr})

    dates = sorted({f["date_eat"] for f in rated})
    today_eat = meta["today_eat"]
    slate_date = today_eat if today_eat in dates else (dates[0] if dates else today_eat)
    slate = [f for f in rated if f["date_eat"] == slate_date]
    comps_n = len({f["comp"] for f in slate})
    with_odds = sum(1 for f in slate if f.get("books"))
    label_en = "Today" if slate_date == today_eat else f"Next slate ({slate_date})"
    label_fr = "Aujourd'hui" if slate_date == today_eat else f"Prochain programme ({slate_date})"
    add("slate", slate_date, None,
        f"{label_en}: {len(slate)} rated fixtures in {comps_n} competitions. {with_odds} carry bookmaker odds.",
        f"{label_fr} : {len(slate)} matchs notés dans {comps_n} compétitions. {with_odds} avec cotes bookmakers.")

    # Only promote a safest pick to editorial highlights when it clears
    # the configured confidence floor; retain lower-confidence picks in
    # fixture-level analysis with an explicit qualification flag.
    safest_sorted = sorted(
        (f for f in slate if f.get("safest", {}).get("qualified") is True),
        key=lambda f: -f["safest"]["p"],
    )
    for f in safest_sorted[:2]:
        s = f["safest"]
        en = f"Safest pick: {f['home']} vs {f['away']} ({f['league_en']}) — {pick_label(s['pick'], 'en')} at {pct(s['p'])} confidence."
        fr = f"Pari le plus sûr : {f['home']} vs {f['away']} ({f['league_fr']}) — {pick_label(s['pick'], 'fr')} à {pct(s['p'])} de confiance."
        add("safest", f["date_eat"], f["comp"], en, fr)

    vals = []
    for f in slate:
        # Defense in depth: editorial value claims require explicit, validated
        # pre-kickoff odds provenance, even if upstream payloads are malformed.
        if (f.get("odds_provenance") or {}).get("eligible") is not True:
            continue
        for v in f.get("value", []):
            vals.append((v["ev"], f, v))
    vals.sort(key=lambda x: -x[0])
    for ev, f, v in vals[:2]:
        mkt_p = v["p"]
        fair = 1.0 / max(mkt_p, 1e-6)
        market_p = min(1.0, 1.0 / v["odds"])
        en = (f"Value edge: {pick_label(v['pick'], 'en')} in {f['home']} vs {f['away']} at {v['odds']:.2f} "
              f"({v['book']}). Model {pct(mkt_p)} vs market {pct(market_p)} (fair {fair:.2f}), EV {pct(v['ev'])}.")
        fr = (f"Valeur détectée : {pick_label(v['pick'], 'fr')} sur {f['home']} vs {f['away']} à {v['odds']:.2f} "
              f"({v['book']}). Modèle {pct(mkt_p)} contre marché {pct(market_p)} (juste {fair:.2f}), EV {pct(v['ev'])}.")
        add("value", f["date_eat"], f["comp"], en, fr)

    bankers = sorted(slate, key=lambda f: -f["top_pick"]["p"])
    if bankers:
        f = bankers[0]
        tp = f["top_pick"]
        en = f"Banker watch: {pick_label(tp['pick'], 'en')} for {f['home']} vs {f['away']} at {pct(tp['p'])}. xG {f['xg']['home']:.2f} – {f['xg']['away']:.2f}."
        fr = f"Favori solide : {pick_label(tp['pick'], 'fr')} pour {f['home']} vs {f['away']} à {pct(tp['p'])}. xG {f['xg']['home']:.2f} – {f['xg']['away']:.2f}."
        add("banker", f["date_eat"], f["comp"], en, fr)

    # model vs market disagreements (upset watch) and draw watch
    disagree = []
    for f in slate:
        # Market-disagreement highlights are odds-derived too; do not compare
        # model probabilities with prices lacking pre-kickoff retrieval proof.
        if (f.get("odds_provenance") or {}).get("eligible") is not True:
            continue
        avg = next((b for b in f.get("books", []) if b["key"] == "avg"), None)
        if not avg:
            continue
        p = f["probs"]["1x2"]
        mkt = avg["implied"]
        fav_m = max(range(3), key=lambda i: mkt[i])
        fav_p = max(range(3), key=lambda i: p[i])
        if fav_m != fav_p:
            disagree.append((p[fav_p] - mkt[fav_p], f, fav_p))
    disagree.sort(key=lambda x: -x[0])
    if disagree:
        diff, f, i = disagree[0]
        team = f["home"] if i == 0 else (f["away"] if i == 2 else "Draw")
        avg = next((b for b in f.get("books", []) if b["key"] == "avg"), None)
        mkt_p = avg["implied"][i] if avg else 0.0
        en = (f"Upset watch: OMEGA disagrees with the market on {f['home']} vs {f['away']} — {pick_label(['1','X','2'][i], 'en')} "
              f"({team}) at {pct(f['probs']['1x2'][i])} vs market {pct(mkt_p)}.")
        fr = (f"Alerte surprise : OMEGA diverge du marché sur {f['home']} vs {f['away']} — {pick_label(['1','X','2'][i], 'fr')} "
              f"({team}) à {pct(f['probs']['1x2'][i])} contre {pct(mkt_p)} pour le marché.")
        # avoid duplicate of banker
        if f is not bankers[0]:
            add("upset", f["date_eat"], f["comp"], en, fr)
    draw_top = max(slate, key=lambda f: f["probs"]["1x2"][1])
    if draw_top["probs"]["1x2"][1] >= 0.27:
        en = f"Draw watch: {draw_top['home']} vs {draw_top['away']} has the highest draw probability on the slate ({pct(draw_top['probs']['1x2'][1])})."
        fr = f"Nul en vue : {draw_top['home']} vs {draw_top['away']} affiche la plus forte probabilité de nul du programme ({pct(draw_top['probs']['1x2'][1])})."
        add("draw", draw_top["date_eat"], draw_top["comp"], en, fr)

    cov = meta["counts"]
    add("verified", slate_date, None,
        f"Fixture checks: {cov['fixtures_verified']} of {cov['fixtures_total']} upcoming fixtures are confirmed by two or more independent sources.",
        f"Contrôle des matchs : {cov['fixtures_verified']} des {cov['fixtures_total']} matchs à venir sont confirmés par au moins deux sources indépendantes.")
    ll = perf["omega"]["logloss"]; bll = perf["league_baseline"]["logloss"]
    en = (f"Engine audit: {cov['historical_matches']:,} real historical matches, {cov['walkforward_matches']:,} walk-forward forecasts, "
          f"log loss {ll:.4f} vs league baseline {bll:.4f}.")
    fr = (f"Audit du moteur : {cov['historical_matches']:,} matchs historiques réels, {cov['walkforward_matches']:,} prévisions en marche avant, "
          f"log loss {ll:.4f} contre {bll:.4f} pour la référence des ligues.")
    add("engine", slate_date, None, en, fr)
    lr = perf.get("live_record") or {}
    if lr.get("settled", 0) > 0:
        en = f"Live ledger: {lr['hits']} of {lr['settled']} settled top picks landed ({pct(lr['hit_rate'])}). {lr.get('pending', 0)} forecasts pending."
        fr = f"Registre en direct : {lr['hits']} picks principaux gagnés sur {lr['settled']} réglés ({pct(lr['hit_rate'])}). {lr.get('pending', 0)} prévisions en attente."
        add("ledger", slate_date, None, en, fr)
    else:
        add("ledger", slate_date, None,
            f"Live ledger opened with {lr.get('pending', 0)} pending forecasts. Settlement is automatic when results arrive.",
            f"Registre en direct ouvert avec {lr.get('pending', 0)} prévisions en attente. Le règlement est automatique dès l'arrivée des résultats.")
    return news[:10]


# ---------------------------------------------------------- main ------------
def main() -> int:
    t0 = time.time()
    now = datetime.now(UTC)
    today_eat = now.astimezone(EAT)
    log(f"[omega] run at {now.strftime('%Y-%m-%dT%H:%M:%SZ')} (EAT {today_eat.strftime('%Y-%m-%d %H:%M')})")

    # 1) data
    matches, comps, hist_status = F.fetch_history()
    result_provenance = result_provenance_summary(matches)
    # Preserve the complete feed result set for provenance reporting, but only
    # use records with known-safe provenance in model training and team mapping.
    model_matches = eligible_result_records(matches)
    excluded_model_rows = len(matches) - len(model_matches)
    log(f"[history] excluded {excluded_model_rows} disputed, ambiguous, or unclassified score records from model use")
    by_comp = defaultdict(list)
    for m in model_matches:
        by_comp[m["comp"]].append(m)

    # 2) fixtures
    fixtures, fix_status = collect_fixtures(matches, now)

    # 3) walk-forward audit
    engines, starts = {}, {}
    eligible_competitions, competition_coverage = competition_engine_eligibility(by_comp, comps)
    for c in sorted(eligible_competitions):
        rows = by_comp[c]
        grp = comps[c]["group"]
        st = E.day_ord(C.BACKTEST_START_MAIN if grp == "main" else C.BACKTEST_START_EXTRA)
        if st > today_eat.date().toordinal() - 200:
            st = today_eat.date().toordinal() - 200
        engines[c] = E.CompEngine(c, rows)
        starts[c] = st
    log(f"[omega] engines: {len(engines)} competitions; excluded: {competition_coverage['excluded']}")
    records, weights, calib, buffer = E.run_walkforward(engines, starts, log)
    t_wf = time.time()
    log(f"[walkforward] done in {time.time() - t0:.1f}s, {len(records)} out-of-sample forecasts")
    agg = E.aggregate(records, comps)

    # 4) live forecasts
    today_ord = today_eat.date().toordinal()
    fixtures_payload = []
    for fx in fixtures:
        c = fx["comp"]
        meta_c = comps.get(c) or {"name_en": fx.get("ts_league") or c, "name_fr": fx.get("ts_league") or c,
                                  "country_en": "Other", "country_fr": "Autres"}
        payload = E.fixture_payload(fx, engines.get(c), meta_c, weights, calib, today_ord, now)
        if not payload.get("rated"):
            payload["league_en"] = payload["league_en"] or meta_c.get("name_en")
        fixtures_payload.append(payload)
    assert_unique_fixture_ids(fixtures_payload)
    rated = [f for f in fixtures_payload if f.get("rated")]
    log(f"[predictions] {len(rated)} rated fixtures of {len(fixtures_payload)} upcoming")

    # Build and validate the current prediction contract before mutating any
    # persistent public snapshot, including the live ledger.
    predictions_payload = {
        "schema_version": 2,
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "today_eat": today_eat.strftime("%Y-%m-%d"),
        "dates": sorted({f["date_eat"] for f in fixtures_payload}),
        "fixtures": fixtures_payload,
    }
    validate_predictions_payload_contract(predictions_payload)

    # 5) ledger
    ledger_path = C.DATA_DIR / "ledger.json"
    ledger = read_json(ledger_path, {"live": []}) or {"live": []}
    live = ledger.get("live", [])
    results_index = build_result_index(model_matches)
    settlement_resolver = F.TeamResolver(model_matches)
    # Keep the public settlement audit on the same explicit eligibility
    # boundary as the live record; legacy/ineligible pending rows remain stored
    # for audit history but must not inflate public live-settlement diagnostics.
    eligible_live = [e for e in live if e.get("selection_eligible") is True]
    settlement_diagnostics = build_settlement_diagnostics(
        eligible_live, results_index, settlement_resolver, today_eat=today_eat.date()
    )
    log(
        "[settlement-audit] pending={total_pending_checked} "
        "would_settle={would_settle} ambiguous={ambiguous} not_found={not_found} "
        "delayed_or_overdue={delayed_or_overdue} needs_review={needs_review}".format(
            **settlement_diagnostics
        )
    )
    live = settle_ledger(live, results_index, settlement_resolver, today_eat.date(), now)
    live = add_new_live_forecasts(live, rated, now)
    pending = [e for e in live if e.get("status") == "pending"]
    void = sorted([e for e in live if e.get("status") == "void"], key=lambda e: e.get("settled_utc") or "", reverse=True)
    settled = sorted([e for e in live if e.get("status") == "settled"], key=lambda e: e.get("settled_utc") or "", reverse=True)
    live = pending + void[:200] + settled[:600]
    lr = live_record(live, today_eat.date())
    # Walk-forward ledger (latest 320 settled forecasts). Preserve all candidate
    # market forecasts so future strategy comparisons can be run out-of-sample.
    wf_ledger = [walkforward_record(r) for r in records[-320:]]
    wf_ledger.reverse()
    write_json(ledger_path, {"generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "live": live, "walkforward": wf_ledger})

    # 6) performance
    n = max(agg["n"], 1)
    MODEL_LABELS = {"poisson": "Poisson", "dixon_coles": "Dixon-Coles", "bivariate_poisson": "Bivariate Poisson",
                    "elo": "Elo", "trueskill": "TrueSkill Gaussian", "form": "Form + xG proxy"}
    omega = {"brier": rnd(agg["brier"]), "logloss": rnd(agg["logloss"]), "hit_rate": rnd(agg["hit1x2"] / n),
             "matches": agg["n"], "ece": rnd(agg["ece_1x2"])}
    league_baseline = {"brier": rnd(agg["base_brier"]), "logloss": rnd(agg["base_ll"]),
                       "hit_rate": rnd(agg["base_hit"] / n)}
    prev12 = {"brier": rnd(agg["prev12_brier"]), "logloss": rnd(agg["prev12_ll"])}
    markets = []
    for k in E.MARKET_ORDER:
        h, tot = agg["markets"][k]
        markets.append({"key": k, "hits": h, "picks": tot, "hit_rate": rnd(h / tot) if tot else None})
    leagues = []
    for c, v in agg["league"].items():
        m = comps.get(c, {"name_en": c, "name_fr": c, "country_en": "", "country_fr": ""})
        n_c = v[0]
        skill = E.league_skill_metrics(v)
        leagues.append({"key": c, "name_en": m["name_en"], "name_fr": m["name_fr"], "country_en": m["country_en"],
                        "country_fr": m["country_fr"], "n": n_c, "hit_rate": rnd(v[1] / n_c) if n_c else None,
                        "brier": rnd(v[2] / n_c) if n_c else None, "logloss": rnd(v[3] / n_c) if n_c else None,
                        "safest_hit_rate": rnd(v[4] / v[5]) if v[5] else None, **skill})
    leagues.sort(key=lambda x: x["name_en"])
    seasons = [{"season": k, "n": v[0], "hit_rate": rnd(v[1] / v[0]), "brier": rnd(v[2] / v[0]), "logloss": rnd(v[3] / v[0])}
               for k, v in sorted(agg["season"].items())]
    monthly = [{"month": k, "n": v[0], "hit_rate": rnd(v[1] / v[0]), "brier": rnd(v[2] / v[0]), "logloss": rnd(v[3] / v[0]),
                "safest_hit_rate": rnd(v[4] / v[0])} for k, v in sorted(agg["month"].items())][-12:]
    bands = [{"band": k, "n": v[1], "hits": v[0], "hit_rate": rnd(v[0] / v[1]), "avg_pred": rnd(v[2] / v[1])}
             for k, v in sorted(agg["bands"].items()) if v[1] > 0]
    bands_safest = [{"band": k, "n": v[1], "hits": v[0], "hit_rate": rnd(v[0] / v[1]), "avg_pred": rnd(v[2] / v[1])}
                    for k, v in sorted(agg["bands_safest"].items()) if v[1] > 0]
    bands_safest_by_market = [
        {"market": market, "ece": rnd(agg["ece_safest_by_market"].get(market)),
         "bands": [{"band": band, "n": values[1], "hits": values[0],
                    "hit_rate": rnd(values[0] / values[1]),
                    "avg_pred": rnd(values[2] / values[1])}
                   for band, values in sorted(market_bands.items()) if values[1] > 0]}
        for market, market_bands in sorted(agg["bands_safest_by_market"].items())
    ]
    thresholds_safest_by_market = [
        {"market": market,
         "thresholds": [{"threshold": threshold, "n": counts[1], "hits": counts[0],
                         "hit_rate": rnd(counts[0] / counts[1]) if counts[1] else None}
                        for threshold, counts in values.items()]}
        for market, values in sorted(agg["thresholds_safest_by_market"].items())
    ]
    thresholds = [{"threshold": k, "n": v[1], "hits": v[0], "hit_rate": rnd(v[0] / v[1]) if v[1] else None}
                  for k, v in agg["thresholds"].items()]
    v = agg["value"]
    # Historical prices have no per-selection capture timestamps or verified
    # pre-kickoff availability. Do not serialize inferred value picks, profit,
    # ROI, or edge breakdowns from those prices, even as "unavailable" metrics.
    value = {"status": "unavailable",
             "reason": "Historical odds lack per-selection capture timestamps and verified pre-kickoff availability; historical value and ROI metrics are suppressed.",
             "picks": 0, "wins": 0, "staked": 0.0, "profit": 0.0,
             "roi": None, "avg_ev": None,
             "by_market": {}, "by_ev": [], "by_conf": [],
             "min_ev": None, "recent": []}
    # bookmaker margins (current season, real historical odds)
    season_start = (today_eat.year if today_eat.month >= 7 else today_eat.year - 1)
    cut = f"{season_start}-07-01"
    margins = {}
    for key, cols in (("b365", ("b365_h", "b365_d", "b365_a")), ("avg", ("odd_h", "odd_d", "odd_a")), ("max", ("max_h", "max_d", "max_a"))):
        ov = []
        for m in matches:
            if m["date"] < cut:
                continue
            a, b, c = (m.get(cols[0]), m.get(cols[1]), m.get(cols[2]))
            if a and b and c:
                ov.append(1 / a + 1 / b + 1 / c - 1.0)
        if ov:
            margins[key] = {"name": E.BOOK_NAMES[key], "matches": len(ov), "avg_overround": rnd(sum(ov) / len(ov))}
    # models
    mw = {k: rnd(x) for k, x in zip(MODEL_NAMES, weights)}
    models = [{"key": k, "name": MODEL_LABELS[k], "logloss": rnd(agg["model_ll"][i]), "brier": rnd(agg["model_brier"][i]),
               "weight": mw[k]} for i, k in enumerate(MODEL_NAMES)]
    for m in models:
        m["weight"] = round(m["weight"], 4)

    counts = {
        # Count only rows admitted to model history; expose the wider raw feed
        # and excluded rows separately for transparent provenance reporting.
        "historical_matches": len(model_matches),
        "historical_records_total": len(matches),
        "historical_excluded_from_model": excluded_model_rows,
        "competitions_total": len(comps),
        "competitions_with_eligible_history": len(by_comp),
        "competitions_history": len(engines),
        "competitions_excluded_from_walkforward": competition_coverage["competitions_excluded"],
        "walkforward_matches": agg["n"],
        "fixtures_total": len(fixtures_payload), "fixtures_rated": len(rated),
        "fixtures_with_odds": sum(1 for f in fixtures_payload if f.get("books")),
        "fixtures_verified": sum(1 for f in fixtures_payload if f.get("verified")),
        "fixtures_with_ou25": sum(1 for f in fixtures_payload if f.get("ou25_odds")),
        "pending_live": lr["pending"],
    }

    # 7) production-validation gate
    checks = []
    def check(key, ok, value, target):
        checks.append({"key": key, "ok": bool(ok), "value": value, "target": target})
    check("sample", agg["n"] >= 3000, agg["n"], ">= 3000")
    check("logloss_vs_league", agg["logloss"] < agg["base_ll"], rnd(agg["logloss"]), f"< league baseline {rnd(agg['base_ll'])}")
    check("logloss_vs_prev12", agg["logloss"] <= agg["prev12_ll"], rnd(agg["logloss"]), f"<= 12-view {rnd(agg['prev12_ll'])}")
    check("brier_vs_league", agg["brier"] < agg["base_brier"], rnd(agg["brier"]), f"< league baseline {rnd(agg['base_brier'])}")
    check("calibration_ece", agg["ece_1x2"] <= 0.035, rnd(agg["ece_1x2"]), "<= 0.035")
    band_bad = [b for b in bands if b["n"] >= 100 and abs(b["hit_rate"] - b["avg_pred"]) > 0.08]
    check("calibration_bands", len(band_bad) == 0, len(band_bad), "0 bands with n>=100 off by > 0.08")
    check("active_models", sum(1 for w in mw.values() if w >= 0.05) >= 4, sum(1 for w in mw.values() if w >= 0.05), ">= 4 models with weight >= 5%")
    active_fixture_sources = independent_source_count(fix_status)
    check("fixture_sources", active_fixture_sources >= 2, active_fixture_sources,
          ">= 2 sources returning usable fixtures")
    check("fixture_verification", counts["fixtures_total"] > 0 and counts["fixtures_verified"] / counts["fixtures_total"] >= 0.5,
          counts["fixtures_verified"], ">= 50% verified by 2+ sources")
    gate_ok = all(c["ok"] for c in checks)
    gate = {"ok": gate_ok, "checks": checks}

    safest_hits, safest_n = agg["markets"]["safest"]
    uncertainty = {
        "method": "95% Wilson score interval for binomial hit rates",
        "one_x_two": {
            "hits": agg["hit1x2"], "n": agg["n"],
            "hit_rate_ci": wilson_interval(agg["hit1x2"], agg["n"]),
        },
        "safest": {
            "hits": safest_hits, "n": safest_n,
            "hit_rate_ci": wilson_interval(safest_hits, safest_n),
        },
        "small_sample_threshold": 100,
        "warning": "Intervals describe sampling uncertainty in hit rates; they do not measure model drift, source errors, market-price availability, or profitability.",
    }

    perf = {
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "today_eat": today_eat.strftime("%Y-%m-%d"),
        "omega": omega, "league_baseline": league_baseline, "prev12": prev12,
        "models": models, "markets": markets, "leagues": leagues, "seasons": seasons, "monthly": monthly,
        "uncertainty": uncertainty, "result_provenance": result_provenance,
        "bands": bands, "bands_safest": bands_safest,
        "bands_safest_by_market": bands_safest_by_market,
        "candidate_market_audit": {
            "description": "Retrospective out-of-sample diagnostics. Market targets differ, so cross-market Brier differences and intervals are exploratory descriptions, not valid tests of market superiority or live selection rules.",
            "markets": agg["candidate_market_audit"],
        },
        "thresholds": thresholds, "thresholds_safest_by_market": thresholds_safest_by_market,
        "value": value,
        "bookmaker_margins": margins, "live_record": lr, "gate": gate,
        "calibration": calib, "weights": mw,
        "weighting": {**E.weighting_diagnostics(records, weights), "stability": E.rolling_model_stability(records)},
        "window": {"start_main": C.BACKTEST_START_MAIN, "start_extra": C.BACKTEST_START_EXTRA,
                   "end": max((r["d"] for r in records), default=None)},
        "counts": counts,
        "safest_min_conf": C.SAFEST_MIN_CONF,
    }
    # season (current) record from walk-forward
    cur_season = f"{season_start}-07-01"
    cur_records = [r for r in records if r["d"] >= cur_season]
    cur_agg = E.aggregate(cur_records, comps)
    cn = max(cur_agg["n"], 1)
    perf["season_record"] = {"season": f"{season_start}/{str(season_start + 1)[-2:]}", "matches": cur_agg["n"],
                             "hit_rate": rnd(cur_agg["hit1x2"] / cn) if cur_agg["n"] else None,
                             "brier": rnd(cur_agg["brier"]) if cur_agg["n"] else None,
                             "logloss": rnd(cur_agg["logloss"]) if cur_agg["n"] else None,
                             "safest_hit_rate": rnd(cur_agg["markets"]["safest"][0] / cur_agg["markets"]["safest"][1])
                             if cur_agg["markets"]["safest"][1] else None,
                             "baseline_logloss": rnd(cur_agg["base_ll"]) if cur_agg["n"] else None}

    # 8) write files
    quality = pipeline_quality(hist_status, fix_status, gate_ok, result_provenance)
    meta = {
        "schema": 1, **quality, "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generated_at_eat": today_eat.strftime("%Y-%m-%d %H:%M"),
        "today_eat": today_eat.strftime("%Y-%m-%d"), "refresh_minutes": 30,
        "site": C.SITE_URL, "repo": C.REPO,
        "counts": counts, "competition_coverage": competition_coverage,
        "result_provenance": result_provenance, "sources": {"history": hist_status, "fixtures": fix_status},
        "weights": mw, "weighting": perf["weighting"], "calibration": calib, "gate_ok": gate_ok, "gate": gate,
        "current_season": perf["season_record"]["season"],
    }
    meta["settlement_audit"] = {
        key: value for key, value in settlement_diagnostics.items()
        if key != "entries"
    }
    sizes = {}
    sizes["settlement_audit"] = write_json(
        C.DATA_DIR / "settlement-audit.json", {
            "generated_at": meta["generated_at"],
            **settlement_diagnostics,
        }
    )
    sizes["meta"] = write_json(C.DATA_DIR / "meta.json", meta)
    sizes["predictions"] = write_json(C.DATA_DIR / "predictions.json", predictions_payload)
    sizes["performance"] = write_json(C.DATA_DIR / "performance.json", perf)
    news = build_news(fixtures_payload, perf, meta, gate)
    sizes["news"] = write_json(C.DATA_DIR / "news.json", {"generated_at": meta["generated_at"], "items": news})
    health = {
        # "ok" means the snapshot completed and can be loaded atomically by the
        # frontend; pipeline_status separately reports degraded source/model quality.
        "status": "ok", **quality, "last_run_utc": meta["generated_at"], "duration_s": round(time.time() - t0, 1),
        "history": hist_status, "fixtures": fix_status, "counts": counts,
        "competition_coverage": competition_coverage, "gate_ok": gate_ok,
    }
    sizes["health"] = write_json(C.DATA_DIR / "health.json", health)
    log(f"[omega] wrote {sizes}")
    log(f"[omega] ensemble logloss={omega['logloss']} brier={omega['brier']} hit={omega['hit_rate']} "
        f"prev12={prev12['logloss']} baseline={league_baseline['logloss']} ece={omega['ece']} gate={'PASS' if gate_ok else 'FAIL'}")
    log(f"[omega] weights={mw}")
    log(f"[omega] total {time.time() - t0:.1f}s (walk-forward {t_wf - t0:.1f}s)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        try:
            C.DATA_DIR.mkdir(parents=True, exist_ok=True)
            prev = read_json(C.DATA_DIR / "health.json", {}) or {}
            prev.update({"status": "failed", "last_error_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")})
            write_json(C.DATA_DIR / "health.json", prev)
        except Exception:  # noqa: BLE001
            pass
        sys.exit(1)
