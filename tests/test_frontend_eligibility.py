from pathlib import Path


def test_ineligible_fixture_detail_hides_actionable_picks_and_value_edges():
    source = (Path(__file__).parents[1] / "assets/js/prediction.js").read_text(
        encoding="utf-8"
    )
    card_start = source.index("function card(f)")
    card_end = source.index("\n  function ", card_start + 1)
    card = source[card_start:card_end]

    assert "const eligible = f.selection_eligible === true;" in card
    assert '(eligible && f.odds_provenance && f.odds_provenance.eligible === true ? (f.value || []) : [])' in card
    assert '(eligible\n          ? \'<div class="picks-row">\'' in card
    assert 'esc(eligible ? t("no_value") : t("b_not_eligible"))' in card
    assert 't("b_not_eligible")' in card


def test_unverified_rated_fixtures_can_still_show_model_probabilities_as_analysis():
    source = (Path(__file__).parents[1] / "assets/js/prediction.js").read_text(
        encoding="utf-8"
    )
    card_start = source.index("function card(f)")
    card_end = source.index("\n  function ", card_start + 1)
    card = source[card_start:card_end]

    # Probabilities remain visible as model analysis; recommendation-like picks
    # and value edges are separately gated by explicit selection eligibility.
    assert 'probRow(O.pickLabel("1"), p["1x2"][0]' in card
    assert 'const eligible = f.selection_eligible === true;' in card
    assert '(eligible && f.odds_provenance && f.odds_provenance.eligible === true ? (f.value || []) : [])' in card


def test_value_board_and_simple_view_require_pre_kickoff_odds_provenance():
    source = (Path(__file__).parents[1] / "assets/js/prediction.js").read_text(
        encoding="utf-8"
    )
    board_start = source.index("function boardHTML(list)")
    board_end = source.index("\n  function ", board_start + 1)
    board = source[board_start:board_end]
    assert "eligible.filter((f) => f.odds_provenance && f.odds_provenance.eligible === true)" in board

    simple_start = source.index("function simpleView(list)")
    simple_end = source.index("\n  function ", simple_start + 1)
    simple = source[simple_start:simple_end]
    assert "const best = (f.odds_provenance && f.odds_provenance.eligible === true ? (f.value || [])" in simple
    assert "eligible && f.odds_provenance && f.odds_provenance.eligible === true && best" in simple

    # Model probabilities remain available; only odds-derived value signals are gated.
    card_start = source.index("function card(f)")
    card_end = source.index("\n  function ", card_start + 1)
    card = source[card_start:card_end]
    assert 'probRow(O.pickLabel("1"), p["1x2"][0]' in card


def test_legacy_live_performance_snapshot_fails_closed_until_validated():
    source = (Path(__file__).parents[1] / "assets/js/performance.js").read_text(
        encoding="utf-8"
    )
    assert "lr.metrics_validated === true" in source
    assert "liveIntegrityNote +" in source
    assert "const roll = liveMetricsValid ? (lr.rolling || {}) : {};" in source
    assert 'const settleBox = !liveMetricsValid' in source
    assert '(!liveMetricsValid ? "info" : (livePending ? "warn" : "ok"))' in source
    assert '(liveMetricsValid ? livePending : "—")' in source
    assert 'liveIntegrityNote +' in source


def test_performance_hides_unverified_roi_and_legacy_ledger_counts():
    source = (Path(__file__).parents[1] / "assets/js/performance.js").read_text(
        encoding="utf-8"
    )
    assert 'const valueVerified = v.status === "verified";' in source
    assert 'valueVerified && v.roi != null' in source
    assert 'liveMetricsValid ? liveSettled : "—"' in source
    assert 'liveMetricsValid ? O.int(livePending) : "—"' in source
    assert 'e.status !== "settled" || validSettledEntry(e)' in source


def test_performance_settled_ledger_rows_require_result_provenance_and_metrics():
    source = (Path(__file__).parents[1] / "assets/js/performance.js").read_text(
        encoding="utf-8"
    )
    assert 'e.settlement_verification !== "independently_verified"' in source
    assert 'typeof e.brier !== "number"' in source
    assert 'typeof e.logloss !== "number"' in source
    assert 'typeof e.top_hit !== "boolean"' in source


def test_walkforward_history_rows_require_complete_out_of_sample_metrics():
    source = (Path(__file__).parents[1] / "assets/js/performance.js").read_text(
        encoding="utf-8"
    )
    assert "function validWalkforwardEntry(e)" in source
    assert "typeof e.hit !== \"boolean\"" in source
    assert "typeof e.brier !== \"number\"" in source
    assert "typeof e.logloss !== \"number\"" in source
    assert "filter(validWalkforwardEntry)" in source


def test_market_metrics_hide_when_denominators_exceed_oos_sample():
    source = (Path(__file__).parents[1] / "assets/js/performance.js").read_text(
        encoding="utf-8"
    )
    assert "const marketSample = Number(o.matches);" in source
    assert "m.picks > marketSample" in source
    assert "m.hits > m.picks" in source
    assert "Math.abs(m.hit_rate - m.hits / m.picks) <= 0.001" in source
    assert "Market statistics are hidden because their denominators do not match the evaluation sample size." in source
    assert "marketMetricsValid ? marketSource.find" in source


def test_missing_historical_market_diagnostics_are_labelled_unavailable():
    source = (Path(__file__).parents[1] / "assets/js/performance.js").read_text(
        encoding="utf-8"
    )
    assert "const candidateAuditAvailable = auditKeys.some" in source
    assert "Candidate-market comparison is unavailable in this historical snapshot" in source
    assert "By-market calibration is unavailable in this historical snapshot." in source
    assert "candidateAuditAvailable" in source


def test_partial_market_audit_omits_unavailable_market_rows():
    source = (Path(__file__).parents[1] / "assets/js/performance.js").read_text(
        encoding="utf-8"
    )
    assert "const candidateAuditRows = auditKeys.filter((key) =>" in source
    assert "return item && Number.isInteger(item.n) && item.n > 0;" in source
    assert "const validSafestMarketSource = safestMarketSource.filter" in source



def test_historical_aggregate_tables_require_reconciled_sample_counts():
    source = (Path(__file__).parents[1] / "assets/js/performance.js").read_text(
        encoding="utf-8"
    )
    assert "function validRateRows(rows, requireFullSample)" in source
    assert "const seasonMetricsValid = validRateRows(seasonSource, true);" in source
    assert "const leagueMetricsValid = validRateRows(leagueSource, true);" in source
    assert "const monthMetricsValid = validRateRows(monthSource, false)" in source
    assert "monthSource[index - 1].month < item.month" in source
    assert "seasonRecordValid = seasonMetricsValid && currentSeasonRow" in source


def test_calibration_and_threshold_groups_validate_denominators():
    source = (Path(__file__).parents[1] / "assets/js/performance.js").read_text(
        encoding="utf-8"
    )
    assert "function validBandRows(rows, expectedSample)" in source
    assert "const bandsMetricsValid = validBandRows(perf.bands, metricSample);" in source
    assert "const safestBandsMetricsValid = validBandRows(perf.bands_safest, metricSample);" in source
    assert "function validThresholdRows(rows)" in source
    assert "Math.abs(item.hit_rate - item.hits / item.n) > 0.001" in source
    assert "thresholdsMetricsValid ? perf.thresholds : []" in source

def test_performance_ledger_rows_require_render_safe_pick_summaries():
    source = (Path(__file__).parents[1] / "assets/js/performance.js").read_text(
        encoding="utf-8"
    )
    assert "function validPickSummary(pick)" in source
    assert 'typeof pick.pick === "string" && pick.pick.length > 0' in source
    assert 'typeof pick.p === "number" && Number.isFinite(pick.p)' in source
    assert "function validLiveEntry(e)" in source
    assert "validPickSummary(e.top_pick) && validPickSummary(e.safest)" in source
    assert ".filter((e) => validLiveEntry(e) && (e.status !== \"settled\" || validSettledEntry(e)))" in source



def test_editorial_value_and_market_comparison_require_odds_provenance():
    source = (Path(__file__).parents[1] / "scripts/omega/update.py").read_text(
        encoding="utf-8"
    )
    news_start = source.index("def build_news(")
    news_end = source.index("\\n\\n# ", news_start + 1)
    news = source[news_start:news_end]
    assert 'if (f.get("odds_provenance") or {}).get("eligible") is not True:' in news
    assert "Market-disagreement highlights are odds-derived too" in news
    assert news.count('if (f.get("odds_provenance") or {}).get("eligible") is not True:') == 2


def test_historical_roi_remains_suppressed_without_selection_level_odds_capture():
    source = (Path(__file__).parents[1] / "scripts/omega/update.py").read_text(
        encoding="utf-8"
    )
    assert 'value = {"status": "unavailable"' in source
    assert "Historical odds lack per-selection capture timestamps" in source
    assert '"roi": None' in source
    assert '"by_market": {}, "by_ev": [], "by_conf": []' in source


def test_homepage_value_highlights_require_selection_and_odds_provenance():
    source = (Path(__file__).parents[1] / "assets/js/home.js").read_text(
        encoding="utf-8"
    )
    assert "f.selection_eligible === true && f.odds_provenance && f.odds_provenance.eligible === true" in source


def test_mobile_navigation_uses_short_bilingual_labels_and_hidden_toast():
    root = Path(__file__).parents[1]
    core = (root / "assets/js/core.js").read_text(encoding="utf-8")
    i18n = (root / "assets/js/i18n.js").read_text(encoding="utf-8")
    css = (root / "assets/css/omega.css").read_text(encoding="utf-8")
    assert '"nav_pred_short"' in core and '"nav_perf_short"' in core
    assert 'nav_pred_short: ["Predictions", "Prédictions"]' in i18n
    assert 'nav_perf_short: ["Performance", "Performances"]' in i18n
    assert '.nav .nav-full { display: none; }' in css
    assert '.nav .nav-short { display: inline; }' in css
    assert 'opacity: 0; visibility: hidden; pointer-events: none;' in css
    assert '#toast.show { transform: translate(-50%, 0); opacity: 1; visibility: visible; }' in css



def test_degraded_pipeline_tooltip_uses_bilingual_issue_explanations():
    root = Path(__file__).parents[1]
    core = (root / "assets/js/core.js").read_text(encoding="utf-8")
    i18n = (root / "assets/js/i18n.js").read_text(encoding="utf-8")

    assert "function qualityIssueTitle(issues)" in core
    assert 'esc(qualityIssueTitle(q.issues))' in core
    assert 'qb.title = q ? qualityIssueTitle(q.issues) : "";' in core
    assert "q.issues.join" not in core
    for key in (
        "historical_feed_errors",
        "historical_feeds_incomplete",
        "historical_rows_quarantined",
        "historical_results_quarantined",
        "fixture_source",
        "model_or_fixture_gate_failed",
        "other",
    ):
        assert f"quality_issue_{key}:" in i18n
    assert "Un ou plusieurs flux de résultats historiques" in i18n
    assert "Certains résultats historiques ont été exclus" in i18n


def test_legacy_snapshot_distinguishes_unknown_eligibility_from_rejection():
    source = (Path(__file__).parents[1] / "assets/js/prediction.js").read_text(
        encoding="utf-8"
    )
    i18n = (Path(__file__).parents[1] / "assets/js/i18n.js").read_text(
        encoding="utf-8"
    )

    assert 'typeof f.selection_eligible === "boolean"' in source
    assert 't("b_eligibility_unavailable")' in source
    assert 'f.selection_eligible === false ? t("b_not_eligible") : t("b_eligibility_unavailable")' in source
    assert 'b_eligibility_unavailable: ["Eligibility unavailable", "Admissibilité indisponible"]' in i18n
    assert 'b_eligibility_unavailable_note:' in i18n

def test_performance_labels_fixed_july_june_window_not_universal_league_season():
    root = Path(__file__).parents[1]
    i18n = (root / "assets/js/i18n.js").read_text(encoding="utf-8")
    update = (root / "scripts/omega/update.py").read_text(encoding="utf-8")
    engine = (root / "scripts/omega/engine.py").read_text(encoding="utf-8")

    assert 'Current July–June reporting window' in i18n
    assert 'Fenêtre de référence juillet–juin en cours' in i18n
    assert 'it is not the official season calendar for every competition' in i18n
    assert 'ne correspond pas au calendrier officiel de chaque championnat' in i18n
    assert 'cur_season = f"{season_start}-07-01"' in update
    assert 'def _season_of(d: str)' in engine

def test_performance_discloses_when_historical_provenance_is_unavailable():
    root = Path(__file__).parents[1]
    source = (root / "assets/js/performance.js").read_text(encoding="utf-8")
    translations = (root / "assets/js/i18n.js").read_text(encoding="utf-8")
    assert 't("result_provenance_unavailable")' in source
    assert "Missing provenance data does not mean zero conflicts or independent verification." in translations
    assert "L’absence de données de provenance ne signifie pas" in translations

