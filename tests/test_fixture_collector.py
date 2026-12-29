"""End-to-end regression tests for ambiguity-aware upcoming fixture collection."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from omega import update


class FixtureCollectorAssociationTests(unittest.TestCase):
    def test_independent_provider_can_match_adjacent_date_by_kickoff(self):
        primary = {
            "comp": "E0", "date": "2026-12-27",
            "home": "Home FC", "away": "Away FC",
            "kickoff_utc": "2026-12-27T20:00:00Z",
            "bookmakers": {"avg": [2.1, 3.2, 3.4]},
            "ou25": {"avg": [1.9, 1.9]}, "ah": {},
            "odds_retrieved_at_utc": "2026-12-27T19:00:00Z",
            "odds_source": "football-data.co.uk",
        }
        secondary = {
            "comp": "E0", "date": "2026-12-28",
            "raw_home": "Home FC", "raw_away": "Away FC",
            "kickoff_utc": "2026-12-28T01:00:00Z",
        }
        empty_feed = lambda *args, **kwargs: []

        with (
            patch.object(update.F, "fetch_fd_fixtures", return_value=[primary]),
            patch.object(update.F, "fetch_fixturedownload", return_value=[secondary]),
            patch.object(update.F, "fetch_openfootball", side_effect=empty_feed),
            patch.object(update.F, "fetch_tsdb_next", side_effect=empty_feed),
            patch.object(update.F, "fetch_openligadb", side_effect=empty_feed),
            patch.object(update.F, "fetch_tsdb", side_effect=empty_feed),
        ):
            fixtures, _ = update.collect_fixtures(
                [{"comp": "E0", "home": "Home FC", "away": "Away FC", "hg": 1, "ag": 0, "_result_verification": "single_source"}],
                datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc),
                log=lambda *args: None,
            )

        self.assertEqual(len(fixtures), 1)
        self.assertIn("football-data", fixtures[0]["sources"])
        self.assertIn("fixturedownload", fixtures[0]["sources"])
        evidence = fixtures[0]["source_evidence"]
        self.assertTrue(any(row.get("source") == "fixturedownload"
                            for row in evidence))
        self.assertEqual(
            [row["provider"] for row in evidence],
            sorted(row["provider"] for row in evidence),
        )
        self.assertEqual(
            fixtures[0]["sources"], sorted(fixtures[0]["sources"])
        )
        self.assertTrue(fixtures[0]["verified"])
        self.assertEqual(fixtures[0]["odds_retrieved_at_utc"], "2026-12-27T19:00:00Z")
        self.assertEqual(fixtures[0]["odds_source"], "football-data.co.uk")

    def test_same_provider_double_header_is_preserved_and_quarantined(self):
        kickoff_one = "2026-12-27T15:00:00Z"
        kickoff_two = "2026-12-27T19:00:00Z"
        feed = [
            {
                "comp": "E0", "date": "2026-12-27",
                "home": "Home FC", "away": "Away FC",
                "kickoff_utc": kickoff_one, "bookmakers": {},
                "ou25": {}, "ah": {},
            },
            {
                "comp": "E0", "date": "2026-12-27",
                "home": "Home FC", "away": "Away FC",
                "kickoff_utc": kickoff_two, "bookmakers": {},
                "ou25": {}, "ah": {},
            },
        ]
        empty_feed = lambda *args, **kwargs: []
        audit_feed = lambda *args, **kwargs: []

        with (
            patch.object(update.F, "fetch_fd_fixtures", return_value=feed),
            patch.object(update.F, "fetch_fixturedownload", side_effect=audit_feed),
            patch.object(update.F, "fetch_openfootball", side_effect=audit_feed),
            patch.object(update.F, "fetch_tsdb_next", side_effect=audit_feed),
            patch.object(update.F, "fetch_openligadb", side_effect=empty_feed),
            patch.object(update.F, "fetch_tsdb", side_effect=audit_feed),
        ):
            fixtures, _ = update.collect_fixtures(
                [{"comp": "E0", "home": "Home FC", "away": "Away FC", "hg": 1, "ag": 0, "_result_verification": "single_source"}],
                datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc),
                log=lambda *args: None,
            )

        self.assertEqual(len(fixtures), 2)
        self.assertEqual(
            {fixture["kickoff_utc"] for fixture in fixtures},
            {kickoff_one, kickoff_two},
        )
        self.assertTrue(all(fixture["identity_status"] == "ambiguous"
                            for fixture in fixtures))
        self.assertTrue(all(fixture["verified"] is False
                            for fixture in fixtures))


    def test_same_provider_double_header_is_order_independent(self):
        kickoff_one = "2026-12-27T15:00:00Z"
        kickoff_two = "2026-12-27T19:00:00Z"
        feed = [
            {"comp": "E0", "date": "2026-12-27", "home": "Home FC",
             "away": "Away FC", "kickoff_utc": kickoff_one, "bookmakers": {},
             "ou25": {}, "ah": {}},
            {"comp": "E0", "date": "2026-12-27", "home": "Home FC",
             "away": "Away FC", "kickoff_utc": kickoff_two, "bookmakers": {},
             "ou25": {}, "ah": {}},
        ]
        empty_feed = lambda *args, **kwargs: []

        def collect(rows):
            with (
                patch.object(update.F, "fetch_fd_fixtures", return_value=rows),
                patch.object(update.F, "fetch_fixturedownload", side_effect=empty_feed),
                patch.object(update.F, "fetch_openfootball", side_effect=empty_feed),
                patch.object(update.F, "fetch_tsdb_next", side_effect=empty_feed),
                patch.object(update.F, "fetch_openligadb", side_effect=empty_feed),
                patch.object(update.F, "fetch_tsdb", side_effect=empty_feed),
            ):
                fixtures, _ = update.collect_fixtures(
                    [{"comp": "E0", "home": "Home FC", "away": "Away FC", "hg": 1, "ag": 0, "_result_verification": "single_source"}],
                    datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc),
                    log=lambda *args: None,
                )
            normalized = {
                (fixture.get("kickoff_utc"), fixture.get("identity_status"),
                 fixture.get("verified"), tuple(sorted(fixture.get("sources") or [])))
                for fixture in fixtures
            }
            return normalized, fixtures

        forward, forward_rows = collect(feed)
        reverse, reverse_rows = collect(list(reversed(feed)))

        self.assertEqual(forward, reverse)
        self.assertEqual(len(forward), 2)
        self.assertTrue(all(row["identity_status"] == "ambiguous"
                            and row["verified"] is False
                            for row in forward_rows + reverse_rows))
        self.assertEqual(
            {row["kickoff_utc"] for row in forward_rows},
            {kickoff_one, kickoff_two},
        )


    def test_late_competing_provider_observation_quarantines_earlier_match(self):
        primary = {
            "comp": "E0", "date": "2026-12-27",
            "home": "Home FC", "away": "Away FC",
            "kickoff_utc": "2026-12-27T17:00:00Z", "bookmakers": {},
            "ou25": {}, "ah": {},
        }
        corroborating = {
            "comp": "E0", "date": "2026-12-27",
            "raw_home": "Home FC", "raw_away": "Away FC",
            "kickoff_utc": "2026-12-27T17:00:00Z",
        }
        competing = [
            {
                "comp": "E0", "date": "2026-12-27",
                "raw_home": "Home FC", "raw_away": "Away FC",
                "kickoff_utc": "2026-12-27T15:00:00Z",
            },
            {
                "comp": "E0", "date": "2026-12-27",
                "raw_home": "Home FC", "raw_away": "Away FC",
                "kickoff_utc": "2026-12-27T19:00:00Z",
            },
        ]
        empty_feed = lambda *args, **kwargs: []

        def collect(rows):
            with (
                patch.object(update.F, "fetch_fd_fixtures", return_value=[primary]),
                patch.object(update.F, "fetch_fixturedownload", return_value=[corroborating]),
                patch.object(update.F, "fetch_openfootball", return_value=rows),
                patch.object(update.F, "fetch_tsdb_next", side_effect=empty_feed),
                patch.object(update.F, "fetch_openligadb", side_effect=empty_feed),
                patch.object(update.F, "fetch_tsdb", side_effect=empty_feed),
            ):
                fixtures, _ = update.collect_fixtures(
                    [{"comp": "E0", "home": "Home FC", "away": "Away FC", "hg": 1, "ag": 0, "_result_verification": "single_source"}],
                    datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc),
                    log=lambda *args: None,
                )
            return [
                {
                    "kickoff_utc": row.get("kickoff_utc"),
                    "identity_status": row.get("identity_status"),
                    "identity_issues": row.get("identity_issues"),
                    "source_evidence": row.get("source_evidence"),
                    "source_conflicts": row.get("source_conflicts"),
                    "verified": row.get("verified"),
                }
                for row in fixtures
            ]

        forward = collect(competing)
        reverse = collect(list(reversed(competing)))

        self.assertEqual(forward, reverse)
        self.assertEqual(len(forward), 2)
        self.assertTrue(all(row["identity_status"] == "ambiguous"
                            for row in forward))
        self.assertTrue(all(row["verified"] is False for row in forward))


    def test_unresolved_team_observation_never_attaches_to_resolved_fixture(self):
        primary = {
            "comp": "E0", "date": "2026-12-27",
            "home": "Home FC", "away": "Away FC",
            "kickoff_utc": "2026-12-27T17:00:00Z", "bookmakers": {},
            "ou25": {}, "ah": {},
        }
        unresolved = {
            "comp": "E0", "date": "2026-12-27",
            "raw_home": "Unmapped Mystery Club", "raw_away": "Away FC",
            "kickoff_utc": "2026-12-27T17:00:00Z",
        }
        empty_feed = lambda *args, **kwargs: []

        with (
            patch.object(update.F, "fetch_fd_fixtures", return_value=[primary]),
            patch.object(update.F, "fetch_fixturedownload", side_effect=empty_feed),
            patch.object(update.F, "fetch_openfootball", return_value=[unresolved]),
            patch.object(update.F, "fetch_tsdb_next", side_effect=empty_feed),
            patch.object(update.F, "fetch_openligadb", side_effect=empty_feed),
            patch.object(update.F, "fetch_tsdb", side_effect=empty_feed),
        ):
            fixtures, _ = update.collect_fixtures(
                [{"comp": "E0", "home": "Home FC", "away": "Away FC", "hg": 1, "ag": 0, "_result_verification": "single_source"}],
                datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc),
                log=lambda *args: None,
            )

        self.assertEqual(len(fixtures), 2)
        resolved = next(row for row in fixtures if row.get("home") == "Home FC")
        unresolved_row = next(row for row in fixtures if row.get("home") is None)
        self.assertEqual(resolved["identity_status"], "resolved")
        self.assertEqual(unresolved_row["identity_status"], "unresolved")
        self.assertIn("football-data", resolved["sources"])
        self.assertNotIn("openfootball", resolved["sources"])
        self.assertIn("openfootball", unresolved_row["sources"])
        evidence = unresolved_row["source_evidence"]
        self.assertEqual(evidence[0]["raw_home"], "Unmapped Mystery Club")
        self.assertEqual(evidence[0]["raw_away"], "Away FC")
        self.assertFalse(unresolved_row["verified"])


    def test_duplicate_same_provider_rows_without_event_ids_are_quarantined(self):
        row = {
            "comp": "E0", "date": "2026-12-27",
            "home": "Home FC", "away": "Away FC",
            "kickoff_utc": "2026-12-27T17:00:00Z", "bookmakers": {},
            "ou25": {}, "ah": {},
        }
        empty_feed = lambda *args, **kwargs: []

        with (
            patch.object(update.F, "fetch_fd_fixtures", return_value=[dict(row), dict(row)]),
            patch.object(update.F, "fetch_fixturedownload", side_effect=empty_feed),
            patch.object(update.F, "fetch_openfootball", side_effect=empty_feed),
            patch.object(update.F, "fetch_tsdb_next", side_effect=empty_feed),
            patch.object(update.F, "fetch_openligadb", side_effect=empty_feed),
            patch.object(update.F, "fetch_tsdb", side_effect=empty_feed),
        ):
            fixtures, _ = update.collect_fixtures(
                [{"comp": "E0", "home": "Home FC", "away": "Away FC", "hg": 1, "ag": 0, "_result_verification": "single_source"}],
                datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc),
                log=lambda *args: None,
            )

        self.assertEqual(len(fixtures), 2)
        self.assertTrue(all(row["identity_status"] == "ambiguous"
                            for row in fixtures))
        self.assertTrue(all(row["verified"] is False
                            for row in fixtures))

    def test_reversed_fixture_review_indices_are_stable_across_feed_row_order(self):
        first = {
            "comp": "E0", "date": "2026-12-27",
            "home": "Alpha FC", "away": "Beta FC",
            "kickoff_utc": "2026-12-27T17:00:00Z", "bookmakers": {},
            "ou25": {}, "ah": {},
        }
        reversed_pair = {
            "comp": "E0", "date": "2026-12-27",
            "home": "Beta FC", "away": "Alpha FC",
            "kickoff_utc": "2026-12-27T17:30:00Z", "bookmakers": {},
            "ou25": {}, "ah": {},
        }
        empty_feed = lambda *args, **kwargs: []

        def collect(rows):
            with (
                patch.object(update.F, "fetch_fd_fixtures", return_value=rows),
                patch.object(update.F, "fetch_fixturedownload", side_effect=empty_feed),
                patch.object(update.F, "fetch_openfootball", side_effect=empty_feed),
                patch.object(update.F, "fetch_tsdb_next", side_effect=empty_feed),
                patch.object(update.F, "fetch_openligadb", side_effect=empty_feed),
                patch.object(update.F, "fetch_tsdb", side_effect=empty_feed),
            ):
                fixtures, _ = update.collect_fixtures(
                    [{"comp": "E0", "home": "Alpha FC", "away": "Beta FC"}],
                    datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc),
                    log=lambda *args: None,
                )
            return [
                (row["home"], row["away"], row["source_conflicts"], row["verified"])
                for row in fixtures
            ]

        forward = collect([first, reversed_pair])
        reverse = collect([reversed_pair, first])

        self.assertEqual(forward, reverse)
        self.assertEqual(len(forward), 2)
        self.assertTrue(all(not row[3] for row in forward))
        self.assertTrue(all(
            any(conflict.get("reason") == "reversed_home_away_duplicate_review"
                for conflict in row[2])
            for row in forward
        ))
        self.assertEqual(
            {conflict["counterpart_index"]
             for row in forward for conflict in row[2]
             if conflict.get("reason") == "reversed_home_away_duplicate_review"},
            {0, 1},
        )


if __name__ == "__main__":
    unittest.main()
