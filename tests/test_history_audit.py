"""Tests for the offline historical snapshot audit."""
import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from omega.audit_history import audit_cache_directory, audit_secondary_provider_cache


class HistoricalCacheAuditTests(unittest.TestCase):
    def _write_main(self, folder, season, rows):
        path = Path(folder) / f"hist_{season}_E0.csv"
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"])
            writer.writerows(rows)
        return path

    def test_audit_reports_cross_season_duplicate_and_score_conflict(self):
        with tempfile.TemporaryDirectory() as temp:
            first = self._write_main(
                temp, "2425", [["10/08/24", "Alpha", "Beta", "1", "0"]]
            )
            second = self._write_main(
                temp, "2526", [["10/08/24", "Alpha", "Beta", "2", "0"]]
            )
            before = {p.name: p.read_bytes() for p in (first, second)}

            report = audit_cache_directory(
                temp, seasons=["2425", "2526"],
                main_leagues={"E0": ("Premier League", "Premier League", "England", "Angleterre")},
                extra_countries={},
            )

            self.assertEqual(report["raw_rows_parsed"], 2)
            self.assertEqual(report["repeated_fixture_identity_groups"], 1)
            self.assertEqual(report["score_conflict_groups"], 1)
            self.assertEqual(report["verification_status_counts"].get("conflict"), 1)
            self.assertEqual(report["model_eligible_rows"], 0)
            self.assertEqual(report["cross_season_exact_repeat_groups"], 0)
            self.assertTrue(report["complete_snapshot_set"])
            self.assertEqual({p.name: p.read_bytes() for p in (first, second)}, before)

    def test_identical_score_repeated_across_season_files_is_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            first = self._write_main(
                temp, "2425", [["10/08/24", "Alpha", "Beta", "1", "0"]]
            )
            second = self._write_main(
                temp, "2526", [["10/08/24", "Alpha", "Beta", "1", "0"]]
            )
            report = audit_cache_directory(
                temp, seasons=["2425", "2526"],
                main_leagues={"E0": ("Premier League", "Premier League", "England", "Angleterre")},
                extra_countries={},
            )
            self.assertEqual(report["exact_score_repeat_groups"], 1)
            self.assertEqual(report["cross_season_exact_repeat_groups"], 1)
            self.assertEqual(report["score_conflict_groups"], 0)
            self.assertEqual(report["raw_rows_parsed"], 2)
            self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_cached_openligadb_result_is_counted_only_after_exact_score_match(self):
        import json

        with tempfile.TemporaryDirectory() as temp:
            primary = [{
                "comp": "D1", "date": "2025-08-22", "home": "Bayern Munich",
                "away": "RB Leipzig", "hg": 2, "ag": 1,
                "_result_source": "football-data.co.uk",
                "_result_verification": "single_source",
            }]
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
            path = Path(temp) / "openligadb_bl1_2025.json"
            path.write_text(json.dumps(payload), encoding="utf-8")

            report = audit_secondary_provider_cache(
                temp, primary, openligadb_seasons=[2025], openfootball_files={},
            )

            self.assertEqual(report["secondary_results_total"], 1)
            self.assertEqual(report["provenance"]["independently_verified"], 1)
            self.assertEqual(report["provenance"]["single_source"], 0)
            self.assertEqual(report["providers"][0]["files_found"], 1)
            self.assertEqual(report["providers"][0]["parse_errors"], [])
            self.assertEqual(path.read_text(encoding="utf-8"), json.dumps(payload))

    def test_cached_openfootball_result_is_reconciled_and_non_final_rows_are_ignored(self):
        import json

        with tempfile.TemporaryDirectory() as temp:
            primary = [{
                "comp": "E0", "date": "2026-12-01", "home": "Arsenal",
                "away": "Chelsea", "hg": 2, "ag": 1,
                "_result_source": "football-data.co.uk",
                "_result_verification": "single_source",
            }]
            payload = {
                "name": "Premier League",
                "matches": [
                    {"date": "2026-12-01", "team1": "Arsenal", "team2": "Chelsea",
                     "score": {"ft": [2, 1]}, "status": "played"},
                    {"date": "2026-12-02", "team1": "Arsenal", "team2": "Chelsea",
                     "score": {"ft": [3, 0]}, "status": "postponed"},
                ],
            }
            path = Path(temp) / "openfootball_results_2026-27_eng.1.json"
            path.write_text(json.dumps(payload), encoding="utf-8")

            report = audit_secondary_provider_cache(
                temp, primary, openligadb_seasons=[],
                openfootball_files={"eng.1": ("E0", "UTC")},
            )

            self.assertEqual(report["secondary_results_total"], 1)
            self.assertEqual(report["provenance"]["independently_verified"], 1)
            self.assertEqual(report["provenance"]["single_source"], 0)
            self.assertEqual(report["providers"][1]["files_found"], 1)
            self.assertEqual(report["providers"][1]["secondary_results_parsed"], 1)
            self.assertEqual(report["providers"][1]["parse_errors"], [])

    def test_cached_secondary_score_disagreement_is_quarantined(self):
        import json

        with tempfile.TemporaryDirectory() as temp:
            primary = [{
                "comp": "E0", "date": "2026-12-01", "home": "Arsenal",
                "away": "Chelsea", "hg": 2, "ag": 1,
                "_result_source": "football-data.co.uk",
                "_result_verification": "single_source",
            }]
            payload = {
                "matches": [{
                    "date": "2026-12-01", "team1": "Arsenal", "team2": "Chelsea",
                    "score": {"ft": [0, 1]}, "status": "played",
                }],
            }
            path = Path(temp) / "openfootball_results_2026-27_eng.1.json"
            path.write_text(json.dumps(payload), encoding="utf-8")

            report = audit_secondary_provider_cache(
                temp, primary, openligadb_seasons=[],
                openfootball_files={"eng.1": ("E0", "UTC")},
            )

            self.assertEqual(report["secondary_results_total"], 1)
            self.assertEqual(report["provenance"]["conflicts"], 1)
            self.assertEqual(report["provenance"]["independently_verified"], 0)
            self.assertEqual(report["provenance"]["single_source"], 0)

    def test_absent_secondary_cache_is_unknown_not_zero_verified(self):
        with tempfile.TemporaryDirectory() as temp:
            report = audit_secondary_provider_cache(
                temp,
                [{"comp": "D1", "date": "2025-08-22", "home": "A", "away": "B",
                  "hg": 1, "ag": 0, "_result_source": "football-data.co.uk",
                  "_result_verification": "single_source"}],
                openligadb_seasons=[2025], openfootball_files={},
            )
            self.assertEqual(report["providers"][0]["files_found"], 0)
            self.assertEqual(report["providers"][0]["files_missing"], 1)
            self.assertEqual(report["provenance"]["single_source"], 1)
            self.assertIn("coverage is unknown", report["warning"])

    def test_missing_cache_is_reported_without_network_or_creation(self):
        with tempfile.TemporaryDirectory() as temp:
            report = audit_cache_directory(
                temp, seasons=["2425"],
                main_leagues={"E0": ("Premier League", "Premier League", "England", "Angleterre")},
                extra_countries={"ARG": ("Argentina", "Argentine")},
            )
            self.assertEqual(report["files_expected"], 2)
            self.assertEqual(report["files_found"], 0)
            self.assertEqual(report["files_missing"], 2)
            self.assertEqual(report["raw_rows_parsed"], 0)
            self.assertFalse(report["complete_snapshot_set"])
            self.assertEqual(list(Path(temp).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
