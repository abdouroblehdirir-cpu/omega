"""Regression tests for chronological walk-forward model updates."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import numpy as np
from omega.engine import _update_daily_model_losses


class DailyModelLossUpdateTests(unittest.TestCase):
    def setUp(self):
        self.initial = np.array([0.95, 1.05, 1.15], dtype=float)
        self.records = [
            {"hg": 2, "ag": 0, "mp": [
                [0.70, 0.20, 0.10], [0.55, 0.25, 0.20], [0.40, 0.35, 0.25],
            ]},
            {"hg": 0, "ag": 1, "mp": [
                [0.60, 0.25, 0.15], [0.30, 0.30, 0.40], [0.20, 0.25, 0.55],
            ]},
            {"hg": 1, "ag": 1, "mp": [
                [0.25, 0.50, 0.25], [0.30, 0.40, 0.30], [0.35, 0.35, 0.30],
            ]},
        ]

    def test_same_day_row_order_does_not_change_next_day_losses(self):
        forward = _update_daily_model_losses(self.initial, self.records)
        reverse = _update_daily_model_losses(self.initial, list(reversed(self.records)))
        np.testing.assert_allclose(forward, reverse, rtol=0, atol=1e-14)

    def test_empty_day_leaves_losses_unchanged(self):
        updated = _update_daily_model_losses(self.initial, [])
        np.testing.assert_array_equal(updated, self.initial)
        self.assertIsNot(updated, self.initial)

    def test_daily_decay_matches_number_of_fixtures(self):
        updated = _update_daily_model_losses(self.initial, self.records)
        losses = []
        for rec in self.records:
            outcome = 0 if rec["hg"] > rec["ag"] else (1 if rec["hg"] == rec["ag"] else 2)
            losses.append([-np.log(max(model[outcome], 1e-9)) for model in rec["mp"]])
        expected_mean = np.mean(losses, axis=0)
        decay = 0.997 ** len(self.records)
        expected = decay * self.initial + (1 - decay) * expected_mean
        np.testing.assert_allclose(updated, expected, rtol=0, atol=1e-14)


if __name__ == "__main__":
    unittest.main()
