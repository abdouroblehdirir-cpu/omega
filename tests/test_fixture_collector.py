"""End-to-end regression tests for ambiguity-aware upcoming fixture collection."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from omega import update


class FixtureCollectorAssociationTests(unittest.TestCase):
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
                [{"comp": "E0", "home": "Home FC", "away": "Away FC"}],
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


if __name__ == "__main__":
    unittest.main()
