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
