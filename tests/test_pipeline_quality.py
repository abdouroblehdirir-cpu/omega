"""Regression tests for OMEGA source and pipeline quality classification."""
from __future__ import annotations

import unittest

from omega.update import competition_engine_eligibility, feed_audit_fields, pipeline_quality, source_audit_fields



class CompetitionCoverageAuditTests(unittest.TestCase):
    def test_metadata_only_competitions_are_reported_with_zero_history(self):
        eligible, audit = competition_engine_eligibility(
            {"league-a": [{"id": 1}]},
            {"league-a": {"group": "main"}, "league-b": {"group": "extra"}},
            minimum=1,
        )
        self.assertEqual(eligible, {"league-a"})
        self.assertEqual(audit["competitions_in_metadata"], 2)
        self.assertEqual(audit["competitions_with_eligible_history"], 1)
        self.assertEqual(audit["competitions_with_zero_eligible_history"], 1)
        self.assertEqual(audit["competitions_excluded"], 1)
        self.assertEqual(audit["excluded"], [{
            "competition": "league-b",
            "eligible_matches": 0,
            "reasons": ["below_minimum_history"],
        }])


    def test_threshold_sensitivity_rebuilds_each_cohort_and_reports_metrics(self):
        from unittest.mock import patch
        from omega import update

        calls = []
        class FakeEngine:
            def __init__(self, comp, rows):
                calls.append(("engine", comp, len(rows)))
        def fake_walkforward(engines, starts, log):
            calls.append(("walkforward", tuple(sorted(engines)), tuple(sorted(starts))))
            return ([{"d": "2026-01-01", "c": "league-a", "hg": 1, "ag": 0, "p": [0.7, 0.2, 0.1], "base": [0.4, 0.3, 0.3]}], None, None, None)
        def fake_aggregate(records, comps):
            return {"n": 10, "logloss": 8.0, "brier": 4.0,
                    "base_ll": 9.0, "base_brier": 5.0}

        by_comp = {"league-a": [{}] * 120, "league-b": [{}] * 90}
        comps = {"league-a": {"group": "main"}, "league-b": {"group": "extra"}}
        starts = {"league-a": 100, "league-b": 200}
        with (
            patch.object(update.E, "CompEngine", FakeEngine),
            patch.object(update.E, "run_walkforward", side_effect=fake_walkforward),
            patch.object(update.E, "aggregate", side_effect=fake_aggregate),
        ):
            result = update.competition_threshold_sensitivity(
                by_comp, comps, starts, thresholds=(90, 120)
            )
        self.assertEqual([item["minimum_history_matches"] for item in result["thresholds"]], [90, 120])
        self.assertEqual([item["competitions_modelled"] for item in result["thresholds"]], [2, 1])
        self.assertEqual([item["logloss"] for item in result["thresholds"]], [0.8, 0.8])
        self.assertEqual(sum(1 for call in calls if call[0] == "walkforward"), 3)
        self.assertEqual(result["method"], "independent_fresh_engine_walkforward_per_threshold")
        self.assertEqual(result["matched_cohort_competitions"], ["league-a"])
        self.assertEqual(result["matched_cohort"]["competitions_modelled"], 1)
        self.assertEqual(result["matched_cohort"]["logloss"], 0.8)

    def test_threshold_sensitivity_requires_start_for_every_selected_competition(self):
        from omega.update import competition_threshold_sensitivity
        by_comp = {"league-a": [{}] * 120}
        comps = {"league-a": {"group": "main"}}
        with self.assertRaisesRegex(ValueError, "missing forecast start ordinals"):
            competition_threshold_sensitivity(by_comp, comps, {}, thresholds=(120,))

    def test_threshold_sensitivity_rejects_nonpositive_thresholds(self):
        from omega.update import competition_threshold_sensitivity
        with self.assertRaises(ValueError):
            competition_threshold_sensitivity({}, {}, {}, thresholds=(0, 120))

    def test_history_volume_buckets_and_group_coverage_are_reported(self):
        eligible, audit = competition_engine_eligibility(
            {
                "main-120": [{}] * 120,
                "main-90": [{}] * 90,
                "extra-30": [{}] * 30,
                "extra-zero": [],
            },
            {
                "main-120": {"group": "main"},
                "main-90": {"group": "main"},
                "extra-30": {"group": "extra"},
                "extra-zero": {"group": "extra"},
            },
        )
        self.assertEqual(eligible, {"main-120"})
        self.assertEqual(audit["history_count_buckets"], {
            "zero": 1, "1_29": 0, "30_59": 1,
            "60_89": 0, "90_119": 1, "120_plus": 1,
        })
        self.assertEqual(audit["coverage_by_group"], {
            "main": {"competitions": 2, "modelled": 1, "excluded": 1},
            "extra": {"competitions": 2, "modelled": 0, "excluded": 2},
        })

    def test_history_without_metadata_remains_explicitly_excluded(self):
        eligible, audit = competition_engine_eligibility(
            {"unknown-league": [{"id": 1}, {"id": 2}]},
            {},
            minimum=1,
        )
        self.assertEqual(eligible, set())
        self.assertEqual(audit["excluded"], [{
            "competition": "unknown-league",
            "eligible_matches": 2,
            "reasons": ["competition_metadata_missing"],
        }])

class FeedAuditFieldsTests(unittest.TestCase):
    def test_no_attempted_requests_are_unavailable(self):
        result = feed_audit_fields({
            "attempted": 0, "succeeded": 0, "failed": 0,
            "records_seen": 0, "fixtures_emitted": 0,
        })
        self.assertEqual(result["feed_status"], "unavailable")
        self.assertEqual(result["feeds_attempted"], 0)

    def test_mixed_success_and_failure_is_partial(self):
        result = feed_audit_fields({
            "attempted": 3, "succeeded": 2, "failed": 1,
            "records_seen": 12, "fixtures_emitted": 8,
        })
        self.assertEqual(result["feed_status"], "partial")
        self.assertEqual(result["feeds_succeeded"], 2)
        self.assertEqual(result["feeds_failed"], 1)
        self.assertEqual(result["records_seen"], 12)
        self.assertEqual(result["fixtures_emitted"], 8)

    def test_all_successful_requests_are_complete(self):
        result = feed_audit_fields({
            "attempted": 2, "succeeded": 2, "failed": 0,
            "records_seen": 5, "fixtures_emitted": 4,
        })
        self.assertEqual(result["feed_status"], "complete")


class SourceFreshnessAuditTests(unittest.TestCase):
    def test_network_success_does_not_claim_upstream_freshness(self):
        result = source_audit_fields()
        self.assertEqual(result["freshness"], "unknown")
        self.assertEqual(result["freshness_basis"], "network_request")
        self.assertTrue(result["checked_at"].endswith("Z"))

    def test_cache_policy_does_not_claim_upstream_freshness(self):
        result = source_audit_fields(cache_max_age_hours=12)
        self.assertEqual(result["freshness"], "unknown")
        self.assertEqual(result["freshness_basis"], "cache_policy")
        self.assertEqual(result["max_cache_age_hours"], 12)

    def test_failed_request_is_unavailable(self):
        result = source_audit_fields(available=False)
        self.assertEqual(result["freshness"], "unavailable")
        self.assertEqual(result["freshness_basis"], "request_failed")


class PipelineQualityTests(unittest.TestCase):
    def test_complete_feeds_and_passing_gate_are_healthy(self):
        result = pipeline_quality(
            {"ok": 4, "total": 4, "errors": []},
            {"football-data": {"ok": True, "feed_status": "complete"}},
            True,
        )
        self.assertEqual(result, {"pipeline_status": "healthy", "pipeline_issues": []})

    def test_partial_fixture_feed_degrades_pipeline(self):
        result = pipeline_quality(
            {"ok": 4, "total": 4, "errors": []},
            {"openfootball": {"ok": True, "feed_status": "partial"}},
            True,
        )
        self.assertEqual(result["pipeline_status"], "degraded")
        self.assertIn("fixture_source:openfootball", result["pipeline_issues"])

    def test_failed_history_and_model_gate_are_both_reported(self):
        result = pipeline_quality(
            {"ok": 2, "total": 3, "errors": ["feed unavailable"]},
            {"football-data": {"ok": True, "feed_status": "complete"}},
            False,
        )
        self.assertEqual(result["pipeline_status"], "degraded")
        self.assertEqual(
            result["pipeline_issues"],
            ["historical_feed_errors", "historical_feeds_incomplete",
             "model_or_fixture_gate_failed"],
        )

    def test_unavailable_fixture_source_is_reported(self):
        result = pipeline_quality(
            {"ok": 1, "total": 1, "errors": []},
            {"thesportsdb": {"ok": False, "feed_status": "unavailable"}},
            True,
        )
        self.assertEqual(result["pipeline_status"], "degraded")
        self.assertEqual(result["pipeline_issues"], ["fixture_source:thesportsdb"])


if __name__ == "__main__":
    unittest.main()

class DeploymentWorkflowSafetyTests(unittest.TestCase):
    def test_pages_deployment_is_restricted_to_main(self):
        from pathlib import Path

        workflow = Path(".github/workflows/omega.yml").read_text(encoding="utf-8")
        update_job = workflow.split("\n  update:\n", 1)[1].split("\n  deploy:\n", 1)[0]
        deploy_job = workflow.split("\n  deploy:\n", 1)[1]
        main_guard = "if: github.ref == 'refs/heads/main'"
        self.assertIn(main_guard, update_job)
        self.assertIn(main_guard, deploy_job)

