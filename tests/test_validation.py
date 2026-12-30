from datetime import date, datetime
import json
import sys
import unittest
import numpy as np
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from omega.fetch import TeamResolver, _parse_fd_extra, _parse_fd_season, _parse_openfootball_result_season, _parse_openligadb_season, reconcile_openligadb_history, _deduplicate_history_records, _num
from omega.validation import confirmed_fixture_kickoff, agreeing_sources, exclude_conflicted_provider_sources, independent_source_count, provider_observation_conflicts, fixture_identity_status_after_conflicts, reconcile_fixture_sources, reconcile_result_records, result_provenance_summary, reversed_fixture_duplicate_candidates, source_contributed, wilson_interval, fixture_identity_key, fixture_association_decision, validate_predictions_payload_contract
from omega.engine import calibration_diagnostics, fixture_payload, weighting_diagnostics
from omega.update import assert_unique_fixture_ids, build_news, collect_fixtures, competition_engine_eligibility, live_record, pipeline_quality, settle_ledger, walkforward_record


class EnsembleWeightingDiagnosticsTests(unittest.TestCase):
    def test_weighting_diagnostics_expose_sample_horizon_and_normalized_weights(self):
        probabilities = [
            [0.60, 0.25, 0.15], [0.55, 0.30, 0.15], [0.50, 0.30, 0.20],
            [0.45, 0.35, 0.20], [0.40, 0.35, 0.25], [0.35, 0.35, 0.30],
        ]
        records = [
            {"d": day, "hg": 1, "ag": 0, "mp": probabilities}
            for day in ("2026-01-01", "2026-01-03", "2026-01-02")
        ]
        weights = np.ones(6, dtype=float) / 6
        diagnostics = weighting_diagnostics(records, weights)
        self.assertEqual(diagnostics["matches_used"], 3)
        self.assertEqual(diagnostics["trained_through"], "2026-01-03")
        self.assertAlmostEqual(diagnostics["effective_half_life_matches"], 230.7, places=1)
        self.assertEqual(diagnostics["final_weight_sum"], 1.0)
        self.assertEqual(diagnostics["learning_rate"], 22.0)
        self.assertEqual(len(diagnostics["per_model"]), 6)
        self.assertTrue(all(item["matches"] == 3 for item in diagnostics["per_model"]))
        self.assertEqual(diagnostics["comparison_basis"], "same_walkforward_fixtures_for_all_models")

    def test_weighting_diagnostics_handles_empty_history(self):
        diagnostics = weighting_diagnostics([], np.ones(6) / 6)
        self.assertEqual(diagnostics["matches_used"], 0)
        self.assertIsNone(diagnostics["trained_through"])


class CalibrationDiagnosticsTests(unittest.TestCase):
    def test_identity_fallback_is_explicit_when_no_prior_oos_samples_exist(self):
        diagnostics = calibration_diagnostics([])
        self.assertEqual(diagnostics["samples"], 0)
        self.assertEqual(diagnostics["one_x_two"]["status"], "identity_fallback")
        self.assertTrue(all(item["status"] == "identity_fallback" for item in diagnostics["binary"].values()))

    def test_calibration_diagnostics_report_market_specific_sparse_classes(self):
        buffer = []
        scores = [(2, 0), (1, 0), (1, 1), (0, 0), (0, 2), (0, 1)]
        outcomes = [scores[i % len(scores)] for i in range(250)]
        for index, (hg, ag) in enumerate(outcomes):
            raw = np.array([0.4, 0.3, 0.3, 0.6, 0.5, 0.4, 0.5, 0.7, 0.6, 0.7])
            buffer.append((raw, hg, ag))
        diagnostics = calibration_diagnostics(buffer)
        self.assertEqual(diagnostics["samples"], 250)
        self.assertEqual(diagnostics["one_x_two"]["status"], "fitted")
        self.assertEqual(diagnostics["binary"]["o15"]["status"], "fitted")
        self.assertEqual(diagnostics["binary"]["o35"]["status"], "identity_fallback")


class CompetitionHistoryEligibilityTests(unittest.TestCase):
    def test_minimum_history_boundary_and_missing_competition_metadata_are_reported(self):
        rows = {
            "EXACT": [{"id": i} for i in range(120)],
            "BELOW": [{"id": i} for i in range(119)],
            "NO_META": [{"id": i} for i in range(150)],
        }
        eligible, report = competition_engine_eligibility(
            rows, {"EXACT": {"group": "main"}, "BELOW": {"group": "main"}}
        )
        self.assertEqual(eligible, {"EXACT"})
        self.assertEqual(report["minimum_eligible_matches"], 120)
        self.assertEqual(report["competitions_with_eligible_history"], 3)
        self.assertEqual(report["competitions_modelled"], 1)
        self.assertEqual(report["competitions_excluded"], 2)
        self.assertEqual(report["eligible"], [
            {"competition": "EXACT", "eligible_matches": 120},
        ])
        self.assertEqual(report["excluded"], [
            {"competition": "BELOW", "eligible_matches": 119,
             "reasons": ["below_minimum_history"]},
            {"competition": "NO_META", "eligible_matches": 150,
             "reasons": ["competition_metadata_missing"]},
        ])

    def test_custom_minimum_is_applied_without_mutating_input(self):
        rows = {"SMALL": [{"id": 1}, {"id": 2}]}
        eligible, report = competition_engine_eligibility(
            rows, {"SMALL": {"group": "extra"}}, minimum=2
        )
        self.assertEqual(eligible, {"SMALL"})
        self.assertEqual(report["minimum_eligible_matches"], 2)
        self.assertEqual(len(rows["SMALL"]), 2)


class PipelineQualityDiagnosticsTests(unittest.TestCase):
    def test_quarantined_historical_rows_degrade_pipeline_and_are_counted(self):
        quality = pipeline_quality({
            "ok": 20, "total": 20, "errors": [],
            "extra_ingestion": {"rows_received": 100, "rows_accepted": 96,
                                "rows_rejected": 4},
        }, {}, True)
        self.assertEqual(quality, {
            "pipeline_status": "degraded",
            "pipeline_issues": ["historical_rows_quarantined"],
        })

    def test_clean_history_does_not_add_quarantine_issue(self):
        quality = pipeline_quality({
            "ok": 20, "total": 20, "errors": [],
            "extra_ingestion": {"rows_received": 100, "rows_accepted": 100,
                                "rows_rejected": 0},
        }, {}, True)
        self.assertEqual(quality["pipeline_status"], "healthy")
        self.assertEqual(quality["pipeline_issues"], [])

    def test_quarantined_historical_results_degrade_pipeline(self):
        quality = pipeline_quality({
            "ok": 20, "total": 20, "errors": [],
            "extra_ingestion": {"rows_received": 100, "rows_accepted": 100,
                                "rows_rejected": 0},
        }, {}, True, {"excluded_from_model_use": 3})
        self.assertEqual(quality["pipeline_status"], "degraded")
        self.assertEqual(quality["pipeline_issues"], ["historical_results_quarantined"])

    def test_clean_result_provenance_does_not_degrade_pipeline(self):
        quality = pipeline_quality({
            "ok": 20, "total": 20, "errors": [],
            "extra_ingestion": {"rows_received": 100, "rows_accepted": 100,
                                "rows_rejected": 0},
        }, {}, True, {"excluded_from_model_use": 0})
        self.assertEqual(quality["pipeline_status"], "healthy")
        self.assertEqual(quality["pipeline_issues"], [])


class FixtureAssociationDecisionTests(unittest.TestCase):
    def fixture(self, day="2026-12-25", kickoff="2026-12-25T15:00:00Z",
                observations=None):
        return {
            "comp": "E0", "home": "Home FC", "away": "Away FC",
            "date": day, "kickoff_utc": kickoff,
            "source_observations": observations or [],
        }

    def observation(self, source="openfootball", event_id=None,
                    day="2026-12-26", kickoff="2026-12-25T16:00:00Z"):
        return {
            "comp": "E0", "home": "Home FC", "away": "Away FC",
            "date": day, "kickoff_utc": kickoff,
            "source": source, "provider_event_id": event_id,
        }

    def test_unique_cross_provider_candidate_can_match_across_adjacent_dates(self):
        result = fixture_association_decision(
            self.observation(), [self.fixture()]
        )
        self.assertEqual(result, {
            "status": "matched", "candidate_indices": [0],
            "reason": "unique_fixture_candidate",
        })

    def test_multiple_candidates_are_ambiguous_not_first_match_wins(self):
        result = fixture_association_decision(
            self.observation(),
            [self.fixture(), self.fixture(day="2026-12-26",
                                          kickoff="2026-12-25T15:30:00Z")],
        )
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["candidate_indices"], [0, 1])
        self.assertEqual(result["reason"], "multiple_fixture_candidates")

    def test_fixture_association_never_crosses_competition_boundaries(self):
        existing = self.fixture()
        existing["comp"] = "D1"
        result = fixture_association_decision(
            self.observation(), [existing]
        )
        self.assertEqual(result, {
            "status": "new", "candidate_indices": [],
            "reason": "no_compatible_fixture_candidate",
        })

    def test_duplicate_same_provider_event_id_candidates_remain_ambiguous(self):
        observations = [{
            "source": "thesportsdb", "provider_event_id": "event-100",
        }]
        candidates = [
            self.fixture(kickoff="2026-12-25T15:00:00Z",
                         observations=observations),
            self.fixture(day="2026-12-26", kickoff="2026-12-25T15:30:00Z",
                         observations=observations),
        ]
        result = fixture_association_decision(
            self.observation(source="thesportsdb", event_id="event-100"),
            candidates,
        )
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["candidate_indices"], [0, 1])
        self.assertEqual(result["reason"], "multiple_fixture_candidates")

    def test_ambiguous_candidate_decision_is_independent_of_candidate_order(self):
        candidates = [
            self.fixture(day="2026-12-25", kickoff="2026-12-25T15:00:00Z"),
            self.fixture(day="2026-12-26", kickoff="2026-12-25T15:30:00Z"),
        ]
        forward = fixture_association_decision(self.observation(), candidates)
        reverse = fixture_association_decision(self.observation(), list(reversed(candidates)))
        self.assertEqual(forward["status"], "ambiguous")
        self.assertEqual(reverse["status"], "ambiguous")
        self.assertEqual(forward["reason"], reverse["reason"])
        self.assertEqual(forward["candidate_indices"], [0, 1])
        self.assertEqual(reverse["candidate_indices"], [0, 1])

    def test_different_event_ids_from_same_provider_remain_separate(self):
        existing = self.fixture(observations=[{
            "source": "thesportsdb", "provider_event_id": "event-100",
        }])
        result = fixture_association_decision(
            self.observation(source="thesportsdb", event_id="event-200"),
            [existing],
        )
        self.assertEqual(result["status"], "new")
        self.assertEqual(result["candidate_indices"], [])

    def test_matching_event_id_is_scoped_to_same_provider(self):
        existing = self.fixture(observations=[{
            "source": "thesportsdb", "provider_event_id": "event-100",
        }])
        result = fixture_association_decision(
            self.observation(source="thesportsdb_next", event_id="event-100"),
            [existing],
        )
        self.assertEqual(result["status"], "matched")

    def test_same_provider_event_id_with_large_kickoff_shift_is_ambiguous(self):
        existing = self.fixture(observations=[{
            "source": "thesportsdb", "provider_event_id": "event-100",
        }])
        result = fixture_association_decision(
            self.observation(source="thesportsdb", event_id="event-100",
                             kickoff="2026-12-25T23:00:00Z"),
            [existing],
        )
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["candidate_indices"], [0])
        self.assertEqual(
            result["reason"], "same_provider_event_schedule_conflict"
        )

    def test_quarantined_candidate_cannot_be_reused_by_later_provider(self):
        quarantined = self.fixture()
        quarantined["identity_status"] = "ambiguous"
        result = fixture_association_decision(
            self.observation(source="openligadb"),
            [quarantined],
        )
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["candidate_indices"], [0])
        self.assertEqual(result["reason"], "candidate_identity_already_ambiguous")

    def test_missing_same_provider_event_id_is_ambiguous(self):
        existing = self.fixture(observations=[{
            "source": "thesportsdb", "provider_event_id": None,
        }])
        result = fixture_association_decision(
            self.observation(source="thesportsdb", event_id="event-100"),
            [existing],
        )
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(
            result["reason"], "same_provider_event_identity_unproven"
        )


class SafestPresentationIntegrityTests(unittest.TestCase):
    def test_engine_does_not_publish_unvalidated_star_rating(self):
        source = (Path(__file__).resolve().parents[1] / "scripts/omega/engine.py").read_text()
        self.assertNotIn('"stars": int(', source)

    def test_candidate_market_audit_is_published_and_rendered_as_descriptive(self):
        root = Path(__file__).resolve().parents[1]
        update = (root / "scripts/omega/update.py").read_text()
        performance = (root / "assets/js/performance.js").read_text()
        self.assertIn('"candidate_market_audit": {', update)
        self.assertIn('agg["candidate_market_audit"]', update)
        self.assertIn('perf.candidate_market_audit', performance)
        self.assertIn('95% Wilson interval', performance)
        self.assertIn('cross-market Brier differences and intervals are exploratory', performance)
        self.assertIn('hit_rate_wilson_95', performance)
        self.assertIn('Paired Δ Brier vs 1X2 (95% CI)', performance)
        self.assertIn('paired_brier_vs_1x2', performance)
        self.assertIn('Markets have different target events', performance)

    def test_prediction_center_does_not_render_star_rating(self):
        source = (Path(__file__).resolve().parents[1] / "assets/js/prediction.js").read_text()
        self.assertNotIn("O.stars(f.stars)", source)

    def test_safest_surfaces_rank_by_probability_after_qualification(self):
        root = Path(__file__).resolve().parents[1]
        home = (root / "assets/js/home.js").read_text()
        prediction = (root / "assets/js/prediction.js").read_text()
        self.assertIn(
            'sl.rated.filter((f) => f.safest && f.safest.qualified === true).slice().sort((a, b) => b.safest.p - a.safest.p)',
            home,
        )
        self.assertIn(
            'eligible.filter((f) => f.safest && f.safest.qualified === true).slice().sort((a, b) => b.safest.p - a.safest.p)',
            prediction,
        )


class WalkforwardCandidateAuditTests(unittest.TestCase):
    def test_ledger_preserves_all_candidate_market_forecasts_and_outcomes(self):
        record = walkforward_record({
            "d": "2026-12-20", "c": "E0", "h": "Home", "a": "Away",
            "hg": 2, "ag": 1,
            "p": [0.45, 0.25, 0.30, 0.78, 0.56, 0.31, 0.52, 0.70, 0.55, 0.75],
            "cs": [["2-1", 0.18]],
        })
        candidates = record["candidate_picks"]
        self.assertEqual(
            [item["market"] for item in candidates],
            ["1x2", "dc", "ou15", "ou25", "ou35", "btts"],
        )
        self.assertTrue(all(isinstance(item["p"], float) for item in candidates))
        self.assertTrue(all(isinstance(item["hit"], bool) for item in candidates))
        self.assertEqual(record["safest_market"], "ou15")
        selected = next(item for item in candidates if item["market"] == record["safest_market"])
        self.assertEqual(selected["pick"], record["safest"])
        self.assertEqual(selected["p"], record["p_safest"])
        self.assertEqual(selected["hit"], record["safest_hit"])


class HomepageSafestQualificationTests(unittest.TestCase):
    def test_homepage_safe_fallback_requires_explicit_qualification(self):
        source = (Path(__file__).resolve().parents[1] / "assets/js/home.js").read_text()
        self.assertIn(
            'sl.rated.filter((f) => f.safest && f.safest.qualified === true)',
            source,
        )


class HistoricalDuplicateScoreTests(unittest.TestCase):
    def test_matching_malformed_duplicate_scores_are_not_verified(self):
        rows = [
            {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
             "away": "RB Leipzig", "hg": 1.5, "ag": 0,
             "_result_source": "football-data.co.uk", "_result_verification": "single_source"},
            {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
             "away": "RB Leipzig", "hg": 1.5, "ag": 0,
             "_result_source": "OpenLigaDB", "_result_verification": "secondary_candidate"},
        ]
        result = _deduplicate_history_records(rows)
        self.assertEqual(result[0]["_result_verification"], "conflict")
        self.assertEqual(result[0]["_result_conflict_reason"], "invalid_duplicate_score")

    def test_conflicting_scores_are_quarantined_not_first_wins(self):
        rows = [
            {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
             "away": "RB Leipzig", "hg": 2, "ag": 0,
             "_result_source": "football-data.co.uk", "_result_verification": "single_source"},
            {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
             "away": "RB Leipzig", "hg": 1, "ag": 0,
             "_result_source": "OpenLigaDB", "_result_verification": "secondary_candidate"},
        ]
        result = _deduplicate_history_records(rows)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["_result_verification"], "conflict")
        self.assertEqual(result[0]["_result_conflict_reason"],
                         "duplicate_fixture_score_disagreement")
        self.assertEqual(
            {(item["hg"], item["ag"]) for item in result[0]["_duplicate_score_observations"]},
            {(1, 0), (2, 0)},
        )

    def test_cross_provider_team_name_aliases_are_quarantined_not_double_counted(self):
        rows = [
            {
                "comp": "D1", "date": "2025-08-22",
                "home": "Bayer Leverkusen", "away": "Bayern München",
                "hg": 2, "ag": 0, "_result_source": "football-data.co.uk",
                "_result_verification": "single_source",
            },
            {
                "comp": "D1", "date": "2025-08-22",
                "home": "Bayer 04 Leverkusen", "away": "Bayern Munchen",
                "hg": 2, "ag": 0, "_result_source": "OpenLigaDB",
                "_result_verification": "secondary_candidate",
            },
        ]
        result = _deduplicate_history_records(rows)
        self.assertEqual(len(result), 2)
        self.assertTrue(all(row["_result_verification"] == "conflict" for row in result))
        self.assertTrue(all(
            row["_result_conflict_reason"] == "normalized_team_identity_collision"
            for row in result
        ))
        self.assertEqual(
            {(row["home"], row["away"]) for row in result},
            {("Bayer Leverkusen", "Bayern München"),
             ("Bayer 04 Leverkusen", "Bayern Munchen")},
        )

    def test_distinct_same_provider_event_ids_preserve_normalized_alias_fixtures(self):
        rows = [
            {
                "comp": "D1", "date": "2025-08-22",
                "home": "Bayer Leverkusen", "away": "Bayern München",
                "hg": 2, "ag": 0, "_result_source": "OpenLigaDB",
                "_result_verification": "single_source",
                "_provider_event_ids": {"openligadb": "fixture-a"},
            },
            {
                "comp": "D1", "date": "2025-08-22",
                "home": "Bayer 04 Leverkusen", "away": "Bayern Munchen",
                "hg": 2, "ag": 0, "_result_source": "OpenLigaDB",
                "_result_verification": "single_source",
                "_provider_event_ids": {"openligadb": "fixture-b"},
            },
        ]
        result = _deduplicate_history_records(rows)
        self.assertEqual(len(result), 2)
        self.assertTrue(all(row["_result_verification"] == "single_source" for row in result))

    def test_same_event_id_with_corrected_date_is_quarantined_not_double_counted(self):
        original = {
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 2, "ag": 0,
            "_result_source": "OpenLigaDB",
            "_result_verification": "single_source",
            "_provider_event_ids": {"openligadb": "match-date-987"},
        }
        corrected = dict(
            original, date="2025-08-23", hg=1, ag=0,
            _result_verification="secondary_candidate",
        )
        result = _deduplicate_history_records([original, corrected])
        self.assertEqual(len(result), 2)
        self.assertTrue(all(row["_result_verification"] == "conflict" for row in result))
        self.assertTrue(all(
            row["_result_conflict_reason"] == "provider_event_date_conflict"
            for row in result
        ))
        self.assertEqual(
            {row["date"] for row in result}, {"2025-08-22", "2025-08-23"}
        )
        self.assertEqual(
            {(row["hg"], row["ag"]) for row in result}, {(2, 0), (1, 0)}
        )
        self.assertTrue(all(
            row["_provider_event_date_conflicts"][0]["dates"]
            == ["2025-08-22", "2025-08-23"]
            for row in result
        ))

    def test_provider_event_id_reused_for_different_teams_is_quarantined(self):
        first = {
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 2, "ag": 0,
            "_result_source": "OpenLigaDB", "_result_verification": "single_source",
            "_provider_event_ids": {"openligadb": "reused-123"},
        }
        second = dict(first, home="Borussia Dortmund", away="Mainz 05",
                      date="2026-02-14", hg=3, ag=1)
        result = _deduplicate_history_records([first, second])
        self.assertEqual(len(result), 2)
        self.assertTrue(all(row["_result_verification"] == "conflict" for row in result))
        self.assertTrue(all(row["_result_conflict_reason"] ==
                            "provider_event_identity_collision" for row in result))

    def test_provider_event_id_reused_across_competitions_is_quarantined(self):
        first = {
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 2, "ag": 0,
            "_result_source": "OpenLigaDB", "_result_verification": "single_source",
            "_provider_event_ids": {"openligadb": "reused-comp-456"},
        }
        second = dict(first, comp="DFB", date="2025-10-29", hg=1, ag=0)
        result = _deduplicate_history_records([first, second])
        self.assertEqual(len(result), 2)
        self.assertTrue(all(row["_result_verification"] == "conflict" for row in result))
        self.assertTrue(all(row["_result_conflict_reason"] ==
                            "provider_event_identity_collision" for row in result))

    def test_same_event_id_score_correction_is_quarantined_and_both_scores_retained(self):
        original = {
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 2, "ag": 0,
            "_result_source": "OpenLigaDB",
            "_result_verification": "single_source",
            "_provider_event_ids": {"openligadb": "match-987"},
        }
        corrected = dict(
            original, hg=1, ag=0,
            _result_verification="secondary_candidate",
        )
        result = _deduplicate_history_records([original, corrected])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["_result_verification"], "conflict")
        self.assertEqual(
            result[0]["_result_conflict_reason"],
            "duplicate_fixture_score_disagreement",
        )
        self.assertEqual(
            {(item["hg"], item["ag"])
             for item in result[0]["_duplicate_score_observations"]},
            {(1, 0), (2, 0)},
        )
        self.assertEqual(
            result[0]["_provider_event_ids"], {"openligadb": "match-987"}
        )

    def test_distinct_provider_correction_does_not_reverify_previous_conflict(self):
        primary = [{
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 2, "ag": 0,
            "_result_source": "football-data.co.uk",
            "_result_verification": "conflict",
            "_result_conflict_reason": "duplicate_fixture_score_disagreement",
        }]
        secondary = [{
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 2, "ag": 0,
            "_result_source": "OpenLigaDB",
        }]
        row = reconcile_result_records(primary, secondary)[0]
        self.assertEqual(row["_result_verification"], "conflict")
        self.assertEqual(
            row["_result_conflict_reason"],
            "duplicate_fixture_score_disagreement",
        )

    def test_matching_duplicates_preserve_provider_provenance(self):
        row = {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
               "away": "RB Leipzig", "hg": 2, "ag": 0,
               "_result_source": "football-data.co.uk", "_result_verification": "single_source"}
        other = dict(row, _result_source="OpenLigaDB", _result_verification="secondary_candidate")
        result = _deduplicate_history_records([row, other])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["_result_verification"], "independently_verified")
        self.assertEqual(result[0]["_result_sources"],
                         ["OpenLigaDB", "football-data.co.uk"])

    def test_repeated_same_provider_history_key_is_quarantined_even_when_score_matches(self):
        row = {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
               "away": "RB Leipzig", "hg": 2, "ag": 0,
               "_result_source": "football-data.co.uk", "_result_verification": "single_source"}
        duplicate = dict(row)
        result = _deduplicate_history_records([row, duplicate])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["_result_verification"], "unresolved_duplicate_primary")
        self.assertEqual(result[0]["_result_conflict_reason"],
                         "same_provider_duplicate_identity_unresolved")

    def test_unresolved_primary_duplicate_is_excluded_and_reported(self):
        row = {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
               "away": "RB Leipzig", "hg": 2, "ag": 0,
               "_result_source": "football-data.co.uk", "_result_verification": "single_source"}
        matches = _deduplicate_history_records([row, dict(row)])
        summary = result_provenance_summary(matches)
        self.assertEqual(summary["unresolved_duplicate_primary"], 1)
        self.assertEqual(summary["model_eligible"], 0)
        self.assertEqual(summary["unclassified"], 0)

    def test_distinct_same_provider_event_ids_are_not_collapsed(self):
        first = {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
                 "away": "RB Leipzig", "hg": 2, "ag": 0,
                 "_result_source": "provider-a", "_result_verification": "single_source",
                 "_provider_event_ids": {"provider-a": "event-100"}}
        second = dict(first, _provider_event_ids={"provider-a": "event-200"})
        result = _deduplicate_history_records([first, second])
        self.assertEqual(len(result), 2)
        self.assertEqual(
            {row["_provider_event_ids"]["provider-a"] for row in result},
            {"event-100", "event-200"},
        )
        self.assertTrue(all(row["_result_verification"] == "single_source" for row in result))

    def test_conflicting_provider_alias_event_ids_quarantine_history_row(self):
        row = {
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 2, "ag": 0,
            "_result_source": "OpenLigaDB", "_result_verification": "single_source",
            "_provider_event_ids": {
                "openligadb": "event-100",
                "openligadb_verification": "event-200",
            },
        }
        result = _deduplicate_history_records([row])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["_provider_event_ids"], {})
        self.assertEqual(result[0]["_provider_event_id_conflicts"], ["openligadb"])
        self.assertEqual(result[0]["_result_verification"], "conflict")

    def test_matching_provider_alias_event_ids_are_canonicalized_in_history(self):
        row = {
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 2, "ag": 0,
            "_result_source": "OpenLigaDB", "_result_verification": "single_source",
            "_provider_event_ids": {
                "openligadb": "event-100",
                "openligadb_verification": "event-100",
            },
        }
        result = _deduplicate_history_records([row])
        self.assertEqual(result[0]["_provider_event_ids"], {"openligadb": "event-100"})
        self.assertNotIn("_provider_event_id_conflicts", result[0])

    def test_incoming_provider_alias_conflict_is_propagated_when_history_rows_merge(self):
        primary = {
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 2, "ag": 0,
            "_result_source": "football-data.co.uk", "_result_verification": "single_source",
        }
        secondary = {
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 2, "ag": 0,
            "_result_source": "OpenLigaDB", "_result_verification": "single_source",
            "_provider_event_ids": {
                "openligadb": "event-100",
                "openligadb_verification": "event-200",
            },
        }
        result = _deduplicate_history_records([primary, secondary])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["_provider_event_id_conflicts"], ["openligadb"])
        self.assertEqual(result[0]["_result_verification"], "conflict")

    def test_provider_aliases_do_not_create_independent_verification(self):
        row = {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
               "away": "RB Leipzig", "hg": 2, "ag": 0,
               "_result_source": "OpenLigaDB", "_result_verification": "single_source"}
        alias = dict(row, _result_source="openligadb_verification",
                     _result_verification="secondary_candidate")
        result = _deduplicate_history_records([row, alias])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["_result_verification"], "single_source")
        self.assertEqual(result[0]["_result_sources"],
                         ["OpenLigaDB", "openligadb_verification"])

    def test_conflicting_duplicate_quarantine_is_order_invariant(self):
        rows = [
            {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
             "away": "RB Leipzig", "hg": 2, "ag": 0,
             "_result_source": "football-data.co.uk", "_result_verification": "single_source"},
            {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
             "away": "RB Leipzig", "hg": 1, "ag": 0,
             "_result_source": "OpenLigaDB", "_result_verification": "secondary_candidate"},
        ]
        forward = _deduplicate_history_records(rows)[0]
        reverse = _deduplicate_history_records(list(reversed(rows)))[0]
        self.assertEqual(forward["_result_verification"], "conflict")
        self.assertEqual(reverse["_result_verification"], "conflict")
        self.assertEqual(
            sorted((item["hg"], item["ag"], item["source"])
                   for item in forward["_duplicate_score_observations"]),
            sorted((item["hg"], item["ag"], item["source"])
                   for item in reverse["_duplicate_score_observations"]),
        )

    def test_malformed_score_sort_values_do_not_crash_deduplication(self):
        rows = [
            {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
             "away": "RB Leipzig", "hg": "invalid", "ag": 0,
             "_result_source": "football-data.co.uk"},
            {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
             "away": "RB Leipzig", "hg": 2, "ag": 0,
             "_result_source": "OpenLigaDB"},
        ]
        result = _deduplicate_history_records(rows)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["_result_verification"], "conflict")


class HistoricalOptionalStatisticParsingTests(unittest.TestCase):
    def test_optional_count_accepts_integer_and_integral_decimal_strings(self):
        from omega.fetch import _optional_count
        self.assertEqual(_optional_count("12"), 12)
        self.assertEqual(_optional_count("12.0"), 12)
        self.assertEqual(_optional_count(" 0.00 "), 0)
        self.assertEqual(_optional_count(7), 7)

    def test_optional_count_rejects_malformed_negative_and_fractional_values(self):
        from omega.fetch import _optional_count
        for value in ("", "N/A", "NaN", "1.5", "-1", "1e2", True, -1):
            with self.subTest(value=value):
                self.assertIsNone(_optional_count(value))

    def test_malformed_shot_statistics_do_not_discard_valid_historical_result(self):
        payload = (
            "Date,HomeTeam,AwayTeam,FTHG,FTAG,HS,AS,HST,AST\n"
            "01/08/2026,Valid Home,Valid Away,2,0,not-a-number,-1,3.5,1e2\n"
        )
        rows = _parse_fd_season(payload, "E0")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["hg"], rows[0]["ag"]), (2, 0))
        self.assertEqual((rows[0]["hs"], rows[0]["as"], rows[0]["hst"], rows[0]["ast"]),
                         (None, None, None, None))


class HistoricalScoreParsingTests(unittest.TestCase):
    def test_goal_count_rejects_noncanonical_integer_lookalikes(self):
        from omega.fetch import _goal_count
        for value in (1.0, "1.0", "1e0", "+1", " 1", -1, True, float("nan")):
            with self.subTest(value=value):
                self.assertIsNone(_goal_count(value))

    def test_goal_count_accepts_integer_and_canonical_digit_string(self):
        from omega.fetch import _goal_count
        self.assertEqual(_goal_count(2), 2)
        self.assertEqual(_goal_count("0"), 0)
        self.assertEqual(_goal_count("12"), 12)

    def test_main_league_parser_rejects_fractional_and_negative_goals(self):
        payload = (
            "Date,HomeTeam,AwayTeam,FTHG,FTAG\n"
            "01/08/2026,Valid Home,Valid Away,2,0\n"
            "02/08/2026,Fractional Home,Fractional Away,1.5,0\n"
            "03/08/2026,Negative Home,Negative Away,-1,2\n"
        )
        rows = _parse_fd_season(payload, "E0")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["hg"], rows[0]["ag"]), (2, 0))

    def test_main_league_parser_rejects_same_team_after_name_normalization(self):
        payload = (
            "Date,HomeTeam,AwayTeam,FTHG,FTAG\n"
            "01/08/2026,North City FC,North City,2,0\n"
            "02/08/2026,Valid Home,Valid Away,1,0\n"
        )
        rows = _parse_fd_season(payload, "E0")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["home"], rows[0]["away"]), ("Valid Home", "Valid Away"))

    def test_extra_league_parser_rejects_fractional_and_nonfinite_goals(self):
        payload = (
            "Date,Home,Away,HG,AG,League\n"
            "01/08/2026,Valid Home,Valid Away,1,0,Premier Division\n"
            "02/08/2026,Fractional Home,Fractional Away,1,0.5,Premier Division\n"
            "03/08/2026,Invalid Home,Invalid Away,NaN,2,Premier Division\n"
        )
        rows = _parse_fd_extra(payload, "IRL")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["hg"], rows[0]["ag"]), (1, 0))

    def test_extra_league_parser_rejects_same_team_after_name_normalization(self):
        payload = (
            "Date,Home,Away,HG,AG,League\n"
            "01/08/2026,North City FC,North City,2,0,Premier Division\n"
            "02/08/2026,Valid Home,Valid Away,1,0,Premier Division\n"
        )
        rows = _parse_fd_extra(payload, "IRL")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["home"], rows[0]["away"]), ("Valid Home", "Valid Away"))

    def test_extra_league_parser_keeps_distinct_competition_names_separate(self):
        payload = (
            "Date,Home,Away,HG,AG,League\n"
            "01/08/2026,Home A,Away A,1,0,Premier Division\n"
            "02/08/2026,Home B,Away B,2,0,Premier League\n"
        )
        rows = _parse_fd_extra(payload, "IRL")
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            {row["comp"] for row in rows},
            {"X-IRL-premier-division", "X-IRL-premier-league"},
        )
        self.assertEqual(
            {row["_league"] for row in rows},
            {"Premier Division", "Premier League"},
        )

    def test_extra_league_parser_quarantines_distinct_leagues_with_same_slug(self):
        payload = (
            "Date,Home,Away,HG,AG,League\n"
            "01/08/2026,Home A,Away A,1,0,Premier Division\n"
            "02/08/2026,Home B,Away B,2,0,Premier-Division\n"
            "03/08/2026,Home C,Away C,3,0,National League\n"
        )
        rows = _parse_fd_extra(payload, "IRL")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["_league"], "National League")
        self.assertEqual(rows[0]["comp"], "X-IRL-national-league")

    def test_extra_league_parser_reports_quarantine_reasons(self):
        payload = (
            "Date,Home,Away,HG,AG,League\n"
            "01/08/2026,Home A,Away A,1,0,Premier Division\n"
            "02/08/2026,Home B,Away B,2,0,Premier-Division\n"
            "03/08/2026,Home C,Away C,3,0,National League\n"
            "invalid,Home D,Away D,1,0,National League\n"
            "04/08/2026,Home E,Away E,1.5,0,National League\n"
            "05/08/2026,Home F,Away F,1,0,!!!\n"
        )
        diagnostics = {}
        rows = _parse_fd_extra(payload, "IRL", diagnostics)
        self.assertEqual(len(rows), 1)
        self.assertEqual(diagnostics, {
            "country_code": "IRL",
            "rows_received": 6,
            "rows_accepted": 1,
            "rows_rejected": 5,
            "rejected_by_reason": {
                "invalid_fixture": 1,
                "invalid_league_slug": 1,
                "competition_slug_collision": 2,
                "invalid_score": 1,
            },
            "colliding_competition_slugs": 1,
        })

    def test_extra_league_parser_rejects_league_names_without_slug(self):
        payload = (
            "Date,Home,Away,HG,AG,League\n"
            "01/08/2026,Home A,Away A,1,0,!!!\n"
            "02/08/2026,Home B,Away B,2,0,National League\n"
        )
        rows = _parse_fd_extra(payload, "IRL")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["_league"], "National League")


class SourceContributionTests(unittest.TestCase):
    def test_successful_nonempty_fixture_feed_counts(self):
        self.assertTrue(source_contributed({"ok": True, "fixtures": 12}))

    def test_empty_successful_feed_does_not_count(self):
        self.assertFalse(source_contributed({"ok": True, "fixtures": 0}))

    def test_resolved_count_takes_precedence(self):
        self.assertFalse(source_contributed({"ok": True, "fixtures": 30, "resolved": 0}))

    def test_failed_feed_does_not_count(self):
        self.assertFalse(source_contributed({"ok": False, "fixtures": 10}))

    def test_malformed_count_does_not_raise(self):
        self.assertFalse(source_contributed({"ok": True, "fixtures": "unknown"}))

    def test_duplicate_provider_endpoints_count_once_in_gate(self):
        statuses = {
            "thesportsdb_next": {"ok": True, "resolved": 4},
            "thesportsdb": {"ok": True, "fixtures": 9},
            "openfootball": {"ok": True, "resolved": 6},
            "failed_feed": {"ok": False, "fixtures": 10},
        }
        self.assertEqual(independent_source_count(statuses), 2)


class FixturePayloadIdentityTests(unittest.TestCase):
    def base_fixture(self):
        return {
            "comp": "E0", "home_key": "home", "away_key": "away",
            "date_eat": "2026-12-25", "kickoff_utc": "2026-12-25T15:00:00Z",
            "kickoff_eat": "2026-12-25 18:00", "time_tbc": False,
            "home": "Home FC", "away": "Away FC",
            "raw_home": "Home FC", "raw_away": "Away FC",
        }

    def test_distinct_provider_event_discriminators_produce_distinct_fixture_ids(self):
        first = fixture_payload(
            self.base_fixture() | {"identity_discriminator": "provider-a-1001"},
            None, {}, None, {}, 0,
        )
        second = fixture_payload(
            self.base_fixture() | {"identity_discriminator": "provider-a-1002"},
            None, {}, None, {}, 0,
        )
        self.assertNotEqual(first["id"], second["id"])
        self.assertTrue(first["id"].endswith("-provider-a-1001"))
        self.assertTrue(second["id"].endswith("-provider-a-1002"))

    def test_same_provider_event_discriminator_survives_rescheduling(self):
        first_fx = self.base_fixture() | {"identity_discriminator": "provider-a-event-1001"}
        rescheduled_fx = first_fx | {
            "date_eat": "2026-12-27",
            "kickoff_utc": "2026-12-27T17:00:00Z",
            "kickoff_eat": "2026-12-27 20:00",
        }
        first = fixture_payload(first_fx, None, {}, None, {}, 0)
        rescheduled = fixture_payload(rescheduled_fx, None, {}, None, {}, 0)
        self.assertEqual(first["id"], rescheduled["id"])

    def test_ordinary_fixture_id_remains_backward_compatible(self):
        payload = fixture_payload(self.base_fixture(), None, {}, None, {}, 0)
        self.assertEqual(payload["id"], "E0-home-away-2026-12-25")


class FixturePublicIdUniquenessTests(unittest.TestCase):
    def test_distinct_fixture_ids_pass(self):
        assert_unique_fixture_ids([
            {"id": "E0-home-away-2026-12-25"},
            {"id": "E0-home-away-provider-a-1002"},
        ])

    def test_duplicate_fixture_ids_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "duplicate public IDs"):
            assert_unique_fixture_ids([
                {"id": "E0-home-away-2026-12-25"},
                {"id": "E0-home-away-2026-12-25"},
            ])

    def test_missing_fixture_id_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "missing or invalid public ID"):
            assert_unique_fixture_ids([{"home": "Home FC", "away": "Away FC"}])


class FixturePayloadProvenanceTests(unittest.TestCase):
    def test_two_source_count_cannot_substitute_for_explicit_reconciliation(self):
        fixture = {
            "comp": "E0", "home_key": "home", "away_key": "away",
            "date_eat": "2026-12-25", "kickoff_utc": "2026-12-25T15:00:00Z",
            "kickoff_eat": "2026-12-25 18:00", "time_tbc": False,
            "home": "Home FC", "away": "Away FC",
            "raw_home": "Home FC", "raw_away": "Away FC",
            "sources": ["football-data", "openfootball"],
            "identity_status": "resolved",
        }
        payload = fixture_payload(fixture, None, {}, None, {}, 0)
        self.assertTrue(payload["source_agreement"])
        self.assertFalse(payload["verified"])
        self.assertFalse(payload["selection_eligible"])

    def test_fixture_payload_blocks_ambiguous_identity_even_with_two_sources(self):
        fixture = {
            "comp": "E0", "home_key": "home", "away_key": "away",
            "date_eat": "2026-12-25", "kickoff_utc": "2026-12-25T15:00:00Z",
            "kickoff_eat": "2026-12-25 18:00", "time_tbc": False,
            "home": "Home FC", "away": "Away FC",
            "raw_home": "Home FC", "raw_away": "Away FC",
            "sources": ["football-data", "openfootball"], "verified": True,
            "identity_status": "ambiguous",
            "identity_issues": [{
                "status": "ambiguous",
                "reason": "provider_internal_event_id_conflict",
            }],
        }
        payload = fixture_payload(fixture, None, {}, None, {}, 0)
        self.assertTrue(payload["source_agreement"])
        self.assertFalse(payload["verified"])
        self.assertEqual(payload["identity_status"], "ambiguous")
        self.assertFalse(payload["selection_eligible"])
        self.assertEqual(
            payload["identity_issues"][0]["reason"],
            "provider_internal_event_id_conflict",
        )

    def test_rescheduled_same_event_identity_cannot_enter_public_predictions(self):
        fixture = {
            "comp": "E0", "home_key": "home", "away_key": "away",
            "date_eat": "2026-12-25", "kickoff_utc": "2026-12-25T23:00:00Z",
            "kickoff_eat": "2026-12-26 02:00", "time_tbc": False,
            "home": "Home FC", "away": "Away FC",
            "raw_home": "Home FC", "raw_away": "Away FC",
            "sources": ["thesportsdb", "openfootball"], "verified": True,
            "identity_status": "ambiguous",
            "identity_issues": [{
                "status": "ambiguous",
                "reason": "same_provider_event_schedule_conflict",
            }],
        }
        payload = fixture_payload(fixture, None, {}, None, {}, 0)
        self.assertTrue(payload["source_agreement"])
        self.assertFalse(payload["verified"])
        self.assertFalse(payload["selection_eligible"])
        self.assertEqual(
            payload["identity_issues"][0]["reason"],
            "same_provider_event_schedule_conflict",
        )

    def test_fixture_payload_blocks_unresolved_identity_even_when_two_sources_agree(self):
        fixture = {
            "comp": "E0", "home_key": "unknown", "away_key": "away",
            "date_eat": "2026-12-25", "kickoff_utc": "2026-12-25T15:00:00Z",
            "kickoff_eat": "2026-12-25 18:00", "time_tbc": False,
            "home": None, "away": None, "raw_home": "Unknown FC", "raw_away": "Away FC",
            "sources": ["football-data", "openfootball"], "verified": True,
            "identity_status": "unresolved",
            "identity_issues": [{"side": "home", "reason": "no_exact_identity_match"}],
        }
        payload = fixture_payload(fixture, None, {}, None, {}, 0)
        self.assertTrue(payload["source_agreement"])
        self.assertFalse(payload["verified"])
        self.assertEqual(payload["identity_status"], "unresolved")
        self.assertFalse(payload["selection_eligible"])
        self.assertEqual(payload["identity_issues"][0]["side"], "home")

    def test_reversed_fixture_review_conflict_blocks_shortlist_eligibility(self):
        fixture = {
            "comp": "E0", "home_key": "home", "away_key": "away",
            "date_eat": "2026-12-25", "kickoff_utc": "2026-12-25T15:00:00Z",
            "kickoff_eat": "2026-12-25 18:00", "time_tbc": False,
            "home": "Home FC", "away": "Away FC",
            "raw_home": "Home FC", "raw_away": "Away FC",
            "sources": ["football-data", "openfootball"],
            "verified": False,
            "source_conflicts": [{
                "source": "cross_fixture_check",
                "provider": "cross_fixture_check",
                "reason": "reversed_home_away_duplicate_review",
                "counterpart_index": 1,
            }],
        }
        payload = fixture_payload(fixture, None, {}, None, {}, 0)
        self.assertFalse(payload["verified"])
        self.assertFalse(payload["selection_eligible"])
        self.assertEqual(
            payload["source_conflicts"][0]["reason"],
            "reversed_home_away_duplicate_review",
        )

    def test_fixture_payload_blocks_rated_output_with_thin_team_history(self):
        class ThinHistoryEngine:
            tidx = {"Home FC": 0, "Away FC": 1}

            def fit_for(self, ordinal, force=False):
                return True

            def has_minimum_team_history(self, home, away, ordinal):
                return False

        fixture = {
            "comp": "E0", "home_key": "home", "away_key": "away",
            "date_eat": "2026-12-25", "kickoff_utc": "2026-12-25T15:00:00Z",
            "kickoff_eat": "2026-12-25 18:00", "time_tbc": False,
            "home": "Home FC", "away": "Away FC",
            "raw_home": "Home FC", "raw_away": "Away FC",
            "sources": ["football-data", "openfootball"], "verified": True,
            "identity_status": "resolved",
        }
        payload = fixture_payload(fixture, ThinHistoryEngine(), {}, None, {}, 0)
        self.assertFalse(payload["rated"])
        self.assertEqual(payload["reason"], "insufficient_team_history")

    def test_fixture_payload_blocks_selection_when_kickoff_time_is_unknown(self):
        fixture = {
            "comp": "E0", "home_key": "home", "away_key": "away",
            "date_eat": "2026-12-25", "kickoff_utc": None,
            "kickoff_eat": None, "time_tbc": True,
            "home": "Home FC", "away": "Away FC",
            "raw_home": "Home FC", "raw_away": "Away FC",
            "sources": ["football-data", "openfootball"], "verified": True,
            "identity_status": "resolved",
        }
        payload = fixture_payload(fixture, None, {}, None, {}, 0)
        self.assertTrue(payload["verified"])
        self.assertFalse(payload["selection_eligible"])

    def test_fixture_payload_blocks_selection_when_kickoff_timestamp_is_missing(self):
        fixture = {
            "comp": "E0", "home_key": "home", "away_key": "away",
            "date_eat": "2026-12-25", "kickoff_utc": None,
            "kickoff_eat": None, "time_tbc": False,
            "home": "Home FC", "away": "Away FC",
            "raw_home": "Home FC", "raw_away": "Away FC",
            "sources": ["football-data", "openfootball"], "verified": True,
            "identity_status": "resolved",
        }
        payload = fixture_payload(fixture, None, {}, None, {}, 0)
        self.assertFalse(payload["selection_eligible"])

    def test_fixture_payload_preserves_conflicts_and_blocks_shortlist_eligibility(self):
        fixture = {
            "comp": "E0", "home_key": "home", "away_key": "away",
            "date_eat": "2026-12-25", "kickoff_utc": "2026-12-25T15:00:00Z",
            "kickoff_eat": "2026-12-25 18:00", "time_tbc": False,
            "home": "Home FC", "away": "Away FC", "raw_home": "Home FC", "raw_away": "Away FC",
            "sources": ["football-data"], "verified": False,
            "source_evidence": [{"source": "football-data", "observed": "2026-12-25T15:00:00Z"}],
            "source_conflicts": [{"source": "openfootball", "reason": "kickoff_mismatch"}],
        }
        payload = fixture_payload(fixture, None, {}, None, {}, 0)
        self.assertFalse(payload["verified"])
        self.assertFalse(payload["selection_eligible"])
        self.assertEqual(payload["source_conflicts"][0]["reason"], "kickoff_mismatch")
        self.assertEqual(payload["source_evidence"][0]["source"], "football-data")


class FixturePayloadSerializationContractTests(unittest.TestCase):
    def test_selection_contract_survives_json_serialization(self):
        now = datetime.fromisoformat("2026-12-29T16:59:59+00:00")
        fixture = {
            "comp": "E0", "home_key": "home", "away_key": "away",
            "date_eat": "2026-12-29", "kickoff_utc": "2026-12-29T17:00:00Z",
            "kickoff_eat": "2026-12-29 20:00", "time_tbc": False,
            "home": "Home FC", "away": "Away FC",
            "raw_home": "Home FC", "raw_away": "Away FC",
            "sources": ["football-data", "openfootball"],
            "verified": True, "identity_status": "resolved",
            "source_conflicts": [],
        }
        payload = fixture_payload(fixture, None, {}, None, {}, 0, now)
        serialized = json.loads(json.dumps(payload))

        self.assertIs(serialized["verified"], True)
        self.assertEqual(serialized["identity_status"], "resolved")
        self.assertIs(serialized["selection_eligible"], True)
        self.assertEqual(serialized["source_conflicts"], [])


class FixturePayloadPreKickoffEligibilityTests(unittest.TestCase):
    def _fixture(self, kickoff):
        return {
            "comp": "E0", "home_key": "home", "away_key": "away",
            "date_eat": "2026-12-29", "kickoff_utc": kickoff,
            "kickoff_eat": "2026-12-29 20:00", "time_tbc": False,
            "home": "Home FC", "away": "Away FC",
            "raw_home": "Home FC", "raw_away": "Away FC",
            "sources": ["football-data", "openfootball"],
            "verified": True, "identity_status": "resolved",
        }

    def test_fixture_first_observed_after_kickoff_is_not_selection_eligible(self):
        now = datetime.fromisoformat("2026-12-29T17:01:00+00:00")
        payload = fixture_payload(self._fixture("2026-12-29T17:00:00Z"), None, {}, None, {}, 0, now)
        self.assertTrue(payload["verified"])
        self.assertFalse(payload["selection_eligible"])

    def test_fixture_at_exact_kickoff_is_not_selection_eligible(self):
        now = datetime.fromisoformat("2026-12-29T17:00:00+00:00")
        payload = fixture_payload(self._fixture("2026-12-29T17:00:00Z"), None, {}, None, {}, 0, now)
        self.assertFalse(payload["selection_eligible"])

    def test_future_fixture_remains_selection_eligible(self):
        now = datetime.fromisoformat("2026-12-29T16:59:59+00:00")
        payload = fixture_payload(self._fixture("2026-12-29T17:00:00Z"), None, {}, None, {}, 0, now)
        self.assertTrue(payload["selection_eligible"])

    def test_malformed_kickoff_fails_closed_when_pipeline_time_is_supplied(self):
        now = datetime.fromisoformat("2026-12-29T16:00:00+00:00")
        payload = fixture_payload(self._fixture("2026-12-29 17:00"), None, {}, None, {}, 0, now)
        self.assertFalse(payload["selection_eligible"])


class FixtureIdentityTrustBoundaryTests(unittest.TestCase):
    def test_fixture_team_resolver_uses_only_eligible_historical_records(self):
        disputed = [{"comp": "E0", "home": "Untrusted Alias FC", "away": "Opponent"}]
        eligible = [{"comp": "E0", "home": "Trusted Club", "away": "Trusted Opponent"}]
        empty_feeds = (
            "fetch_fd_fixtures", "fetch_fixturedownload", "fetch_openfootball",
            "fetch_tsdb_next", "fetch_openligadb", "fetch_tsdb",
        )
        with patch("omega.update.eligible_result_records", return_value=eligible) as filter_rows, \
             patch("omega.update.F.TeamResolver") as resolver, \
             patch("omega.update.log"):
            for name in empty_feeds:
                patcher = patch(f"omega.update.F.{name}", return_value=[])
                patcher.start()
                self.addCleanup(patcher.stop)
            collect_fixtures(disputed + eligible, datetime.now().astimezone())
        filter_rows.assert_called_once_with(disputed + eligible)
        resolver.assert_called_once_with(eligible)


class FixtureSourceReconciliationTests(unittest.TestCase):
    def test_confirmed_kickoff_uses_only_agreeing_sources(self):
        values = {
            "football-data": "2026-12-25T15:00:00Z",
            "openfootball": "2026-12-25T22:30:00Z",
        }
        result = reconcile_fixture_sources(values)
        self.assertEqual(
            confirmed_fixture_kickoff(values, result["agreeing"]),
            "2026-12-25T15:00:00Z",
        )

    def test_source_reconciliation_is_independent_of_mapping_insertion_order(self):
        from itertools import permutations

        items = [
            ("football-data", "2026-12-25T15:00:00Z"),
            ("openfootball", "2026-12-25T19:00:00Z"),
            ("thesportsdb", "2026-12-25T21:30:00Z"),
        ]
        outcomes = []
        for ordered in permutations(items):
            values = dict(ordered)
            result = reconcile_fixture_sources(values)
            outcomes.append((
                result,
                confirmed_fixture_kickoff(values, result["agreeing"]),
            ))

        self.assertTrue(all(outcome == outcomes[0] for outcome in outcomes))
        self.assertEqual(outcomes[0][0]["agreeing"], ["football-data", "openfootball"])
        self.assertEqual(outcomes[0][1], "2026-12-25T15:00:00Z")

    def test_declared_primary_provider_anchors_reconciliation(self):
        from itertools import permutations

        items = [
            ("fixturedownload", "2026-12-25T23:00:00Z"),
            ("football-data", "2026-12-25T15:00:00Z"),
            ("openfootball", "2026-12-25T15:00:00Z"),
        ]
        outcomes = []
        for ordered in permutations(items):
            values = dict(ordered)
            result = reconcile_fixture_sources(values)
            outcomes.append((
                result,
                confirmed_fixture_kickoff(values, result["agreeing"]),
            ))

        self.assertTrue(all(outcome == outcomes[0] for outcome in outcomes))
        result, kickoff = outcomes[0]
        self.assertEqual(result["agreeing"], ["football-data", "openfootball"])
        self.assertEqual(
            [(item["source"], item["reason"]) for item in result["conflicts"]],
            [("fixturedownload", "kickoff_mismatch")],
        )
        self.assertEqual(kickoff, "2026-12-25T15:00:00Z")


    def test_date_only_agreement_does_not_create_a_kickoff(self):
        values = {
            "football-data": "2026-12-25",
            "openfootball": "2026-12-25",
        }
        result = reconcile_fixture_sources(values)
        self.assertIsNone(confirmed_fixture_kickoff(values, result["agreeing"]))

    def test_later_agreeing_provider_can_supply_confirmed_kickoff(self):
        values = {
            "openfootball": "2026-12-25",
            "football-data": "2026-12-25T15:00:00Z",
        }
        result = reconcile_fixture_sources(values)
        self.assertEqual(
            confirmed_fixture_kickoff(values, result["agreeing"]),
            "2026-12-25T15:00:00Z",
        )

    def test_conflicting_kickoff_is_retained_as_explicit_conflict(self):
        result = reconcile_fixture_sources({
            "football-data": "2026-12-25T15:00:00Z",
            "openfootball": "2026-12-25T22:30:00Z",
        })
        self.assertEqual(result["agreeing"], ["football-data"])
        self.assertEqual(result["conflicts"][0]["reason"], "kickoff_mismatch")
        self.assertEqual(result["conflicts"][0]["observed"], "2026-12-25T22:30:00Z")

    def test_conflicting_date_is_retained_as_explicit_conflict(self):
        result = reconcile_fixture_sources({
            "football-data": "2026-12-25T15:00:00Z",
            "openfootball": "2026-12-27T15:00:00Z",
        })
        self.assertEqual(result["agreeing"], ["football-data"])
        self.assertEqual(result["conflicts"][0]["reason"], "date_mismatch")

    def test_date_only_source_can_corroborate_without_claiming_time(self):
        result = reconcile_fixture_sources({
            "football-data": "2026-12-25T15:00:00Z",
            "openfootball": "2026-12-25",
        })
        self.assertEqual(result, {"agreeing": ["football-data", "openfootball"], "conflicts": []})

    def test_duplicate_provider_endpoint_is_not_independent_evidence(self):
        result = reconcile_fixture_sources({
            "thesportsdb_next": "2026-12-25T15:00:00Z",
            "thesportsdb": "2026-12-25T22:00:00Z",
        })
        self.assertEqual(result, {"agreeing": ["thesportsdb_next"], "conflicts": []})
    def test_malformed_primary_date_is_reported_and_not_verified(self):
        result = reconcile_fixture_sources({
            "football-data": "not-a-date",
            "openfootball": "2026-12-25T15:00:00Z",
        })
        self.assertEqual(result["agreeing"], ["openfootball"])
        self.assertEqual(result["conflicts"][0]["reason"], "invalid_date")

    def test_malformed_timestamp_is_not_downgraded_to_date_only(self):
        result = reconcile_fixture_sources({
            "football-data": "2026-12-25Tnot-a-timeZ",
            "openfootball": "2026-12-25T15:00:00Z",
        })
        self.assertEqual(result["agreeing"], ["openfootball"])
        self.assertEqual(result["conflicts"][0]["reason"], "invalid_kickoff")

    def test_provider_aliases_are_normalized_before_counting(self):
        statuses = {
            "TheSportsDB_next": {"ok": True, "resolved": 2},
            "the-sports-db": {"ok": True, "resolved": 3},
            "OpenFootball": {"ok": True, "resolved": 1},
        }
        self.assertEqual(independent_source_count(statuses), 2)




class ProviderObservationConflictTests(unittest.TestCase):
    def test_identical_duplicate_observations_are_not_conflicts(self):
        rows = [
            {"source": "football-data", "observed": "2026-12-25T15:00:00Z"},
            {"source": "football-data", "observed": "2026-12-25T15:00:00Z"},
        ]
        self.assertEqual(provider_observation_conflicts(rows), [])

    def test_date_only_and_timed_observation_can_coexist(self):
        rows = [
            {"source": "openfootball", "observed": "2026-12-25"},
            {"source": "openfootball", "observed": "2026-12-25T15:00:00Z"},
        ]
        self.assertEqual(provider_observation_conflicts(rows), [])

    def test_same_provider_conflicting_kickoffs_are_flagged(self):
        rows = [
            {"source": "football-data", "observed": "2026-12-25T15:00:00Z"},
            {"source": "football-data", "observed": "2026-12-25T22:30:00Z"},
        ]
        conflicts = provider_observation_conflicts(rows)
        self.assertEqual(len(conflicts), 2)
        self.assertEqual({item["reason"] for item in conflicts},
                         {"provider_internal_kickoff_conflict"})

    def test_date_span_conflict_is_independent_of_row_order(self):
        from itertools import permutations

        rows = [
            {"source": "football-data", "observed": "2026-12-25"},
            {"source": "football-data", "observed": "2026-12-26"},
            {"source": "football-data", "observed": "2026-12-27"},
        ]
        outcomes = [
            provider_observation_conflicts(list(ordered))
            for ordered in permutations(rows)
        ]
        self.assertTrue(all(result == outcomes[0] for result in outcomes))
        self.assertEqual(len(outcomes[0]), 3)
        self.assertEqual(
            {item["reason"] for item in outcomes[0]},
            {"provider_internal_date_conflict"},
        )

    def test_provider_endpoints_are_grouped_as_one_provider(self):
        rows = [
            {"source": "thesportsdb_next", "observed": "2026-12-25T15:00:00Z"},
            {"source": "thesportsdb", "observed": "2026-12-27T15:00:00Z"},
        ]
        conflicts = provider_observation_conflicts(rows)
        self.assertEqual(len(conflicts), 2)
        self.assertEqual({item["provider"] for item in conflicts}, {"thesportsdb"})
        self.assertEqual({item["reason"] for item in conflicts},
                         {"provider_internal_date_conflict"})

    def test_distinct_event_ids_from_one_provider_are_not_one_fixture_vote(self):
        rows = [
            {"source": "thesportsdb_next", "observed": "2026-12-25T15:00:00Z",
             "provider_event_id": "1001"},
            {"source": "thesportsdb", "observed": "2026-12-25T15:30:00Z",
             "provider_event_id": "1002"},
        ]
        conflicts = provider_observation_conflicts(rows)
        self.assertEqual(len(conflicts), 2)
        self.assertEqual({item["reason"] for item in conflicts},
                         {"provider_internal_event_id_conflict"})

    def test_repeated_same_event_id_is_not_an_identity_conflict(self):
        rows = [
            {"source": "thesportsdb_next", "observed": "2026-12-25T15:00:00Z",
             "provider_event_id": "1001"},
            {"source": "thesportsdb", "observed": "2026-12-25T15:30:00Z",
             "provider_event_id": "1001"},
        ]
        self.assertEqual(provider_observation_conflicts(rows), [])

    def test_event_id_conflict_quarantines_fixture_identity(self):
        conflicts = [{
            "provider": "thesportsdb",
            "reason": "provider_internal_event_id_conflict",
        }]
        self.assertEqual(
            fixture_identity_status_after_conflicts("resolved", conflicts),
            "ambiguous",
        )

    def test_unrelated_conflicts_do_not_change_fixture_identity_status(self):
        conflicts = [{"reason": "provider_internal_kickoff_conflict"}]
        self.assertEqual(
            fixture_identity_status_after_conflicts("resolved", conflicts),
            "resolved",
        )



    def test_conflicted_provider_vote_is_removed_using_provider_aliases(self):
        sources = {
            "football-data": "2026-12-25T15:00:00Z",
            "thesportsdb": "2026-12-25T15:00:00Z",
            "openfootball": "2026-12-25",
        }
        conflicts = [
            {"provider": "thesportsdb", "source": "thesportsdb_next",
             "reason": "provider_internal_kickoff_conflict"}
        ]
        self.assertEqual(
            exclude_conflicted_provider_sources(sources, conflicts),
            {"football-data": "2026-12-25T15:00:00Z",
             "openfootball": "2026-12-25"}
        )



class ReversedFixtureDuplicateTests(unittest.TestCase):
    def fixture(self, **overrides):
        row = {
            "comp": "E0", "date_eat": "2026-12-26",
            "home": "Arsenal", "away": "Chelsea",
            "kickoff_utc": "2026-12-26T15:00:00Z",
        }
        row.update(overrides)
        return row

    def test_reversed_orientation_on_same_date_is_flagged_for_review(self):
        rows = [
            self.fixture(),
            self.fixture(home="Chelsea", away="Arsenal",
                         kickoff_utc="2026-12-26T15:30:00Z"),
        ]
        self.assertEqual(
            reversed_fixture_duplicate_candidates(rows),
            [{
                "left_index": 0, "right_index": 1, "competition": "E0",
                "date": "2026-12-26",
                "reason": "reversed_home_away_duplicate_review",
            }],
        )

    def test_utc_midnight_crossing_uses_the_shared_eat_fixture_date(self):
        rows = [
            self.fixture(kickoff_utc="2026-12-26T21:30:00Z"),
            self.fixture(home="Chelsea", away="Arsenal",
                         kickoff_utc="2026-12-27T02:00:00Z"),
        ]
        self.assertEqual(
            reversed_fixture_duplicate_candidates(rows),
            [{
                "left_index": 0, "right_index": 1, "competition": "E0",
                "date": "2026-12-26",
                "reason": "reversed_home_away_duplicate_review",
            }],
        )

    def test_different_eat_dates_are_not_grouped_even_near_utc_midnight(self):
        rows = [
            self.fixture(date_eat="2026-12-26",
                         kickoff_utc="2026-12-26T21:30:00Z"),
            self.fixture(date_eat="2026-12-27", home="Chelsea", away="Arsenal",
                         kickoff_utc="2026-12-27T02:00:00Z"),
        ]
        self.assertEqual(reversed_fixture_duplicate_candidates(rows), [])

    def test_different_competitions_are_not_cross_flagged(self):
        rows = [self.fixture(), self.fixture(comp="FA_CUP", home="Chelsea", away="Arsenal")]
        self.assertEqual(reversed_fixture_duplicate_candidates(rows), [])

    def test_distinct_kickoff_times_over_six_hours_are_not_flagged(self):
        rows = [
            self.fixture(),
            self.fixture(home="Chelsea", away="Arsenal",
                         kickoff_utc="2026-12-26T22:30:00Z"),
        ]
        self.assertEqual(reversed_fixture_duplicate_candidates(rows), [])

    def test_same_orientation_is_not_a_reversed_duplicate(self):
        self.assertEqual(
            reversed_fixture_duplicate_candidates([self.fixture(), self.fixture()]), []
        )

    def test_missing_team_identity_is_not_guessed(self):
        rows = [self.fixture(), self.fixture(home=None, away="Arsenal")]
        self.assertEqual(reversed_fixture_duplicate_candidates(rows), [])

    def test_published_historical_match_count_uses_eligible_records(self):
        source = (Path(__file__).resolve().parents[1] / "scripts/omega/update.py").read_text()
        self.assertIn('"historical_matches": len(model_matches)', source)
        self.assertIn('"historical_records_total": len(matches)', source)
        self.assertIn('"historical_excluded_from_model": excluded_model_rows', source)

class HistoricalResultConsumerBoundaryTests(unittest.TestCase):
    def test_production_pipeline_routes_model_consumers_through_eligible_history(self):
        source = (Path(__file__).resolve().parents[1] / "scripts/omega/update.py").read_text()
        self.assertIn("model_matches = eligible_result_records(matches)", source)
        self.assertIn("for m in model_matches:", source)
        self.assertIn("fixtures, fix_status = collect_fixtures(matches, now)", source)
        self.assertIn("results_index = build_result_index(model_matches)", source)
        self.assertIn("settlement_resolver = F.TeamResolver(model_matches)", source)
        self.assertIn("records, weights, calib, buffer = E.run_walkforward(engines, starts, log)", source)
        self.assertIn("engines[c] = E.CompEngine(c, rows)", source)
        self.assertIn('"historical_excluded_from_model": excluded_model_rows', source)

class ResultProvenanceTests(unittest.TestCase):
    def test_invalid_scores_are_excluded_from_model_eligibility(self):
        from omega.validation import eligible_result_records, result_provenance_summary
        rows = [
            {"hg": 2, "ag": 1, "_result_verification": "single_source"},
            {"hg": 1.5, "ag": 0, "_result_verification": "independently_verified"},
            {"hg": True, "ag": 0, "_result_verification": "single_source"},
            {"hg": "2", "ag": "0", "_result_verification": "single_source"},
        ]
        eligible = eligible_result_records(rows)
        self.assertEqual(eligible, [rows[0], rows[3]])
        summary = result_provenance_summary(rows)
        self.assertEqual(summary["model_eligible"], 2)
        self.assertEqual(summary["excluded_from_model_use"], 2)
        self.assertEqual(summary["invalid_score_records"], 2)
        self.assertEqual(summary["independently_verified"], 0)

    def test_all_quarantined_result_classes_are_excluded_from_model_eligibility(self):
        from omega.validation import eligible_result_records
        quarantined = [
            {"comp": "E0", "date": "2026-01-01", "home": "A", "away": "B",
             "hg": 2, "ag": 0, "_result_verification": status,
             "_result_conflict_reason": reason}
            for status, reason in (
                ("conflict", "provider_event_identity_collision"),
                ("conflict", "provider_event_date_conflict"),
                ("unresolved_duplicate_primary", "duplicate_primary"),
                ("unresolved_duplicate_secondary", "duplicate_secondary"),
                ("secondary_candidate", "secondary_only"),
                ("unclassified", "missing_provenance"),
            )
        ]
        safe_single = dict(quarantined[0], _result_verification="single_source")
        safe_verified = dict(quarantined[0], _result_verification="independently_verified")
        self.assertEqual(eligible_result_records(quarantined + [safe_single, safe_verified]),
                         [safe_single, safe_verified])

    def test_provider_event_identity_conflict_reason_does_not_override_safe_status(self):
        from omega.validation import eligible_result_records
        row = {
            "comp": "E0", "date": "2026-01-01", "home": "A", "away": "B",
            "hg": 2, "ag": 0, "_result_verification": "conflict",
            "_result_conflict_reason": "provider_event_identity_collision",
            "_provider_event_identity_conflicts": [
                {"provider": "openligadb", "event_id": "reused"}
            ],
        }
        self.assertEqual(eligible_result_records([row]), [])

    def test_single_provider_results_are_not_claimed_as_verified(self):
        rows = [
            {"_result_source": "football-data.co.uk", "_result_verification": "single_source"},
            {"_result_source": "football-data.co.uk", "_result_verification": "single_source"},
        ]
        summary = result_provenance_summary(rows)
        self.assertEqual(summary["total"], 2)
        self.assertEqual(summary["independently_verified"], 0)
        self.assertEqual(summary["single_source"], 2)
        self.assertEqual(summary["status"], "single_source")
        self.assertEqual(summary["providers"], ["football-data.co.uk"])

    def test_result_alias_from_same_provider_cannot_claim_independent_verification(self):
        primary = [{
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 2, "ag": 1,
            "_result_source": "OpenLigaDB",
            "_result_verification": "single_source",
        }]
        secondary = [{
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 2, "ag": 1,
            "_result_source": "OpenLigaDB verification",
        }]
        row = reconcile_result_records(primary, secondary)[0]
        self.assertEqual(row["_result_verification"], "single_source")
        self.assertEqual(
            set(row["_result_sources"]),
            {"OpenLigaDB", "OpenLigaDB verification"},
        )

    def test_same_provider_conflicting_result_is_still_quarantined(self):
        primary = [{
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 2, "ag": 1,
            "_result_source": "OpenLigaDB",
            "_result_verification": "single_source",
        }]
        secondary = [{
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 1, "ag": 1,
            "_result_source": "OpenLigaDB verification",
        }]
        row = reconcile_result_records(primary, secondary)[0]
        self.assertEqual(row["_result_verification"], "conflict")

    def test_conflict_only_provenance_is_not_mislabeled_single_source(self):
        summary = result_provenance_summary([{
            "hg": 2, "ag": 1, "_result_verification": "conflict",
        }])
        self.assertEqual(summary["single_source"], 0)
        self.assertEqual(summary["conflicts"], 1)
        self.assertEqual(summary["status"], "unverified")

    def test_unclassified_only_provenance_is_not_mislabeled_single_source(self):
        summary = result_provenance_summary([{"hg": 2, "ag": 1}])
        self.assertEqual(summary["single_source"], 0)
        self.assertEqual(summary["unclassified"], 1)
        self.assertEqual(summary["status"], "unverified")

    def test_empty_result_provenance_is_unavailable(self):
        summary = result_provenance_summary([])
        self.assertEqual(summary["total"], 0)
        self.assertEqual(summary["model_eligible"], 0)
        self.assertEqual(summary["excluded_from_model_use"], 0)
        self.assertIsNone(summary["coverage_pct"])
        self.assertEqual(summary["status"], "unavailable")

    def test_unknown_provenance_is_reported_not_assumed_verified(self):
        summary = result_provenance_summary([{"hg": 2, "ag": 1}])
        self.assertEqual(summary["unclassified"], 1)
        self.assertEqual(summary["independently_verified"], 0)




class OpenLigaDBParserTests(unittest.TestCase):
    class Resolver:
        def resolve(self, comp, name):
            return {"FC Bayern München": "Bayern Munich", "RB Leipzig": "RB Leipzig"}.get(name)

    def test_aliases_resolving_both_sides_to_same_team_are_rejected(self):
        class CollidingResolver:
            def resolve(self, comp, name):
                return "Bayern Munich"

        payload = [{
            "matchIsFinished": True,
            "matchDateTime": "2025-08-22T20:30:00",
            "team1": {"teamName": "Bayern"},
            "team2": {"teamName": "FC Bayern München"},
            "matchResults": [{
                "resultTypeKind": "After90Minutes",
                "pointsTeam1": 2, "pointsTeam2": 1,
            }],
        }]
        self.assertEqual(
            _parse_openligadb_season(json.dumps(payload), CollidingResolver()),
            [],
        )

    def test_selects_regulation_time_not_penalties(self):
        payload = [{
            "matchIsFinished": True,
            "matchDateTime": "2025-08-22T20:30:00",
            "team1": {"teamName": "FC Bayern München"},
            "team2": {"teamName": "RB Leipzig"},
            "matchResults": [
                {"resultTypeKind": "After90Minutes", "pointsTeam1": 2, "pointsTeam2": 1},
                {"resultTypeKind": "AfterPenalties", "pointsTeam1": 5, "pointsTeam2": 4},
            ],
        }]
        rows = _parse_openligadb_season(json.dumps(payload), self.Resolver())
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["hg"], rows[0]["ag"]), (2, 1))

    def test_preserves_provider_event_id_for_result_identity_audit(self):
        payload = [{
            "matchID": 98765,
            "matchIsFinished": True,
            "matchDateTime": "2025-08-22T20:30:00",
            "team1": {"teamName": "FC Bayern München"},
            "team2": {"teamName": "RB Leipzig"},
            "matchResults": [{
                "resultTypeKind": "After90Minutes",
                "pointsTeam1": 2, "pointsTeam2": 1,
            }],
        }]
        rows = _parse_openligadb_season(json.dumps(payload), self.Resolver())
        self.assertEqual(rows[0]["_provider_event_ids"], {"openligadb": "98765"})

    def test_multiple_full_time_results_are_rejected_as_ambiguous(self):
        payload = [{
            "matchIsFinished": True,
            "matchDateTime": "2025-08-22T20:30:00",
            "team1": {"teamName": "FC Bayern München"},
            "team2": {"teamName": "RB Leipzig"},
            "matchResults": [
                {"resultTypeKind": "After90Minutes", "pointsTeam1": 2, "pointsTeam2": 1},
                {"resultTypeKind": "After90Minutes", "pointsTeam1": 3, "pointsTeam2": 1},
            ],
        }]
        self.assertEqual(_parse_openligadb_season(json.dumps(payload), self.Resolver()), [])

    def test_noncanonical_decimal_score_strings_are_rejected(self):
        payload = [{
            "matchIsFinished": True,
            "matchDateTime": "2025-08-22T20:30:00",
            "team1": {"teamName": "FC Bayern München"},
            "team2": {"teamName": "RB Leipzig"},
            "matchResults": [{"resultTypeKind": "After90Minutes", "pointsTeam1": "2.0", "pointsTeam2": "1"}],
        }]
        self.assertEqual(_parse_openligadb_season(json.dumps(payload), self.Resolver()), [])

    def test_fractional_scores_are_not_truncated(self):
        payload = [{
            "matchIsFinished": True,
            "matchDateTime": "2025-08-22T20:30:00",
            "team1": {"teamName": "FC Bayern München"},
            "team2": {"teamName": "RB Leipzig"},
            "matchResults": [{"resultTypeKind": "After90Minutes", "pointsTeam1": 2.5, "pointsTeam2": 1}],
        }]
        self.assertEqual(_parse_openligadb_season(json.dumps(payload), self.Resolver()), [])

    def test_malformed_team_objects_are_ignored(self):
        payload = [{
            "matchIsFinished": True,
            "matchDateTime": "2025-08-22T20:30:00",
            "team1": "Bayern",
            "team2": {"teamName": "RB Leipzig"},
            "matchResults": [{"resultTypeKind": "After90Minutes", "pointsTeam1": 2, "pointsTeam2": 1}],
        }]
        self.assertEqual(_parse_openligadb_season(json.dumps(payload), self.Resolver()), [])

    def test_negative_or_boolean_scores_are_rejected(self):
        base = {
            "matchIsFinished": True,
            "matchDateTime": "2025-08-22T20:30:00",
            "team1": {"teamName": "FC Bayern München"},
            "team2": {"teamName": "RB Leipzig"},
        }
        for home_score, away_score in [(-1, 0), (True, 1)]:
            payload = [dict(base, matchResults=[{
                "resultTypeKind": "After90Minutes",
                "pointsTeam1": home_score, "pointsTeam2": away_score,
            }])]
            self.assertEqual(_parse_openligadb_season(json.dumps(payload), self.Resolver()), [])

    def test_impossible_calendar_date_is_rejected(self):
        payload = [{
            "matchIsFinished": True,
            "matchDateTime": "2025-19-42T20:30:00",
            "team1": {"teamName": "FC Bayern München"},
            "team2": {"teamName": "RB Leipzig"},
            "matchResults": [{"resultTypeKind": "After90Minutes", "pointsTeam1": 2, "pointsTeam2": 1}],
        }]
        self.assertEqual(_parse_openligadb_season(json.dumps(payload), self.Resolver()), [])

    def test_malformed_match_results_are_ignored(self):
        payload = [{
            "matchIsFinished": True,
            "matchDateTime": "2025-08-22T20:30:00",
            "team1": {"teamName": "FC Bayern München"},
            "team2": {"teamName": "RB Leipzig"},
            "matchResults": {"resultTypeKind": "After90Minutes", "pointsTeam1": 2, "pointsTeam2": 1},
        }]
        self.assertEqual(_parse_openligadb_season(json.dumps(payload), self.Resolver()), [])

    def test_ignores_unfinished_or_ambiguous_score_rows(self):
        payload = [{
            "matchIsFinished": True,
            "matchDateTime": "2025-08-22T20:30:00",
            "team1": {"teamName": "FC Bayern München"},
            "team2": {"teamName": "RB Leipzig"},
            "matchResults": [{"resultTypeKind": "AfterPenalties", "pointsTeam1": 5, "pointsTeam2": 4}],
        }, {
            "matchIsFinished": False,
            "matchDateTime": "2025-08-23T15:30:00",
            "team1": {"teamName": "FC Bayern München"},
            "team2": {"teamName": "RB Leipzig"},
            "matchResults": [],
        }]
        self.assertEqual(_parse_openligadb_season(json.dumps(payload), self.Resolver()), [])

class StrictTeamResolutionTests(unittest.TestCase):
    def test_resolution_details_distinguish_resolved_ambiguous_and_unresolved(self):
        resolver = TeamResolver([
            {"comp": "D1", "home": "FC Köln", "away": "Koln"},
            {"comp": "E0", "home": "Arsenal", "away": "Chelsea"},
        ])
        self.assertEqual(resolver.resolve_detail("E0", "Arsenal"), {
            "status": "resolved", "team": "Arsenal", "reason": "exact",
        })
        self.assertEqual(resolver.resolve_detail("D1", "Köln")["status"], "ambiguous")
        self.assertEqual(resolver.resolve_detail("E0", "Unknown FC")["status"], "unresolved")
        self.assertEqual(resolver.resolve_detail("X0", "Arsenal")["reason"], "competition_unmapped")

    def test_exact_normalized_and_explicit_aliases_resolve(self):
        resolver = TeamResolver([
            {"comp": "D1", "home": "Bayern Munich", "away": "Leverkusen"},
        ])
        self.assertEqual(resolver.resolve("D1", "Bayern München"), "Bayern Munich")
        self.assertEqual(resolver.resolve("D1", "Bayer 04 Leverkusen"), "Leverkusen")

    def test_normalization_collision_is_ambiguous(self):
        resolver = TeamResolver([
            {"comp": "D1", "home": "FC Köln", "away": "Koln"},
        ])
        self.assertIsNone(resolver.resolve("D1", "Köln"))

    def test_global_alias_cannot_resolve_outside_its_competition(self):
        resolver = TeamResolver([
            {"comp": "D1", "home": "Bayern Munich", "away": "Leverkusen"},
            {"comp": "E0", "home": "Arsenal", "away": "Chelsea"},
        ])
        result = resolver.resolve_detail("E0", "Bayern München")
        self.assertEqual(result["status"], "unresolved")
        self.assertIsNone(result["team"])
        self.assertEqual(result["reason"], "no_exact_identity_match")

    def test_generic_club_names_are_not_accepted_as_unique_aliases(self):
        resolver = TeamResolver([
            {"comp": "ES1", "home": "Ath Madrid", "away": "La Coruna"},
            {"comp": "ES1", "home": "Ath Bilbao", "away": "Alaves"},
        ])
        for raw in ("Athletic", "Atletico", "Deportivo"):
            result = resolver.resolve_detail("ES1", raw)
            self.assertEqual(result["status"], "ambiguous", raw)
            self.assertIsNone(result["team"], raw)
            self.assertEqual(result["reason"], "generic_alias_requires_exact_identity", raw)

    def test_specific_full_club_names_still_resolve(self):
        resolver = TeamResolver([
            {"comp": "ES1", "home": "Ath Madrid", "away": "La Coruna"},
            {"comp": "ES1", "home": "Ath Bilbao", "away": "Alaves"},
        ])
        self.assertEqual(resolver.resolve("ES1", "Atletico de Madrid"), "Ath Madrid")
        self.assertEqual(resolver.resolve("ES1", "Athletic Bilbao"), "Ath Bilbao")
        self.assertEqual(resolver.resolve("ES1", "Deportivo La Coruna"), "La Coruna")

    def test_fuzzy_or_prefix_near_match_is_not_accepted(self):
        resolver = TeamResolver([
            {"comp": "D1", "home": "Bayern Munich", "away": "Bayer Leverkusen"},
        ])
        self.assertIsNone(resolver.resolve("D1", "Bayern Munich II"))
        self.assertIsNone(resolver.resolve("D1", "Bayer Leverkusenn"))


class OpenLigaDBIngestionStatusTests(unittest.TestCase):
    def test_empty_success_response_is_not_counted_as_fetched(self):
        with patch("omega.fetch.C.SEASONS", ["2526"]), patch(
            "omega.fetch.cached_get", return_value="[]"
        ):
            _, status = reconcile_openligadb_history([], log=lambda *_: None)
        self.assertEqual(status["seasons_fetched"], 0)
        self.assertEqual(status["seasons_with_results"], 0)
        self.assertEqual(status["season_details"][0]["status"], "error")
        self.assertIn("non-empty", status["errors"][0])

    def test_malformed_response_is_not_counted_as_fetched(self):
        with patch("omega.fetch.C.SEASONS", ["2526"]), patch(
            "omega.fetch.cached_get", return_value='{"events":[]}'
        ):
            _, status = reconcile_openligadb_history([], log=lambda *_: None)
        self.assertEqual(status["seasons_fetched"], 0)
        self.assertEqual(status["season_details"][0]["status"], "error")


class HistoricalReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.primary = [{
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 6, "ag": 0,
            "_result_source": "football-data.co.uk",
            "_result_verification": "single_source",
        }]

    def test_matching_independent_score_is_verified(self):
        secondary = [{
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 6, "ag": 0,
        }]
        row = reconcile_result_records(self.primary, secondary)[0]
        self.assertEqual(row["_result_verification"], "independently_verified")
        self.assertEqual(row["_result_sources"], ["OpenLigaDB", "football-data.co.uk"])

    def test_exact_secondary_event_id_is_carried_to_reconciled_primary(self):
        secondary = [{
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 6, "ag": 0,
            "_provider_event_ids": {"openligadb": "match-42"},
        }]
        row = reconcile_result_records(self.primary, secondary)[0]
        self.assertEqual(row["_provider_event_ids"], {"openligadb": "match-42"})

    def test_conflicting_provider_event_ids_are_removed_and_flagged(self):
        primary = [dict(self.primary[0], _provider_event_ids={"openligadb": "old-id"})]
        secondary = [{
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 6, "ag": 0,
            "_provider_event_ids": {"openligadb": "new-id"},
        }]
        row = reconcile_result_records(primary, secondary)[0]
        self.assertEqual(row["_provider_event_ids"], {})
        self.assertEqual(row["_provider_event_id_conflicts"], ["openligadb"])
        self.assertEqual(row["_result_verification"], "conflict")
        self.assertEqual(row["_result_conflict_reason"], "provider_event_id_conflict")

    def test_provider_alias_event_id_conflict_is_not_hidden_by_raw_alias_key(self):
        primary = [dict(
            self.primary[0],
            _provider_event_ids={"openligadb_verification": "old-id"},
        )]
        secondary = [{
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 6, "ag": 0,
            "_provider_event_ids": {"openligadb": "new-id"},
        }]
        row = reconcile_result_records(primary, secondary)[0]
        self.assertEqual(row["_provider_event_ids"], {})
        self.assertEqual(row["_provider_event_id_conflicts"], ["openligadb"])
        self.assertEqual(row["_result_verification"], "conflict")

    def test_matching_provider_alias_event_id_is_normalized(self):
        primary = [dict(
            self.primary[0],
            _provider_event_ids={"openligadb_verification": "match-42"},
        )]
        secondary = [{
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 6, "ag": 0,
            "_provider_event_ids": {"openligadb": "match-42"},
        }]
        row = reconcile_result_records(primary, secondary)[0]
        self.assertEqual(row["_provider_event_ids"], {"openligadb": "match-42"})
        self.assertNotIn("_provider_event_id_conflicts", row)


    def test_fractional_primary_score_cannot_be_independently_verified(self):
        primary = [dict(self.primary[0], hg=6.5)]
        secondary = [{
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 6, "ag": 0,
        }]
        row = reconcile_result_records(primary, secondary)[0]
        self.assertEqual(row["_result_verification"], "conflict")

    def test_fractional_secondary_score_cannot_verify_primary(self):
        secondary = [{
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 6.5, "ag": 0,
        }]
        row = reconcile_result_records(self.primary, secondary)[0]
        self.assertEqual(row["_result_verification"], "conflict")

    def test_boolean_score_cannot_be_independently_verified(self):
        primary = [dict(self.primary[0], hg=True)]
        secondary = [{
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 1, "ag": 0,
        }]
        row = reconcile_result_records(primary, secondary)[0]
        self.assertEqual(row["_result_verification"], "conflict")

    def test_conflicting_score_is_flagged_not_overwritten(self):
        secondary = [{
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 5, "ag": 0,
        }]
        row = reconcile_result_records(self.primary, secondary)[0]
        self.assertEqual(row["_result_verification"], "conflict")
        self.assertEqual((row["hg"], row["ag"]), (6, 0))

    def test_date_or_team_mismatch_stays_single_source(self):
        secondary = [{
            "comp": "D1", "date": "2025-08-23", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 6, "ag": 0,
        }]
        row = reconcile_result_records(self.primary, secondary)[0]
        self.assertEqual(row["_result_verification"], "single_source")

    def test_duplicate_secondary_records_are_not_used(self):
        duplicate = {
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 6, "ag": 0,
        }
        row = reconcile_result_records(self.primary, [duplicate, dict(duplicate)])[0]
        self.assertEqual(row["_result_verification"], "unresolved_duplicate_secondary")

    def test_ambiguous_later_provider_score_disagreement_overrides_prior_verification(self):
        first = dict(
            self.primary[0], _result_source="football-data.co.uk+OpenLigaDB",
            _result_sources=["OpenLigaDB", "football-data.co.uk"],
            _result_verification="independently_verified",
        )
        candidates = [
            {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
             "away": "RB Leipzig", "hg": 6, "ag": 0, "_result_source": "OpenFootball"},
            {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
             "away": "RB Leipzig", "hg": 5, "ag": 0, "_result_source": "OpenFootball"},
        ]
        row = reconcile_result_records([first], candidates)[0]
        self.assertEqual(row["_result_verification"], "conflict")
        self.assertEqual(row["_result_conflict_reason"],
                         "ambiguous_secondary_score_disagreement")

    def test_ambiguous_later_provider_invalid_score_overrides_prior_verification(self):
        first = dict(
            self.primary[0], _result_source="football-data.co.uk+OpenLigaDB",
            _result_sources=["OpenLigaDB", "football-data.co.uk"],
            _result_verification="independently_verified",
        )
        candidates = [
            {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
             "away": "RB Leipzig", "hg": 6, "ag": 0, "_result_source": "OpenFootball"},
            {"comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
             "away": "RB Leipzig", "hg": 6.5, "ag": 0, "_result_source": "OpenFootball"},
        ]
        row = reconcile_result_records([first], candidates)[0]
        self.assertEqual(row["_result_verification"], "conflict")
        self.assertEqual(row["_result_conflict_reason"],
                         "ambiguous_secondary_invalid_score")

    def test_ambiguous_later_provider_duplicate_scores_preserve_prior_verification(self):
        first = dict(
            self.primary[0], _result_source="football-data.co.uk+OpenLigaDB",
            _result_sources=["OpenLigaDB", "football-data.co.uk"],
            _result_verification="independently_verified",
        )
        candidate = {
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 6, "ag": 0, "_result_source": "OpenFootball",
        }
        row = reconcile_result_records([first], [candidate, dict(candidate)])[0]
        self.assertEqual(row["_result_verification"], "independently_verified")

    def test_second_provider_preserves_first_provider_verification(self):
        first = {
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 6, "ag": 0,
            "_result_source": "football-data.co.uk", "_result_sources": ["OpenLigaDB", "football-data.co.uk"],
            "_result_verification": "independently_verified",
        }
        no_match = reconcile_result_records([first], [])[0]
        self.assertEqual(no_match["_result_verification"], "independently_verified")
        self.assertEqual(no_match["_result_sources"], ["OpenLigaDB", "football-data.co.uk"])

    def test_second_provider_is_added_without_erasing_first(self):
        first = {
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 6, "ag": 0,
            "_result_source": "football-data.co.uk+OpenLigaDB",
            "_result_sources": ["OpenLigaDB", "football-data.co.uk"],
            "_result_verification": "independently_verified",
        }
        second = {
            "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
            "away": "RB Leipzig", "hg": 6, "ag": 0, "_result_source": "OpenFootball",
        }
        row = reconcile_result_records([first], [second])[0]
        self.assertEqual(row["_result_verification"], "independently_verified")
        self.assertEqual(row["_result_sources"], ["OpenFootball", "OpenLigaDB", "football-data.co.uk"])

class OpenFootballResultParserTests(unittest.TestCase):
    def setUp(self):
        self.history = [{
            "comp": "P1", "date": "2026-12-20", "home": "Sporting Braga",
            "away": "Academico de Viseu", "hg": 1, "ag": 0,
        }]
        self.resolver = TeamResolver(self.history)

    def test_only_explicit_full_time_score_is_parsed(self):
        payload = json.dumps({"matches": [
            {"date": "2026-12-20", "team1": "Sporting Braga", "team2": "Academico de Viseu",
             "score": {"ht": [0, 0], "ft": [2, 1]}},
            {"date": "2026-12-21", "team1": "Sporting Braga", "team2": "Academico de Viseu",
             "score": [0, 0]},
            {"date": "2026-12-22", "team1": "Sporting Braga", "team2": "Academico de Viseu"},
        ]})
        rows = _parse_openfootball_result_season(payload, self.resolver, "P1")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["hg"], rows[0]["ag"]), (2, 1))
        self.assertEqual(rows[0]["_result_source"], "OpenFootball")

    def test_postponed_and_invalid_scores_are_rejected(self):
        payload = json.dumps({"matches": [
            {"date": "2026-12-20", "team1": "Sporting Braga", "team2": "Academico de Viseu",
             "status": "postponed", "score": {"ft": [1, 0]}},
            {"date": "2026-12-20", "team1": "Sporting Braga", "team2": "Academico de Viseu",
             "score": {"ft": [-1, 0]}},
            {"date": "2026-12-20", "team1": "Unknown FC", "team2": "Academico de Viseu",
             "score": {"ft": [1, 0]}},
        ]})
        self.assertEqual(_parse_openfootball_result_season(payload, self.resolver, "P1"), [])


class WilsonIntervalTests(unittest.TestCase):
    def test_known_fifty_percent_interval(self):
        interval = wilson_interval(50, 100)
        self.assertAlmostEqual(interval[0], 0.4038, places=3)
        self.assertAlmostEqual(interval[1], 0.5962, places=3)

    def test_all_successes_and_no_successes_stay_bounded(self):
        self.assertEqual(wilson_interval(10, 10)[1], 1.0)
        self.assertEqual(wilson_interval(0, 10)[0], 0.0)

    def test_empty_or_invalid_counts_return_none(self):
        self.assertIsNone(wilson_interval(0, 0))
        self.assertIsNone(wilson_interval(11, 10))
        self.assertIsNone(wilson_interval(-1, 10))


class FixtureAgreementTests(unittest.TestCase):
    def test_matching_kickoff_times_agree(self):
        sources = {
            "primary": "2026-12-24T15:00:00Z",
            "secondary": "2026-12-24T16:30:00Z",
        }
        self.assertEqual(agreeing_sources(sources), ["primary", "secondary"])

    def test_kickoff_difference_at_six_hour_boundary_is_accepted(self):
        sources = {
            "primary": "2026-12-24T08:00:00Z",
            "secondary": "2026-12-24T14:00:00Z",
        }
        self.assertEqual(agreeing_sources(sources), ["primary", "secondary"])

    def test_kickoff_difference_over_six_hours_is_rejected(self):
        sources = {
            "primary": "2026-12-24T08:00:00Z",
            "secondary": "2026-12-24T16:30:00Z",
        }
        self.assertEqual(agreeing_sources(sources), ["primary"])

    def test_date_difference_at_one_day_boundary_is_accepted(self):
        sources = {
            "primary": "2026-12-24T08:00:00Z",
            "secondary": "2026-12-25",
        }
        self.assertEqual(agreeing_sources(sources), ["primary", "secondary"])

    def test_date_difference_over_one_day_is_rejected(self):
        sources = {
            "primary": "2026-12-24T15:00:00Z",
            "secondary": "2026-12-26T15:00:00Z",
        }
        self.assertEqual(agreeing_sources(sources), ["primary"])

    def test_date_only_source_can_confirm_date(self):
        sources = {
            "primary": "2026-12-24T15:00:00Z",
            "date_only": "2026-12-24",
        }
        self.assertEqual(agreeing_sources(sources), ["primary", "date_only"])

    def test_secondary_kickoff_times_are_compared_pairwise(self):
        sources = {
            "date_only_primary": "2026-12-24",
            "source_a": "2026-12-24T08:00:00Z",
            "source_b": "2026-12-24T19:00:00Z",
        }
        self.assertEqual(
            agreeing_sources(sources),
            ["date_only_primary", "source_a"],
        )

    def test_two_endpoints_from_one_provider_count_once(self):
        sources = {
            "football-data": "2026-12-24T15:00:00Z",
            "thesportsdb_next": "2026-12-24T15:30:00Z",
            "thesportsdb": "2026-12-24T15:30:00Z",
        }
        self.assertEqual(
            agreeing_sources(sources),
            ["football-data", "thesportsdb_next"],
        )

    def test_same_provider_does_not_create_two_source_verification(self):
        sources = {
            "thesportsdb_next": "2026-12-24T15:00:00Z",
            "thesportsdb": "2026-12-24T15:00:00Z",
        }
        self.assertEqual(agreeing_sources(sources), ["thesportsdb_next"])

    def test_empty_or_invalid_sources_are_rejected(self):
        self.assertEqual(agreeing_sources({}), [])
        self.assertEqual(agreeing_sources({"bad": "not-a-date"}), [])


if __name__ == "__main__":
    unittest.main()




class LiveLedgerEligibilityTests(unittest.TestCase):
    def test_live_metrics_ignore_legacy_and_unverified_entries(self):
        eligible = {
            "selection_eligible": True, "status": "settled",
            "settlement_verification": "independently_verified",
            "date_eat": "2026-12-20", "score": [1, 0],
            "p1x2": [0.6, 0.25, 0.15],
            "top_hit": True, "safest_hit": True,
            "brier": 0.2, "logloss": 0.4,
        }
        legacy = {
            "status": "settled", "date_eat": "2026-12-20",
            "top_hit": False, "safest_hit": False, "brier": 0.9, "logloss": 1.8,
        }
        unverified_pending = {
            "selection_eligible": False, "status": "pending",
            "date_eat": "2026-12-26",
        }
        result = live_record([eligible, legacy, unverified_pending], date.fromisoformat("2026-12-25"))
        self.assertEqual(result["settled"], 1)
        self.assertEqual(result["hits"], 1)
        self.assertEqual(result["pending"], 0)
        self.assertEqual(result["void"], 0)
        self.assertEqual(result["hit_rate"], 1.0)

    def test_legacy_only_ledger_does_not_claim_a_live_track_record(self):
        legacy = {
            "status": "settled", "date_eat": "2026-12-20",
            "top_hit": True, "safest_hit": True, "brier": 0.1, "logloss": 0.2,
        }
        result = live_record([legacy], date.fromisoformat("2026-12-25"))
        self.assertEqual(result["settled"], 0)
        self.assertIsNone(result["hit_rate"])
        self.assertEqual(result["pending"], 0)


    def test_unverified_rated_fixture_does_not_create_public_news(self):
        news = build_news(
            [{"rated": True, "selection_eligible": False}],
            {}, {}, {}
        )
        self.assertEqual(news, [])

    def test_safest_news_requires_configured_confidence_qualification(self):
        fixture = {
            "rated": True, "selection_eligible": True, "date_eat": "2026-12-25",
            "comp": "E0", "books": [],
            "safest": {"market": "dc", "pick": "1X", "p": 0.69, "qualified": False},
            "league_en": "Premier League", "league_fr": "Premier League",
            "home": "Home FC", "away": "Away FC",
            "top_pick": {"pick": "1", "p": 0.55},
            "xg": {"home": 1.2, "away": 0.9},
            "probs": {"1x2": [0.45, 0.30, 0.25]}, "value": [],
        }
        perf = {"omega": {"logloss": 0.9}, "league_baseline": {"logloss": 1.0},
                "live_record": {"settled": 0, "pending": 0}}
        meta = {"today_eat": "2026-12-25",
                "counts": {"fixtures_verified": 1, "fixtures_total": 1,
                           "historical_matches": 3000, "walkforward_matches": 2500}}
        news = build_news([fixture], perf, meta, {})
        self.assertFalse(any(item["kind"] == "safest" for item in news))
        fixture["safest"]["qualified"] = True
        news = build_news([fixture], perf, meta, {})
        self.assertTrue(any(item["kind"] == "safest" for item in news))


    def test_public_news_uses_only_explicitly_eligible_fixtures(self):
        eligible = {
            "rated": True, "selection_eligible": True, "date_eat": "2026-12-25",
            "comp": "E0", "books": [], "safest": {"pick": "1X", "p": 0.81, "qualified": True},
            "league_en": "Premier League", "league_fr": "Premier League",
            "home": "Eligible FC", "away": "Verified United",
            "top_pick": {"pick": "1", "p": 0.7},
            "xg": {"home": 1.4, "away": 0.8}, "probs": {"1x2": [0.5, 0.3, 0.2]},
            "value": [],
        }
        ineligible = dict(eligible, selection_eligible=False, home="Unverified FC",
                          safest={"pick": "12", "p": 0.99})
        legacy = dict(eligible)
        legacy.pop("selection_eligible")
        news = build_news(
            [ineligible, legacy, eligible],
            {"omega": {"logloss": 0.9}, "league_baseline": {"logloss": 1.0},
             "live_record": {"settled": 0, "pending": 0}},
            {"today_eat": "2026-12-25",
             "counts": {"fixtures_verified": 1, "fixtures_total": 1,
                        "historical_matches": 3000, "walkforward_matches": 2500}},
            {}
        )
        self.assertTrue(news)
        self.assertIn("1 rated fixtures", news[0]["en"])
        self.assertTrue(all("Unverified FC" not in item["en"] for item in news))
        self.assertTrue(any("Eligible FC" in item["en"] for item in news))


class TeamIdentityBoundaryTests(unittest.TestCase):
    def test_generic_atletico_alias_is_not_guessed(self):
        resolver = TeamResolver([
            {"comp": "SP1", "home": "Ath Madrid", "away": "Ath Bilbao"},
        ])
        detail = resolver.resolve_detail("SP1", "Atletico")
        self.assertEqual(detail["status"], "ambiguous")
        self.assertEqual(detail["reason"], "generic_alias_requires_exact_identity")
        self.assertIsNone(detail["team"])

    def test_all_guarded_generic_aliases_remain_ambiguous(self):
        teams = [
            "Ath Bilbao", "Ath Madrid", "La Coruna", "Eintracht Frankfurt",
            "Rot-Weiss Essen", "Hansa Rostock", "Dynamo Dresden",
            "MSV Duisburg", "Alemannia Aachen", "Hamburger SV",
        ]
        matches = [
            {"comp": "GUARD", "home": team, "away": f"Opponent {index}"}
            for index, team in enumerate(teams)
        ]
        resolver = TeamResolver(matches)
        for raw in (
            "Athletic", "Atletico", "Deportivo", "Eintracht", "Frankfurt",
            "Essen", "Rostock", "Dresden", "Duisburg", "Aachen", "Hamburg",
        ):
            with self.subTest(raw=raw):
                detail = resolver.resolve_detail("GUARD", raw)
                self.assertEqual(detail["status"], "ambiguous")
                self.assertEqual(detail["reason"], "generic_alias_requires_exact_identity")
                self.assertIsNone(detail["team"])

    def test_explicit_alias_only_resolves_inside_its_competition(self):
        resolver = TeamResolver([
            {"comp": "E0", "home": "Man United", "away": "Arsenal"},
            {"comp": "D1", "home": "Other United", "away": "Bayern Munich"},
        ])
        self.assertEqual(resolver.resolve_detail("E0", "Manchester United"),
                         {"status": "resolved", "team": "Man United",
                          "reason": "explicit_alias"})
        self.assertEqual(resolver.resolve_detail("D1", "Manchester United")["status"],
                         "unresolved")

    def test_normalized_name_collision_is_not_resolved_by_first_match(self):
        resolver = TeamResolver([
            {"comp": "TEST", "home": "Paris FC", "away": "Paris-FC"},
            {"comp": "TEST", "home": "North FC", "away": "South FC"},
        ])
        detail = resolver.resolve_detail("TEST", "PARIS FC")
        self.assertEqual(detail["status"], "ambiguous")
        self.assertEqual(detail["reason"], "normalized_name_collision")
        self.assertIsNone(detail["team"])

    def test_exact_canonical_name_survives_normalized_collision(self):
        resolver = TeamResolver([
            {"comp": "TEST", "home": "Paris", "away": "Paris FC"},
        ])
        self.assertEqual(resolver.resolve("TEST", "Paris"), "Paris")
        self.assertEqual(resolver.resolve("TEST", "Paris FC"), "Paris FC")

class FrontendSnapshotCoherenceTests(unittest.TestCase):
    def test_frontend_rejects_mixed_generation_data_files(self):
        source = (Path(__file__).resolve().parents[1] / "assets/js/core.js").read_text()
        self.assertIn('const KEYS = ["meta", "predictions", "performance", "news", "ledger", "health"]', source)
        self.assertIn('data[key].generated_at !== data.meta.generated_at', source)
        self.assertIn('typeof data.meta.generated_at !== "string"', source)
        self.assertIn(r"/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{3})?Z$/", source)
        self.assertIn('new Date(stamp).toISOString()', source)
        self.assertIn('stamp > Date.now() + 5 * 60 * 1000', source)
        self.assertIn('data.health.status === "ok"', source)
        self.assertIn('data.health.last_run_utc === data.meta.generated_at', source)
        self.assertIn('if (failures.length === 0 && coherentSnapshot(candidate))', source)

    def test_incoherent_download_does_not_replace_valid_cached_snapshot(self):
        source = (Path(__file__).resolve().parents[1] / "assets/js/core.js").read_text()
        self.assertIn('if (!coherentSnapshot(state.data))', source)
        self.assertIn('if (coherentSnapshot(cached)) state.data = cached;', source)
        self.assertIn('state.offline = failures.length > 0;', source)



class SettlementScoreTypeSafetyTests(unittest.TestCase):
    def setUp(self):
        from omega.settlement import build_result_index, resolve_result
        self.build_result_index = build_result_index
        self.resolve_result = resolve_result

    def row(self, hg, ag, match_date="2026-12-20"):
        return {
            "comp": "E0", "date": match_date, "home": "Home FC",
            "away": "Away FC", "hg": hg, "ag": ag,
            "_result_verification": "independently_verified",
        }

    def entry(self):
        return {
            "comp": "E0", "date_eat": "2026-12-20",
            "home": "Home FC", "away": "Away FC",
        }

    def test_later_result_outside_window_is_review_not_automatic_settlement(self):
        row = self.row(2, 1, "2026-12-25")
        index = self.build_result_index([row])
        resolver = TeamResolver([row])
        outcome = self.resolve_result(
            self.entry(), index, resolver,
            max_date_days=2, today_eat=date.fromisoformat("2026-12-30"),
        )
        self.assertEqual(outcome["status"], "ambiguous")
        self.assertEqual(outcome["reason"], "possible_reschedule_outside_window")
        self.assertEqual(outcome["candidate_dates"], ["2026-12-25"])

    def test_result_inside_window_still_settles_normally(self):
        row = self.row(2, 1, "2026-12-21")
        index = self.build_result_index([row])
        resolver = TeamResolver([row])
        outcome = self.resolve_result(
            self.entry(), index, resolver,
            max_date_days=2, today_eat=date.fromisoformat("2026-12-30"),
        )
        self.assertEqual(outcome["status"], "settled")
        self.assertEqual(outcome["score"], [2, 1])

    def test_exact_provider_event_id_settles_verified_result_outside_date_window(self):
        row = self.row(2, 1, "2026-12-25") | {
            "_provider_event_ids": {"openligadb": "match-777"},
        }
        entry = self.entry() | {
            "source_evidence": [{
                "source": "openligadb", "provider": "openligadb",
                "provider_event_id": "match-777",
            }],
        }
        index = self.build_result_index([row])
        outcome = self.resolve_result(
            entry, index, TeamResolver([row]),
            max_date_days=2, today_eat=date.fromisoformat("2026-12-30"),
        )
        self.assertEqual(outcome["status"], "settled")
        self.assertEqual(outcome["score"], [2, 1])
        self.assertEqual(outcome["identity_match"], "provider_event_id")
        self.assertEqual(outcome["identity_provider"], "openligadb")

    def test_conflicting_forecast_event_ids_from_one_provider_are_ambiguous(self):
        row = self.row(2, 1, "2026-12-25") | {
            "_provider_event_ids": {"openligadb": "match-777"},
        }
        entry = self.entry() | {
            "source_evidence": [
                {"provider": "openligadb", "provider_event_id": "match-777"},
                {"provider": "openligadb", "provider_event_id": "match-888"},
            ],
        }
        outcome = self.resolve_result(
            entry, self.build_result_index([row]), TeamResolver([row]),
            max_date_days=2, today_eat=date.fromisoformat("2026-12-30"),
        )
        self.assertEqual(outcome["status"], "ambiguous")
        self.assertEqual(
            outcome["reason"], "forecast_provider_event_identity_conflict"
        )

    def test_event_id_from_different_provider_does_not_bypass_date_window(self):
        row = self.row(2, 1, "2026-12-25") | {
            "_provider_event_ids": {"openligadb": "match-777"},
        }
        entry = self.entry() | {
            "source_evidence": [{
                "source": "thesportsdb", "provider": "thesportsdb",
                "provider_event_id": "match-777",
            }],
        }
        outcome = self.resolve_result(
            entry, self.build_result_index([row]), TeamResolver([row]),
            max_date_days=2, today_eat=date.fromisoformat("2026-12-30"),
        )
        self.assertEqual(outcome["status"], "ambiguous")
        self.assertEqual(outcome["reason"], "possible_reschedule_outside_window")

    def test_duplicate_provider_event_id_results_are_ambiguous(self):
        first = self.row(2, 1, "2026-12-25") | {
            "_provider_event_ids": {"openligadb": "match-777"},
        }
        second = self.row(1, 0, "2026-12-26") | {
            "_provider_event_ids": {"openligadb": "match-777"},
        }
        entry = self.entry() | {
            "source_evidence": [{
                "source": "openligadb", "provider": "openligadb",
                "provider_event_id": "match-777",
            }],
        }
        outcome = self.resolve_result(
            entry, self.build_result_index([first, second]),
            TeamResolver([first, second]), max_date_days=2,
            today_eat=date.fromisoformat("2026-12-30"),
        )
        self.assertEqual(outcome["status"], "ambiguous")
        self.assertEqual(outcome["reason"], "provider_event_id_not_unique")

    def test_future_result_is_not_a_reschedule_candidate(self):
        row = self.row(2, 1, "2026-12-31")
        index = self.build_result_index([row])
        resolver = TeamResolver([row])
        outcome = self.resolve_result(
            self.entry(), index, resolver,
            max_date_days=2, today_eat=date.fromisoformat("2026-12-30"),
        )
        self.assertEqual(outcome["status"], "not_found")
        self.assertEqual(outcome["reason"], "no_matching_result")

    def test_possible_reschedule_is_not_auto_voided_after_expiry(self):
        row = self.row(2, 1, "2026-12-25")
        index = self.build_result_index([row])
        resolver = TeamResolver([row])
        entry = self.entry() | {
            "id": "E0-home-away-2026-12-20",
            "status": "pending",
            "selection_eligible": True,
            "kickoff_utc": "2026-12-20T15:00:00Z",
            "top_pick": {"pick": "1"},
            "safest": {"pick": "1X"},
            "p1x2": [0.5, 0.3, 0.2],
        }
        live = [entry]
        settle_ledger(
            live, index, resolver,
            today_eat=date.fromisoformat("2027-01-10"),
            now=datetime.fromisoformat("2027-01-10T12:00:00+00:00"),
        )
        self.assertEqual(entry["status"], "pending")
        self.assertEqual(
            entry["settlement_audit"]["reason"],
            "possible_reschedule_outside_window",
        )
        self.assertEqual(
            entry["settlement_audit"]["candidate_dates"],
            ["2026-12-25"],
        )

    def test_rejects_fractional_scores_instead_of_truncating(self):
        self.assertEqual(self.build_result_index([self.row(1.5, 0)]), {})

    def test_rejects_boolean_scores(self):
        self.assertEqual(self.build_result_index([self.row(True, 0)]), {})

    def test_rejects_negative_and_non_decimal_score_strings(self):
        rows = [self.row(-1, 0), self.row("1.0", 0), self.row("+1", 0), self.row(" 1", 0)]
        self.assertEqual(self.build_result_index(rows), {})

    def test_accepts_nonnegative_integer_and_canonical_digit_string_scores(self):
        rows = [self.row(2, 1), self.row("0", "3")]
        index = self.build_result_index(rows)
        self.assertEqual(len(index["E0"]), 2)


class HistoricalCountPresentationTests(unittest.TestCase):
    def test_homepage_and_performance_use_the_same_eligible_history_count(self):
        root = Path(__file__).resolve().parents[1]
        home = (root / "assets/js/home.js").read_text()
        performance = (root / "assets/js/performance.js").read_text()
        self.assertIn("const c = meta.counts;", home)
        self.assertIn('O.int(c.historical_matches)', home)
        self.assertIn("const c = perf.counts || meta.counts || {};", performance)
        self.assertIn("a: O.int(c.historical_matches)", performance)
        self.assertIn("d: O.int(c.historical_records_total)", performance)
        self.assertIn("e: O.int(c.historical_excluded_from_model)", performance)

    def test_methodology_has_matching_english_and_french_count_placeholders(self):
        source = (Path(__file__).resolve().parents[1] / "assets/js/i18n.js").read_text()
        start = source.index("methods:")
        end = source.index("disclaimer_title:", start)
        methods = source[start:end]
        for placeholder in ("{a}", "{b}", "{c}", "{d}", "{e}"):
            self.assertIn(placeholder, methods)
        self.assertIn("eligible historical matches", methods)
        self.assertIn("matchs historiques admissibles", methods)
        self.assertIn("raw records", methods)
        self.assertIn("enregistrements bruts", methods)


class PredictionCenterTimeWindowTests(unittest.TestCase):
    def test_upcoming_time_filter_excludes_past_and_invalid_kickoffs(self):
        source = (Path(__file__).resolve().parents[1] / "assets/js/prediction.js").read_text()
        self.assertIn("const delta = new Date(f.kickoff_utc).getTime() - now;", source)
        self.assertIn("return Number.isFinite(delta) && delta >= 0 && delta <= hrs * 36e5;", source)

    def test_elapsed_kickoff_is_not_misreported_as_live_without_status(self):
        source = (Path(__file__).resolve().parents[1] / "assets/js/prediction.js").read_text()
        self.assertIn('const status = String(f.status || "").trim().toLowerCase();', source)
        self.assertIn('const live = status === "live" || status === "in_progress";', source)
        self.assertNotIn("mins <= 0 && mins >= -115", source)


class HistoricalShotConsistencyTests(unittest.TestCase):
    def test_on_target_shots_cannot_exceed_total_shots(self):
        payload = (
            "Date,HomeTeam,AwayTeam,FTHG,FTAG,HS,AS,HST,AST\n"
            "01/08/2026,Home FC,Away FC,1,0,8,11,9,4\n"
        )
        rows = _parse_fd_season(payload, "E0")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["hs"], rows[0]["hst"]), (None, None))
        self.assertEqual((rows[0]["as"], rows[0]["ast"]), (11, 4))
        self.assertEqual((rows[0]["hg"], rows[0]["ag"]), (1, 0))

    def test_valid_shot_pairs_are_preserved(self):
        payload = (
            "Date,HomeTeam,AwayTeam,FTHG,FTAG,HS,AS,HST,AST\n"
            "01/08/2026,Home FC,Away FC,2,1,14,9,6,3\n"
        )
        rows = _parse_fd_season(payload, "E0")
        self.assertEqual((rows[0]["hs"], rows[0]["hst"]), (14, 6))
        self.assertEqual((rows[0]["as"], rows[0]["ast"]), (9, 3))

    def test_missing_total_shots_does_not_invalidate_available_on_target_count(self):
        payload = (
            "Date,HomeTeam,AwayTeam,FTHG,FTAG,HS,AS,HST,AST\n"
            "01/08/2026,Home FC,Away FC,0,0,,7,2,1\n"
        )
        rows = _parse_fd_season(payload, "E0")
        self.assertIsNone(rows[0]["hs"])
        self.assertEqual(rows[0]["hst"], 2)
        self.assertEqual((rows[0]["as"], rows[0]["ast"]), (7, 1))


class FixtureDecimalOddsBoundaryTests(unittest.TestCase):
    def test_decimal_odds_at_or_below_one_are_unavailable(self):
        self.assertIsNone(_num({"price": "1.00"}, ["price"]))
        self.assertIsNone(_num({"price": "0.99"}, ["price"]))

    def test_decimal_odds_strictly_above_one_are_retained(self):
        self.assertEqual(_num({"price": "1.01"}, ["price"]), 1.01)
        self.assertEqual(_num({"price": "2.50"}, ["price"]), 2.5)

    def test_non_finite_or_malformed_prices_are_unavailable(self):
        for value in ("nan", "inf", "-inf", "not-a-price", ""):
            with self.subTest(value=value):
                self.assertIsNone(_num({"price": value}, ["price"]))

    def test_invalid_first_candidate_does_not_hide_valid_fallback(self):
        self.assertEqual(_num({"first": "1.00", "second": "2.10"}, ["first", "second"]), 2.1)



class FixtureIdentityKeyTests(unittest.TestCase):
    def test_same_teams_in_same_competition_on_different_dates_are_distinct(self):
        first = fixture_identity_key("E0", "2026-12-26", "Arsenal", "Chelsea")
        second = fixture_identity_key("E0", "2027-01-02", "Arsenal", "Chelsea")
        self.assertNotEqual(first, second)

    def test_same_fixture_observations_with_same_date_share_identity(self):
        first = fixture_identity_key("E0", "2026-12-26", "Arsenal", "Chelsea")
        second = fixture_identity_key("E0", "2026-12-26", "Arsenal", "Chelsea")
        self.assertEqual(first, second)

    def test_competition_and_home_away_orientation_are_identity_dimensions(self):
        baseline = fixture_identity_key("E0", "2026-12-26", "Arsenal", "Chelsea")
        self.assertNotEqual(baseline, fixture_identity_key("FA_CUP", "2026-12-26", "Arsenal", "Chelsea"))
        self.assertNotEqual(baseline, fixture_identity_key("E0", "2026-12-26", "Chelsea", "Arsenal"))



class PredictionSnapshotSchemaContractTests(unittest.TestCase):
    def test_writer_validates_prediction_contract_before_any_persistent_write(self):
        source = (Path(__file__).resolve().parents[1] / "scripts/omega/update.py").read_text()
        validation = source.index("validate_predictions_payload_contract(predictions_payload)")
        ledger_write = source.index("write_json(ledger_path")
        first_output_write = source.index('sizes["settlement_audit"] = write_json')
        self.assertLess(validation, ledger_write)
        self.assertLess(validation, first_output_write)

    def valid_payload(self):
        return {
            "schema_version": 2,
            "generated_at": "2026-12-29T17:00:00Z",
            "today_eat": "2026-12-29",
            "dates": ["2026-12-29"],
            "fixtures": [{
                "id": "E0-home-away-2026-12-29",
                "verified": True,
                "identity_status": "resolved",
                "selection_eligible": True,
                "source_conflicts": [],
            }],
        }

    def test_current_schema_accepts_complete_fixture_contract(self):
        validate_predictions_payload_contract(self.valid_payload())

    def test_missing_eligibility_field_is_rejected(self):
        payload = self.valid_payload()
        del payload["fixtures"][0]["selection_eligible"]
        with self.assertRaisesRegex(ValueError, "selection_eligible"):
            validate_predictions_payload_contract(payload)

    def test_non_boolean_eligibility_is_rejected(self):
        payload = self.valid_payload()
        payload["fixtures"][0]["selection_eligible"] = None
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            validate_predictions_payload_contract(payload)

    def test_invalid_identity_status_is_rejected(self):
        payload = self.valid_payload()
        payload["fixtures"][0]["identity_status"] = "unknown"
        with self.assertRaisesRegex(ValueError, "invalid identity_status"):
            validate_predictions_payload_contract(payload)

    def test_source_conflicts_must_remain_a_list(self):
        payload = self.valid_payload()
        payload["fixtures"][0]["source_conflicts"] = None
        with self.assertRaisesRegex(ValueError, "source_conflicts must be a list"):
            validate_predictions_payload_contract(payload)

    def test_unversioned_legacy_payload_is_not_mistaken_for_current_schema(self):
        payload = self.valid_payload()
        payload.pop("schema_version")
        with self.assertRaisesRegex(ValueError, "unsupported schema_version"):
            validate_predictions_payload_contract(payload)


class ReversedResultOrientationReconciliationTests(unittest.TestCase):
    def test_reversed_secondary_event_does_not_verify_primary_score(self):
        primary = [{
            "comp": "E0", "date": "2026-12-22",
            "home": "Arsenal", "away": "Chelsea",
            "hg": 2, "ag": 0,
            "_result_source": "football-data",
            "_result_verification": "single_source",
            "_provider_event_ids": {"openligadb": "event-42"},
        }]
        secondary = [{
            "comp": "E0", "date": "2026-12-22",
            "home": "Chelsea", "away": "Arsenal",
            "hg": 0, "ag": 2,
            "_result_source": "openligadb",
            "_provider_event_ids": {"openligadb": "event-42"},
        }]
        result = reconcile_result_records(primary, secondary)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["_result_verification"], "single_source")
        self.assertEqual(result[0]["_provider_event_ids"], {"openligadb": "event-42"})
