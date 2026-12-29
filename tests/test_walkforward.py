"""Regression tests for chronological walk-forward model updates."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import numpy as np
from omega.engine import _update_daily_model_losses


class TeamHistoricalCoverageTests(unittest.TestCase):
    def test_team_history_counts_only_completed_matches_before_forecast_day(self):
        from datetime import date
        from omega.engine import CompEngine

        rows = [
            {"date": f"2026-12-{day:02d}", "home": "Home FC", "away": "Other FC",
             "hg": 1, "ag": 0}
            for day in range(1, 6)
        ]
        rows += [
            {"date": "2026-12-06", "home": "Away FC", "away": "Other FC",
             "hg": 0, "ag": 0}
        ]
        engine = CompEngine("TEST", rows)
        engine.advance_until(date(2026, 12, 6).toordinal())

        self.assertEqual(engine.team_history_count("Home FC", date(2026, 12, 6).toordinal()), 5)
        self.assertEqual(engine.team_history_count("Away FC", date(2026, 12, 6).toordinal()), 0)
        self.assertTrue(engine.has_minimum_team_history("Home FC", "Home FC", date(2026, 12, 6).toordinal()))
        self.assertFalse(engine.has_minimum_team_history("Home FC", "Away FC", date(2026, 12, 6).toordinal()))

    def test_newly_promoted_or_unseen_team_has_zero_history(self):
        from omega.engine import CompEngine

        rows = [
            {"date": "2026-12-01", "home": "Established FC", "away": "Other FC",
             "hg": 2, "ag": 1}
        ]
        engine = CompEngine("TEST", rows)
        engine.advance_until( date(2026, 12, 2).toordinal() )
        self.assertEqual(engine.team_history_count("Newly Promoted FC", date(2026, 12, 2).toordinal()), 0)
        self.assertFalse(engine.has_minimum_team_history("Established FC", "Newly Promoted FC", date(2026, 12, 2).toordinal()))

    def test_long_absence_excludes_old_matches_and_resets_team_ratings(self):
        from omega.engine import CompEngine

        rows = [
            {"date": f"2024-01-{day:02d}", "home": "Returning FC", "away": "Old Rival FC",
             "hg": 2, "ag": 0}
            for day in range(1, 7)
        ]
        engine = CompEngine("TEST", rows)
        engine.advance_until(date(2024, 1, 7).toordinal())
        engine.elo.r["Returning FC"] = 1825.0
        engine.elo.last["Returning FC"] = date(2024, 1, 6)
        engine.ts.mu["Returning FC"] = 1.7
        engine.ts.var["Returning FC"] = 0.12
        engine.ts.last["Returning FC"] = date(2024, 1, 6)
        engine.form.att["Returning FC"] = 1.8
        engine.form.dfn["Returning FC"] = 0.6
        for fit in (engine.pois, engine.dc, engine.bp):
            fit.theta[2 + engine.tidx["Returning FC"]] = 0.8
            fit.theta[2 + fit.n + engine.tidx["Returning FC"]] = -0.7

        forecast_day = date(2026, 12, 1).toordinal()
        self.assertEqual(engine.team_history_count("Returning FC", forecast_day), 0)
        self.assertFalse(engine.has_minimum_team_history(
            "Returning FC", "New Division Opponent", forecast_day
        ))
        self.assertNotIn("Returning FC", engine.elo.r)
        self.assertNotIn("Returning FC", engine.ts.mu)
        self.assertNotIn("Returning FC", engine.ts.var)
        self.assertNotIn("Returning FC", engine.form.att)
        self.assertNotIn("Returning FC", engine.form.dfn)
        for fit in (engine.pois, engine.dc, engine.bp):
            self.assertEqual(fit.theta[2 + engine.tidx["Returning FC"]], 0.0)
            self.assertEqual(fit.theta[2 + fit.n + engine.tidx["Returning FC"]], 0.0)

    def test_same_team_name_in_another_competition_does_not_share_history(self):
        from omega.engine import CompEngine

        league_one = CompEngine("E0", [
            {"date": "2026-12-01", "home": "Shared FC", "away": "North FC",
             "hg": 2, "ag": 0},
            {"date": "2026-12-02", "home": "Shared FC", "away": "North FC",
             "hg": 1, "ag": 0},
        ])
        league_two = CompEngine("D1", [
            {"date": "2026-12-01", "home": "Shared FC", "away": "South FC",
             "hg": 0, "ag": 3},
        ])
        league_one.advance_until(date(2026, 12, 3).toordinal())
        league_two.advance_until(date(2026, 12, 2).toordinal())

        self.assertEqual(league_one.team_history_count("Shared FC", date(2026, 12, 3).toordinal()), 2)
        self.assertEqual(league_two.team_history_count("Shared FC", date(2026, 12, 3).toordinal()), 1)
        self.assertNotIn("South FC", league_one.tidx)
        self.assertNotIn("North FC", league_two.tidx)
        self.assertIsNot(league_one.base_counts, league_two.base_counts)
        self.assertNotEqual(league_one.base_probs(), league_two.base_probs())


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



class CalibrationCoherenceTests(unittest.TestCase):
    def test_double_chance_probabilities_are_derived_from_calibrated_1x2(self):
        from omega.engine import calibrate

        raw = np.array([0.50, 0.30, 0.20, 0.65, 0.45, 0.25, 0.40,
                        0.80, 0.50, 0.70])
        fitted = {
            "T": 0.8,
            "platt": [[1.2, -0.1], [0.9, 0.05], [1.1, 0.0], [0.8, 0.1]],
        }
        p = calibrate(raw, fitted)
        self.assertAlmostEqual(p[7], p[0] + p[1], places=12)
        self.assertAlmostEqual(p[8], p[1] + p[2], places=12)
        self.assertAlmostEqual(p[9], p[0] + p[2], places=12)
        self.assertAlmostEqual(float(p[:3].sum()), 1.0, places=12)

    def test_calibration_fits_only_independent_binary_markets(self):
        from omega.engine import fit_calibration

        scores = [(2, 0), (1, 1), (0, 2), (2, 1), (1, 0), (0, 1)]
        probs = np.array([0.52, 0.27, 0.21, 0.72, 0.48, 0.26, 0.38,
                          0.79, 0.47, 0.74])
        buffer = [(probs, hg, ag) for hg, ag in scores for _ in range(50)]
        fitted = fit_calibration(buffer)
        self.assertEqual(len(fitted["platt"]), 4)


class CalibrationClassBalanceTests(unittest.TestCase):
    def test_sparse_outcome_classes_keep_identity_calibration(self):
        from omega.engine import fit_calibration

        raw = np.tile(np.array([0.55, 0.25, 0.20, 0.70, 0.45, 0.25, 0.35,
                                0.80, 0.45, 0.75]), (250, 1))
        buffer = [(row, 1, 0) for row in raw]
        fitted = fit_calibration(buffer)
        self.assertEqual(fitted["T"], 1.0)
        self.assertEqual(fitted["platt"], [[1.0, 0.0] for _ in range(4)])

    def test_class_balanced_calibration_returns_finite_parameters(self):
        from omega.engine import fit_calibration

        scores = [(2, 0), (1, 1), (0, 2), (2, 1), (1, 0), (0, 1)]
        probs = np.array([0.52, 0.27, 0.21, 0.72, 0.48, 0.26, 0.38,
                          0.79, 0.47, 0.74])
        buffer = [(probs, hg, ag) for hg, ag in scores for _ in range(50)]
        fitted = fit_calibration(buffer)
        self.assertTrue(np.isfinite(fitted["T"]))
        self.assertEqual(len(fitted["platt"]), 4)
        self.assertTrue(all(np.isfinite(value) for pair in fitted["platt"] for value in pair))



class MarketAggregationCountTests(unittest.TestCase):
    def test_safest_reliability_is_separated_by_selected_market(self):
        from omega.engine import aggregate, MODEL_NAMES, league_skill_metrics

        def record(probabilities, home_goals, away_goals):
            return {
                "d": "2026-12-20", "c": "E0", "h": "Home FC", "a": "Away FC",
                "hg": home_goals, "ag": away_goals, "p": probabilities,
                "mp": [[0.40, 0.30, 0.30] for _ in MODEL_NAMES],
                "base": [0.40, 0.30, 0.30],
                "cs": [["1-0", 0.20], ["2-0", 0.12], ["0-0", 0.10]],
                "odds": [None, None, None, None, None],
                "odds_max": [None, None, None],
            }

        # Both safest selections are 80%, but one is double chance (a win)
        # and the other is Over 1.5 (a loss).
        dc = record([0.40, 0.40, 0.20, 0.70, 0.40, 0.30, 0.40,
                     0.80, 0.60, 0.60], 1, 0)
        ou15 = record([0.35, 0.35, 0.30, 0.80, 0.40, 0.30, 0.40,
                       0.70, 0.65, 0.65], 0, 0)
        result = aggregate([dc, ou15], {})

        self.assertEqual(result["bands_safest"]["0.8"], [1, 2, 1.6])
        self.assertEqual(result["bands_safest_by_market"]["dc"]["0.8"], [1, 1, 0.8])
        self.assertEqual(result["bands_safest_by_market"]["ou15"]["0.8"], [0, 1, 0.8])
        self.assertAlmostEqual(result["ece_safest_by_market"]["dc"], 0.2)
        self.assertAlmostEqual(result["ece_safest_by_market"]["ou15"], 0.8)
        self.assertEqual(result["thresholds_safest_by_market"]["dc"]["0.80"], [1, 1])
        self.assertEqual(result["thresholds_safest_by_market"]["ou15"]["0.80"], [0, 1])

    def test_empty_walkforward_has_empty_market_calibration(self):
        from omega.engine import aggregate
        result = aggregate([], {})
        self.assertEqual(result["bands_safest_by_market"], {})
        self.assertEqual(result["thresholds_safest_by_market"], {})
        self.assertEqual(result["ece_safest_by_market"], {})

    def test_each_market_counts_one_forecast_per_match(self):
        from omega.engine import aggregate, MARKET_ORDER, MODEL_NAMES

        record = {
            "d": "2026-12-20", "c": "E0", "h": "Home FC", "a": "Away FC",
            "hg": 1, "ag": 0,
            "p": [0.55, 0.25, 0.20, 0.70, 0.45, 0.25, 0.35, 0.80, 0.45, 0.75],
            "mp": [[0.55, 0.25, 0.20] for _ in MODEL_NAMES],
            "base": [0.40, 0.30, 0.30],
            "cs": [["1-0", 0.20], ["2-0", 0.12], ["0-0", 0.10]],
            "odds": [None, None, None, None, None],
            "odds_max": [None, None, None],
        }
        result = aggregate([record], {})
        for market in MARKET_ORDER:
            expected = 0 if market == "dnb" and record["hg"] == record["ag"] else 1
            self.assertEqual(result["markets"][market][1], expected, market)




class CandidateMarketAuditTests(unittest.TestCase):
    def test_all_six_markets_are_compared_on_same_oos_records(self):
        from omega.engine import candidate_market_audit

        records = [
            {"p": [0.45, 0.25, 0.30, 0.78, 0.56, 0.31, 0.52, 0.70, 0.55, 0.75],
             "cs": [["2-1", 0.18]], "hg": 2, "ag": 1},
            {"p": [0.25, 0.35, 0.40, 0.62, 0.48, 0.22, 0.44, 0.60, 0.75, 0.65],
             "cs": [["1-0", 0.16]], "hg": 0, "ag": 2},
        ]
        audit = candidate_market_audit(records)
        self.assertEqual(set(audit), {"1x2", "dc", "ou15", "ou25", "ou35", "btts"})
        self.assertTrue(all(item["n"] == 2 for item in audit.values()))
        self.assertTrue(all(item["hit_rate"] is not None for item in audit.values()))
        self.assertTrue(all(len(item["hit_rate_wilson_95"]) == 2 for item in audit.values()))
        self.assertTrue(all(0 <= item["hit_rate_wilson_95"][0] <= item["hit_rate"] <= item["hit_rate_wilson_95"][1] <= 1
                            for item in audit.values()))
        self.assertTrue(all(item["brier"] is not None for item in audit.values()))
        for market in ("dc", "ou15", "ou25", "ou35", "btts"):
            paired = audit[market]["paired_brier_vs_1x2"]
            self.assertEqual(paired["n"], 2)
            self.assertIsNotNone(paired["mean_delta"])
            self.assertIsNone(paired["ci95"], "two fixtures are too few for a stable interval")
        self.assertIsNone(audit["1x2"]["paired_brier_vs_1x2"])

    def test_paired_interval_is_suppressed_below_minimum_sample(self):
        from omega.engine import candidate_market_audit

        record = {"p": [0.45, 0.25, 0.30, 0.78, 0.56, 0.31, 0.52, 0.70, 0.55, 0.75],
                  "cs": [["2-1", 0.18]], "hg": 2, "ag": 1}
        audit = candidate_market_audit([record] * 29)
        self.assertEqual(audit["dc"]["paired_brier_vs_1x2"]["n"], 29)
        self.assertIsNotNone(audit["dc"]["paired_brier_vs_1x2"]["mean_delta"])
        self.assertIsNone(audit["dc"]["paired_brier_vs_1x2"]["ci95"])

    def test_paired_interval_is_reported_at_minimum_sample(self):
        from omega.engine import candidate_market_audit

        record = {"p": [0.45, 0.25, 0.30, 0.78, 0.56, 0.31, 0.52, 0.70, 0.55, 0.75],
                  "cs": [["2-1", 0.18]], "hg": 2, "ag": 1}
        audit = candidate_market_audit([record] * 30)
        interval = audit["dc"]["paired_brier_vs_1x2"]["ci95"]
        self.assertEqual(len(interval), 2)
        self.assertLessEqual(interval[0], audit["dc"]["paired_brier_vs_1x2"]["mean_delta"])
        self.assertGreaterEqual(interval[1], audit["dc"]["paired_brier_vs_1x2"]["mean_delta"])

    def test_empty_audit_reports_null_metrics_not_zero_accuracy(self):
        from omega.engine import candidate_market_audit

        audit = candidate_market_audit([])
        self.assertTrue(all(item["n"] == 0 for item in audit.values()))
        self.assertTrue(all(item["hit_rate"] is None for item in audit.values()))
        self.assertTrue(all(item["hit_rate_wilson_95"] is None for item in audit.values()))
        self.assertTrue(all(item["brier"] is None for item in audit.values()))
        self.assertTrue(all(item["paired_brier_vs_1x2"] is None or
                            item["paired_brier_vs_1x2"]["ci95"] is None
                            for item in audit.values()))

    def test_aggregate_exposes_descriptive_candidate_audit(self):
        from omega.engine import aggregate, candidate_market_audit

        result = aggregate([], {})
        self.assertEqual(result["candidate_market_audit"], candidate_market_audit([]))


class WalkforwardHistoricalOddsIsolationTests(unittest.TestCase):
    def test_walkforward_discards_historical_prices_even_when_rows_contain_them(self):
        from unittest.mock import patch
        from omega.engine import run_walkforward

        class StubEngine:
            def __init__(self):
                self.rows = [{
                    "date": "2026-12-20", "home": "Home FC", "away": "Away FC",
                    "hg": 1, "ag": 0,
                    "odd_h": 2.1, "odd_d": 3.2, "odd_a": 3.5,
                    "max_h": 2.2, "max_d": 3.3, "max_a": 3.6,
                    "odd_over": 1.9, "odd_under": 1.9,
                }]
                self.arr_ord = np.array([date(2026, 12, 20).toordinal()])
                self.idx = 0

            def advance_until(self, ordinal):
                self.idx = sum(1 for value in self.arr_ord if value < ordinal)

            def prepare_team_state(self, team, ordinal):
                return None

            def fit_for(self, ordinal):
                return True

            def total_goals(self, ordinal):
                return 2.6

            def base_probs(self):
                return [0.4, 0.3, 0.3]

        matrix = np.full((3, 3), 1 / 9, dtype=float)
        raw = np.array([0.4, 0.3, 0.3, 0.7, 0.45, 0.25, 0.35, 0.8, 0.45, 0.75])
        mats = [matrix.copy() for _ in range(6)]
        with patch("omega.engine.make_prediction",
                   return_value=(matrix, raw, raw, {}, 2.6, mats)) as make_prediction_mock:
            records, _, _, buffer = run_walkforward(
                {"TEST": StubEngine()},
                {"TEST": date(2026, 12, 20).toordinal()},
                log=lambda *_: None,
            )

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["odds"], [None, None, None, None, None])
        self.assertEqual(records[0]["odds_max"], [None, None, None])
        # Historical prices must not enter either prediction calibration or its
        # rolling calibration buffer: their quote-capture times are unverified.
        self.assertEqual(len(make_prediction_mock.call_args.args), 7)
        self.assertEqual(len(buffer), 1)
        self.assertEqual(len(buffer[0]), 3)


class HistoricalOddsBacktestSafetyTests(unittest.TestCase):
    def test_aggregate_does_not_create_value_bets_without_verified_prices(self):
        from omega.engine import aggregate, MODEL_NAMES

        record = {
            "d": "2026-12-20", "c": "E0", "h": "Home FC", "a": "Away FC",
            "hg": 1, "ag": 0,
            "p": [0.55, 0.25, 0.20, 0.70, 0.45, 0.25, 0.35, 0.80, 0.45, 0.75],
            "mp": [[0.55, 0.25, 0.20] for _ in MODEL_NAMES],
            "base": [0.40, 0.30, 0.30],
            "cs": [["1-0", 0.20], ["2-0", 0.12], ["0-0", 0.10]],
            "odds": [None, None, None, None, None],
            "odds_max": [None, None, None],
        }
        value = aggregate([record], {})["value"]
        self.assertEqual(value["n"], 0)
        self.assertEqual(value["staked"], 0.0)
        self.assertEqual(value["profit"], 0.0)
        self.assertEqual(value["picks"], [])




class CommittedPerformanceSnapshotSafetyTests(unittest.TestCase):
    def test_legacy_snapshot_roi_is_not_marked_verified_and_ui_fails_closed(self):
        import json
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        snapshot_path = root / "data" / "performance.json"
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        value = snapshot.get("value")
        # Preserve production-generated snapshots byte-for-byte. Legacy value
        # metrics may remain in the file, but they are not verified evidence.
        if value is not None:
            self.assertNotEqual(value.get("status"), "verified")
        performance_js = (root / "assets" / "js" / "performance.js").read_text(encoding="utf-8")
        self.assertIn('const valueVerified = v.status === "verified"', performance_js)
        self.assertIn('const valueBody = valueVerified', performance_js)
        self.assertIn('const valueHasUnverifiedRoi = typeof v.roi === "number" && Number.isFinite(v.roi)', performance_js)
        self.assertIn('t("value_unverified_note", { roi: O.pct(v.roi), picks: O.int(v.picks || 0) })', performance_js)
        self.assertIn('t("value_unverified_badge", { roi: O.pct(v.roi) })', performance_js)
        i18n_js = (root / "assets" / "js" / "i18n.js").read_text(encoding="utf-8")
        self.assertIn('value_unverified_note: ["Unverified historical simulation:', i18n_js)
        self.assertIn('Simulation historique non vérifiée', i18n_js)
        self.assertIn('value_unverified_badge: ["Unverified {roi}", "Non vérifié {roi}"]', i18n_js)
        self.assertIn('value_unavailable_note: ["No historical ROI is available in this snapshot.', i18n_js)
        self.assertIn('Betting-return metrics are shown only when historical prices have independently verified', i18n_js)
        self.assertIn('t("value_unavailable_note")', performance_js)



class WalkforwardLedgerCandidateRetentionTests(unittest.TestCase):
    def test_serialized_walkforward_record_retains_all_six_candidate_markets(self):
        from omega.update import walkforward_record

        record = {
            "d": "2026-12-20", "c": "E0", "h": "Home FC", "a": "Away FC",
            "hg": 2, "ag": 1,
            "p": [0.45, 0.25, 0.30, 0.78, 0.56, 0.31, 0.52, 0.70, 0.55, 0.75],
            "cs": [["2-1", 0.18], ["1-0", 0.12], ["2-0", 0.10]],
        }
        serialized = walkforward_record(record)
        candidates = serialized["candidate_picks"]

        self.assertEqual(
            [item["market"] for item in candidates],
            ["1x2", "dc", "ou15", "ou25", "ou35", "btts"],
        )
        self.assertTrue(all(set(item) == {"market", "pick", "p", "hit"} for item in candidates))
        self.assertTrue(all(isinstance(item["hit"], bool) for item in candidates))
        self.assertEqual(serialized["score"], "2-1")

    def test_serialized_candidate_probabilities_and_outcomes_match_engine(self):
        from omega.update import walkforward_record
        from omega.engine import pick_set, pick_hits

        probabilities = np.array(
            [0.45, 0.25, 0.30, 0.78, 0.56, 0.31, 0.52, 0.70, 0.55, 0.75]
        )
        scores = [["2-1", 0.18], ["1-0", 0.12], ["2-0", 0.10]]
        record = {
            "d": "2026-12-20", "c": "E0", "h": "Home FC", "a": "Away FC",
            "hg": 2, "ag": 1, "p": probabilities.tolist(), "cs": scores,
        }
        serialized = walkforward_record(record)
        expected = pick_set(probabilities, scores)

        for item in serialized["candidate_picks"]:
            pick, probability = expected[item["market"]]
            self.assertEqual(item["pick"], pick)
            self.assertAlmostEqual(item["p"], round(float(probability), 4))
            self.assertEqual(item["hit"], bool(pick_hits(pick, 2, 1)))



class WalkforwardTemporalBoundaryTests(unittest.TestCase):
    def test_advance_until_excludes_every_result_on_the_forecast_date(self):
        from omega.engine import CompEngine

        rows = [
            {"date": "2026-12-01", "home": "Alpha", "away": "Beta", "hg": 2, "ag": 0},
            {"date": "2026-12-02", "home": "Beta", "away": "Gamma", "hg": 1, "ag": 1},
            {"date": "2026-12-03", "home": "Alpha", "away": "Gamma", "hg": 0, "ag": 3},
            {"date": "2026-12-03", "home": "Gamma", "away": "Alpha", "hg": 4, "ag": 0},
        ]
        engine = CompEngine("TEST", rows)
        forecast_day = date(2026, 12, 3).toordinal()

        engine.advance_until(forecast_day)

        self.assertEqual(engine.idx, 2)
        self.assertEqual(engine.team_history_count("Alpha", forecast_day), 1)
        self.assertEqual(engine.team_history_count("Beta", forecast_day), 2)
        self.assertEqual(engine.team_history_count("Gamma", forecast_day), 1)
        self.assertEqual(engine.total_days, [
            date(2026, 12, 1).toordinal(),
            date(2026, 12, 2).toordinal(),
        ])

    def test_model_fit_slices_only_the_pre_forecast_prefix(self):
        from unittest.mock import patch
        from omega.engine import CompEngine

        start = date(2026, 1, 1).toordinal()
        rows = [
            {"date": date.fromordinal(start + day).isoformat(), "home": "Alpha", "away": "Beta",
             "hg": day % 3, "ag": (day + 1) % 2}
            for day in range(31)
        ]
        forecast_day = start + 30
        engine = CompEngine("TEST", rows)
        engine.advance_until(forecast_day)
        captured = []

        def capture_fit(*args, **kwargs):
            captured.append(tuple(len(arg) for arg in args[:5]))
            return None

        engine.pois.fitted = True
        engine.dc.fitted = True
        engine.bp.fitted = True
        with (
            patch.object(engine.pois, "fit", side_effect=capture_fit),
            patch.object(engine.dc, "fit", side_effect=capture_fit),
            patch.object(engine.bp, "fit", side_effect=capture_fit),
            patch.object(engine.elo, "fit_mapping", return_value=None),
        ):
            self.assertTrue(engine.fit_for(forecast_day))

        self.assertEqual(captured, [(30, 30, 30, 30, 30)] * 3)
        self.assertEqual(engine.idx, 30)

    def test_walkforward_settles_daily_results_after_generating_that_days_forecasts(self):
        source = (Path(__file__).parents[1] / "scripts/omega/engine.py").read_text(
            encoding="utf-8"
        )
        prediction = source.index("make_prediction(eng, r[\"home\"], r[\"away\"], day")
        settlement = source.index("engines[comp].advance_until(day + 1)", prediction)
        buffer_update = source.index("buffer.append((np.array(rec[\"raw\"]), rec[\"hg\"], rec[\"ag\"]))", settlement)
        weight_update = source.index("dloss = _update_daily_model_losses(dloss, day_recs)", buffer_update)

        self.assertLess(prediction, settlement)
        self.assertLess(settlement, buffer_update)
        self.assertLess(buffer_update, weight_update)
        self.assertIn("while self.idx < len(self.rows) and self.arr_ord[self.idx] < ordinal:", source)


class MarketPickProbabilityConsistencyTests(unittest.TestCase):
    def test_double_chance_pick_uses_derived_calibrated_1x2_probability(self):
        from omega.engine import pick_set

        # Deliberately contradictory legacy DC slots must not override the
        # public DC probabilities derived from calibrated 1X2.
        p = np.array([0.3925, 0.2573, 0.3501, 0.7924, 0.5688, 0.3378,
                      0.5955, 0.99, 0.01, 0.02])
        picks = pick_set(p, [["1-1", 0.116]])

        self.assertEqual(picks["dc"][0], "12")
        self.assertAlmostEqual(picks["dc"][1], p[0] + p[2], places=7)

    def test_dnb_pick_probability_is_conditional_on_no_draw(self):
        from omega.engine import pick_set

        p = np.array([0.3925, 0.2573, 0.3501, 0.7924, 0.5688, 0.3378,
                      0.5955, 0.6499, 0.6075, 0.7427])
        picks = pick_set(p, [["1-1", 0.116]])

        self.assertEqual(picks["dnb"][0], "H")
        self.assertAlmostEqual(picks["dnb"][1], p[0] / (p[0] + p[2]), places=7)
        self.assertGreater(picks["dnb"][1], p[0])



class EnsembleWeightingDiagnosticsTests(unittest.TestCase):
    def test_all_model_scores_use_the_same_oos_sample_and_match_final_weights(self):
        from omega.engine import weighting_diagnostics
        from omega.models import MODEL_NAMES

        records = []
        for day, outcomes in (("2026-01-01", [(2, 0), (0, 1)]), ("2026-01-02", [(1, 1)])):
            for hg, ag in outcomes:
                probabilities = [
                    [0.70, 0.20, 0.10],
                    [0.60, 0.25, 0.15],
                    [0.50, 0.30, 0.20],
                    [0.40, 0.35, 0.25],
                    [0.30, 0.40, 0.30],
                    [0.20, 0.30, 0.50],
                ]
                records.append({"d": day, "hg": hg, "ag": ag, "mp": probabilities})
        dloss = np.full(len(MODEL_NAMES), 0.95, dtype=float)
        dloss = _update_daily_model_losses(dloss, records[:2])
        dloss = _update_daily_model_losses(dloss, records[2:])
        raw_weights = np.exp(np.clip(-22.0 * (dloss - dloss.min()), -30, 0))
        weights = raw_weights / raw_weights.sum()
        diagnostic = weighting_diagnostics(records, weights)

        self.assertEqual(diagnostic["matches_used"], 3)
        self.assertEqual(diagnostic["comparison_basis"], "same_walkforward_fixtures_for_all_models")
        self.assertEqual([item["key"] for item in diagnostic["per_model"]], MODEL_NAMES)
        self.assertTrue(all(item["matches"] == 3 for item in diagnostic["per_model"]))
        self.assertTrue(all(item["mean_logloss"] is not None for item in diagnostic["per_model"]))
        self.assertTrue(all(item["mean_brier"] is not None for item in diagnostic["per_model"]))
        np.testing.assert_allclose(
            [item["final_weight"] for item in diagnostic["per_model"]],
            weights,
            rtol=0,
            atol=1e-8,
        )
        scores = np.array([item["discounted_logloss"] for item in diagnostic["per_model"]])
        expected_raw = np.exp(np.clip(-22.0 * (scores - scores.min()), -30, 0))
        np.testing.assert_allclose(weights, expected_raw / expected_raw.sum(), rtol=0, atol=2e-6)


class RollingModelStabilityTests(unittest.TestCase):
    def test_calendar_windows_report_sample_size_and_rank_only_with_20_matches(self):
        from omega.engine import rolling_model_stability
        from omega.models import MODEL_NAMES

        records = []
        for day in range(1, 26):
            probabilities = [[0.70, 0.20, 0.10] for _ in MODEL_NAMES]
            records.append({
                "d": f"2026-01-{day:02d}", "hg": 1, "ag": 0,
                "raw": [0.65, 0.20, 0.15], "mp": probabilities, "base": [0.45, 0.25, 0.30],
            })
        result = rolling_model_stability(records)
        by_days = {item["days"]: item for item in result["windows"]}
        self.assertEqual(result["trained_through"], "2026-01-25")
        self.assertEqual(by_days[30]["matches"], 25)
        self.assertEqual(by_days[30]["status"], "ranked")
        self.assertEqual(by_days[30]["best_model"], MODEL_NAMES[0])
        self.assertEqual(by_days[90]["matches"], 25)
        self.assertEqual(by_days[365]["matches"], 25)
        self.assertAlmostEqual(by_days[30]["equal_weight_logloss"], -np.log(0.70), places=5)
        self.assertAlmostEqual(by_days[30]["league_baseline_logloss"], -np.log(0.45), places=5)
        self.assertAlmostEqual(by_days[30]["equal_weight_gap"], -np.log(0.65) + np.log(0.70), places=5)
        self.assertEqual(by_days[30]["league_baseline_matches"], 25)

    def test_league_baseline_excludes_same_day_and_future_results(self):
        from omega.engine import CompEngine, day_ord

        rows = [
            {"date": "2025-01-01", "home": "A", "away": "B", "hg": 2, "ag": 0},
            {"date": "2025-01-02", "home": "C", "away": "D", "hg": 0, "ag": 0},
            {"date": "2025-01-03", "home": "E", "away": "F", "hg": 0, "ag": 1},
        ]
        engine = CompEngine("TEST", rows)
        engine.advance_until(day_ord("2025-01-02"))
        first_day_prior = engine.base_probs()
        expected_counts = np.array([4.0 * 0.997 + 1.0, 3.0 * 0.997, 4.0 * 0.997])
        expected = expected_counts / expected_counts.sum()
        np.testing.assert_allclose(first_day_prior, expected, rtol=0, atol=1e-6)
        engine.advance_until(day_ord("2025-01-03"))
        second_day_prior = engine.base_probs()
        self.assertNotEqual(first_day_prior, second_day_prior)

    def test_competition_and_season_breakdowns_keep_sample_counts(self):
        from omega.engine import rolling_model_stability
        from omega.models import MODEL_NAMES

        records = []
        for day in range(1, 26):
            for comp in ("A", "B"):
                records.append({
                    "d": f"2025-07-{day:02d}", "c": comp, "hg": 1, "ag": 0,
                    "raw": [0.65, 0.20, 0.15],
                    "mp": [[0.70, 0.20, 0.10] for _ in MODEL_NAMES],
                    "base": [0.45, 0.25, 0.30],
                })
        result = rolling_model_stability(records)
        competitions = {item["competition"]: item for item in result["by_competition"]}
        seasons = {item["season"]: item for item in result["by_season"]}
        self.assertEqual(competitions["A"]["matches"], 25)
        self.assertEqual(competitions["B"]["matches"], 25)
        self.assertEqual(competitions["A"]["status"], "ranked")
        self.assertEqual(seasons["2025/26"]["matches"], 50)
        self.assertEqual(seasons["2025/26"]["status"], "ranked")
        self.assertAlmostEqual(competitions["A"]["league_baseline_logloss"], -np.log(0.45), places=5)

    def test_competition_breakdown_normalizes_missing_keys_and_season_boundary(self):
        from omega.engine import rolling_model_stability
        from omega.models import MODEL_NAMES

        def record(day, comp_marker):
            item = {
                "d": day, "hg": 1, "ag": 0,
                "raw": [0.65, 0.20, 0.15],
                "mp": [[0.70, 0.20, 0.10] for _ in MODEL_NAMES],
            }
            if comp_marker != "omitted":
                item["c"] = comp_marker
            return item

        records = [
            record("2025-06-30", None),
            record("2025-07-01", ""),
            record("2025-07-02", "omitted"),
            record("2026-06-30", "A"),
        ]
        result = rolling_model_stability(records)
        competitions = {item["competition"]: item for item in result["by_competition"]}
        seasons = {item["season"]: item for item in result["by_season"]}
        self.assertEqual(competitions["unknown"]["matches"], 3)
        self.assertEqual(competitions["A"]["matches"], 1)
        self.assertEqual(seasons["2024/25"]["matches"], 1)
        self.assertEqual(seasons["2025/26"]["matches"], 3)

    def test_sparse_window_is_not_ranked(self):
        from omega.engine import rolling_model_stability
        from omega.models import MODEL_NAMES

        records = [{
            "d": f"2026-01-{day:02d}", "hg": 1, "ag": 0,
            "raw": [0.65, 0.20, 0.15],
            "mp": [[0.70, 0.20, 0.10] for _ in MODEL_NAMES],
        } for day in range(1, 10)]
        result = rolling_model_stability(records)
        short = next(item for item in result["windows"] if item["days"] == 30)
        self.assertEqual(short["matches"], 9)
        self.assertEqual(short["status"], "insufficient_sample")
        self.assertIsNone(short["best_model"])


class LeagueSkillAggregationTests(unittest.TestCase):
    def test_league_skill_tracks_model_and_baselines_on_same_oos_sample(self):
        from omega.engine import aggregate, MODEL_NAMES, league_skill_metrics

        record = {
            "d": "2026-12-20", "c": "E0", "h": "Home FC", "a": "Away FC",
            "hg": 2, "ag": 0,
            "p": [0.60, 0.25, 0.15, 0.70, 0.65, 0.30, 0.55, 0.85, 0.40, 0.75],
            "mp": [[0.55, 0.25, 0.20] for _ in MODEL_NAMES],
            "base": [0.50, 0.30, 0.20],
            "cs": [["2-0", 0.20], ["1-0", 0.15], ["2-1", 0.10]],
            "odds": [None, None, None, None, None],
            "odds_max": [None, None, None],
        }
        result = aggregate([record], {})
        league = result["league"]["E0"]

        self.assertEqual(league[0], 1)
        self.assertAlmostEqual(league[6], -np.log(0.50))
        self.assertAlmostEqual(league[8], -np.log(0.5375))
        self.assertEqual(league[9], 1)
        self.assertEqual(len(league), 10)
        self.assertIsNone(league_skill_metrics(league)["skill_vs_baseline"])

    def test_league_skill_is_suppressed_until_twenty_matches(self):
        from omega.engine import league_skill_metrics

        values = [19, 10, 12.0, 15.0, 8, 19, 14.0, 18.0, 13.0, 11]
        below = league_skill_metrics(values)
        self.assertIsNone(below["skill_vs_baseline"])
        self.assertIsNone(below["skill_vs_prev12"])

        values[0] = 20
        eligible = league_skill_metrics(values)
        self.assertIsNotNone(eligible["skill_vs_baseline"])
        self.assertIsNotNone(eligible["skill_vs_prev12"])



class FinalLiveCalibrationRefreshTests(unittest.TestCase):
    def test_final_live_calibration_uses_all_walkforward_results(self):
        from unittest.mock import patch
        from omega.engine import run_walkforward

        class StubEngine:
            def __init__(self):
                self.rows = [{
                    "date": "2026-12-20", "home": "Home FC", "away": "Away FC",
                    "hg": 1, "ag": 0,
                }]
                self.arr_ord = np.array([date(2026, 12, 20).toordinal()])
                self.idx = 0

            def advance_until(self, ordinal):
                self.idx = sum(1 for value in self.arr_ord if value < ordinal)

            def prepare_team_state(self, team, ordinal):
                return None

            def fit_for(self, ordinal):
                return True

            def total_goals(self, ordinal):
                return 2.6

            def base_probs(self):
                return [0.4, 0.3, 0.3]

        matrix = np.full((3, 3), 1 / 9, dtype=float)
        raw = np.array([0.4, 0.3, 0.3, 0.7, 0.45, 0.25, 0.35, 0.8, 0.45, 0.75])
        mats = [matrix.copy() for _ in range(6)]
        final_calibration = {"T": 0.91, "platt": [[1.0, 0.0]] * 4}
        with (
            patch("omega.engine.C.CALIB_MIN_SAMPLES", 1),
            patch("omega.engine.make_prediction",
                  return_value=(matrix, raw, raw, {}, 2.6, mats)),
            patch("omega.engine.fit_calibration", return_value=final_calibration) as fit_mock,
        ):
            records, _, calibration, buffer = run_walkforward(
                {"TEST": StubEngine()},
                {"TEST": date(2026, 12, 20).toordinal()},
                log=lambda *_: None,
            )

        self.assertEqual(len(records), 1)
        self.assertEqual(len(buffer), 1)
        fit_mock.assert_called_once_with(buffer)
        self.assertIs(calibration, final_calibration)
