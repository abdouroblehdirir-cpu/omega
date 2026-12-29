import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from omega import config as C
from omega import update as U
from omega.threshold_experiment import load_bundle, run_experiment


class OfflineThresholdExperimentTests(unittest.TestCase):
    def _bundle(self, **overrides):
        value = {
            "schema_version": 1,
            "dataset_kind": "omega_reconciled_history_export_v1",
            "history_reconciled": True,
            "matches": [
                {"comp": "L1", "date": "2025-08-01", "home": "A", "away": "B",
                 "hg": 1, "ag": 0, "_result_verification": "single_source"},
                {"comp": "L1", "date": "2025-08-08", "home": "B", "away": "A",
                 "hg": 0, "ag": 0, "_result_verification": "conflict"},
                {"comp": "L1", "date": "2025-08-15", "home": "A", "away": "B",
                 "hg": 2, "ag": 1, "_result_verification": "independently_verified"},
            ],
            "competitions": {"L1": {"group": "main"}},
        }
        value.update(overrides)
        return value

    def test_load_bundle_requires_reconciled_export_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            path.write_text(json.dumps(self._bundle()), encoding="utf-8")
            bundle, digest = load_bundle(path)
            self.assertEqual(bundle["schema_version"], 1)
            self.assertEqual(len(digest), 64)
            path.write_text(json.dumps(self._bundle(history_reconciled=False)), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "history_reconciled"):
                load_bundle(path)

    def test_run_experiment_filters_ineligible_rows_and_is_offline(self):
        bundle = self._bundle()
        with patch.object(U, "competition_threshold_sensitivity", return_value={"thresholds": []}) as run:
            report = run_experiment(bundle, "a" * 64, (1, 2))
        self.assertEqual(report["input"]["records_total"], 3)
        self.assertEqual(report["input"]["records_model_eligible"], 2)
        self.assertEqual(report["input"]["verification_status_counts"]["conflict"], 1)
        self.assertEqual(report["evaluation_policy"]["start_main"], C.BACKTEST_START_MAIN)
        self.assertFalse(report["evaluation_policy"]["live_refresh_called"])
        self.assertFalse(report["evaluation_policy"]["public_data_written"])
        self.assertFalse(report["evaluation_policy"]["deployment_triggered"])
        by_comp, comps, starts = run.call_args.args[:3]
        self.assertEqual(len(by_comp["L1"]), 2)
        self.assertEqual(comps, bundle["competitions"])
        self.assertEqual(starts["L1"], U.E.day_ord(C.BACKTEST_START_MAIN))

    def test_cluster_bootstrap_is_deterministic_and_preserves_paired_metrics(self):
        records = [
            {"d": "2026-01-" + str(day).zfill(2), "hg": 1 if day % 2 else 0,
             "ag": 0 if day % 2 else 1,
             "p": [0.7, 0.2, 0.1] if day % 2 else [0.2, 0.2, 0.6],
             "base": [0.4, 0.3, 0.3] if day % 2 else [0.3, 0.3, 0.4]}
            for day in range(1, 21)
        ]
        first = U.walkforward_cluster_bootstrap(records, samples=200, seed=17)
        second = U.walkforward_cluster_bootstrap(records, samples=200, seed=17)
        self.assertEqual(first, second)
        self.assertEqual(first["date_clusters"], 20)
        self.assertEqual(first["minimum_date_clusters"], 20)
        self.assertEqual(first["walkforward_matches"], 20)
        self.assertIn("paired_logloss_delta_model_minus_baseline", first["intervals"])
        self.assertIn("paired_brier_delta_model_minus_baseline", first["intervals"])

    def test_moving_block_bootstrap_is_deterministic_and_reports_block_method(self):
        records = [
            {"d": "2026-03-" + str(day).zfill(2), "hg": 1 if day % 2 else 0,
             "ag": 0 if day % 2 else 1,
             "p": [0.7, 0.2, 0.1] if day % 2 else [0.2, 0.2, 0.6],
             "base": [0.4, 0.3, 0.3] if day % 2 else [0.3, 0.3, 0.4]}
            for day in range(1, 21)
        ]
        first = U.walkforward_moving_block_bootstrap(records, samples=200, seed=23, block_length=3)
        second = U.walkforward_moving_block_bootstrap(records, samples=200, seed=23, block_length=3)
        self.assertEqual(first, second)
        self.assertEqual(first["date_clusters"], 20)
        self.assertEqual(first["block_length_observed_match_dates"], 3)
        self.assertIn("paired_logloss_delta_model_minus_baseline", first["intervals"])
        self.assertIn("overlapping circular blocks", first["interpretation"])

    def test_moving_block_bootstrap_rejects_invalid_block_lengths(self):
        records = [
            {"d": "2026-03-" + str(day).zfill(2), "hg": 1, "ag": 0,
             "p": [0.7, 0.2, 0.1], "base": [0.4, 0.3, 0.3]}
            for day in range(1, 21)
        ]
        for block_length in (True, 1, 21, 2.5):
            with self.subTest(block_length=block_length):
                with self.assertRaises(ValueError):
                    U.walkforward_moving_block_bootstrap(records, samples=100,
                                                          block_length=block_length)

    def test_moving_block_bootstrap_suppresses_small_cluster_intervals(self):
        records = [
            {"d": "2026-03-" + str(day).zfill(2), "hg": 1, "ag": 0,
             "p": [0.7, 0.2, 0.1], "base": [0.4, 0.3, 0.3]}
            for day in range(1, 20)
        ]
        result = U.walkforward_moving_block_bootstrap(records, samples=100, block_length=3)
        self.assertEqual(result["date_clusters"], 19)
        self.assertIsNone(result["intervals"])
        self.assertEqual(result["reason"], "insufficient_match_date_clusters")


    def test_competition_season_bootstrap_is_deterministic_and_stratified(self):
        records = []
        for comp in ("L1", "L2"):
            for day in range(1, 21):
                records.append({
                    "c": comp, "d": "2026-03-" + str(day).zfill(2),
                    "hg": 1 if day % 2 else 0, "ag": 0 if day % 2 else 1,
                    "p": [0.7, 0.2, 0.1] if day % 2 else [0.2, 0.2, 0.6],
                    "base": [0.4, 0.3, 0.3] if day % 2 else [0.3, 0.3, 0.4],
                })
        first = U.walkforward_competition_season_block_bootstrap(
            records, samples=200, seed=31, block_length=3)
        second = U.walkforward_competition_season_block_bootstrap(
            records, samples=200, seed=31, block_length=3)
        self.assertEqual(first, second)
        self.assertEqual(first["stratum_count"], 2)
        self.assertEqual(first["date_clusters"], 20)
        self.assertEqual(first["competition_season_date_clusters"], 40)
        self.assertEqual(
            {(row["competition"], row["season"]) for row in first["strata"]},
            {("L1", "2025/26"), ("L2", "2025/26")},
        )
        self.assertIn("paired_logloss_delta_model_minus_baseline", first["intervals"])
        self.assertIn("observed competition-season strata", first["conditioning"])
        self.assertEqual(first["stratum_weighting"], "fixed_observed_match_count_share")

    def test_competition_season_bootstrap_suppresses_underpowered_strata(self):
        records = []
        for day in range(1, 21):
            records.append({
                "c": "L1", "d": "2026-03-" + str(day).zfill(2),
                "hg": 1, "ag": 0, "p": [0.7, 0.2, 0.1],
                "base": [0.4, 0.3, 0.3],
            })
        records.append({
            "c": "L2", "d": "2026-03-01", "hg": 1, "ag": 0,
            "p": [0.7, 0.2, 0.1], "base": [0.4, 0.3, 0.3],
        })
        result = U.walkforward_competition_season_block_bootstrap(
            records, samples=100, block_length=3)
        self.assertIsNone(result["intervals"])
        self.assertEqual(
            result["reason"], "insufficient_dates_in_competition_season_stratum")
        self.assertEqual(result["minimum_stratum_date_clusters"], 20)
        self.assertEqual(result["underpowered_strata"], [
            {"competition": "L1", "season": "2025/26", "date_clusters": 20},
            {"competition": "L2", "season": "2025/26", "date_clusters": 1},
        ])

    def test_competition_season_bootstrap_requires_competition_identity(self):
        record = {
            "d": "2026-03-01", "hg": 1, "ag": 0,
            "p": [0.7, 0.2, 0.1], "base": [0.4, 0.3, 0.3],
        }
        with self.assertRaisesRegex(ValueError, "competition key"):
            U.walkforward_competition_season_block_bootstrap([record], samples=100)


    def test_cluster_bootstrap_does_not_report_interval_for_one_date(self):
        records = [{
            "d": "2026-01-01", "hg": 1, "ag": 0,
            "p": [0.7, 0.2, 0.1], "base": [0.4, 0.3, 0.3],
        }]
        result = U.walkforward_cluster_bootstrap(records, samples=200, seed=17)
        self.assertEqual(result["date_clusters"], 1)
        self.assertIsNone(result["intervals"])
        self.assertEqual(result["reason"], "insufficient_match_date_clusters")
        self.assertEqual(result["minimum_date_clusters"], 20)

    def test_cluster_bootstrap_with_fewer_than_twenty_dates_has_no_interval(self):
        records = [
            {"d": "2026-02-" + str(day).zfill(2), "hg": 1, "ag": 0,
             "p": [0.7, 0.2, 0.1], "base": [0.4, 0.3, 0.3]}
            for day in range(1, 20)
        ]
        result = U.walkforward_cluster_bootstrap(records, samples=200, seed=17)
        self.assertEqual(result["date_clusters"], 19)
        self.assertIsNone(result["intervals"])
        self.assertEqual(result["minimum_date_clusters"], 20)

    def test_cluster_bootstrap_rejects_non_object_rows_and_noncanonical_dates(self):
        for records in ([None], [{"d": "2026-2-01"}], [{"d": "2026-02-30"}]):
            with self.subTest(records=records):
                with self.assertRaises(ValueError):
                    U.walkforward_cluster_bootstrap(records, samples=100)

    def test_cluster_bootstrap_rejects_fractional_boolean_and_string_scores(self):
        for hg in (1.5, True, "1", 10 ** 400):
            with self.subTest(home_goals=hg):
                with self.assertRaisesRegex(ValueError, "invalid walk-forward record"):
                    U.walkforward_cluster_bootstrap([{
                        "d": "2026-01-01", "hg": hg, "ag": 0,
                        "p": [0.7, 0.2, 0.1], "base": [0.4, 0.3, 0.3],
                    }], samples=100)

    def test_cluster_bootstrap_rejects_invalid_records(self):
        with self.assertRaisesRegex(ValueError, "valid date key"):
            U.walkforward_cluster_bootstrap([{"hg": 1, "ag": 0}], samples=100)
        with self.assertRaisesRegex(ValueError, "normalized"):
            U.walkforward_cluster_bootstrap([
                {"d": "2026-01-01", "hg": 1, "ag": 0,
                 "p": [0.8, 0.2, 0.2], "base": [0.4, 0.3, 0.3]}
            ], samples=100)

    def test_threshold_sensitivity_labels_common_cohort_as_fixed_reference(self):
        result = U.competition_threshold_sensitivity({}, {}, {}, thresholds=(1, 2))
        self.assertEqual(result["matched_cohort_competitions"], [])
        self.assertEqual(sorted(result["matched_cohort"]["serial_dependence_sensitivity"]), ["2", "3", "5"])
        self.assertEqual(sorted(result["matched_cohort"]["competition_season_dependence_sensitivity"]), ["2", "3", "5"])
        self.assertTrue(all(value["intervals"] is None for value in result["matched_cohort"]["serial_dependence_sensitivity"].values()))
        self.assertTrue(all(value["intervals"] is None for value in result["matched_cohort"]["competition_season_dependence_sensitivity"].values()))
        self.assertIn("Fixed reference cohort", result["matched_cohort_interpretation"])
        self.assertIn("not a threshold-specific paired comparison",
                      result["matched_cohort_interpretation"])
        self.assertEqual([row["minimum_history_matches"] for row in result["thresholds"]],
                         [1, 2])
        self.assertTrue(all(row["walkforward_matches"] == 0 for row in result["thresholds"]))

    def test_threshold_sensitivity_rejects_non_integer_thresholds(self):
        for thresholds in ((True,), (60.5,), ("60",), (), (0,)):
            with self.subTest(thresholds=thresholds):
                with self.assertRaisesRegex(ValueError, "positive integer match counts"):
                    U.competition_threshold_sensitivity({}, {}, {}, thresholds=thresholds)

    def test_run_experiment_rejects_empty_or_nonpositive_thresholds(self):
        bundle = self._bundle()
        for thresholds in ((), (0,), (-1,), (True,)):
            with self.subTest(thresholds=thresholds):
                with self.assertRaisesRegex(ValueError, "positive integers"):
                    run_experiment(bundle, "c" * 64, thresholds)

    def test_run_experiment_rejects_non_object_match_rows(self):
        bundle = self._bundle(matches=[{"comp": "L1"}, None, "bad"])
        with patch.object(U, "competition_threshold_sensitivity") as run:
            with self.assertRaisesRegex(ValueError, "entries must be objects"):
                run_experiment(bundle, "e" * 64, (1,))
        run.assert_not_called()

    def test_run_experiment_rejects_malformed_competition_metadata(self):
        bundle = self._bundle(competitions={"L1": "main"})
        with patch.object(U, "competition_threshold_sensitivity") as run:
            with self.assertRaisesRegex(ValueError, "metadata must be objects"):
                run_experiment(bundle, "d" * 64, (1,))
        run.assert_not_called()

    def test_run_experiment_rejects_eligible_competition_without_group(self):
        bundle = self._bundle(competitions={"L1": {"group": "unknown"}})
        with patch.object(U, "competition_threshold_sensitivity") as run:
            with self.assertRaisesRegex(ValueError, "unsupported/missing group"):
                run_experiment(bundle, "b" * 64, (1,))
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
