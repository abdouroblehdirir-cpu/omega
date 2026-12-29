"""Tests for the offline historical snapshot audit."""
import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from omega.audit_history import audit_cache_directory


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
            self.assertFalse(report["complete_snapshot_set"])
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
