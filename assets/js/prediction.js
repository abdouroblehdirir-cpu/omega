/* OMEGA — Prediction Center page renderer */
(function () {
  const O = window.OMEGA;
  const I = window.OMEGA_I18N;
  const t = I.t;
  const $ = O.$, $$ = O.$$, esc = O.esc;

  const WINDOWS = { "3": 3, "6": 6, "12": 12, "24": 24, "72": 72, "168": 168 };
  const st = {
    date: null,
    comp: "all",
    win: "all",
    safest: false,
    live: false,
    valEv: "0",
    valMinP: "0",
    view: "simple",
    open: new Set(),
    openOdds: new Set(),
    catOpen: new Set(),
    focus: null,
    shellBuilt: false,
  };
  try {
    const sv = localStorage.getItem("omega_pred_view");
    if (sv === "detailed" || sv === "simple") st.view = sv;
    const so = JSON.parse(localStorage.getItem("omega_pred_drawers") || "null");
    if (so && so.open) so.open.forEach((id) => st.open.add(id));
    if (so && so.odds) so.odds.forEach((id) => st.openOdds.add(id));
  } catch (e) { /* ignore */ }
  function persistDrawers() {
    try { localStorage.setItem("omega_pred_drawers", JSON.stringify({ open: Array.from(st.open).slice(-200), odds: Array.from(st.openOdds).slice(-200) })); } catch (e) { /* ignore */ }
  }
  function isShort(s) { return s && s.fair != null && s.fair <= 1.15; }
  function isRenderableRatedFixture(f) {
    if (!f || f.rated !== true) return false;
    const probability = (x) => typeof x === "number" && Number.isFinite(x) && x >= 0 && x <= 1;
    const pair = (x) => Array.isArray(x) && x.length === 2 && typeof x[0] === "string" && probability(x[1]);
    const p = f.probs, k = f.picks;
    return !!p && Array.isArray(p["1x2"]) && p["1x2"].length === 3 &&
      p["1x2"].every(probability) && !!p.dc && ["1X", "X2", "12"].every((x) => probability(p.dc[x])) &&
      !!p.dnb && Array.isArray(p.dnb) && p.dnb.length === 2 && p.dnb.every(probability) &&
      !!p.ou && ["1.5", "2.5", "3.5"].every((x) => Array.isArray(p.ou[x]) && p.ou[x].length === 2 && p.ou[x].every(probability)) &&
      Array.isArray(p.btts) && p.btts.length === 2 && p.btts.every(probability) &&
      !!f.xg && ["home", "away", "total"].every((x) => typeof f.xg[x] === "number" && Number.isFinite(f.xg[x])) &&
      !!f.ratings && typeof f.ratings.elo_diff === "number" && Number.isFinite(f.ratings.elo_diff) &&
      Array.isArray(f.top_scores) && f.top_scores.length > 0 && f.top_scores.every(pair) &&
      !!f.top_pick && typeof f.top_pick.pick === "string" && probability(f.top_pick.p) &&
      !!f.safest && typeof f.safest.pick === "string" && probability(f.safest.p) &&
      !!k && ["ou15", "ou25", "ou35", "btts", "cs", "1x2", "dc", "dnb"].every((x) => pair(k[x]));
  }

  function pred() { return O.state.predictions; }
  function dates() { return ((pred() && pred().dates) || []).slice().sort(); }
  function defaultDate() {
    const ds = dates();
    const today = O.todayEAT();
    if (ds.includes(today)) return today;
    return ds.find((d) => d >= today) || ds[ds.length - 1] || today;
  }
  function liveState(f) {
    const status = String(f.status || "").trim().toLowerCase();
    const live = status === "live" || status === "in_progress";
    if (!f.kickoff_utc) return { live: live, soon: false };
    const mins = (new Date(f.kickoff_utc).getTime() - Date.now()) / 60000;
    return { live: live, soon: !live && mins > 0 && mins <= 60, mins: mins };
  }
  function filtered() {
    const p = pred();
    if (!p) return [];
    let list = p.fixtures.filter((f) => f.date_eat === st.date);
    if (st.comp !== "all") list = list.filter((f) => f.comp === st.comp);
    if (st.win !== "all") {
      const hrs = WINDOWS[st.win];
      const now = Date.now();
      list = list.filter((f) => {
        if (!f.kickoff_utc) return false;
        const delta = new Date(f.kickoff_utc).getTime() - now;
        return Number.isFinite(delta) && delta >= 0 && delta <= hrs * 36e5;
      });
    }
    return list.slice().sort((a, b) => String(a.kickoff_utc || a.date_eat + "T23:59").localeCompare(String(b.kickoff_utc || b.date_eat + "T23:59")));
  }

  // next date after the current one with fixtures; mode "rated" needs more rated fixtures than minRated
  function nextSlate(mode, minRated) {
    const p = pred();
    if (!p) return null;
    const ratedBy = {}, anyBy = {};
    (p.fixtures || []).forEach((f) => {
      if (!f.date_eat || f.date_eat <= (st.date || "")) return;
      anyBy[f.date_eat] = (anyBy[f.date_eat] || 0) + 1;
      if (isRenderableRatedFixture(f) && f.selection_eligible === true) ratedBy[f.date_eat] = (ratedBy[f.date_eat] || 0) + 1;
    });
    const ds = Object.keys(mode === "rated" ? ratedBy : anyBy).sort();
    if (mode !== "rated") return ds[0] || null;
    return ds.find((d) => (ratedBy[d] || 0) > (minRated || 0)) || null;
  }

  function sparseHTML(list) {
    const ratedN = list.filter((f) => isRenderableRatedFixture(f) && f.selection_eligible === true).length;
    const unratedN = list.length - ratedN;
    if (list.length === 0) {
      const filteredActive = st.comp !== "all" || st.win !== "all";
      const nd = filteredActive ? null : nextSlate("any");
      return '<div class="card panel-cyan sparse-card"><h3 class="sparse-title">' + esc(filteredActive ? t("sparse_filtered_title") : t("sparse_none_title")) + "</h3>" +
        "<p>" + esc(filteredActive ? t("sparse_filtered_text", { d: O.fmtDateShort(st.date) }) : t("sparse_none_text", { d: O.fmtDateShort(st.date) })) + "</p>" +
        '<div class="fx-actions">' +
        (filteredActive ? '<button type="button" class="btn small ghost" id="sparse-reset">' + esc(t("reset_filters")) + "</button>" : "") +
        (nd ? '<button type="button" class="btn small" data-goto-date="' + esc(nd) + '">' + esc(t("sparse_next_btn", { d: O.fmtDateShort(nd) })) + "</button>" : "") +
        "</div></div>";
    }
    if (ratedN <= 2) {
      const nd = nextSlate("rated", ratedN);
      return '<div class="card panel-cyan sparse-card"><h3 class="sparse-title">' + esc(t("sparse_thin_title")) + "</h3>" +
        "<p>" + esc(unratedN > 0 ? t("sparse_thin_text", { rated: ratedN, total: list.length, unrated: unratedN }) : t("sparse_quiet_text", { rated: ratedN, d: O.fmtDateShort(st.date) })) + "</p>" +
        '<p class="small muted">' + esc(t("sparse_thin_why")) + "</p>" +
        '<div class="fx-actions"><a class="btn small ghost" href="performance.html#coverage">' + esc(t("sparse_cov_btn")) + "</a>" +
        (nd ? '<button type="button" class="btn small ghost" data-goto-date="' + esc(nd) + '">' + esc(t("sparse_next_rated_btn", { d: O.fmtDateShort(nd) })) + "</button>" : "") +
        "</div></div>";
    }
    return "";
  }

  // --------------------------------------------------------- card parts
  function probRow(label, p, cls) {
    return '<div class="prob-row"><span class="lab">' + esc(label) + "</span>" + O.pbar(p, cls || "") + '<span class="val">' + O.pct(p) + "</span></div>";
  }
  function mktRow(name, pick, p, cls) {
    return '<div class="mkt-row"><span class="m-name">' + esc(name) + '</span><span class="m-pick">' + esc(pick) + "</span>" + O.pbar(p, cls || "") + '<span class="m-p">' + O.pct(p) + "</span></div>";
  }
  function catBlock(key, title, rows) {
    return '<details class="acc sub" data-key="' + esc(key) + '"' + (st.catOpen.has(key) ? " open" : "") + '><summary><span class="chev" aria-hidden="true">›</span> ' + esc(title) + '</summary><div class="acc-body">' + rows + "</div></details>";
  }

  function marketsDrawer(f) {
    const p = f.probs, k = f.picks;
    const result = [
      mktRow(t("pick_1"), O.pickLabel("1"), p["1x2"][0], "cyan"), mktRow(t("pick_X"), O.pickLabel("X"), p["1x2"][1], "violet"), mktRow(t("pick_2"), O.pickLabel("2"), p["1x2"][2], "magenta"),
      mktRow(t("mkt_dc") + " · 1X", O.pickLabel("1X"), p.dc["1X"], "cyan"), mktRow(t("mkt_dc") + " · X2", O.pickLabel("X2"), p.dc["X2"], "magenta"), mktRow(t("mkt_dc") + " · 12", O.pickLabel("12"), p.dc["12"], ""),
      mktRow(t("mkt_dnb") + " · H", O.pickLabel("H"), p.dnb[0], "cyan"), mktRow(t("mkt_dnb") + " · A", O.pickLabel("A"), p.dnb[1], "magenta"),
    ].join("");
    const goals = [
      mktRow(t("mkt_ou15"), O.pickLabel(k.ou15[0]) + " (" + O.pct(k.ou15[1]) + ")", k.ou15[1], ""),
      mktRow(t("mkt_ou25"), O.pickLabel(k.ou25[0]) + " (" + O.pct(k.ou25[1]) + ")", k.ou25[1], ""),
      mktRow(t("mkt_ou35"), O.pickLabel(k.ou35[0]) + " (" + O.pct(k.ou35[1]) + ")", k.ou35[1], ""),
      mktRow(t("mkt_btts"), O.pickLabel(k.btts[0]) + " (" + O.pct(k.btts[1]) + ")", k.btts[1], ""),
    ].join("");
    const score = f.top_scores.map((s) => mktRow(t("mkt_cs") + " " + s[0], (s[0] === k.cs[0] ? "★ " : "") + s[0], s[1], "orange")).join("");
    const sp = f.specials || {};
    const specials = [
      mktRow(esc(f.home) + " " + t("goals_for") + " 0.5", "O0.5", sp.h_o05 || 0, "cyan"),
      mktRow(esc(f.home) + " " + t("goals_for") + " 0.5", "U0.5", 1 - (sp.h_o05 || 0), "violet"),
      mktRow(esc(f.away) + " " + t("goals_for") + " 0.5", "O0.5", sp.a_o05 || 0, "magenta"),
      mktRow(esc(f.away) + " " + t("goals_for") + " 0.5", "U0.5", 1 - (sp.a_o05 || 0), "violet"),
      mktRow(esc(f.home) + " win to nil", "WIN", sp.h_wtn || 0, "cyan"),
      mktRow(esc(f.away) + " win to nil", "WIN", sp.a_wtn || 0, "magenta"),
      mktRow(t("cat_specials") + " · even", "EVEN", sp.even || 0, ""),
      mktRow(t("cat_specials") + " · odd", "ODD", 1 - (sp.even || 0), ""),
    ].join("");
    return '<div class="fx-drawer' + (st.open.has(f.id) ? " open" : "") + '" id="mk-' + esc(f.id) + '">' +
      catBlock(f.id + ":result", t("cat_result"), result) + catBlock(f.id + ":goals", t("cat_goals"), goals) + catBlock(f.id + ":score", t("cat_score"), score) + catBlock(f.id + ":specials", t("cat_specials"), specials) +
      '<p class="tiny dim" style="margin:8px 0 0">' + esc(t("top_scores")) + ": " + f.top_scores.slice(0, 3).map((s) => s[0] + " " + O.pct(s[1])).join(" · ") + "</p></div>";
  }

  function oddsDrawer(f) {
    if (!f.books || !f.books.length) return "";
    const bookRows = f.books.map((b) => "<tr><td class=\"name\">" + esc(b.name) + '</td><td class="num">' + O.num(b.odds[0]) + '</td><td class="num">' + O.num(b.odds[1]) + '</td><td class="num">' + O.num(b.odds[2]) + '</td><td class="num">' + O.pct(b.implied[0]) + "</td><td class=\"num\">" + O.pct(b.implied[1]) + "</td><td class=\"num\">" + O.pct(b.implied[2]) + '</td><td class="num orange">' + O.pct(b.overround) + "</td></tr>").join("");
    const ou = f.ou25_odds || {};
    const ouRows = Object.keys(ou).map((key) => {
      const b = ou[key];
      const nm = key === "b365" ? "Bet365" : (key === "avg" ? t("col_book") + " · avg" : t("col_book") + " · max");
      return "<tr><td class=\"name\">" + esc(nm) + '</td><td class="num">' + O.num(b.odds[0]) + " (" + O.pct(b.implied[0]) + ')</td><td class="num">' + O.num(b.odds[1]) + " (" + O.pct(b.implied[1]) + ')</td><td class="num orange">' + O.pct(b.overround) + "</td></tr>";
    }).join("");
    const vals = (f.selection_eligible === true && f.odds_provenance && f.odds_provenance.eligible === true ? (f.value || []) : []).map((v) => '<span class="chip"><b>' + esc(O.pickLabel(v.pick)) + "</b> @ " + O.num(v.odds) + " · " + esc(v.book) + " · " + esc(t("ev_label")) + " +" + O.pct(v.ev) + " · " + esc(t("col_prob")) + " " + O.pct(v.p) + " (" + esc(t("fair")) + " " + O.num(v.fair) + ")</span>").join("");
    const timingNote = f.odds_provenance && f.odds_provenance.eligible === true
      ? '<p class="tiny dim">'+ esc(t("odds_retrieved_note")) + " · " + esc(f.odds_provenance.retrieved_at_utc || "") + "</p>"
      : '<p class="tiny dim">'+ esc(t("odds_timing_unverified")) + "</p>";
    return '<div class="fx-drawer' + (st.openOdds.has(f.id) ? " open" : "") + '" id="od-' + esc(f.id) + '">' + timingNote +
      '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>' + esc(t("col_book")) + '</th><th class="num">1</th><th class="num">X</th><th class="num">2</th><th class="num">' + esc(t("col_implied")) + " 1</th><th class=\"num\">" + esc(t("col_implied")) + ' X</th><th class="num">' + esc(t("col_implied")) + ' 2</th><th class="num">' + esc(t("col_margin")) + "</th></tr></thead><tbody>" + bookRows + "</tbody></table></div>" +
      (ouRows ? '<div class="tbl-wrap" style="margin-top:10px"><table class="tbl"><thead><tr><th>O/U 2.5</th><th class="num">' + esc(t("pick_O2_5")) + '</th><th class="num">' + esc(t("pick_U2_5")) + '</th><th class="num">' + esc(t("col_margin")) + "</th></tr></thead><tbody>" + ouRows + "</tbody></table></div>" : "") +
      '<div class="value-strip">' + (vals || '<span class="chip">' + esc(t(f.books && f.books.length ? (f.odds_provenance && f.odds_provenance.eligible ? "no_value" : "odds_timing_unverified") : "odds_unavailable")) + "</span>") + "</div>" +
      '<p class="tiny dim" style="margin:6px 0 0">' + esc(t("best_price")) + " · " + esc(t("ev_label")) + " = " + esc(t("col_prob")) + " × " + esc(t("col_odds")) + " − 1</p>" + "</div>";
  }

  function card(f) {
    const ls = liveState(f);
    const rated = isRenderableRatedFixture(f);
    const flags = [O.flag(f.country_en || "")];
    const badges = [];
    if (f.verified) badges.push('<span class="badge ok" title="' + esc(t("b_verification_note")) + '"><span class="dot"></span>' + esc(t("b_verified")) + "</span>");
    else badges.push('<span class="badge warn"><span class="dot"></span>' + esc(t("b_single")) + "</span>");
    if (f.source_conflicts && f.source_conflicts.length) badges.push('<span class="badge bad" title="' + esc(t("b_source_conflict_note")) + '"><span class="dot"></span>' + esc(t("b_source_conflict")) + " · " + f.source_conflicts.length + "</span>");
    if (rated && f.selection_eligible !== true) {
      const known = typeof f.selection_eligible === "boolean";
      const label = known ? t("b_not_eligible") : t("b_eligibility_unavailable");
      const note = known ? t("b_not_eligible_note") : t("b_eligibility_unavailable_note");
      badges.push('<span class="badge ' + (known ? "bad" : "warn") + '" title="' + esc(note) + '"><span class="dot"></span>' + esc(label) + "</span>");
    }
    if (f.identity_status && f.identity_status !== "resolved") badges.push('<span class="badge bad" title="' + esc(t("b_identity_note")) + '"><span class="dot"></span>' + esc(t("b_identity_unresolved")) + "</span>");
    if (f.books && f.books.length && f.odds_provenance && f.odds_provenance.eligible === true) badges.push('<span class="badge info"><span class="dot"></span>' + esc(t("b_odds")) + "</span>");
    else if (f.books && f.books.length) badges.push('<span class="badge warn"><span class="dot"></span>' + esc(t("b_odds_unverified")) + "</span>");
    else badges.push('<span class="badge warn"><span class="dot"></span>' + esc(t("b_no_odds")) + "</span>");
    if (ls.live) badges.push('<span class="badge hot"><span class="dot"></span>' + esc(t("b_live")) + "</span>");
    else if (ls.soon) badges.push('<span class="badge hot"><span class="dot"></span>' + esc(t("b_soon")) + "</span>");
    if (f.time_tbc) badges.push('<span class="badge warn"><span class="dot"></span>' + esc(t("b_tbc")) + "</span>");
    if (!rated) badges.push('<span class="badge bad"><span class="dot"></span>' + esc(t("b_unrated")) + "</span>");
    const when = f.kickoff_eat ? O.fmtDateShort(f.date_eat) + " · " + f.kickoff_eat.slice(11) + " EAT" : O.fmtDateShort(f.date_eat) + " · " + t("tbc");
    let body = "";
    if (rated) {
      const p = f.probs, s = f.safest, tp = f.top_pick;
      const eligible = f.selection_eligible === true;
      const vals = (eligible ? (f.value || []) : []).map((v) => '<span class="chip"><b>' + esc(O.pickLabel(v.pick)) + "</b> @ " + O.num(v.odds) + " · EV +" + O.pct(v.ev) + "</span>").join("");
      const xgRow = '<div class="xg-line"><span>xG <b>' + O.num(f.xg.home) + " – " + O.num(f.xg.away) + '</b></span><span>Total <b>' + O.num(f.xg.total) + '</b></span><span>Elo Δ <b>' + (f.ratings.elo_diff > 0 ? "+" : "") + O.num(f.ratings.elo_diff, 0) + "</b></span></div>";
      const chipsRow = '<div class="chips">' + f.top_scores.slice(0, 3).map((x) => '<span class="chip">' + esc(x[0]) + " <b>" + O.pct(x[1]) + "</b></span>").join("") + "</div>";
      body = '' +
        probRow(O.pickLabel("1"), p["1x2"][0], "cyan") + probRow(O.pickLabel("X"), p["1x2"][1], "violet") + probRow(O.pickLabel("2"), p["1x2"][2], "magenta") +
        '<div class="fx-secondary">' + xgRow + chipsRow + "</div>" +
        '<details class="fx-more"><summary>' + esc(t("xg_label") + " · " + t("top_scores")) + '</summary><div class="fx-more-body">' + xgRow + chipsRow + "</div></details>" +
        (eligible
          ? '<div class="picks-row">' +
            '<div class="pick-box"><span class="pb-lab">' + esc(t("top_pick")) + '</span><span class="pb-pick">' + esc(O.pickLabel(tp.pick)) + '</span><div class="pb-meta">' + O.pct(tp.p) + " · " + esc(t("fair_odds")) + " " + O.num(tp.fair) + "</div></div>" +
            '<div class="pick-box safest"><span class="pb-lab">' + esc(t("safest_pick")) + '</span><span class="pb-pick">' + esc(O.pickLabel(s.pick)) + '</span><div class="pb-meta">' + O.pct(s.p) + " · " + esc(t("fair_odds")) + " " + O.num(s.fair) + " · " + esc(t("mkt_" + s.market).split(" (")[0]) + "</div></div>" +
            "</div>" +
            '<p class="tiny dim">' + esc(t("safest_note")) + "</p>"
          : '<p class="tiny dim">' + esc(f.selection_eligible === false ? t("b_not_eligible") : t("b_eligibility_unavailable")) + "</p>") +
        '<div class="value-strip">' + (vals || '<span class="chip">' + esc(eligible ? t("no_value") : (f.selection_eligible === false ? t("b_not_eligible") : t("b_eligibility_unavailable"))) + "</span>") + "</div>" +
        '<div class="fx-actions">' +
        '<button type="button" class="btn small ghost" data-act="markets" data-id="' + esc(f.id) + '" aria-expanded="' + (st.open.has(f.id) ? "true" : "false") + '" aria-controls="mk-' + esc(f.id) + '">' + esc(st.open.has(f.id) ? t("hide_markets") : t("all_markets")) + " ▾</button>" +
        (f.books && f.books.length ? '<button type="button" class="btn small ghost" data-act="odds" data-id="' + esc(f.id) + '" aria-expanded="' + (st.openOdds.has(f.id) ? "true" : "false") + '" aria-controls="od-' + esc(f.id) + '">' + esc(st.openOdds.has(f.id) ? t("hide_odds") : t("odds_value")) + " ▾</button>" : "") +
        "</div>" + marketsDrawer(f) + oddsDrawer(f);
    } else {
      body = '<p class="small muted">' + esc(t("unrated_note")) + "</p>";
    }
    return '<article class="card fx-card tilt" id="fx-' + esc(f.id) + '" aria-label="' + esc((f.home || f.raw_home) + " vs " + (f.away || f.raw_away)) + '">' +
      '<div class="fx-top"><span class="fx-league">' + flags.join(" ") + " " + esc(O.lname(f, "league")) + '</span><span class="fx-time">' + esc(when) + "</span></div>" +
      '<div class="fx-body">' +
      '<div class="fx-teams"><div class="fx-team">' + esc(f.home || f.raw_home) + '</div><div class="fx-vs">VS</div><div class="fx-team away">' + esc(f.away || f.raw_away) + "</div></div>" +
      '<div class="fx-badges">' + badges.join("") + "</div>" + body + "</div></article>";
  }

  // -------------------------------------------------------- simple list
  function simpleView(list) {
    if (!list.length) return '<div class="empty"><span class="big">∅</span>' + esc(t("empty_filtered")) + "</div>";
    const note = '<p class="simple-note small dim">' + esc(t("pred_simple_note")) + "</p>";
    const rows = list.map((f) => {
      const ko = f.kickoff_eat ? f.kickoff_eat.slice(11) + " EAT" : t("tbc");
      const when = O.fmtDateShort(f.date_eat) + " · " + ko;
      const eligible = f.selection_eligible === true;
      if (!isRenderableRatedFixture(f)) {
        return '<div class="fx-row unrated" role="listitem"><span class="fr-time">' + esc(when) + '</span><span class="fr-match"><b>' + esc(f.home || f.raw_home) + " vs " + esc(f.away || f.raw_away) + "</b><small>" + O.flag(f.country_en) + " " + esc(O.lname(f, "league")) + '</small></span><span class="fr-pick"><span class="badge bad"><span class="dot"></span>' + esc(t("b_unrated")) + '</span></span><span class="fr-value"></span><span class="fr-go"></span></div>';
      }
      const ls = liveState(f), s = f.safest;
      const best = (f.odds_provenance && f.odds_provenance.eligible === true ? (f.value || []) : []).slice().sort((a, b) => b.ev - a.ev)[0];
      const liveBadge = ls.live ? ' <span class="badge hot"><span class="dot"></span>' + esc(t("b_live")) + "</span>" : (ls.soon ? ' <span class="badge hot"><span class="dot"></span>' + esc(t("b_soon")) + "</span>" : "");
      return '<div class="fx-row" role="listitem">' +
        '<span class="fr-time">' + esc(when) + liveBadge + "</span>" +
        '<span class="fr-match"><b>' + esc(f.home) + " vs " + esc(f.away) + "</b><small>" + O.flag(f.country_en) + " " + esc(O.lname(f, "league")) + " · " + esc(f.verified ? t("b_verified") : t("b_single")) + "</small></span>" +
        (eligible
          ? '<span class="fr-pick"><b class="lime">' + esc(O.pickLabel(s.pick)) + "</b><small>" + O.pct(s.p) + " · " + esc(t("fair_odds")) + " <b>" + O.num(s.fair) + "</b>" + (isShort(s) ? ' · <span class="orange">' + esc(t("short_price")) + "</span>" : "") + "</small></span>"
          : '<span class="fr-pick"><span class="badge ' + (f.selection_eligible === false ? "bad" : "warn") + '">' + esc(f.selection_eligible === false ? t("b_not_eligible") : t("b_eligibility_unavailable")) + "</span></span>") +
        '<span class="fr-value">' + (eligible && f.odds_provenance && f.odds_provenance.eligible === true && best ? '<span class="chip"><b>' + esc(O.pickLabel(best.pick)) + "</b> @ " + O.num(best.odds) + " · EV +" + O.pct(best.ev) + "</span>" : "") + "</span>" +
        '<span class="fr-go"><button type="button" class="btn small ghost" data-open-match="' + esc(f.id) + '">' + esc(t("view_details")) + " ▸</button></span></div>";
    }).join("");
    return note + '<div class="simple-list" role="list" aria-label="' + esc(t("nav_pred")) + '">' + rows + "</div>";
  }

  function syncViewButtons() {
    $$(".vt-btn").forEach((b) => {
      const on = b.dataset.view === st.view;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }
  function setView(v) {
    st.view = v === "detailed" ? "detailed" : "simple";
    try { localStorage.setItem("omega_pred_view", st.view); } catch (e) { /* ignore */ }
    applyFilters();
  }

  // ------------------------------------------------------------- boards
  function boardHTML(list) {
    let html = "";
    const rated = list.filter(isRenderableRatedFixture);
    const eligible = rated.filter((f) => f.selection_eligible === true);
    if (st.safest) {
      const safe = eligible.filter((f) => f.safest && f.safest.qualified === true).slice().sort((a, b) => b.safest.p - a.safest.p).slice(0, 8);
      const allVals = [];
      eligible.filter((f) => f.odds_provenance && f.odds_provenance.eligible === true).forEach((f) => (f.value || []).forEach((v) => allVals.push({ f: f, v: v })));
      allVals.sort((a, b) => b.v.ev - a.v.ev);
      const evMin = parseFloat(st.valEv || "0");
      const pMin = parseFloat(st.valMinP || "0");
      const vals = allVals.filter((x) => x.v.ev >= evMin - 1e-9 && x.v.p >= pMin - 1e-9);
      const perfV = (O.state.performance && O.state.performance.value) || {};
      const roiTxt = perfV.status !== "verified" || perfV.roi == null ? "—" : (perfV.roi >= 0 ? "+" : "") + O.pct(perfV.roi);
      const evSel = [["0", "min_edge_any"], ["0.05", "min_edge_5"], ["0.10", "min_edge_10"], ["0.15", "min_edge_15"]]
        .map((o) => '<option value="' + o[0] + '"' + (o[0] === String(st.valEv) ? " selected" : "") + ">" + esc(t(o[1])) + "</option>").join("");
      const pSel = [["0", "val_any_p"], ["0.3", "min_prob_30"], ["0.4", "min_prob_40"], ["0.5", "min_prob_50"]]
        .map((o) => '<option value="' + o[0] + '"' + (o[0] === String(st.valMinP) ? " selected" : "") + ">" + esc(t(o[1])) + "</option>").join("");
      const valBlock = allVals.length
        ? '<div class="value-board"><div class="value-board-head"><h4 class="pixel" style="font-size:10px;color:var(--lime);margin:0">' + esc(t("board_value_title")) + '</h4>' +
          '<div class="vb-filters"><label class="vb-ctl" for="v-ev"><span>' + esc(t("col_min_edge")) + '</span><select id="v-ev">' + evSel + '</select></label>' +
          '<label class="vb-ctl" for="v-p"><span>' + esc(t("col_min_prob")) + '</span><select id="v-p">' + pSel + "</select></label></div></div>" +
          '<p class="tbl-note">' + esc(t("value_board_caution", { roi: roiTxt })) + "</p>" +
          (vals.length
            ? '<p class="tbl-note"><b class="lime">' + esc(t("value_board_count", { shown: Math.min(vals.length, 8), total: allVals.length })) + "</b></p>" +
              '<div class="tbl-wrap"><table class="tbl" style="min-width:0"><thead><tr><th>' + esc(t("col_match")) + '</th><th>' + esc(t("col_pick")) + '</th><th class="num">' + esc(t("col_odds")) + '</th><th class="num">' + esc(t("col_prob")) + '</th><th class="num">' + esc(t("col_edge")) + '</th></tr></thead><tbody>' +
              vals.slice(0, 8).map((x) => '<tr><td class="name">' + esc(x.f.home) + " vs " + esc(x.f.away) + '</td><td class="lime">' + esc(O.pickLabel(x.v.pick)) + '</td><td class="num">' + O.num(x.v.odds) + '</td><td class="num">' + O.pct(x.v.p) + '</td><td class="num"><span class="chip"><b>+' + O.pct(x.v.ev) + "</b></span></td></tr>").join("") + "</tbody></table></div>"
            : '<div class="empty">' + esc(t("value_board_none")) + "</div>") +
          "</div>"
        : "";
      const safeTable = safe.length
        ? '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>#</th><th>' + esc(t("col_match")) + '</th><th>' + esc(t("col_comp")) + '</th><th>' + esc(t("col_kickoff")) + '</th><th>' + esc(t("col_pick")) + '</th><th>' + esc(t("col_conf")) + '</th><th class="num">' + esc(t("col_fair")) + "</th><th></th></tr></thead><tbody>" +
          safe.map((f, i) => "<tr><td class=\"num\">" + (i + 1) + '</td><td class="name">' + esc(f.home) + " vs " + esc(f.away) + '</td><td>' + esc(O.lname(f, "league")) + '</td><td class="nowrap">' + esc(f.kickoff_eat ? f.kickoff_eat.slice(11) : "TBC") + '</td><td class="lime">' + esc(O.pickLabel(f.safest.pick)) + '</td><td class="nowrap">' + O.pct(f.safest.p) + " " + O.asciiBar(f.safest.p, 8) + '</td><td class="num nowrap">' + O.num(f.safest.fair) + (isShort(f.safest) ? ' <span class="chip short-chip">' + esc(t("short_price")) + "</span>" : "") + "</td></tr>").join("") + "</tbody></table></div>"
        : '<div class="empty">' + esc(t("empty_filtered")) + "</div>";
      html += '<div class="card panel-lime tilt"><div class="sec-head"><h3 class="sec-title" style="font-size:14px">' + esc(t("board_safest_title")) + '</h3><span class="badge ok"><span class="dot"></span>TOP ' + safe.length + "</span></div>" +
        '<p class="sec-sub" style="margin-bottom:8px">' + esc(t("board_safest_sub")) + "</p>" +
        valBlock +
        '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:16px 0 8px">' + esc(t("col_conf")) + " · TOP " + safe.length + "</h4>" +
        safeTable +
        '<p class="tbl-note"><a href="performance.html">' + esc(t("perf_link")) + "</a></p>" +
        "</div>";
    }
    if (st.live) {
      const liveOnes = rated.filter((f) => f.selection_eligible === true && (() => { const ls = liveState(f); return ls.live || ls.soon; })());
      html += '<div class="card panel-hot tilt"><div class="sec-head"><h3 class="sec-title" style="font-size:14px">' + esc(t("board_live_title")) + '</h3><span class="badge hot"><span class="dot"></span>' + liveOnes.length + "</span></div>" +
        '<p class="sec-sub" style="margin-bottom:8px">' + esc(t("board_live_sub")) + "</p>" +
        (liveOnes.length ? '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>' + esc(t("col_match")) + '</th><th>' + esc(t("col_comp")) + '</th><th>' + esc(t("col_kickoff")) + '</th><th>' + esc(t("col_pick")) + '</th><th>' + esc(t("col_conf")) + '</th><th>' + esc(t("col_status_r")) + "</th></tr></thead><tbody>" +
          liveOnes.map((f) => { const ls = liveState(f); return '<tr><td class="name">' + esc(f.home) + " vs " + esc(f.away) + '</td><td>' + esc(O.lname(f, "league")) + '</td><td class="nowrap">' + esc(f.kickoff_eat ? f.kickoff_eat.slice(11) : "TBC") + '</td><td class="lime">' + esc(O.pickLabel(f.safest.pick)) + '</td><td class="nowrap">' + O.pct(f.safest.p) + '</td><td><span class="badge ' + (ls.live ? "hot" : "warn") + '"><span class="dot"></span>' + esc(ls.live ? t("b_live") : t("b_soon")) + "</span></td></tr>"; }).join("") + "</tbody></table></div>" : '<div class="empty">' + esc(t("board_live_empty")) + "</div>") +
        "</div>";
    }
    return html;
  }

  // -------------------------------------------------------------- shell
  function compOptions() {
    const p = pred();
    const map = new Map();
    (p.fixtures || []).forEach((f) => {
      if (!map.has(f.comp)) map.set(f.comp, { key: f.comp, name_en: f.league_en, name_fr: f.league_fr, country_en: f.country_en, country_fr: f.country_fr });
    });
    return Array.from(map.values()).sort((a, b) => (O.lname(a) + "").localeCompare(O.lname(b) + ""));
  }

  function buildShell() {
    const main = $("#main");
    const ds = dates();
    const comps = compOptions();
    main.innerHTML = '' +
      '<header class="page-head"><span class="kicker">▸ Ω ' + esc(t("brand_sub")) + '</span><h1 class="page-title grad-text pixel">' + esc(t("pred_title")) + '</h1><p class="page-sub">' + esc(t("pred_sub")) + "</p></header>" +
      O.howto("pred") +
      '<div class="cube-wrap" aria-hidden="true"><div class="cube"><div class="face f1">1\nX\n2</div><div class="face f2">∑\n∫\nΔ</div><div class="face f3">Ω\nπ\nλ</div><div class="face f4">√\n∞\nθ</div><div class="face f5">≠\n≈\n÷</div><div class="face f6">%\n±\n≥</div></div></div>' +
      '<section class="card panel-cyan" aria-label="Filters">' +
      '<div class="controls">' +
      '<div class="ctl"><label for="f-date">' + esc(t("filter_date")) + ' (EAT)</label><div class="date-nav"><button type="button" class="icon-btn" id="d-prev" aria-label="' + esc(t("prev_day")) + '" title="' + esc(t("prev_day")) + '">◀</button><input type="date" id="f-date" value="' + esc(st.date) + '"><button type="button" class="icon-btn" id="d-next" aria-label="' + esc(t("next_day")) + '" title="' + esc(t("next_day")) + '">▶</button></div></div>' +
      '<div class="ctl"><label for="f-comp">' + esc(t("filter_league")) + '</label><select id="f-comp"><option value="all">' + esc(t("all_leagues")) + "</option>" + comps.map((c) => '<option value="' + esc(c.key) + '"' + (st.comp === c.key ? " selected" : "") + ">" + O.flag(c.country_en) + " " + esc(O.lname(c)) + (c.country_en ? " · " + esc(O.lname(c, "country")) : "") + "</option>").join("") + "</select></div>" +
      '<div class="ctl"><label for="f-win">' + esc(t("filter_time")) + '</label><select id="f-win">' +
      '<option value="all">' + esc(t("all_times")) + "</option>" +
      [["3", "next_3h"], ["6", "next_6h"], ["12", "next_12h"], ["24", "next_24h"], ["72", "next_3d"], ["168", "next_7d"]].map((w) => '<option value="' + w[0] + '"' + (st.win === w[0] ? " selected" : "") + ">" + esc(t(w[1])) + "</option>").join("") + "</select></div>" +
      "</div>" +
      '<div class="toggles">' +
      '<div class="view-toggle" role="group" aria-label="' + esc(t("pred_view_label")) + '"><span class="vt-lab">' + esc(t("pred_view_label")) + '</span><button type="button" class="vt-btn" data-view="simple">' + esc(t("pred_view_simple")) + '</button><button type="button" class="vt-btn" data-view="detailed">' + esc(t("pred_view_detailed")) + "</button></div>" +
      '<label class="switch"><input type="checkbox" id="t-safest"' + (st.safest ? " checked" : "") + '><span class="track" aria-hidden="true"></span><span class="sw-lab">' + esc(t("toggle_safest")) + "</span></label>" +
      '<label class="switch"><input type="checkbox" id="t-live"' + (st.live ? " checked" : "") + '><span class="track" aria-hidden="true"></span><span class="sw-lab">' + esc(t("toggle_live")) + "</span></label>" +
      '<button type="button" class="icon-btn" id="f-reset">' + esc(t("reset_filters")) + "</button>" +
      "</div></section>" +
      '<div id="summary" class="summary-line" aria-live="polite"></div>' +
      '<div id="sparse" aria-live="polite"></div>' +
      '<div id="board"></div>' +
      '<div id="grid" class="fx-grid"></div>';

    const dd = $("#f-date"); if (dd && ds.length) { dd.min = ds[0]; dd.max = ds[ds.length - 1]; }
    const on = (id, ev, fn) => { const el = $("#" + id); if (el) el.addEventListener(ev, fn); };
    on("f-date", "change", (e) => { if (e.target.value) { st.date = e.target.value; applyFilters(); } });
    on("f-comp", "change", (e) => { st.comp = e.target.value; applyFilters(); });
    on("f-win", "change", (e) => { st.win = e.target.value; applyFilters(); });
    on("t-safest", "change", (e) => { st.safest = e.target.checked; applyFilters(); });
    on("t-live", "change", (e) => { st.live = e.target.checked; applyFilters(); });
    on("f-reset", "click", () => { st.comp = "all"; st.win = "all"; st.safest = false; st.live = false; st.valEv = "0"; st.valMinP = "0"; st.date = defaultDate(); $("#f-comp").value = "all"; $("#f-win").value = "all"; $("#t-safest").checked = false; $("#t-live").checked = false; $("#f-date").value = st.date; applyFilters(); });
    on("d-prev", "click", () => stepDate(-1));
    on("d-next", "click", () => stepDate(1));
    $$(".vt-btn").forEach((b) => b.addEventListener("click", () => setView(b.dataset.view)));
    syncViewButtons();
    const grid = $("#grid");
    grid.addEventListener("click", (e) => {
      const openBtn = e.target.closest("button[data-open-match]");
      if (openBtn) {
        st.focus = openBtn.dataset.openMatch;
        st.view = "detailed";
        try { localStorage.setItem("omega_pred_view", "detailed"); } catch (err) { /* ignore */ }
        applyFilters();
        return;
      }
      const btn = e.target.closest("button[data-act]");
      if (!btn) return;
      const id = btn.dataset.id;
      const set = btn.dataset.act === "markets" ? st.open : st.openOdds;
      const open = !set.has(id);
      if (open) set.add(id); else set.delete(id);
      persistDrawers();
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      const panel = document.getElementById((btn.dataset.act === "markets" ? "mk-" : "od-") + id);
      if (panel) panel.classList.toggle("open", open);
      btn.textContent = btn.dataset.act === "markets" ? (open ? t("hide_markets") : t("all_markets")) + " ▾" : (open ? t("hide_odds") : t("odds_value")) + " ▾";
    });
    // remember sub-drawer (details) state inside market cards
    grid.addEventListener("toggle", (e) => {
      const d = e.target && e.target.closest ? e.target.closest("details.acc[data-key]") : null;
      if (!d) return;
      if (d.open) st.catOpen.add(d.dataset.key); else st.catOpen.delete(d.dataset.key);
    }, true);
    const boardEl = $("#board");
    if (boardEl) boardEl.addEventListener("change", (e) => {
      if (e.target.id === "v-ev") st.valEv = e.target.value;
      else if (e.target.id === "v-p") st.valMinP = e.target.value;
      else return;
      boardEl.innerHTML = boardHTML(filtered());
    });
    const sparseBox = $("#sparse");
    if (sparseBox) sparseBox.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-goto-date]");
      if (b) {
        st.date = b.dataset.gotoDate;
        const dd = $("#f-date"); if (dd) dd.value = st.date;
        applyFilters();
        const top = $("#summary"); if (top) top.scrollIntoView({ behavior: "smooth", block: "start" });
        return;
      }
      if (e.target.closest("#sparse-reset")) { const rb = $("#f-reset"); if (rb) rb.click(); }
    });
    st.shellBuilt = true;
  }

  function stepDate(dir) {
    const ds = dates();
    if (!ds.length) return;
    let i = ds.indexOf(st.date);
    if (i < 0) { i = ds.findIndex((d) => d >= st.date); if (i < 0) i = ds.length - 1; }
    let j = i + dir;
    if (j < 0) j = 0; if (j >= ds.length) j = ds.length - 1;
    if (ds[j] !== st.date) { st.date = ds[j]; const dd = $("#f-date"); if (dd) dd.value = st.date; applyFilters(); }
  }

  function applyFilters() {
    const list = filtered();
    const rated = list.filter(isRenderableRatedFixture);
    const sum = $("#summary");
    if (sum) {
      const chips = [
        '<span class="badge info"><span class="dot"></span>' + esc(O.fmtDateShort(st.date)) + " · EAT</span>",
        '<span class="badge"><span class="dot"></span>' + esc(t("summary_fixtures", { n: list.length })) + "</span>",
        '<span class="badge ok"><span class="dot"></span>' + esc(t("summary_rated", { n: rated.length })) + "</span>",
        '<span class="badge hot"><span class="dot"></span>' + esc(t("summary_verified", { n: list.filter((f) => f.verified).length })) + "</span>",
        '<span class="badge warn"><span class="dot"></span>' + esc(t("summary_odds", { n: list.filter((f) => f.books && f.books.length).length })) + "</span>",
      ];
      if (st.comp !== "all") { const c = compOptions().find((x) => x.key === st.comp); if (c) chips.push('<span class="badge info"><span class="dot"></span>' + esc(O.lname(c)) + "</span>"); }
      if (st.win !== "all") chips.push('<span class="badge info"><span class="dot"></span>' + esc(t({ "3": "next_3h", "6": "next_6h", "12": "next_12h", "24": "next_24h", "72": "next_3d", "168": "next_7d" }[st.win])) + "</span>");
      sum.innerHTML = chips.join("");
    }
    const board = $("#board");
    if (board) board.innerHTML = boardHTML(list);
    const sparse = $("#sparse");
    if (sparse) sparse.innerHTML = sparseHTML(list);
    const grid = $("#grid");
    if (grid) {
      if (st.view === "simple") {
        grid.className = "fx-simple";
        grid.innerHTML = simpleView(list);
      } else {
        grid.className = "fx-grid";
        grid.innerHTML = list.length ? list.map(card).join("") : '<div class="empty" style="grid-column:1/-1"><span class="big">∅</span>' + esc(t("empty_filtered")) + "</div>";
      }
      O.setTilt(grid);
      syncViewButtons();
    }
    if (st.focus) {
      const el = document.getElementById("fx-" + st.focus);
      st.focus = null;
      if (el) {
        setTimeout(() => { el.scrollIntoView({ behavior: "smooth", block: "start" }); el.style.borderColor = "var(--lime)"; setTimeout(() => { el.style.borderColor = ""; }, 2400); }, 60);
      }
    }
  }

  function render() {
    const main = $("#main");
    const p = pred();
    if (!p || !O.state.meta) {
      main.innerHTML = O.state.offline && !p
        ? '<div class="empty"><span class="big">Ω</span>' + esc(t("load_error")) + ' <button type="button" class="btn small" id="retry">' + esc(t("retry")) + "</button></div>"
        : '<div class="loader"><span class="spin-glyph">Ω</span><br>' + esc(t("loading")) + "</div>";
      const rb = $("#retry"); if (rb) rb.addEventListener("click", () => O.loadData(true));
      st.shellBuilt = false;
      return;
    }
    // read URL parameters once
    if (!st._init) {
      st._init = true;
      try {
        const q = new URLSearchParams(location.search);
        if (q.get("date")) st.date = q.get("date");
        if (q.get("comp")) st.comp = q.get("comp");
        if (q.get("match")) {
          st.focus = q.get("match");
          st.view = "detailed";
          const f = (p.fixtures || []).find((x) => x.id === q.get("match"));
          if (f) { st.date = f.date_eat; st.comp = f.comp; st.open.add(f.id); st.openOdds.add(f.id); }
        }
      } catch (e) { /* ignore */ }
    }
    if (!st.date) st.date = defaultDate();
    buildShell();
    applyFilters();
  }

  document.addEventListener("DOMContentLoaded", () => O.boot("prediction", render));
})();
