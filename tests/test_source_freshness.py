import sys
import unittest
import json
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from unittest.mock import patch

from omega import fetch
from omega.update import feed_audit_fields, source_audit_fields


class SourceFreshnessAuditTests(unittest.TestCase):
    def test_historical_csv_schema_accepts_valid_header_without_rows(self):
        fetch._validate_fd_csv_schema(
            "Date,HomeTeam,AwayTeam,FTHG,FTAG\n",
            ("Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"),
            "test season",
        )

    def test_historical_csv_schema_rejects_html_error_page(self):
        with self.assertRaisesRegex(ValueError, "invalid CSV schema"):
            fetch._validate_fd_csv_schema(
                "<html><body>Service unavailable</body></html>",
                ("Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"),
                "test season",
            )

    def test_historical_csv_schema_rejects_missing_required_columns(self):
        with self.assertRaisesRegex(ValueError, "FTAG"):
            fetch._validate_fd_csv_schema(
                "Date,HomeTeam,AwayTeam,FTHG\n",
                ("Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"),
                "test season",
            )

    def test_fetch_history_counts_html_success_response_as_failed_job(self):
        with (
            patch.object(fetch.C, "MAIN_LEAGUES", {"E0": ("England", "Angleterre", "England", "Angleterre")}),
            patch.object(fetch.C, "SEASONS", ["2627"]),
            patch.object(fetch.C, "EXTRA_COUNTRIES", {}),
            patch.object(fetch, "cached_get", return_value="<html>temporarily unavailable</html>"),
            patch.object(fetch, "reconcile_openligadb_history", side_effect=lambda rows, **kwargs: (rows, {})),
            patch.object(fetch, "reconcile_openfootball_history", side_effect=lambda rows, **kwargs: (rows, {})),
        ):
            matches, competitions, status = fetch.fetch_history(log=lambda *_: None)
        self.assertEqual(matches, [])
        self.assertEqual(competitions, {})
        self.assertEqual(status["ok"], 0)
        self.assertEqual(status["total"], 1)
        self.assertIn("invalid CSV schema", status["errors"][0])

    def test_historical_csv_schema_accepts_utf8_bom(self):
        fetch._validate_fd_csv_schema(
            chr(0xFEFF) + "Date,HomeTeam,AwayTeam,FTHG,FTAG\n",
            ("Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"),
            "test season",
        )

    def test_direct_request_does_not_claim_upstream_freshness(self):
        result = source_audit_fields()
        self.assertEqual(result["freshness"], "unknown")
        self.assertEqual(result["freshness_basis"], "network_request")
        self.assertTrue(result["checked_at"].endswith("Z"))
        self.assertNotIn("max_cache_age_hours", result)

    def test_cache_policy_does_not_claim_upstream_freshness(self):
        result = source_audit_fields(12)
        self.assertEqual(result["freshness"], "unknown")
        self.assertEqual(result["freshness_basis"], "cache_policy")
        self.assertEqual(result["max_cache_age_hours"], 12)

    def test_feed_audit_distinguishes_complete_partial_and_unavailable(self):
        self.assertEqual(feed_audit_fields({"attempted": 3, "succeeded": 3, "failed": 0})["feed_status"], "complete")
        partial = feed_audit_fields({"attempted": 3, "succeeded": 2, "failed": 1})
        self.assertEqual(partial["feed_status"], "partial")
        self.assertEqual(partial["feeds_failed"], 1)
        self.assertEqual(feed_audit_fields({"attempted": 3, "succeeded": 0, "failed": 3})["feed_status"], "unavailable")

    def test_feed_audit_exposes_received_and_emitted_fixture_counts(self):
        result = feed_audit_fields({
            "attempted": 2, "succeeded": 2, "failed": 0,
            "records_seen": 7, "fixtures_emitted": 3,
        })
        self.assertEqual(result["feed_status"], "complete")
        self.assertEqual(result["records_seen"], 7)
        self.assertEqual(result["fixtures_emitted"], 3)

    def test_openfootball_fetch_reports_partial_feed_failure(self):
        feeds = {"one.json": ("E0", "UTC"), "two.json": ("E1", "UTC")}
        responses = ['{"matches": []}', RuntimeError("simulated outage")]

        def fake_get(url):
            response = responses.pop(0)
            if isinstance(response, Exception):
                raise response
            return response

        audit = {}
        with patch.object(fetch.C, "OPENFOOTBALL", feeds), patch.object(fetch, "http_get", side_effect=fake_get):
            result = fetch.fetch_openfootball(audit=audit)
        self.assertEqual(result, [])
        self.assertEqual(audit, {"attempted": 2, "succeeded": 1, "failed": 1, "records_seen": 0, "fixtures_emitted": 0})

    def test_fixturedownload_rejects_malformed_records_as_failed_feed(self):
        with patch.object(fetch, "FIXTUREDOWNLOAD", {"one": "E0"}), patch.object(fetch, "http_get", return_value='[1, "bad"]'):
            audit = {}
            self.assertEqual(fetch.fetch_fixturedownload(audit=audit), [])
        self.assertEqual(audit, {"attempted": 1, "succeeded": 0, "failed": 1, "records_seen": 0, "fixtures_emitted": 0})

    def test_tsdb_next_accepts_empty_events_but_rejects_invalid_events(self):
        with patch.object(fetch, "TSDB_NEXT_LEAGUES", {"1": "E0"}), patch.object(fetch, "http_get", return_value='{"events": null}'):
            audit = {}
            self.assertEqual(fetch.fetch_tsdb_next(audit=audit), [])
        self.assertEqual(audit, {"attempted": 1, "succeeded": 1, "failed": 0, "records_seen": 0, "fixtures_emitted": 0})
        with patch.object(fetch, "TSDB_NEXT_LEAGUES", {"1": "E0"}), patch.object(fetch, "http_get", return_value='{"events": "invalid"}'):
            audit = {}
            self.assertEqual(fetch.fetch_tsdb_next(audit=audit), [])
        self.assertEqual(audit, {"attempted": 1, "succeeded": 0, "failed": 1, "records_seen": 0, "fixtures_emitted": 0})

    def test_tsdb_daily_rejects_invalid_events_shape(self):
        with patch.object(fetch.C, "TSDB_DAYS_AHEAD", 0), patch.object(fetch, "http_get", return_value='{"events": {}}'):
            audit = {}
            result = fetch.fetch_tsdb(datetime(2026, 12, 25), audit=audit)
        self.assertEqual(result, [])
        self.assertEqual(audit, {"attempted": 1, "succeeded": 0, "failed": 1, "records_seen": 0, "fixtures_emitted": 0})

    def test_fixture_field_validation_rejects_bad_dates_blank_and_same_teams(self):
        self.assertTrue(fetch._valid_fixture_fields("2026-12-25", "Home FC", "Away FC"))
        self.assertFalse(fetch._valid_fixture_fields("2026-19-25", "Home FC", "Away FC"))
        self.assertFalse(fetch._valid_fixture_fields("2026-12-25", "", "Away FC"))
        self.assertFalse(fetch._valid_fixture_fields("2026-12-25", "Same FC", "Same FC"))

    def test_utc_timestamp_validation_requires_real_canonical_timestamp(self):
        self.assertTrue(fetch._valid_utc_timestamp("2026-12-25T18:30:00Z"))
        self.assertFalse(fetch._valid_utc_timestamp("2026-19-25T18:30:00Z"))
        self.assertFalse(fetch._valid_utc_timestamp("2026-12-25T18:30:00"))
        self.assertFalse(fetch._valid_utc_timestamp("2026-12-25T25:30:00Z"))

    def test_openfootball_skips_invalid_fixture_identity_fields(self):
        payload = json.dumps({"matches": [
            {"date": "2026-12-25", "team1": "Home FC", "team2": "Away FC"},
            {"date": "2026-19-25", "team1": "Home FC", "team2": "Away FC"},
            {"date": "2026-12-25", "team1": "", "team2": "Away FC"},
            {"date": "2026-12-25", "team1": "Same FC", "team2": "Same FC"},
        ]})
        with patch.object(fetch.C, "OPENFOOTBALL", {"one.json": ("E0", "UTC")}), patch.object(fetch, "http_get", return_value=payload):
            audit = {}
            rows = fetch.fetch_openfootball(audit=audit)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["raw_home"], rows[0]["raw_away"]), ("Home FC", "Away FC"))
        self.assertEqual(audit, {"attempted": 1, "succeeded": 1, "failed": 0, "records_seen": 4, "fixtures_emitted": 1})

    def test_failed_provider_is_unavailable(self):
        result = source_audit_fields(available=False)
        self.assertEqual(result["freshness"], "unavailable")
        self.assertEqual(result["freshness_basis"], "request_failed")
        self.assertTrue(result["checked_at"].endswith("Z"))


if __name__ == "__main__":
    unittest.main()
