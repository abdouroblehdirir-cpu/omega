import math
import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from omega.fetch import TeamResolver
from omega.settlement import build_result_index, build_settlement_diagnostics, resolve_result
from omega.validation import eligible_result_records
from omega.update import settle_ledger, live_record, build_live_entry, add_new_live_forecasts


class SettlementResolverTests(unittest.TestCase):
    def setUp(self):
        self.history = [
            {"comp": "P1", "date": "2026-12-22", "home": "Sporting Braga",
             "away": "Academico de Viseu", "hg": 2, "ag": 0,
             "_result_source": "feed-a", "_result_verification": "independently_verified"},
            {"comp": "P1", "date": "2026-12-22", "home": "Sporting Braga",
             "away": "Academico de Viseu", "hg": 2, "ag": 0,
             "_result_source": "feed-a", "_result_verification": "independently_verified"},
        ]
        self.index = build_result_index(self.history)
        self.resolver = TeamResolver(self.history)
        self.entry = {
            "comp": "P1", "date_eat": "2026-12-22",
            "home": "Sporting Braga", "away": "Academico de Viseu",
            "top_pick": {"pick": "1"}, "safest": {"pick": "1X"},
            "p1x2": [0.7, 0.2, 0.1],
        }

    def test_conflicted_and_unclassified_scores_are_excluded_from_result_index(self):
        rows = [
            dict(self.history[0], _result_verification="conflict", home="Conflict FC"),
            dict(self.history[0], _result_verification="unresolved_duplicate_secondary", home="Duplicate FC"),
            dict(self.history[0], _result_verification="secondary_candidate", home="Secondary FC"),
            dict(self.history[0], _result_verification="unknown", home="Unknown FC"),
        ]
        index = build_result_index(rows)
        indexed = index.get("P1", [])
        self.assertEqual(len(indexed), 2)
        self.assertEqual(
            {row["_result_verification"] for row in indexed},
            {"conflict", "unresolved_duplicate_secondary"},
        )
        self.assertNotIn("secondary_candidate", {
            row["_result_verification"] for row in indexed
        })

    def test_single_source_result_cannot_settle_a_live_forecast(self):
        rows = [dict(self.history[0], _result_verification="single_source")]
        result = resolve_result(self.entry, build_result_index(rows), self.resolver)
        self.assertEqual(result["status"], "not_found")
        self.assertEqual(result["reason"], "no_matching_result")

    def test_single_source_result_is_excluded_from_settlement_index(self):
        rows = [dict(self.history[0], _result_verification="single_source")]
        self.assertEqual(build_result_index(rows), {})

    def test_only_explicitly_eligible_provenance_enters_model_training(self):
        rows = [
            dict(self.history[0], _result_verification="single_source"),
            dict(self.history[0], _result_verification="independently_verified", date="2026-12-21"),
            dict(self.history[0], _result_verification="conflict", date="2026-12-20"),
            dict(self.history[0], _result_verification="unresolved_duplicate_secondary", date="2026-12-19"),
            dict(self.history[0], _result_verification="secondary_candidate", date="2026-12-18"),
            dict(self.history[0], _result_verification=None, date="2026-12-17"),
        ]
        eligible = eligible_result_records(rows)
        self.assertEqual([r["date"] for r in eligible], ["2026-12-22", "2026-12-21"])

    def test_unique_result_settles_and_preserves_provenance(self):
        result = resolve_result(self.entry, self.index, self.resolver)
        self.assertEqual(result["status"], "settled")
        self.assertEqual(result["score"], [2, 0])
        self.assertEqual(result["source"], "feed-a")
        self.assertEqual(result["verification"], "independently_verified")

    def test_future_forecast_cannot_match_a_prior_nearby_result(self):
        future_entry = dict(self.entry, date_eat="2026-12-24")
        result = resolve_result(
            future_entry, self.index, self.resolver, today_eat=date(2026, 12, 23)
        )
        self.assertEqual(result["status"], "not_found")
        self.assertEqual(result["reason"], "forecast_not_due")

    def test_result_after_today_cannot_settle_a_due_forecast(self):
        future_rows = [dict(self.history[0], date="2026-12-23")]
        result = resolve_result(
            self.entry, build_result_index(future_rows), self.resolver,
            today_eat=date(2026, 12, 22),
        )
        self.assertEqual(result["status"], "not_found")
        self.assertEqual(result["reason"], "no_matching_result")

    def test_live_forecast_cannot_settle_before_exact_utc_kickoff(self):
        pending = dict(
            self.entry, id="P1-before-kickoff", date_eat="2026-12-22",
            kickoff_utc="2026-12-22T18:00:00Z",
            status="pending", selection_eligible=True,
        )
        settled = settle_ledger(
            [pending], self.index, self.resolver, date(2026, 12, 22),
            datetime(2026, 12, 22, 17, 59, 59, tzinfo=timezone.utc),
        )
        self.assertEqual(settled[0]["status"], "pending")
        self.assertEqual(settled[0]["settlement_audit"]["reason"], "forecast_not_due_kickoff")

    def test_live_forecast_at_exact_utc_kickoff_is_not_settled(self):
        pending = dict(
            self.entry, id="P1-at-kickoff", date_eat="2026-12-22",
            kickoff_utc="2026-12-22T18:00:00Z",
            status="pending", selection_eligible=True,
        )
        settled = settle_ledger(
            [pending], self.index, self.resolver, date(2026, 12, 22),
            datetime(2026, 12, 22, 18, 0, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(settled[0]["status"], "pending")
        self.assertEqual(settled[0]["settlement_audit"]["reason"], "forecast_not_due_kickoff")

    def test_legacy_forecast_without_kickoff_time_waits_until_next_eat_day(self):
        pending = dict(
            self.entry, id="P1-legacy-same-day", date_eat="2026-12-22",
            status="pending", selection_eligible=True,
        )
        settled = settle_ledger(
            [pending], self.index, self.resolver, date(2026, 12, 22),
            datetime(2026, 12, 22, 23, 59, 59, tzinfo=timezone.utc),
        )
        self.assertEqual(settled[0]["status"], "pending")
        self.assertEqual(settled[0]["settlement_audit"]["reason"], "kickoff_time_unverified")

    def test_live_forecast_can_settle_after_exact_utc_kickoff(self):
        pending = dict(
            self.entry, id="P1-after-kickoff", date_eat="2026-12-22",
            kickoff_utc="2026-12-22T18:00:00Z",
            status="pending", selection_eligible=True,
        )
        settled = settle_ledger(
            [pending], self.index, self.resolver, date(2026, 12, 22),
            datetime(2026, 12, 22, 18, 0, 1, tzinfo=timezone.utc),
        )
        self.assertEqual(settled[0]["status"], "settled")

    def test_future_forecast_remains_pending_in_live_ledger(self):
        pending = dict(
            self.entry, id="P1-future", date_eat="2026-12-24",
            status="pending", selection_eligible=True,
        )
        settled = settle_ledger(
            [pending], self.index, self.resolver, date(2026, 12, 23),
            datetime(2026, 12, 23, tzinfo=timezone.utc),
        )
        self.assertEqual(settled[0]["status"], "pending")
        self.assertEqual(
            settled[0]["settlement_audit"]["reason"], "kickoff_time_unverified"
        )

    def test_future_forecast_diagnostics_do_not_offer_prior_result_candidate(self):
        pending = dict(
            self.entry, id="P1-future-diagnostic",
            date_eat="2026-12-24", status="pending",
        )
        report = build_settlement_diagnostics(
            [pending], self.index, self.resolver, today_eat=date(2026, 12, 23)
        )
        self.assertEqual(report["not_found"], 1)
        self.assertEqual(report["entries"][0]["reason"], "forecast_not_due")
        self.assertEqual(report["entries"][0]["candidate_count"], 0)

    def test_team_name_variant_resolves_only_when_identity_is_unique(self):
        entry = dict(self.entry, home="Sporting-Braga")
        result = resolve_result(entry, self.index, self.resolver)
        self.assertEqual(result["status"], "settled")

    def test_conflicting_scores_are_ambiguous(self):
        rows = self.history + [dict(self.history[0], hg=1, ag=0)]
        result = resolve_result(self.entry, build_result_index(rows), self.resolver)
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["reason"], "multiple_result_candidates")

    def test_adjacent_date_candidates_are_not_silently_selected(self):
        rows = self.history[:1] + [dict(self.history[0], date="2026-12-23")]
        result = resolve_result(self.entry, build_result_index(rows), self.resolver)
        self.assertEqual(result["status"], "ambiguous")

    def test_distinct_same_provider_event_ids_block_same_day_same_score_fallback(self):
        rows = [
            dict(self.history[0], _provider_event_ids={"openligadb": "event-100"}),
            dict(self.history[0], _provider_event_ids={"openligadb": "event-200"}),
        ]
        result = resolve_result(
            dict(self.entry, source_evidence=[]),
            build_result_index(rows),
            self.resolver,
        )
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["reason"], "multiple_result_event_identities")
        self.assertEqual(result["candidate_count"], 2)

    def test_exact_event_id_with_reversed_home_away_is_not_settled(self):
        reversed_row = dict(
            self.history[0], home="Academico de Viseu", away="Sporting Braga",
            _provider_event_ids={"openligadb": "match-77"},
        )
        entry = dict(self.entry, source_evidence=[{
            "provider": "openligadb", "provider_event_id": "match-77",
        }])
        result = resolve_result(
            entry, build_result_index([reversed_row]),
            TeamResolver([reversed_row]),
        )
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["reason"], "provider_event_team_mismatch")

    def test_date_fallback_does_not_match_reversed_home_away_result(self):
        reversed_row = dict(
            self.history[0], home="Academico de Viseu", away="Sporting Braga",
        )
        result = resolve_result(
            dict(self.entry, source_evidence=[]),
            build_result_index([reversed_row]),
            TeamResolver([reversed_row]),
        )
        self.assertEqual(result["status"], "not_found")
        self.assertEqual(result["reason"], "no_matching_result")

    def test_rescheduled_event_id_blocks_stale_in_window_date_fallback(self):
        original = dict(
            self.history[0],
            _provider_event_ids={"openligadb": "match-42"},
        )
        rescheduled = dict(
            self.history[0],
            date="2027-01-05",
            _provider_event_ids={"openligadb_verification": "match-42"},
        )
        entry = dict(self.entry, source_evidence=[])
        result = resolve_result(
            entry, build_result_index([original, rescheduled]), self.resolver,
            today_eat=date(2027, 1, 6),
        )
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["reason"], "rescheduled_event_has_competing_dates")
        self.assertEqual(result["candidate_dates"], ["2026-12-22", "2027-01-05"])

    def test_conflicted_result_provenance_does_not_settle(self):
        rows = [dict(self.history[0], _result_verification="conflict")]
        result = resolve_result(self.entry, build_result_index(rows), self.resolver)
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["reason"], "result_provenance_conflict")

    def test_unresolved_duplicate_provenance_does_not_settle(self):
        rows = [dict(self.history[0], _result_verification="unresolved_duplicate_secondary")]
        result = resolve_result(self.entry, build_result_index(rows), self.resolver)
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["reason"], "result_provenance_conflict")

    def test_conflicting_result_event_identity_blocks_exact_id_settlement(self):
        row = dict(self.history[0], _result_verification="independently_verified",
                   _provider_event_id_conflicts=["openligadb"])
        entry = dict(self.entry, source_evidence=[{
            "source": "openligadb", "provider": "openligadb",
            "provider_event_id": "match-42",
        }])
        result = resolve_result(entry, build_result_index([row]), self.resolver)
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["reason"], "provider_event_identity_conflict")

    def test_multiple_provider_event_ids_for_one_result_are_one_unique_match(self):
        row = dict(
            self.history[0],
            _provider_event_ids={"openligadb": "match-42", "provider-b": "event-99"},
        )
        entry = dict(self.entry, source_evidence=[
            {"provider": "openligadb", "provider_event_id": "match-42"},
            {"provider": "provider-b", "provider_event_id": "event-99"},
        ])
        result = resolve_result(entry, build_result_index([row]), self.resolver)
        self.assertEqual(result["status"], "settled")
        self.assertEqual(result["score"], [2, 0])
        self.assertEqual(result["identity_match"], "provider_event_id")
        self.assertEqual(result["identity_provider"], "openligadb,provider_b")

    def test_conflicting_result_event_identity_blocks_date_fallback(self):
        row = dict(self.history[0], _result_verification="independently_verified",
                   _provider_event_id_conflicts=["openligadb"])
        entry = dict(self.entry, source_evidence=[])
        result = resolve_result(entry, build_result_index([row]), self.resolver)
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["reason"], "result_provenance_conflict")

    def test_unresolved_primary_duplicate_remains_visible_and_does_not_settle(self):
        rows = [dict(self.history[0], _result_verification="unresolved_duplicate_primary")]
        index = build_result_index(rows)
        self.assertEqual(len(index["P1"]), 1)
        result = resolve_result(self.entry, index, self.resolver)
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["reason"], "result_provenance_conflict")

    def test_malformed_conflicted_result_remains_visible_for_manual_review(self):
        rows = [dict(self.history[0], hg="not-a-score",
                     _result_verification="conflict")]
        index = build_result_index(rows)
        self.assertEqual(len(index["P1"]), 1)
        result = resolve_result(self.entry, index, self.resolver)
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["reason"], "result_provenance_conflict")
        self.assertEqual(result["invalid_score_candidate_count"], 1)
        self.assertEqual(result["candidate_scores"], [])

    def test_old_malformed_conflicted_result_is_not_auto_voided(self):
        rows = [dict(self.history[0], ag=None, _result_verification="conflict")]
        pending = dict(self.entry, id="P1-malformed-conflict-old", status="pending",
                       selection_eligible=True)
        settled = settle_ledger(
            [pending], build_result_index(rows), self.resolver, date(2027, 1, 5),
            datetime(2027, 1, 5, tzinfo=timezone.utc),
        )
        self.assertEqual(settled[0]["status"], "pending")
        self.assertEqual(settled[0]["settlement_audit"]["reason"],
                         "result_provenance_conflict")

    def test_old_unresolved_primary_duplicate_is_not_auto_voided(self):
        rows = [dict(self.history[0], _result_verification="unresolved_duplicate_primary")]
        pending = dict(self.entry, id="P1-unresolved-primary-old", status="pending",
                       selection_eligible=True)
        settled = settle_ledger(
            [pending], build_result_index(rows), self.resolver, date(2027, 1, 5),
            datetime(2027, 1, 5, tzinfo=timezone.utc),
        )
        self.assertEqual(settled[0]["status"], "pending")
        self.assertEqual(settled[0]["settlement_audit"]["reason"],
                         "result_provenance_conflict")

    def test_competition_mismatch_does_not_settle(self):
        rows = [dict(self.history[0], comp="E2")]
        result = resolve_result(self.entry, build_result_index(rows), self.resolver)
        self.assertEqual(result["status"], "not_found")

    def test_unresolved_team_identity_does_not_settle(self):
        entry = dict(self.entry, home="Unknown Athletic")
        result = resolve_result(entry, self.index, self.resolver)
        self.assertEqual(result["status"], "not_found")
        self.assertEqual(result["reason"], "team_identity_unresolved")

    def test_invalid_date_is_rejected(self):
        entry = dict(self.entry, date_eat="not-a-date")
        result = resolve_result(entry, self.index, self.resolver)
        self.assertEqual(result["reason"], "invalid_forecast_date")

    def test_diagnostics_explain_pending_entry_without_mutating_it(self):
        pending = dict(self.entry, id="P1-test", status="pending")
        report = build_settlement_diagnostics([pending], self.index, self.resolver)
        self.assertEqual(report["total_pending_checked"], 1)
        self.assertEqual(report["would_settle"], 1)
        self.assertEqual(report["entries"][0]["candidate_count"], 2)
        self.assertEqual(pending["status"], "pending")
        self.assertNotIn("score", pending)

    def test_diagnostics_report_missing_result_reason(self):
        pending = dict(self.entry, id="P1-missing", status="pending", home="Unknown Athletic")
        report = build_settlement_diagnostics([pending], self.index, self.resolver)
        self.assertEqual(report["not_found"], 1)
        self.assertEqual(report["entries"][0]["reason"], "team_identity_unresolved")
        self.assertEqual(report["entries"][0]["candidate_count"], 0)

    def test_diagnostics_classify_old_unmatched_forecast_as_overdue(self):
        pending = dict(self.entry, id="P1-overdue", status="pending")
        report = build_settlement_diagnostics(
            [pending], {}, self.resolver, today_eat=date(2027, 1, 5)
        )
        self.assertEqual(report["delayed_or_overdue"], 1)
        self.assertEqual(report["entries"][0]["age_days"], 14)
        self.assertEqual(report["entries"][0]["lifecycle"], "overdue")

    def test_ambiguous_old_forecast_is_flagged_for_review(self):
        rows = self.history[:1] + [dict(self.history[0], hg=1, ag=0)]
        pending = dict(self.entry, id="P1-ambiguous", status="pending")
        report = build_settlement_diagnostics(
            [pending], build_result_index(rows), self.resolver,
            today_eat=date(2027, 1, 5)
        )
        self.assertEqual(report["needs_review"], 1)
        self.assertEqual(report["entries"][0]["lifecycle"], "ambiguous_review")

    def test_ambiguous_old_forecast_is_not_auto_voided(self):
        rows = self.history[:1] + [dict(self.history[0], hg=1, ag=0)]
        pending = dict(self.entry, id="P1-ambiguous-old", status="pending", selection_eligible=True)
        settled = settle_ledger(
            [pending], build_result_index(rows), self.resolver, date(2027, 1, 5),
            datetime(2027, 1, 5, tzinfo=timezone.utc),
        )
        self.assertEqual(settled[0]["status"], "pending")
        self.assertEqual(settled[0]["settlement_audit"]["status"], "ambiguous")

    def test_legacy_ineligible_forecast_is_not_settled(self):
        pending = dict(self.entry, id="P1-legacy", status="pending")
        settled = settle_ledger(
            [pending], self.index, self.resolver, date(2027, 1, 5),
            datetime(2027, 1, 5, tzinfo=timezone.utc),
        )
        self.assertEqual(settled[0]["status"], "pending")
        self.assertNotIn("settlement_audit", settled[0])

    def test_old_unmatched_forecast_is_voided_only_after_fourteen_days(self):
        pending = dict(self.entry, id="P1-expired", status="pending", selection_eligible=True)
        settled = settle_ledger(
            [pending], {}, self.resolver, date(2027, 1, 6),
            datetime(2027, 1, 6, tzinfo=timezone.utc),
        )
        self.assertEqual(settled[0]["status"], "void")
        self.assertEqual(settled[0]["void_reason"], "no_result_after_14_days")

    def test_diagnostics_ignore_non_pending_entries(self):
        settled = dict(self.entry, status="settled")
        report = build_settlement_diagnostics([settled], self.index, self.resolver)
        self.assertEqual(report["total_pending_checked"], 0)
        self.assertEqual(report["entries"], [])




class LiveForecastSnapshotLifecycleTests(unittest.TestCase):
    def fixture(self, **changes):
        fixture = {
            "id": "P1-immutable-snapshot",
            "date_eat": "2026-12-30",
            "kickoff_eat": "2026-12-30 18:00",
            "kickoff_utc": "2026-12-30T15:00:00Z",
            "comp": "P1", "league_en": "Primeira Liga", "league_fr": "Liga Portugal",
            "home": "Home FC", "away": "Away FC", "selection_eligible": True,
            "top_pick": {"pick": "1", "p": 0.61},
            "safest": {"pick": "1X", "p": 0.82},
            "probs": {"1x2": [0.61, 0.23, 0.16]},
            "books": [{"key": "avg", "odds": [1.8, 3.5, 4.2]}],
        }
        fixture.update(changes)
        return fixture

    def test_new_entry_separates_snapshot_time_from_scheduled_freeze_boundary(self):
        now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
        entry = build_live_entry(self.fixture(), now)
        self.assertEqual(entry["added_utc"], "2026-12-29T12:00:00Z")
        self.assertEqual(entry["forecast_snapshot_utc"], "2026-12-29T12:00:00Z")
        self.assertEqual(entry["scheduled_freeze_utc"], "2026-12-30T15:00:00Z")
        self.assertEqual(entry["kickoff_utc"], entry["scheduled_freeze_utc"])
        self.assertEqual(entry["p1x2"], [0.61, 0.23, 0.16])

    def test_new_entry_preserves_provider_event_identity_evidence(self):
        evidence = [{
            "source": "openligadb", "provider": "openligadb",
            "observed": "2026-12-30T15:00:00Z",
            "provider_event_id": "match-42",
        }]
        entry = build_live_entry(
            self.fixture(source_evidence=evidence),
            datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(entry["source_evidence"], evidence)


    def test_refresh_never_overwrites_existing_fixture_snapshot(self):
        now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
        original = build_live_entry(self.fixture(), now)
        original_copy = dict(original)
        revised_fixture = self.fixture(
            top_pick={"pick": "2", "p": 0.99},
            safest={"pick": "2", "p": 0.99},
            probs={"1x2": [0.01, 0.0, 0.99]},
            kickoff_utc="2026-12-30T16:00:00Z",
        )
        refreshed = add_new_live_forecasts(
            [original], [revised_fixture], datetime(2026, 12, 29, 13, 0, tzinfo=timezone.utc)
        )
        self.assertEqual(len(refreshed), 1)
        self.assertEqual(refreshed[0], original_copy)

    def test_ineligible_fixture_is_not_added_to_live_ledger(self):
        result = add_new_live_forecasts(
            [], [self.fixture(selection_eligible=False)],
            datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(result, [])



class LiveLedgerScoringTests(unittest.TestCase):
    def test_settlement_writes_logloss_required_by_live_record(self):
        history = [{
            "comp": "P1", "date": "2026-12-22", "home": "Sporting Braga",
            "away": "Academico de Viseu", "hg": 2, "ag": 0,
            "_result_source": "feed-a", "_result_verification": "independently_verified",
        }]
        resolver = TeamResolver(history)
        index = build_result_index(history)
        entry = {
            "id": "P1-live-score-test", "status": "pending", "selection_eligible": True, "comp": "P1",
            "date_eat": "2026-12-22", "home": "Sporting Braga",
            "away": "Academico de Viseu", "top_pick": {"pick": "1"},
            "safest": {"pick": "1X"}, "p1x2": [0.7, 0.2, 0.1],
        }
        settled = settle_ledger(
            [entry], index, resolver, date(2026, 12, 24),
            datetime(2026, 12, 24, tzinfo=timezone.utc),
        )
        self.assertEqual(settled[0]["status"], "settled", f"settlement audit: {settled[0].get('settlement_audit')}")
        self.assertAlmostEqual(settled[0]["logloss"], -math.log(0.7), places=4)
        record = live_record(settled, date(2026, 12, 24))
        self.assertEqual(record["settled"], 1)
        self.assertAlmostEqual(record["logloss"], -math.log(0.7), places=4)


if __name__ == "__main__":
    unittest.main()


class LiveLedgerMetricIntegrityTests(unittest.TestCase):
    def valid_entry(self):
        return {
            "status": "settled", "selection_eligible": True,
            "settlement_verification": "independently_verified", "date_eat": "2026-12-22",
            "score": [2, 0], "p1x2": [0.7, 0.2, 0.1],
            "top_hit": True, "safest_hit": True, "brier": 0.14,
            "logloss": -math.log(0.7),
        }

    def test_live_record_counts_only_complete_provenance_labelled_settlements(self):
        valid = self.valid_entry()
        missing_provenance = dict(valid, settlement_verification=None)
        invalid_score = dict(valid, score=[2, -1])
        invalid_probability = dict(valid, p1x2=[0.7, 0.7, 0.1])
        invalid_metric = dict(valid, logloss=float("nan"))
        record = live_record(
            [valid, missing_provenance, invalid_score, invalid_probability, invalid_metric],
            date(2026, 12, 24),
        )
        self.assertEqual(record["settled"], 1)
        self.assertEqual(record["hits"], 1)
        self.assertAlmostEqual(record["logloss"], -math.log(0.7), places=4)

    def test_live_record_rejects_boolean_or_string_metrics_and_noncanonical_dates(self):
        cases = [
            dict(self.valid_entry(), brier=True),
            dict(self.valid_entry(), logloss=False),
            dict(self.valid_entry(), brier="0.14"),
            dict(self.valid_entry(), p1x2=["0.7", 0.2, 0.1]),
            dict(self.valid_entry(), date_eat="20261222"),
        ]
        for invalid in cases:
            with self.subTest(entry=invalid):
                record = live_record([invalid], date(2026, 12, 24))
                self.assertEqual(record["settled"], 0)
                self.assertIsNone(record["hit_rate"])

    def test_live_record_returns_no_metrics_when_all_settlements_fail_integrity(self):
        invalid = dict(self.valid_entry(), settlement_verification="conflict")
        record = live_record([invalid], date(2026, 12, 24))
        self.assertEqual(record["settled"], 0)
        self.assertIsNone(record["hit_rate"])
        self.assertIsNone(record["brier"])
        self.assertIsNone(record["logloss"])


class LiveMetricValidationFlagTests(unittest.TestCase):
    def test_live_record_marks_its_aggregates_as_validated(self):
        record = live_record([], date(2026, 12, 25))
        self.assertIs(record["metrics_validated"], True)


class LiveLedgerOddsMetricSuppressionTests(unittest.TestCase):
    def test_legacy_unverified_clv_fields_never_enter_public_metrics(self):
        entry = {
            "status": "settled", "selection_eligible": True,
            "settlement_verification": "independently_verified",
            "date_eat": "2026-12-22", "score": [2, 0],
            "p1x2": [0.7, 0.2, 0.1], "top_hit": True,
            "safest_hit": True, "brier": 0.14,
            "logloss": -math.log(0.7),
            # Legacy fields are intentionally untrusted: retrieval/poll times
            # are not bookmaker quote timestamps or verified closing prices.
            "open_odds_avg": [1.8, 3.5, 4.2],
            "closing_odds_avg": [1.7, 3.6, 4.4],
            "clv": 0.125,
        }
        record = live_record([entry], date(2026, 12, 24))
        self.assertEqual(record["settled"], 1)
        self.assertNotIn("clv", record)
        self.assertNotIn("clv_n", record)
        self.assertNotIn("clv_avg", record)
        self.assertNotIn("clv_avg", record["rolling"]["d30"])

