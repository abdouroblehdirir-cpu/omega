from pathlib import Path


def test_ineligible_fixture_detail_hides_actionable_picks_and_value_edges():
    source = (Path(__file__).parents[1] / "assets/js/prediction.js").read_text(
        encoding="utf-8"
    )
    card_start = source.index("function card(f)")
    card_end = source.index("\n  function ", card_start + 1)
    card = source[card_start:card_end]

    assert "const eligible = f.selection_eligible === true;" in card
    assert '(eligible ? (f.value || []) : [])' in card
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
    assert '(eligible ? (f.value || []) : [])' in card
