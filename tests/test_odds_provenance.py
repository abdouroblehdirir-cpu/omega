"""Regression tests for fail-closed bookmaker-odds timing provenance."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from omega.engine import odds_provenance


class OddsProvenanceTests(unittest.TestCase):
    def fixture(self, retrieved):
        return {
            "kickoff_utc": "2026-12-30T18:00:00Z",
            "odds_retrieved_at_utc": retrieved,
            "odds_source": "football-data.co.uk",
            "bookmakers": {"avg": [2.1, 3.2, 3.4]},
            "ou25": {},
        }

    def test_missing_retrieval_timestamp_is_ineligible(self):
        fx = self.fixture(None)
        fx.pop("odds_retrieved_at_utc")
        self.assertFalse(odds_provenance(fx)["eligible"])

    def test_malformed_retrieval_timestamp_is_ineligible(self):
        self.assertFalse(odds_provenance(self.fixture("not-a-timestamp"))["eligible"])

    def test_retrieval_after_kickoff_is_ineligible(self):
        self.assertFalse(odds_provenance(self.fixture("2026-12-30T18:00:01Z"))["eligible"])

    def test_retrieval_exactly_at_kickoff_is_ineligible(self):
        self.assertFalse(odds_provenance(self.fixture("2026-12-30T18:00:00Z"))["eligible"])

    def test_retrieval_before_kickoff_is_eligible(self):
        self.assertTrue(odds_provenance(self.fixture("2026-12-30T17:59:59Z"))["eligible"])

    def test_odds_without_complete_valid_market_are_ineligible(self):
        fx = self.fixture("2026-12-30T17:00:00Z")
        fx["bookmakers"] = {"avg": [2.1, None, 3.4]}
        self.assertFalse(odds_provenance(fx)["eligible"])

    def test_missing_source_is_ineligible(self):
        fx = self.fixture("2026-12-30T17:00:00Z")
        fx["odds_source"] = ""
        self.assertFalse(odds_provenance(fx)["eligible"])

    def test_missing_kickoff_is_ineligible(self):
        fx = self.fixture("2026-12-30T17:00:00Z")
        fx["kickoff_utc"] = None
        self.assertFalse(odds_provenance(fx)["eligible"])

    def test_non_finite_or_non_numeric_odds_are_ineligible(self):
        for odds in ([float("nan"), 3.2, 3.4], [float("inf"), 3.2, 3.4],
                     ["2.1", 3.2, 3.4], [1.0, 3.2, 3.4],
                     [10 ** 10000, 3.2, 3.4], [True, 3.2, 3.4]):
            fx = self.fixture("2026-12-30T17:00:00Z")
            fx["bookmakers"] = {"avg": odds}
            self.assertFalse(odds_provenance(fx)["eligible"], odds)


if __name__ == "__main__":
    unittest.main()
