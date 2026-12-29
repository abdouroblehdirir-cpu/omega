import sys
import unittest
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from unittest.mock import patch

from omega import fetch
from omega.update import feed_audit_fields, pipeline_quality, source_audit_fields


class KickoffTimezoneConversionTests(unittest.TestCase):
    def test_valid_standard_and_daylight_times_convert_to_utc(self):
        self.assertEqual(fetch.to_utc("2026-01-15", "12:30", "Europe/London"),
                         "2026-01-15T12:30:00Z")
        self.assertEqual(fetch.to_utc("2026-07-15", "12:30", "Europe/London"),
                         "2026-07-15T11:30:00Z")

    def test_nonexistent_dst_wall_time_is_rejected(self):
        self.assertIsNone(fetch.to_utc("2026-03-29", "01:30", "Europe/London"))

    def test_ambiguous_dst_wall_time_is_rejected(self):
        self.assertIsNone(fetch.to_utc("2026-10-25", "01:30", "Europe/London"))

    def test_invalid_clock_values_are_rejected(self):
        for clock in ("24:00", "12:60", "12:3", "not-a-time"):
            with self.subTest(clock=clock):
                self.assertIsNone(fetch.to_utc("2026-07-15", clock, "Europe/London"))


class SourceFreshnessAuditTests(unittest.TestCase):
    def test_pipeline_quality_marks_partial_or_failed_sources_degraded(self):
        history = {"ok": 9, "total": 10, "errors": ["one history feed failed"]}
        fixtures = {
            "openfootball": {"ok": True, "feed_status": "partial"},
            "football-data": {"ok": True, "fixtures": 12},
        }
        result = pipeline_quality(history, fixtures, True)
        self.assertEqual(result["pipeline_status"], "degraded")
        self.assertIn("historical_feed_errors", result["pipeline_issues"])
        self.assertIn("historical_feeds_incomplete", result["pipeline_issues"])
        self.assertIn("fixture_source:openfootball", result["pipeline_issues"])

    def test_pipeline_quality_does_not_confuse_completed_snapshot_with_gate_pass(self):
        result = pipeline_quality(
            {"ok": 10, "total": 10, "errors": []},
            {"football-data": {"ok": True, "fixtures": 12}},
            False,
        )
        self.assertEqual(result["pipeline_status"], "degraded")
        self.assertEqual(result["pipeline_issues"], ["model_or_fixture_gate_failed"])

    def test_pipeline_quality_is_healthy_only_when_all_checks_are_clean(self):
        result = pipeline_quality(
            {"ok": 10, "total": 10, "errors": []},
            {"openfootball": {"ok": True, "feed_status": "complete"}},
            True,
        )
        self.assertEqual(result, {"pipeline_status": "healthy", "pipeline_issues": []})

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

    def test_cache_rejects_future_dated_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            cache_dir = Path(directory)
            cache_file = cache_dir / "history.csv"
            cache_file.write_text("stale", encoding="utf-8")
            os.utime(cache_file, (2000000, 2000000))
            with (
                patch.object(fetch.C, "CACHE_DIR", cache_dir),
                patch.object(fetch.time, "time", return_value=1996400),
                patch.object(fetch, "http_get", return_value="fresh"),
            ):
                self.assertEqual(fetch.cached_get("https://example.test/data", "history.csv"), "fresh")
            self.assertEqual(cache_file.read_text(encoding="utf-8"), "fresh")

    def test_cache_unreadable_entry_is_refetched(self):
        with tempfile.TemporaryDirectory() as directory:
            cache_dir = Path(directory)
            cache_file = cache_dir / "history.csv"
            cache_file.write_text("old", encoding="utf-8")
            with (
                patch.object(fetch.C, "CACHE_DIR", cache_dir),
                patch.object(Path, "read_text", side_effect=UnicodeError("bad cache encoding")),
                patch.object(fetch, "http_get", return_value="fresh") as request,
            ):
                self.assertEqual(fetch.cached_get("https://example.test/data", "history.csv"), "fresh")
            request.assert_called_once_with("https://example.test/data")
            self.assertEqual(cache_file.read_text(encoding="utf-8"), "fresh")

    def test_cache_does_not_fall_back_to_stale_data_after_request_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            cache_dir = Path(directory)
            cache_file = cache_dir / "history.csv"
            cache_file.write_text("old", encoding="utf-8")
            os.utime(cache_file, (1000000, 1000000))
            with (
                patch.object(fetch.C, "CACHE_DIR", cache_dir),
                patch.object(fetch.time, "time", return_value=2000000),
                patch.object(fetch, "http_get", side_effect=RuntimeError("offline")),
            ):
                with self.assertRaisesRegex(RuntimeError, "offline"):
                    fetch.cached_get("https://example.test/data", "history.csv")
            self.assertEqual(cache_file.read_text(encoding="utf-8"), "old")

    def test_cache_refresh_replaces_file_with_complete_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            cache_dir = Path(directory)
            cache_file = cache_dir / "history.csv"
            cache_file.write_text("old", encoding="utf-8")
            with (
                patch.object(fetch.C, "CACHE_DIR", cache_dir),
                patch.object(fetch, "http_get", return_value="new-complete-payload"),
            ):
                result = fetch.cached_get("https://example.test/data", "history.csv", fresh=True)
            self.assertEqual(result, "new-complete-payload")
            self.assertEqual(cache_file.read_text(encoding="utf-8"), "new-complete-payload")
            self.assertEqual(sorted(p.name for p in cache_dir.iterdir()), ["history.csv"])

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




class FixtureFeedSchemaTests(unittest.TestCase):
    def test_football_data_fixture_feed_rejects_html_success_page(self):
        with patch("omega.fetch.http_get", return_value="<html>temporary error</html>"):
            with self.assertRaisesRegex(ValueError, "football-data fixtures: invalid CSV schema"):
                fetch.fetch_fd_fixtures()

    def test_football_data_fixture_feed_accepts_valid_empty_csv(self):
        payload = "Div,Date,HomeTeam,AwayTeam,Time,AvgH,AvgD,AvgA\\n"
        with patch("omega.fetch.http_get", return_value=payload):
            self.assertEqual(fetch.fetch_fd_fixtures(), [])


class HistoricalOddsIntegrityTests(unittest.TestCase):
    def test_odds_triplet_never_mixes_families(self):
        row = {
            "AvgH": "1.80", "AvgD": "", "AvgA": "4.20",
            "BbAvH": "1.91", "BbAvD": "3.40", "BbAvA": "4.10",
        }
        self.assertEqual(fetch._odds_triplet(row, (
            ("AvgH", "AvgD", "AvgA"), ("BbAvH", "BbAvD", "BbAvA"),
        )), [1.91, 3.4, 4.1])

    def test_odds_triplet_returns_missing_when_no_complete_family(self):
        row = {"AvgH": "1.8", "AvgD": "3.4", "BbAvA": "4.1"}
        self.assertEqual(fetch._odds_triplet(row, (
            ("AvgH", "AvgD", "AvgA"), ("BbAvH", "BbAvD", "BbAvA"),
        )), [None, None, None])

    def test_non_finite_odds_are_rejected(self):
        for value in ("nan", "inf", "-inf", "0", "0.99", "bad"):
            self.assertIsNone(fetch._num({"odd": value}, ("odd",)))
        self.assertEqual(fetch._num({"odd": "1.50"}, ("odd",)), 1.5)

    def test_historical_parser_keeps_average_and_maximum_families_separate(self):
        csv_text = (
            "Date,HomeTeam,AwayTeam,FTHG,FTAG,AvgH,AvgD,AvgA,MaxH,MaxD,MaxA,B365H,B365D,B365A\n"
            "01/08/2026,Home,Away,2,1,1.80,,4.20,1.75,3.50,4.50,1.85,3.40,4.30\n"
        )
        with patch.dict(fetch.C.MAIN_LEAGUES, {"E0": ("England", "Angleterre", "England", "Angleterre")}):
            row = fetch._parse_fd_season(csv_text, "E0")[0]
        self.assertEqual([row["odd_h"], row["odd_d"], row["odd_a"]], [None, None, None])
        self.assertEqual([row["max_h"], row["max_d"], row["max_a"]], [1.75, 3.5, 4.5])
        self.assertEqual([row["b365_h"], row["b365_d"], row["b365_a"]], [1.85, 3.4, 4.3])

if __name__ == "__main__":
    unittest.main()
