/* OMEGA — Performance & Methodology page renderer */
(function () {
  const O = window.OMEGA;
  const I = window.OMEGA_I18N;
  const t = I.t;
  const $ = O.$, esc = O.esc;
  const openAcc = new Set(["backtest"]);
  let toggleBound = false;

  function acc(key, title, body, badge) {
    return '<details class="acc" data-acc="' + key + '"' + (openAcc.has(key) ? " open" : "") + ">" +
      '<summary><span class="chev" aria-hidden="true">›</span><span class="acc-sum-text">' + esc(title) + "</span>" +
      '<span class="acc-sum-right">' + (badge || "") + "</span></summary>" +
      '<div class="acc-body">' + body + "</div></details>";
  }
  function tbl(headers, rows, minWidth) {
    return '<div class="tbl-wrap"><table class="tbl"' + (minWidth ? ' style="min-width:' + minWidth + 'px"' : "") + "><thead><tr>" +
      headers.map((h) => "<th" + (h.num ? ' class="num"' : "") + ">" + esc(h.label) + "</th>").join("") +
      "</tr></thead><tbody>" + rows.join("") + "</tbody></table></div>";
  }
  function kv(k, v, cls) {
    return '<div><span class="k">' + esc(k) + '</span><span class="v ' + (cls || "") + '">' + v + "</span></div>";
  }
  function gapCell(rate, pred) {
    if (rate == null || pred == null) return "—";
    const d = rate - pred;
    const cls = Math.abs(d) <= 0.03 ? "lime" : (Math.abs(d) <= 0.07 ? "orange" : "red");
    return '<span class="' + cls + '">' + (d >= 0 ? "+" : "") + O.pct(d) + "</span>";
  }

  function resultProvenanceNote(resultProv) {
    if (!resultProv || resultProv.total == null) {
      return '<p class="disclaimer"><b>' + esc(t("result_provenance_unavailable")) + '</b></p>';
    }
    const duplicates = (resultProv.unresolved_duplicate_primary || 0) +
      (resultProv.unresolved_duplicate_secondary || 0);
    return '<p class="disclaimer"><b>' + esc(t("result_provenance_note", {
      single: O.int(resultProv.single_source || 0),
      verified: O.int(resultProv.independently_verified || 0),
      coverage: O.int(resultProv.coverage_pct || 0),
      conflicts: O.int(resultProv.conflicts || 0),
      excluded: O.int(resultProv.excluded_from_model_use || 0),
      duplicates: O.int(duplicates),
      unclassified: O.int(resultProv.unclassified || 0)
    })) + '</b></p>';
  }

  function render() {
    const main = $("#main");
    const meta = O.state.meta;
    const perf = O.state.performance;
    const news = O.state.news;
    const ledger = O.state.ledger;
    if (!main) return;
    if (!perf || !meta) {
      main.innerHTML = O.state.offline && !perf
        ? '<div class="empty"><span class="big">Ω</span>' + esc(t("load_error")) + ' <button type="button" class="btn small" id="retry">' + esc(t("retry")) + "</button></div>"
        : '<div class="loader"><span class="spin-glyph">Ω</span><br>' + esc(t("loading")) + "</div>";
      const rb = $("#retry"); if (rb) rb.addEventListener("click", () => O.loadData(true));
      return;
    }
    if (!toggleBound) {
      toggleBound = true;
      main.addEventListener("toggle", (e) => {
        const d = e.target && e.target.closest ? e.target.closest("details[data-acc]") : null;
        if (!d) return;
        if (d.open) openAcc.add(d.dataset.acc); else openAcc.delete(d.dataset.acc);
      }, true);
      window.addEventListener("hashchange", () => {
        const h = (location.hash || "").replace(/^#/, "").replace(/[^a-z0-9_-]/gi, "");
        const target = main.querySelector('details.acc[data-acc="' + h + '"]');
        if (target) { target.open = true; openAcc.add(target.dataset.acc); target.scrollIntoView({ block: "start" }); }
      });
    }
    const o = perf.omega, base = perf.league_baseline, p12 = perf.prev12, lr = perf.live_record || {}, sr = perf.season_record || {};
    const gate = perf.gate || { ok: false, checks: [] };
    const lang = I.getLang();
    const metricSample = Number(o.matches);
    function validRateRows(rows, requireFullSample) {
      if (!Array.isArray(rows) || !rows.length || !Number.isInteger(metricSample) || metricSample <= 0) return false;
      let total = 0;
      for (const item of rows) {
        if (!item || !Number.isInteger(item.n) || item.n <= 0 ||
            typeof item.hit_rate !== "number" || !Number.isFinite(item.hit_rate) || item.hit_rate < 0 || item.hit_rate > 1 ||
            typeof item.brier !== "number" || !Number.isFinite(item.brier) || item.brier < 0 ||
            typeof item.logloss !== "number" || !Number.isFinite(item.logloss) || item.logloss < 0 ||
            (item.safest_hit_rate != null && (typeof item.safest_hit_rate !== "number" ||
              !Number.isFinite(item.safest_hit_rate) || item.safest_hit_rate < 0 || item.safest_hit_rate > 1))) return false;
        total += item.n;
      }
      return requireFullSample ? total === metricSample : total <= metricSample;
    }
    function validBandRows(rows, expectedSample) {
      if (!Array.isArray(rows) || !rows.length) return false;
      let total = 0;
      for (const item of rows) {
        if (!item || !Number.isInteger(item.n) || item.n <= 0 ||
            !Number.isInteger(item.hits) || item.hits < 0 || item.hits > item.n ||
            typeof item.hit_rate !== "number" || !Number.isFinite(item.hit_rate) ||
            Math.abs(item.hit_rate - item.hits / item.n) > 0.001 ||
            typeof item.avg_pred !== "number" || !Number.isFinite(item.avg_pred) ||
            item.avg_pred < 0 || item.avg_pred > 1) return false;
        total += item.n;
      }
      return total === expectedSample;
    }
    function validThresholdRows(rows) {
      if (!Array.isArray(rows) || !rows.length) return false;
      let previousN = Infinity, previousThreshold = -Infinity;
      return rows.every((item) => {
        const threshold = Number(item && item.threshold);
        if (!item || !Number.isFinite(threshold) || threshold <= previousThreshold ||
            !Number.isInteger(item.n) || item.n <= 0 || item.n > metricSample ||
            !Number.isInteger(item.hits) || item.hits < 0 || item.hits > item.n ||
            typeof item.hit_rate !== "number" || !Number.isFinite(item.hit_rate) ||
            Math.abs(item.hit_rate - item.hits / item.n) > 0.001 || item.n > previousN) return false;
        previousThreshold = threshold; previousN = item.n;
        return true;
      });
    }
    const seasonSource = Array.isArray(perf.seasons) ? perf.seasons : [];
    const monthSource = Array.isArray(perf.monthly) ? perf.monthly : [];
    const leagueSource = Array.isArray(perf.leagues) ? perf.leagues : [];
    const seasonMetricsValid = validRateRows(seasonSource, true);
    const leagueMetricsValid = validRateRows(leagueSource, true);
    const monthMetricsValid = validRateRows(monthSource, false) &&
      monthSource.every((item, index) => /^\d{4}-(0[1-9]|1[0-2])$/.test(item.month) &&
        (index === 0 || monthSource[index - 1].month < item.month));
    const bandsMetricsValid = validBandRows(perf.bands, metricSample);
    const safestBandsMetricsValid = validBandRows(perf.bands_safest, metricSample);
    const thresholdsMetricsValid = validThresholdRows(perf.thresholds);
    const currentSeasonRow = seasonSource.find((item) => item.season === sr.season);
    const seasonRecordValid = seasonMetricsValid && currentSeasonRow &&
      sr.matches === currentSeasonRow.n && sr.hit_rate === currentSeasonRow.hit_rate &&
      sr.brier === currentSeasonRow.brier && sr.logloss === currentSeasonRow.logloss;

    // ------------------------------------------------ live + season record
    const liveMetricsValid = lr.metrics_validated === true;
    const liveSettled = liveMetricsValid ? (lr.settled || 0) : 0;
    const livePending = liveMetricsValid ? (lr.pending || 0) : 0;
    const liveKv = !liveMetricsValid
      ? kv(t("settle"), "—") + kv(t("hits"), "—") + kv(t("misses"), "—") + kv(t("hit_rate"), "—") + kv(t("brier"), "—") + kv(t("logloss"), "—") + kv(t("pending"), "—")
      : liveSettled
        ? kv(t("settle"), liveSettled, "cyan") + kv(t("hits"), lr.hits, "lime") + kv(t("misses"), lr.misses, "red") + kv(t("hit_rate"), O.pct(lr.hit_rate), "lime") + kv(t("brier"), O.num(lr.brier, 4), "cyan") + kv(t("logloss"), O.num(lr.logloss, 4), "magenta") + kv(t("safest_settled"), lr.safest_settled ? O.pct(lr.safest_hit_rate) + " (" + lr.safest_hits + "/" + lr.safest_settled + ")" : "—", "gold") + kv(t("pending"), livePending, "orange")
        : kv(t("settle"), 0, "cyan") + kv(t("hits"), 0) + kv(t("misses"), 0) + kv(t("hit_rate"), "—") + kv(t("brier"), "—") + kv(t("logloss"), "—") + kv(t("pending"), livePending, "orange");
    const seasonKv = seasonRecordValid
      ? kv(t("settle"), O.int(sr.matches), "cyan") + kv(t("hit_rate"), O.pct(sr.hit_rate), "lime") + kv(t("safest_settled"), O.pct(sr.safest_hit_rate), "gold") + kv(t("brier"), O.num(sr.brier, 4), "cyan") + kv(t("logloss"), O.num(sr.logloss, 4), "magenta") + kv(t("league_baseline"), O.num(sr.baseline_logloss, 4), "orange")
      : kv(t("settle"), "—") + kv(t("hit_rate"), "—") + kv(t("safest_settled"), "—") + kv(t("brier"), "—") + kv(t("logloss"), "—") + kv(t("league_baseline"), "—");

    const liveArr = ((ledger && ledger.live) || []).filter((e) => e.selection_eligible === true);
    const pendingArr = liveArr.filter((e) => e.status === "pending").slice().sort((a, b) => String(a.kickoff_eat || a.date_eat).localeCompare(String(b.kickoff_eat || b.date_eat)));
    const fp = pendingArr[0] || null;
    const firstPendingTxt = fp ? O.fmtDateShort(fp.date_eat) + (fp.kickoff_eat ? " · " + fp.kickoff_eat.slice(11) + " EAT" : "") : "—";
    const voidCount = liveMetricsValid && lr.void != null ? lr.void : liveArr.filter((e) => e.status === "void").length;
    const tlBy = {};
    pendingArr.forEach((e) => { if (e.date_eat) tlBy[e.date_eat] = (tlBy[e.date_eat] || 0) + 1; });
    const tlDates = Object.keys(tlBy).sort();
    const openedRaw = liveArr.map((e) => e.added_utc).filter(Boolean).sort()[0];
    const openedTxt = openedRaw ? O.fmtDateShort(String(openedRaw).slice(0, 10)) : "";
    const settleTimeline = tlDates.length
      ? '<div class="settle-cal"><h4 class="pixel" style="font-size:9px;color:var(--cyan);margin:2px 0 6px">' + esc(t("settle_timeline_title")) + '</h4><div class="cal-chips">' +
        tlDates.slice(0, 12).map((d) => '<span class="cal-chip"><b>' + esc(O.fmtDateShort(d)) + "</b> " + tlBy[d] + "</span>").join("") + "</div>" +
        '<p class="settle-meta" style="margin-top:8px">' + esc(t("settle_timeline_note")) + (openedTxt ? " " + esc(t("settle_opened", { d: openedTxt })) : "") + "</p></div>"
      : "";
    const liveIntegrityNote = !liveMetricsValid
      ? '<p class="disclaimer"><b>' + esc(lang === "fr"
          ? "Les statistiques du registre seront affichées après une actualisation validée des règlements."
          : "Live ledger statistics will appear after a validated settlement refresh.") + "</b></p>"
      : "";
    const liveSampleNote = liveMetricsValid && liveSettled < 30
      ? '<p class="disclaimer"><b>' + esc(t("live_small_sample", { n: O.int(lr.settled || 0) })) + "</b></p>"
      : "";
    const settlementAudit = meta.settlement_audit || {};
    const settlementAuditHTML = settlementAudit.total_pending_checked != null
      ? '<div class="card" style="margin-top:12px"><h3 class="settle-title">' + esc(t("settlement_audit_title")) + "</h3>" +
        '<div class="kv">' +
        kv(t("settlement_checked"), O.int(settlementAudit.total_pending_checked), "cyan") +
        kv(t("settlement_delayed"), O.int(settlementAudit.delayed_or_overdue || 0), (settlementAudit.delayed_or_overdue || 0) ? "orange" : "lime") +
        kv(t("settlement_review"), O.int(settlementAudit.needs_review || 0), (settlementAudit.needs_review || 0) ? "orange" : "lime") +
        "</div><p class=\"tbl-note\">" + esc(t("settlement_audit_note")) + "</p></div>"
      : "";
    const settleBox = !liveMetricsValid
      ? ""
      : liveSettled
        ? '<p class="tbl-note">' + esc(t("settle_box_text")) + "</p>"
        : '<div class="settle-box"><h3 class="settle-title">' + esc(t("settle_box_title")) + "</h3><p>" + esc(t("settle_box_text")) + '</p><p class="settle-meta">' + esc(t("settle_waiting", { pending: livePending, d: firstPendingTxt })) + "</p>" +
          (voidCount ? '<p class="settle-meta">' + esc(t("settle_void_note", { void: voidCount })) + "</p>" : "") +
          settleTimeline +
          '<p class="settle-meta">' + esc(t("settle_wf_lead")) + "</p></div>";

    const tiles = '<section class="section" id="live" aria-labelledby="live-title">' +
      '<div class="sec-head"><h2 class="sec-title grad-text" id="live-title">' + esc(t("live_record_title")) + '</h2><span class="badge ' + (!liveMetricsValid ? "info" : (livePending ? "warn" : "ok")) + '"><span class="dot"></span>' + (liveMetricsValid ? livePending : "—") + " " + esc(t("pending")) + "</span></div>" +
      '<p class="sec-sub">' + esc(t("live_record_note")) + "</p>" +
      liveIntegrityNote +
      liveSampleNote +
      '<div class="card panel-cyan tilt"><div class="kv">' + liveKv + "</div>" +
      settleBox + "</div>" +
      settlementAuditHTML +
      '<div class="sec-head" style="margin-top:18px"><h3 class="sec-title" style="font-size:14px">' + esc(t("season_record_title")) + '</h3><span class="badge info"><span class="dot"></span>' + esc(sr.season || meta.current_season) + "</span></div>" +
      '<p class="sec-sub">' + esc(t("season_record_note", { season: sr.season || meta.current_season })) + "</p>" +
      '<div class="card tilt"><div class="kv">' + seasonKv + "</div></div></section>";

    // ------------------------------------------------------------- gate
    const gateHTML = '<section class="section" id="gate" aria-labelledby="gate-title">' +
      '<div class="sec-head"><h2 class="sec-title grad-text" id="gate-title">' + esc(t("gate_title")) + "</h2></div>" +
      '<div class="gate ' + (gate.ok ? "ok" : "bad") + '">' +
      '<div class="gate-head"><span class="gate-status">' + esc(gate.ok ? "✔ " + t("gate_pass") : "✖ " + t("gate_fail")) + '</span><span class="muted small">' + esc(t("gate_note")) + "</span></div>" +
      '<div class="check-list">' + (gate.checks || []).map((c) => {
        const label = t("gate_" + c.key) || c.key;
        const val = typeof c.value === "number" ? (c.key === "sample" || c.key === "fixture_verification" ? O.int(c.value) : O.num(c.value, 4)) : c.value;
        return '<div class="check ' + (c.ok ? "ok" : "bad") + '"><span class="mark" aria-hidden="true">' + (c.ok ? "✔" : "✖") + '</span><span><span>' + esc(label) + "</span><span class=\"c-val\">" + esc(val) + " · " + esc(c.target) + "</span></span></div>";
      }).join("") + "</div></div></section>";

    // --------------------------------------------------------- backtest
    const btRows = [
      "<tr><td class=\"name lime\">" + esc(t("omega_ensemble")) + '</td><td class="num">' + O.int(o.matches) + '</td><td class="num">' + O.num(o.brier, 4) + '</td><td class="num">' + O.num(o.logloss, 4) + '</td><td class="num">' + O.pct(o.hit_rate) + " " + O.asciiBar(o.hit_rate, 8) + "</td></tr>",
      '<tr><td class="name">' + esc(t("prev12_name")) + '</td><td class="num">' + O.int(o.matches) + '</td><td class="num">' + O.num(p12.brier, 4) + '</td><td class="num">' + O.num(p12.logloss, 4) + '</td><td class="num">—</td></tr>',
      '<tr><td class="name">' + esc(t("league_baseline")) + '</td><td class="num">' + O.int(o.matches) + '</td><td class="num">' + O.num(base.brier, 4) + '</td><td class="num">' + O.num(base.logloss, 4) + '</td><td class="num">' + O.pct(base.hit_rate) + " " + O.asciiBar(base.hit_rate, 8, "orange") + "</td></tr>",
    ];
    const seasonRows = (seasonMetricsValid ? seasonSource : []).map((s) => '<tr><td class="name">' + esc(s.season) + '</td><td class="num">' + O.int(s.n) + '</td><td class="num">' + O.num(s.brier, 4) + '</td><td class="num">' + O.num(s.logloss, 4) + '</td><td class="num">' + O.pct(s.hit_rate) + " " + O.asciiBar(s.hit_rate, 8) + "</td></tr>");
    const monthRows = (monthMetricsValid ? monthSource : []).map((m) => '<tr><td class="name">' + esc(m.month) + '</td><td class="num">' + O.int(m.n) + '</td><td class="num">' + O.num(m.brier, 4) + '</td><td class="num">' + O.num(m.logloss, 4) + '</td><td class="num">' + O.pct(m.hit_rate) + " " + O.asciiBar(m.hit_rate, 8) + '</td><td class="num">' + O.pct(m.safest_hit_rate) + " " + O.asciiBar(m.safest_hit_rate, 8, "magenta") + "</td></tr>");
    const roll = liveMetricsValid ? (lr.rolling || {}) : {};
    function rollRow(label, x) {
      if (!x || !x.settled) return '<tr><td class="name">' + esc(label) + '</td><td class="num">0</td><td class="num">—</td><td class="num">—</td><td class="num">—</td><td class="num">—</td></tr>';
      return '<tr><td class="name">' + esc(label) + '</td><td class="num">' + O.int(x.settled) + '</td><td class="num lime">' + O.pct(x.hit_rate) + '</td><td class="num">' + O.num(x.brier, 4) + '</td><td class="num">' + O.num(x.logloss, 4) + '</td><td class="num gold">' + (x.safest_settled ? O.pct(x.safest_hit_rate) + " (" + x.safest_hits + "/" + x.safest_settled + ")" : "—") + "</td></tr>";
    }
    const rollingBody = '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:18px 0 8px">' + esc(t("rolling_title")) + "</h4>" +
      tbl([{ label: t("col_window") }, { label: t("settle"), num: true }, { label: t("hit_rate"), num: true }, { label: t("brier"), num: true }, { label: t("logloss"), num: true }, { label: t("safest_settled"), num: true }],
        [rollRow(t("rolling_30"), roll.d30), rollRow(t("rolling_90"), roll.d90), rollRow(t("rolling_all"), lr)], 620) +
      '<p class="tbl-note">' + esc(t("rolling_note")) + "</p>" +
      (liveSettled ? "" : '<p class="tbl-note"><b class="orange">' + esc(t("rolling_none")) + "</b></p>");
    const uncertainty = perf.uncertainty || {};
    function intervalText(item) {
      const ci = item && item.hit_rate_ci;
      return ci && ci.length === 2 ? O.pct(ci[0]) + "–" + O.pct(ci[1]) + " (n=" + O.int(item.n) + ")" : "—";
    }
    const uncertaintyLine = uncertainty.one_x_two && uncertainty.safest
      ? '<p class="tbl-note"><b>' + esc(t("uncertainty_note")) + '</b><br>1X2: ' +
        esc(intervalText(uncertainty.one_x_two)) + ' · Safest: ' + esc(intervalText(uncertainty.safest)) + "</p>"
      : "";
    const resultProv = perf.result_provenance || {};
    const provenanceLine = resultProvenanceNote(resultProv);
    const btBody = '<p class="sec-sub">' + esc(t("bt_note", { a: perf.window.start_main, b: perf.window.start_extra, c: perf.window.end || perf.today_eat })) + "</p>" + provenanceLine +
      tbl([{ label: t("col_system") }, { label: t("col_matches"), num: true }, { label: t("col_brier"), num: true }, { label: t("col_logloss"), num: true }, { label: t("hit_rate"), num: true }], btRows) +
      uncertaintyLine +
      '<p class="tbl-note">' + esc(t("prev12_note")) + "</p>" +
      rollingBody +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:16px 0 8px">' + esc(t("seasons_table")) + "</h4>" +
      tbl([{ label: t("col_month") }, { label: t("col_matches"), num: true }, { label: t("col_brier"), num: true }, { label: t("col_logloss"), num: true }, { label: t("hit_rate"), num: true }], seasonRows) + (seasonMetricsValid ? "" : '<p class="disclaimer">Season statistics are unavailable because their sample counts or metrics are inconsistent.</p>') +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:16px 0 8px">' + esc(t("monthly_table")) + "</h4>" +
      tbl([{ label: t("col_month") }, { label: t("col_matches"), num: true }, { label: t("col_brier"), num: true }, { label: t("col_logloss"), num: true }, { label: t("hit_rate"), num: true }, { label: t("col_safest"), num: true }], monthRows) + (monthMetricsValid ? "" : '<p class="disclaimer">Monthly statistics are unavailable because their dates, sample counts, or metrics are inconsistent.</p>');

    // ------------------------------------------------------- calibration
    function bandTable(rows, expectedSample) {
      const valid = validBandRows(rows, expectedSample);
      return tbl([{ label: t("col_band") }, { label: t("col_matches"), num: true }, { label: t("col_avg_pred"), num: true }, { label: t("col_actual"), num: true }, { label: t("col_gap"), num: true }, { label: "" }],
        (valid ? rows : []).map((b) => '<tr><td class="name">' + esc(Math.round(parseFloat(b.band) * 100) + "–" + (Math.round(parseFloat(b.band) * 100) + 10)) + "%</td><td class=\"num\">" + O.int(b.n) + '</td><td class="num cyan">' + O.pct(b.avg_pred) + '</td><td class="num lime">' + O.pct(b.hit_rate) + '</td><td class="num">' + gapCell(b.hit_rate, b.avg_pred) + "</td><td>" + O.pbar(b.hit_rate, "cyan") + "</td></tr>"), 480);
    }
    const safestMarketSource = Array.isArray(perf.bands_safest_by_market) ? perf.bands_safest_by_market : [];
    const validSafestMarketSource = safestMarketSource.filter((m) =>
      m && typeof m.market === "string" && Array.isArray(m.bands) && m.bands.length > 0
    );
    const safestMarketTables = validSafestMarketSource.length
      ? validSafestMarketSource.map((m) => '<h4 class="pixel" style="font-size:10px;color:var(--gold);margin:16px 0 6px">' +
          esc(m.market.toUpperCase()) + ' · ECE ' + esc(O.pct(m.ece)) + "</h4>" + bandTable(m.bands, m.bands.reduce((n, item) => n + item.n, 0))).join("")
      : '<p class="disclaimer">' + esc(lang === "fr"
          ? "Calibration par marché indisponible dans cet instantané historique."
          : "By-market calibration is unavailable in this historical snapshot.") + "</p>";
    const candidateAudit = perf.candidate_market_audit || {};
    const candidateMarkets = candidateAudit.markets || {};
    const candidateLabels = { en: { "1x2": "1X2", dc: "Double chance", ou15: "Over/Under 1.5", ou25: "Over/Under 2.5", ou35: "Over/Under 3.5", btts: "Both teams to score" }, fr: { "1x2": "1N2", dc: "Double chance", ou15: "Plus/Moins 1,5", ou25: "Plus/Moins 2,5", ou35: "Plus/Moins 3,5", btts: "Les deux équipes marquent" } };
    const auditKeys = ["1x2", "dc", "ou15", "ou25", "ou35", "btts"];
    const candidateAuditAvailable = auditKeys.some((key) => {
      const item = candidateMarkets[key];
      return item && Number.isInteger(item.n) && item.n > 0;
    });
    const candidateAuditRows = auditKeys.filter((key) => {
      const item = candidateMarkets[key];
      return item && Number.isInteger(item.n) && item.n > 0;
    }).map((key) => {
      const item = candidateMarkets[key];
      const interval = Array.isArray(item.hit_rate_wilson_95) && item.hit_rate_wilson_95.length === 2
        ? O.pct(item.hit_rate_wilson_95[0]) + "–" + O.pct(item.hit_rate_wilson_95[1]) : "—";
      const paired = item.paired_brier_vs_1x2;
      const pairedText = paired && paired.mean_delta != null
        ? O.num(paired.mean_delta, 4) + (Array.isArray(paired.ci95) ? " (" + O.num(paired.ci95[0], 4) + "–" + O.num(paired.ci95[1], 4) + ")" : "")
        : (key === "1x2" ? "Reference" : "—");
      return '<tr><td class="name">' + esc(candidateLabels[lang] ? candidateLabels[lang][key] : candidateLabels.en[key]) + '</td><td class="num">' + O.int(item.n || 0) + '</td><td class="num">' + (item.hit_rate == null ? "—" : O.pct(item.hit_rate)) + '</td><td class="num">' + interval + '</td><td class="num">' + (item.mean_predicted_probability == null ? "—" : O.pct(item.mean_predicted_probability)) + '</td><td class="num">' + (item.brier == null ? "—" : O.num(item.brier, 4)) + '</td><td class="num">' + pairedText + '</td><td class="num">' + (item.calibration_gap == null ? "—" : O.pct(item.calibration_gap)) + '</td></tr>';
    }).join("");
    const candidateAuditBody = '<h4 class="pixel" style="font-size:10px;color:var(--gold);margin:16px 0 8px">' + (lang === "fr" ? "AUDIT COMPARATIF DES MARCHÉS" : "CANDIDATE-MARKET COMPARISON") + "</h4>" +
      '<p class="sec-sub">' + (lang === "fr" ? "Diagnostic hors échantillon. Les marchés ont des événements cibles différents : les écarts Brier et intervalles entre marchés sont exploratoires, pas des tests de supériorité. IC de Wilson à 95 % ; intervalle descriptif apparié affiché à partir de 30 matchs. Aucune règle de sélection en direct." : "Out-of-sample diagnostics. Markets have different target events: cross-market Brier differences and intervals are exploratory, not tests of superiority. 95% Wilson interval; descriptive paired interval shown from 30 matches. No live selection rule.") + "</p>" +
      (candidateAuditAvailable
        ? tbl([{ label: t("col_market") }, { label: t("col_matches"), num: true }, { label: t("hit_rate"), num: true }, { label: "95% CI", num: true }, { label: lang === "fr" ? "Prob. moy." : "Mean prob.", num: true }, { label: t("col_brier"), num: true }, { label: lang === "fr" ? "Δ Brier vs 1N2 (IC 95 %)" : "Paired Δ Brier vs 1X2 (95% CI)", num: true }, { label: lang === "fr" ? "Écart" : "Gap", num: true }], candidateAuditRows, 900)
        : '<p class="disclaimer">' + esc(lang === "fr"
            ? "Audit comparatif des marchés indisponible dans cet instantané historique ; aucun échantillon vérifié n’est fourni."
            : "Candidate-market comparison is unavailable in this historical snapshot; no verified sample is supplied.") + "</p>");
    const bandsBody = '<p class="sec-sub">' + esc(t("bands_note")) + "</p>" +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:4px 0 8px">' + esc(t("bands_teams")) + "</h4>" + bandTable(perf.bands || [], metricSample) +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:16px 0 8px">' + esc(t("bands_safest")) + "</h4>" + bandTable(perf.bands_safest || [], metricSample) +
      '<p class="sec-sub">' + esc(t("bands_safest")) + " — by selected market</p>" + safestMarketTables + candidateAuditBody +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:16px 0 8px">' + esc(t("thresholds_title") || "Safest pick by confidence threshold") + "</h4>" +
      tbl([{ label: t("col_band"), num: true }, { label: t("col_picks"), num: true }, { label: t("hits"), num: true }, { label: t("hit_rate"), num: true }, { label: "" }],
        (thresholdsMetricsValid ? perf.thresholds : []).map((x) => '<tr><td class="name num">≥ ' + esc(O.pct(parseFloat(x.threshold), 0)) + '</td><td class="num">' + O.int(x.n) + '</td><td class="num">' + O.int(x.hits) + '</td><td class="num lime">' + O.pct(x.hit_rate) + "</td><td>" + O.pbar(x.hit_rate || 0, "lime") + "</td></tr>"), 420) + (thresholdsMetricsValid ? "" : '<p class="disclaimer">Confidence-threshold statistics are unavailable because their counts or rates are inconsistent.</p>');

    // ----------------------------------------------------------- models
    const weighting = perf.weighting || {};
    const weightingByModel = Object.fromEntries((weighting.per_model || []).map((item) => [item.key, item]));
    const modelRows = (perf.models || []).slice().sort((a, b) => b.weight - a.weight).map((m) => {
      const evidence = weightingByModel[m.key] || {};
      return '<tr><td class="name">' + esc(I.mname(m.key)) + '<small class="model-desc">' + esc(I.mdesc(m.key)) + '</small></td><td class="num">' + O.int(evidence.matches == null ? weighting.matches_used : evidence.matches) + '</td><td class="num">' + O.num(m.logloss, 4) + '</td><td class="num">' + O.num(m.brier, 4) + '</td><td class="num">' + O.num(evidence.discounted_logloss, 4) + '</td><td class="num">' + O.pct(m.weight) + " " + O.pbar(m.weight * 2.2, "cyan") + "</td></tr>";
    });
    const stability = (weighting.stability && weighting.stability.windows) || [];
    const stabilityRows = stability.map((w) => {
      const sufficient = w.status === "ranked" && Number.isFinite(w.ensemble_logloss) && Number.isFinite(w.best_model_logloss);
      const delta = sufficient ? w.ensemble_logloss - w.best_model_logloss : null;
      return '<tr><td class="name">' + esc(String(w.days) + " " + t("days")) + '</td><td class="num">' + O.int(w.matches) + '</td><td class="num">' + O.num(w.ensemble_logloss, 4) + '</td><td class="num">' + O.num(w.equal_weight_logloss, 4) + '</td><td class="num">' + O.num(w.equal_weight_gap, 4) + '</td><td class="num">' + O.num(w.league_baseline_logloss, 4) + '</td><td class="num">' + O.num(w.league_baseline_gap, 4) + '</td><td class="name">' + esc(w.best_model ? I.mname(w.best_model) : t("insufficient_sample")) + '</td><td class="num">' + O.num(w.best_model_logloss, 4) + '</td></tr>';
    }).join("");
    const stabilityGroups = (stabilityData, key) => (stabilityData || []).map((w) =>
      '<tr><td class="name">' + esc(w[key]) + '</td><td class="num">' + O.int(w.matches) +
      '</td><td class="num">' + O.num(w.ensemble_logloss, 4) +
      '</td><td class="num">' + O.num(w.equal_weight_logloss, 4) +
      '</td><td class="num">' + O.num(w.equal_weight_gap, 4) +
      '</td><td class="num">' + O.num(w.league_baseline_logloss, 4) +
      '</td><td class="num">' + O.num(w.league_baseline_gap, 4) +
      '</td><td>' + esc(w.status === "ranked" ? t("ranked_sample") : t("insufficient_sample")) + '</td></tr>'
    );
    const groupHeaders = (label) => [{ label }, { label: t("col_matches"), num: true },
      { label: t("col_ensemble_logloss"), num: true }, { label: t("col_equal_weight"), num: true },
      { label: t("col_equal_gap"), num: true }, { label: t("col_league_baseline"), num: true },
      { label: t("col_baseline_gap"), num: true }, { label: t("col_sample_status") }];
    const stabilityBody = '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:16px 0 8px">' + esc(t("stability_title")) + '</h4>' +
      '<p class="sec-sub">' + esc(t("stability_note")) + '</p>' +
      tbl([{ label: t("col_window") }, { label: t("col_matches"), num: true }, { label: t("col_ensemble_logloss"), num: true }, { label: t("col_equal_weight"), num: true }, { label: t("col_equal_gap"), num: true }, { label: t("col_league_baseline"), num: true }, { label: t("col_baseline_gap"), num: true }, { label: t("col_best_model") }, { label: t("col_best_logloss"), num: true }], stabilityRows, 900) +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:18px 0 8px">' + esc(t("competition_breakdown_title")) + '</h4>' +
      tbl(groupHeaders(t("col_competition")), stabilityGroups((weighting.stability || {}).by_competition, "competition"), 900) +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:18px 0 8px">' + esc(t("season_breakdown_title")) + '</h4>' +
      tbl(groupHeaders(t("col_season")), stabilityGroups((weighting.stability || {}).by_season, "season"), 900);
    const weightingInfo = '<p class="sec-sub">' + esc(t("weighting_method")) + ': ' +
      esc(weighting.matches_used == null ? "—" : O.int(weighting.matches_used)) + ' · ' +
      esc(t("weighting_half_life")) + ': ' +
      esc(weighting.effective_half_life_matches == null ? "—" : O.num(weighting.effective_half_life_matches, 1)) + ' · ' +
      esc(t("weighting_eta")) + ': ' +
      esc(weighting.learning_rate == null ? "—" : O.num(weighting.learning_rate, 1)) + ' · ' +
      esc(t("weighting_through")) + ': ' + esc(weighting.trained_through || "—") + '</p>';
    const plattNames = ["platt_o15", "platt_o25", "platt_o35", "platt_btts"];
    const platt = (perf.calibration && perf.calibration.platt) || [];
    const calibDiag = (perf.calibration && perf.calibration.diagnostics) || null;
    const calibStatus = (status) => status === "fitted" ? t("calib_fitted") : t("calib_identity");
    const calibRows = platt.map((ab, i) => {
      const key = ["o15", "o25", "o35", "btts"][i];
      const status = calibDiag && calibDiag.binary && calibDiag.binary[key] ? calibStatus(calibDiag.binary[key].status) : "—";
      return '<tr><td class="name">' + esc(t(plattNames[i])) + '</td><td class="num cyan">' + O.num(ab[0], 3) + '</td><td class="num cyan">' + O.num(ab[1], 3) + '</td><td>' + esc(status) + "</td></tr>";
    }).join("");
    const calibSamples = calibDiag ? O.int(calibDiag.samples) : "—";
    const oneXTwoStatus = calibDiag && calibDiag.one_x_two ? calibStatus(calibDiag.one_x_two.status) : "—";
    const modelsBody = '<p class="sec-sub">' + esc(t("models_note")) + "</p>" +
      tbl([{ label: t("col_model") }, { label: t("col_matches"), num: true }, { label: t("col_logloss"), num: true }, { label: t("col_brier"), num: true }, { label: t("col_discounted_logloss"), num: true }, { label: t("col_weight"), num: true }], modelRows) +
      weightingInfo + stabilityBody +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:16px 0 8px">' + esc(t("calib_title")) + "</h4>" +
      '<div class="kv">' + kv(t("calib_samples"), calibSamples, "cyan") + kv(t("calib_temp"), O.num(perf.calibration.T, 4), "lime") + kv("1X2", oneXTwoStatus, "cyan") + kv("Hedge η", O.num(22, 1), "cyan") + "</div>" +
      '<div style="margin-top:10px">' + tbl([{ label: t("calib_platt") }, { label: "a", num: true }, { label: "b", num: true }, { label: t("calib_status") }], platt.map((ab, i) => '<tr><td class="name">' + esc(t(plattNames[i])) + '</td><td class="num">' + O.num(ab[0], 3) + '</td><td class="num">' + O.num(ab[1], 3) + '</td><td>' + esc(calibDiag && calibDiag.binary && calibDiag.binary[["o15", "o25", "o35", "btts"][i]] ? calibStatus(calibDiag.binary[["o15", "o25", "o35", "btts"][i]].status) : "—") + "</td></tr>"), 480) + "</div>";

    // ---------------------------------------------------------- markets
    const marketSource = Array.isArray(perf.markets) ? perf.markets : [];
    const marketSample = Number(o.matches);
    const marketMetricsValid = Number.isInteger(marketSample) && marketSample > 0 &&
      marketSource.length > 0 && marketSource.every((m) => {
        if (!m || typeof m.key !== "string" ||
            !Number.isInteger(m.picks) || m.picks < 0 || m.picks > marketSample ||
            !Number.isInteger(m.hits) || m.hits < 0 || m.hits > m.picks) return false;
        if (m.picks === 0) return m.hit_rate == null;
        return typeof m.hit_rate === "number" && Number.isFinite(m.hit_rate) &&
          Math.abs(m.hit_rate - m.hits / m.picks) <= 0.001;
      });
    const marketRows = marketMetricsValid ? marketSource.map((m) => '<tr><td class="name">' + esc(t("mkt_" + m.key) || m.key) + '</td><td class="num">' + O.int(m.picks) + '</td><td class="num">' + O.int(m.hits) + '</td><td class="num lime">' + O.pct(m.hit_rate) + "</td><td>" + O.pbar(m.hit_rate || 0, m.key === "safest" ? "magenta" : "cyan") + "</td></tr>") : [];
    const marketsBody = '<p class="sec-sub">' + esc(t("markets_note")) + "</p>" +
      (marketMetricsValid
        ? tbl([{ label: t("col_market") }, { label: t("col_picks"), num: true }, { label: t("hits"), num: true }, { label: t("hit_rate"), num: true }, { label: "" }], marketRows, 520)
        : '<p class="disclaimer"><b>' + esc(lang === "fr"
            ? "Les statistiques par marché sont masquées : les dénominateurs ne correspondent pas à la taille de l’échantillon."
            : "Market statistics are hidden because their denominators do not match the evaluation sample size.") + "</b></p>");

    // ----------------------------------------------------------- leagues
    const skillCell = (x) => x == null ? "—" : '<span class="' + (x >= 0 ? "lime" : "red") + '">' + (x >= 0 ? "+" : "") + O.num(x, 4) + "</span>";
    const leagueRows = (leagueMetricsValid ? leagueSource : []).slice().sort((a, b) => b.n - a.n).map((l) =>
      '<tr><td class="name">' + O.flag(l.country_en) + " " + esc(O.lname(l)) + '</td><td class="num">' + O.int(l.n) + '</td><td class="num">' + O.num(l.brier, 4) + '</td><td class="num">' + O.num(l.logloss, 4) + '</td><td class="num">' + O.num(l.baseline_logloss, 4) + '</td><td class="num">' + skillCell(l.skill_vs_baseline) + '</td><td class="num">' + skillCell(l.skill_vs_prev12) + '</td><td class="num lime">' + O.pct(l.hit_rate) + " " + O.asciiBar(l.hit_rate, 6) + '</td><td class="num gold">' + O.pct(l.safest_hit_rate) + "</td></tr>");
    const leaguesBody = '<p class="sec-sub">' + esc(t("leagues_note")) + "</p>" +
      '<p class="tbl-note">' + esc(t("league_skill_note")) + "</p>" +
      tbl([{ label: t("col_league") }, { label: t("col_matches"), num: true }, { label: t("col_brier"), num: true }, { label: t("col_logloss"), num: true }, { label: t("league_base"), num: true }, { label: t("league_skill"), num: true }, { label: t("league_skill12"), num: true }, { label: t("hit_rate"), num: true }, { label: t("col_safest"), num: true }], leagueRows, 860) + (leagueMetricsValid ? "" : '<p class="disclaimer">League statistics are unavailable because their sample counts or metrics are inconsistent.</p>');

    // ------------------------------------------------------------- value
    const v = perf.value || {};
    const margins = perf.bookmaker_margins || {};
    const marginRows = Object.keys(margins).map((k) => '<tr><td class="name">' + esc(margins[k].name) + '</td><td class="num">' + O.int(margins[k].matches) + '</td><td class="num orange">' + O.pct(margins[k].avg_overround) + " " + O.asciiBar(margins[k].avg_overround * 8, 8, "magenta") + "</td></tr>");
    const vBy = v.by_market || {};
    const vByRows = Object.keys(vBy).map((k) => '<tr><td class="name">' + esc(t("mkt_" + k) || k) + '</td><td class="num">' + O.int(vBy[k].picks) + '</td><td class="num">' + O.int(vBy[k].wins) + '</td><td class="num ' + (vBy[k].profit >= 0 ? "lime" : "red") + '">' + (vBy[k].profit >= 0 ? "+" : "") + O.num(vBy[k].profit, 2) + "</td></tr>");
    const vRecent = (v.recent || []).slice().reverse().map((p) => '<tr><td class="nowrap">' + esc(p.d) + '</td><td class="name">' + esc(p.h) + " vs " + esc(p.a) + '</td><td>' + esc(O.pickLabel(p.pick)) + '</td><td class="num">' + O.num(p.odds) + '</td><td class="num">' + O.pct(p.p) + '</td><td class="num">+' + O.pct(p.ev) + '</td><td class="num">' + esc(p.score) + '</td><td><span class="stamp ' + (p.won ? "won" : "lost") + '">' + esc(p.won ? t("won") : t("lost")) + "</span></td></tr>");
    const evRowsAll = [{ min_ev: v.min_ev, picks: v.picks, wins: v.wins, profit: v.profit, roi: v.roi }].concat(v.by_ev || []);
    const evRows = evRowsAll.map((x) => '<tr><td class="name num">≥ ' + esc(O.pct(x.min_ev, 0)) + '</td><td class="num">' + O.int(x.picks) + '</td><td class="num">' + O.int(x.wins) + '</td><td class="num ' + (x.profit >= 0 ? "lime" : "red") + '">' + (x.profit >= 0 ? "+" : "") + O.num(x.profit, 2) + '</td><td class="num ' + ((x.roi || 0) >= 0 ? "lime" : "red") + '">' + (x.roi == null ? "—" : (x.roi >= 0 ? "+" : "") + O.pct(x.roi)) + "</td></tr>");
    const confRows = (v.by_conf || []).map((x) => '<tr><td class="name">' + esc(t("conf_" + x.key)) + '</td><td class="num">' + O.int(x.picks) + '</td><td class="num">' + O.int(x.wins) + '</td><td class="num ' + (x.profit >= 0 ? "lime" : "red") + '">' + (x.profit >= 0 ? "+" : "") + O.num(x.profit, 2) + '</td><td class="num ' + ((x.roi || 0) >= 0 ? "lime" : "red") + '">' + (x.roi == null ? "—" : (x.roi >= 0 ? "+" : "") + O.pct(x.roi)) + "</td></tr>");
    const valueBodyDetails = '<p class="sec-sub">' + esc(t("value_note", { ev: O.pct(perf.value.min_ev, 0) })) + "</p>" +
      '<div class="kv">' + kv(t("value_picks"), O.int(v.picks), "cyan") + kv(t("value_wins"), O.int(v.wins), "lime") + kv(t("value_profit"), (v.profit >= 0 ? "+" : "") + O.num(v.profit, 2), v.profit >= 0 ? "lime" : "red") + kv(t("value_roi"), (v.roi == null ? "—" : (v.roi >= 0 ? "+" : "") + O.pct(v.roi)), v.roi >= 0 ? "lime" : "red") + kv(t("value_avg_ev"), v.avg_ev == null ? "—" : "+" + O.pct(v.avg_ev), "gold") + "</div>" +
      '<p class="sec-sub">' + esc(t("value_frame")) + "</p>" +
      (v.roi != null && v.roi < 0 ? '<p class="disclaimer"><b>' + esc(t("value_warning")) + "</b></p>" : "") +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:16px 0 8px">' + esc(t("value_by_edge")) + "</h4>" +
      tbl([{ label: t("col_min_edge") }, { label: t("col_picks"), num: true }, { label: t("value_wins"), num: true }, { label: t("value_profit"), num: true }, { label: t("value_roi"), num: true }], evRows, 460) +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:16px 0 8px">' + esc(t("value_by_conf")) + "</h4>" +
      (confRows.length ? tbl([{ label: t("col_conf_band") }, { label: t("col_picks"), num: true }, { label: t("value_wins"), num: true }, { label: t("value_profit"), num: true }, { label: t("value_roi"), num: true }], confRows, 460) : '<p class="muted">' + esc(t("no_data")) + "</p>") +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:16px 0 8px">' + esc(t("value_by_market")) + "</h4>" +
      (vByRows.length ? tbl([{ label: t("col_market") }, { label: t("col_picks"), num: true }, { label: t("value_wins"), num: true }, { label: t("value_profit"), num: true }], vByRows, 420) : '<p class="muted">' + esc(t("no_data")) + "</p>") +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:16px 0 8px">' + esc(t("margins_title")) + "</h4>" +
      (marginRows.length ? tbl([{ label: t("col_margin_name") }, { label: t("col_matches"), num: true }, { label: t("col_avg_margin"), num: true }], marginRows, 420) : "") +
      '<p class="tbl-note">' + esc(t("margins_note")) + "</p>" +
      (vRecent.length ? '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:16px 0 8px">' + esc(t("recent_value")) + '</h4><div class="tbl-wrap" style="max-height:330px;overflow:auto"><table class="tbl"><thead><tr><th>' + esc(t("col_date")) + "</th><th>" + esc(t("col_match")) + "</th><th>" + esc(t("col_pick")) + '</th><th class="num">' + esc(t("col_odds")) + '</th><th class="num">' + esc(t("col_prob")) + '</th><th class="num">' + esc(t("ev_label")) + '</th><th class="num">' + esc(t("col_result")) + "</th><th>" + esc(t("col_status_r")) + "</th></tr></thead><tbody>" + vRecent.join("") + "</tbody></table></div>" : "");
    // Fail closed: show betting-return analytics only when the data pipeline
    // explicitly certifies that the historical prices were verified pre-kickoff.
    const valueVerified = v.status === "verified";
    const valueHasUnverifiedRoi = typeof v.roi === "number" && Number.isFinite(v.roi);
    const valueBody = valueVerified
      ? valueBodyDetails
      : '<p class="disclaimer">' + esc(valueHasUnverifiedRoi
          ? t("value_unverified_note", { roi: O.pct(v.roi), picks: O.int(v.picks || 0) })
          : t("value_unavailable_note")) + "</p>";

    // ---------------------------------------------------------- coverage
    const c = perf.counts || meta.counts || {};
    const srcFix = (meta.sources && meta.sources.fixtures) || {};
    const hist = (meta.sources && meta.sources.history) || {};
    const extraHist = hist.extra_ingestion;
    const extraReasons = extraHist && extraHist.rejected_by_reason && typeof extraHist.rejected_by_reason === "object"
      ? extraHist.rejected_by_reason : null;
    const reasonLabels = {
      invalid_fixture: t("hist_reject_invalid_fixture"),
      invalid_league_slug: t("hist_reject_invalid_league"),
      competition_slug_collision: t("hist_reject_slug_collision"),
      invalid_score: t("hist_reject_invalid_score")
    };
    const reasonRows = extraReasons
      ? Object.keys(reasonLabels).map((key) => '<tr><td>' + esc(reasonLabels[key]) + '</td><td class="num">' + O.int(Number(extraReasons[key]) || 0) + '</td></tr>')
      : [];
    const countryRows = extraHist && Array.isArray(extraHist.countries)
      ? extraHist.countries.map((item) => '<tr><td>' + esc(item.country_code || "—") + '</td><td class="num">' + O.int(item.rows_received) + '</td><td class="num">' + O.int(item.rows_accepted) + '</td><td class="num">' + O.int(item.rows_rejected) + '</td></tr>')
      : [];
    const historyIngestionBody = extraHist
      ? '<p class="tbl-note">' + esc(t("hist_ingestion_summary", {
          received: O.int(extraHist.rows_received), accepted: O.int(extraHist.rows_accepted),
          rejected: O.int(extraHist.rows_rejected)
        })) + '</p>' +
        (reasonRows.length ? tbl([{ label: t("hist_rejection_reason") }, { label: t("hist_rejected"), num: true }], reasonRows, 360) : "") +
        (countryRows.length ? tbl([{ label: t("hist_country") }, { label: t("hist_received"), num: true }, { label: t("hist_accepted"), num: true }, { label: t("hist_rejected"), num: true }], countryRows, 480) : "")
      : '<p class="disclaimer">' + esc(t("hist_ingestion_unreported")) + '</p>';
    const srcRows = Object.keys(srcFix).map((k) => {
      const s = srcFix[k] || {};
      const freshness = s.freshness === "fresh" ? t("src_fresh") : (s.freshness === "unavailable" ? t("src_unavailable") : t("src_unknown"));
      const basis = s.freshness_basis === "network_request" ? t("src_live_request") : (s.freshness_basis === "cache_policy" ? t("src_cache_policy", { h: s.max_cache_age_hours }) : "");
      const checked = s.checked_at ? t("src_checked") + ": " + s.checked_at + (basis ? " · " + basis : "") : t("src_unknown");
      const feedStatus = s.feed_status === "complete" ? t("src_feeds_complete") : (s.feed_status === "partial" ? t("src_feeds_partial") : (s.feed_status === "unavailable" ? t("src_feeds_unavailable") : ""));
      const feedCounts = s.feeds_attempted != null ? t("src_feed_counts", { ok: O.int(s.feeds_succeeded || 0), total: O.int(s.feeds_attempted || 0), failed: O.int(s.feeds_failed || 0) }) : "";
      const yieldCounts = s.records_seen != null ? t("src_fixture_yield", { seen: O.int(s.records_seen || 0), emitted: O.int(s.fixtures_emitted || 0) }) : "";
      return `<tr><td class="name">${esc(k)}</td><td>${s.ok ? '<span class="stamp won">' + esc(t("src_ok")) + "</span>" : '<span class="stamp lost">' + esc(t("src_fail")) + "</span>"}<div class="small muted">${esc(freshness)}</div>${feedStatus ? '<div class="small muted">' + esc(feedStatus) + '</div>' : ""}</td><td class="num">${s.fixtures != null ? O.int(s.fixtures) : "—"}</td><td class="small muted">${esc(s.error || (s.resolved != null ? "+" + s.resolved + " matched" : (s.matched != null ? s.matched + " matched" : "")))}${feedCounts ? '<div class="small muted">' + esc(feedCounts) + '</div>' : ""}${yieldCounts ? '<div class="small muted">' + esc(yieldCounts) + '</div>' : ""}<div class="small muted">${esc(checked)}</div></td></tr>`;
    });
    const ratedComps = (perf.leagues || []).slice().sort((a, b) => String(a.name_en || "").localeCompare(String(b.name_en || "")));
    const ratedRows = ratedComps.map((l) => '<tr><td class="name">' + O.flag(l.country_en) + " " + esc(O.lname(l)) + '</td><td>' + esc(O.lname(l, "country") || "—") + '</td><td class="num">' + O.int(l.n) + '</td><td class="num lime">' + O.pct(l.hit_rate) + "</td></tr>");
    const unMap = new Map();
    ((O.state.predictions && O.state.predictions.fixtures) || []).forEach((f) => {
      if (f.rated) return;
      const cur = unMap.get(f.comp) || { name_en: f.league_en, name_fr: f.league_fr, country_en: f.country_en, country_fr: f.country_fr, n: 0 };
      cur.n += 1; unMap.set(f.comp, cur);
    });
    const unrated = Array.from(unMap.values()).sort((a, b) => String(a.name_en || "").localeCompare(String(b.name_en || "")));
    const reqItems = [1, 2, 3, 4, 5].map((i) => '<li><b>' + esc(t("cov_req_" + i + "t")) + "</b><span>" + esc(t("cov_req_" + i + "d")) + "</span></li>").join("");
    const ratedNow = ratedComps.length;
    const coverageBody = '<p class="sec-sub">' + esc(t("coverage_note")) + "</p>" +
      '<div class="kv">' + kv(t("cov_total"), O.int(c.fixtures_total), "cyan") + kv(t("cov_rated"), O.int(c.fixtures_rated), "lime") + kv(t("cov_odds"), O.int(c.fixtures_with_odds), "cyan") + kv(t("cov_ou"), O.int(c.fixtures_with_ou25), "cyan") + kv(t("cov_verified"), O.int(c.fixtures_verified), "gold") + "</div>" +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:18px 0 8px">' + esc(t("cov_rated_title", { n: ratedNow })) + "</h4>" +
      '<p class="tbl-note" style="margin:0 0 8px">' + esc(t("cov_rated_note")) + "</p>" +
      (ratedRows.length ? tbl([{ label: t("col_league") }, { label: t("col_country") }, { label: t("col_rated_n"), num: true }, { label: t("hit_rate"), num: true }], ratedRows, 480) : "") +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:18px 0 8px">' + esc(t("cov_reqs_title")) + "</h4>" +
      '<ul class="req-list">' + reqItems + "</ul>" +
      (unrated.length ? '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:18px 0 8px">' + esc(t("cov_unrated_title", { n: unrated.length })) + "</h4>" +
        '<p class="tbl-note" style="margin:0 0 8px">' + esc(t("cov_unrated_note")) + "</p>" +
        '<div class="chips">' + unrated.map((x) => '<span class="chip">' + O.flag(x.country_en) + " " + esc(O.lname(x)) + " (" + x.n + ")</span>").join("") + "</div>" : "") +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:18px 0 8px">' + esc(t("cov_sources")) + "</h4>" +
      '<p class="tbl-note">' + esc(t("cov_source_freshness_note")) + "</p>" +
      tbl([{ label: t("col_source") }, { label: t("col_status") }, { label: t("col_fixtures"), num: true }, { label: "" }], srcRows, 480) +
      '<div class="kv" style="margin-top:12px">' + kv(t("hist_status"), O.int(hist.ok || 0) + "/" + O.int(hist.total || 0) + " CSV", "lime") + "</div>" +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:18px 0 8px">' + esc(t("hist_ingestion_title")) + "</h4>" +
      historyIngestionBody;

    // ------------------------------------------------------------ ledger
    function validPickSummary(pick) {
      return !!pick && typeof pick === "object" &&
        typeof pick.pick === "string" && pick.pick.length > 0 &&
        typeof pick.p === "number" && Number.isFinite(pick.p) &&
        pick.p >= 0 && pick.p <= 1;
    }
    function validLiveEntry(e) {
      return !!e && typeof e === "object" && e.selection_eligible === true &&
        typeof e.home === "string" && e.home.length > 0 &&
        typeof e.away === "string" && e.away.length > 0 &&
        validPickSummary(e.top_pick) && validPickSummary(e.safest);
    }
    function validSettledEntry(e) {
      if (!validLiveEntry(e) || e.status !== "settled" ||
          e.settlement_verification !== "independently_verified" ||
          typeof e.date_eat !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(e.date_eat) ||
          !Array.isArray(e.score) || e.score.length !== 2 ||
          !e.score.every((x) => Number.isInteger(x) && x >= 0) ||
          !Array.isArray(e.p1x2) || e.p1x2.length !== 3 ||
          !e.p1x2.every((x) => typeof x === "number" && Number.isFinite(x) && x >= 0 && x <= 1) ||
          Math.abs(e.p1x2.reduce((a, b) => a + b, 0) - 1) > 0.02 ||
          typeof e.brier !== "number" || !Number.isFinite(e.brier) || e.brier < 0 || e.brier > 2 ||
          typeof e.logloss !== "number" || !Number.isFinite(e.logloss) || e.logloss < 0 ||
          typeof e.top_hit !== "boolean" ||
          (e.safest_hit != null && typeof e.safest_hit !== "boolean")) return false;
      return true;
    }
    const liveEntries = ((ledger && ledger.live) || [])
      .filter((e) => validLiveEntry(e) && (e.status !== "settled" || validSettledEntry(e)))
      .slice().sort((a, b) => String(b.date_eat).localeCompare(String(a.date_eat)) || String(a.kickoff_eat || "").localeCompare(String(b.kickoff_eat || "")));
    function validWalkforwardEntry(e) {
      if (!e || typeof e !== "object" ||
          typeof e.d !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(e.d) ||
          typeof e.c !== "string" || !e.c ||
          typeof e.h !== "string" || !e.h ||
          typeof e.a !== "string" || !e.a ||
          typeof e.score !== "string" || !/^\d{1,2}-\d{1,2}$/.test(e.score) ||
          !Array.isArray(e.p1x2) || e.p1x2.length !== 3 ||
          !e.p1x2.every((x) => typeof x === "number" && Number.isFinite(x) && x >= 0 && x <= 1) ||
          Math.abs(e.p1x2.reduce((a, b) => a + b, 0) - 1) > 0.02 ||
          typeof e.pick !== "string" || !e.pick ||
          typeof e.p_pick !== "number" || !Number.isFinite(e.p_pick) || e.p_pick < 0 || e.p_pick > 1 ||
          typeof e.hit !== "boolean" ||
          typeof e.safest !== "string" || !e.safest ||
          typeof e.p_safest !== "number" || !Number.isFinite(e.p_safest) || e.p_safest < 0 || e.p_safest > 1 ||
          (e.safest_hit != null && typeof e.safest_hit !== "boolean") ||
          typeof e.brier !== "number" || !Number.isFinite(e.brier) || e.brier < 0 || e.brier > 2 ||
          typeof e.logloss !== "number" || !Number.isFinite(e.logloss) || e.logloss < 0) return false;
      return true;
    }
    const wfEntries = ((ledger && ledger.walkforward) || []).filter(validWalkforwardEntry);
    function stampFor(e) {
      if (e.status === "void") return '<span class="stamp void">' + esc(t("void_stamp")) + "</span>";
      if (e.status !== "settled") return '<span class="stamp wait">' + esc(t("wait")) + "</span>";
      return '<span class="stamp ' + (e.top_hit ? "won" : "lost") + '">' + esc(e.top_hit ? t("won") : t("lost")) + "</span>";
    }
    const liveRows = liveEntries.slice(0, 60).map((e) => '<tr><td class="nowrap">' + esc(e.date_eat) + " " + esc(e.kickoff_eat ? e.kickoff_eat.slice(11) : "") + '</td><td class="name">' + esc(e.home) + " vs " + esc(e.away) + '</td><td class="lime">' + esc(O.pickLabel(e.top_pick.pick)) + " (" + O.pct(e.top_pick.p) + ")" + '</td><td class="gold">' + esc(O.pickLabel(e.safest.pick)) + " (" + O.pct(e.safest.p) + ")" + '</td><td class="num">' + (e.score ? esc(e.score[0] + "-" + e.score[1]) : "—") + "</td><td>" + stampFor(e) + "</td></tr>");
    const wfRows = wfEntries.slice(0, 80).map((e) => '<tr><td class="nowrap">' + esc(e.d) + '</td><td class="name">' + esc(e.h) + " vs " + esc(e.a) + '</td><td class="lime">' + esc(O.pickLabel(e.pick)) + " (" + O.pct(e.p_pick) + ")" + '</td><td class="gold">' + esc(O.pickLabel(e.safest)) + " (" + O.pct(e.p_safest) + ")" + '</td><td class="num">' + esc(e.score) + "</td><td>" + (e.hit ? '<span class="stamp won">' + esc(t("won")) + "</span>" : '<span class="stamp lost">' + esc(t("lost")) + "</span>") + "</td></tr>");
    const ledgerBody = '<p class="sec-sub">' + esc(t("ledger_note")) + "</p>" +
      '<p class="summary-line"><span class="badge ' + (!liveMetricsValid ? "info" : (liveSettled ? "ok" : (livePending ? "warn" : "info"))) + '"><span class="dot"></span>' + esc(t("ledger_status", { settled: liveMetricsValid ? liveSettled : "—", pending: liveMetricsValid ? livePending : "—", void: liveMetricsValid ? voidCount : "—" })) + "</span></p>" +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:4px 0 8px">' + esc(t("raw_json")) + "</h4>" +
      '<div class="raw-links"><a href="data/predictions.json">' + esc(t("raw_predictions")) + '</a><a href="data/performance.json">' + esc(t("raw_performance")) + '</a><a href="data/ledger.json">' + esc(t("raw_ledger")) + '</a><a href="data/meta.json">' + esc(t("raw_meta")) + '</a><a href="data/health.json">' + esc(t("raw_health")) + '</a><a href="data/news.json">' + esc(t("raw_news")) + '</a><a href="https://github.com/' + esc(meta.repo || "abdouroblehdirir-cpu/omega") + '" rel="noopener">' + esc(t("raw_repo")) + "</a></div>" +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:18px 0 8px">' + esc(t("ledger_live")) + "</h4>" +
      (liveRows.length ? '<div class="tbl-wrap" style="max-height:340px;overflow:auto"><table class="tbl"><thead><tr><th>' + esc(t("col_date")) + "</th><th>" + esc(t("col_match")) + "</th><th>" + esc(t("col_pick")) + " 1X2</th><th>" + esc(t("col_safest_pick")) + "</th><th class=\"num\">" + esc(t("col_result")) + "</th><th>" + esc(t("col_status_r")) + "</th></tr></thead><tbody>" + liveRows.join("") + "</tbody></table></div>" : '<p class="muted">' + esc(t("no_ledger")) + "</p>") +
      '<h4 class="pixel" style="font-size:10px;color:var(--cyan);margin:18px 0 8px">' + esc(t("ledger_wf")) + "</h4>" +
      '<p class="tbl-note" style="margin:0 0 8px">' + esc(t("wf_settle_note")) + "</p>" +
      (wfRows.length ? '<div class="tbl-wrap" style="max-height:360px;overflow:auto"><table class="tbl"><thead><tr><th>' + esc(t("col_date")) + "</th><th>" + esc(t("col_match")) + "</th><th>" + esc(t("col_pick")) + " 1X2</th><th>" + esc(t("col_safest_pick")) + "</th><th class=\"num\">" + esc(t("col_result")) + "</th><th>" + esc(t("col_status_r")) + "</th></tr></thead><tbody>" + wfRows.join("") + "</tbody></table></div>" : '<p class="muted">' + esc(t("no_ledger")) + "</p>");

    // -------------------------------------------------------- methodology
    const methods = I.D.methods || [];
    const mBlocks = '<div class="prose">' + methods.map((m) => {
      const vars = {
        a: O.int(c.historical_matches),
        b: c.competitions_total,
        c: O.int(c.walkforward_matches),
        d: O.int(c.historical_records_total),
        e: O.int(c.historical_excluded_from_model)
      };
      let p = m.p[lang === "fr" ? 1 : 0], title = m.t[lang === "fr" ? 1 : 0];
      Object.keys(vars).forEach((k) => { p = p.replace(new RegExp("\\{" + k + "\\}", "g"), vars[k]); });
      return '<div class="method-block"><h3>' + esc(title) + "</h3><p>" + esc(p) + "</p></div>";
    }).join("") + "</div>";
    const disc = '<div class="prose">' + ["disclaimer_1", "disclaimer_2", "disclaimer_3", "disclaimer_4"].map((k) => '<div class="disclaimer">' + esc(t(k)) + "</div>").join("") + "</div>";

    // ------------------------------------------------------------- output
    main.innerHTML = '' +
      '<header class="page-head"><span class="kicker">▸ Ω ' + esc(t("brand_sub")) + '</span><h1 class="page-title grad-text pixel">' + esc(t("perf_title")) + '</h1><p class="page-sub">' + esc(t("perf_sub")) + "</p></header>" +
      O.howto("perf") +
      '<div class="cube-wrap" aria-hidden="true"><div class="cube"><div class="face f1">Brier·LogLoss</div><div class="face f2">∑∫Δ</div><div class="face f3">Ωπλ</div><div class="face f4">≠ECE</div><div class="face f5">≈÷±</div><div class="face f6">ROI·EV·%</div></div></div>' +
      tiles + gateHTML +
      '<section class="section">' +
      acc("backtest", t("sec_backtest"), btBody, '<span class="badge ok"><span class="dot"></span>' + O.num(o.logloss, 4) + " vs " + O.num(base.logloss, 4) + "</span>") +
      acc("bands", t("sec_bands"), bandsBody, '<span class="badge info"><span class="dot"></span>ECE ' + O.num(o.ece, 4) + "</span>") +
      acc("models", t("sec_models"), modelsBody, '<span class="badge ok"><span class="dot"></span>' + (perf.models || []).length + "</span>") +
      acc("markets", t("sec_markets"), marketsBody, (function () { const sm = marketMetricsValid ? marketSource.find((x) => x.key === "safest") : null; return '<span class="badge hot"><span class="dot"></span>' + (sm && sm.hit_rate != null ? O.pct(sm.hit_rate) : "—") + "</span>"; })()) +
      acc("leagues", t("sec_leagues"), leaguesBody, '<span class="badge info"><span class="dot"></span>' + (perf.leagues || []).length + " leagues</span>") +
      acc("value", t("sec_value"), valueBody, '<span class="badge ' + (valueVerified ? ((v.roi || 0) >= 0 ? "ok" : "warn") : "info") + '"><span class="dot"></span>' + (valueVerified
      ? "ROI " + (v.roi == null ? "—" : (v.roi >= 0 ? "+" : "") + O.pct(v.roi))
      : (valueHasUnverifiedRoi ? esc(t("value_unverified_badge", { roi: O.pct(v.roi) })) : "ROI —")) + "</span>") +
      acc("coverage", t("sec_coverage"), coverageBody, '<span class="badge ' + (c.fixtures_verified ? "ok" : "warn") + '"><span class="dot"></span>' + O.int(c.fixtures_verified) + "/" + O.int(c.fixtures_total) + "</span>") +
      acc("ledger", t("sec_ledger"), ledgerBody, '<span class="badge info"><span class="dot"></span>' + (liveMetricsValid ? O.int(livePending) : "—") + " pending</span>") +
      acc("method", t("sec_method"), mBlocks, "") +
      acc("disclaimer", t("sec_disclaimer"), '<h3 class="pixel" style="font-size:11px;color:var(--orange);margin-bottom:10px">' + esc(t("disclaimer_title")) + "</h3>" + disc, "") +
      "</section>";
    O.setTilt(main);
    const hash = (location.hash || "").replace(/^#/, "").replace(/[^a-z0-9_-]/gi, "");
    if (hash) {
      const target = main.querySelector('details.acc[data-acc="' + hash + '"]');
      if (target) { target.open = true; openAcc.add(target.dataset.acc); setTimeout(() => target.scrollIntoView({ block: "start" }), 80); }
      else {
        const sec = main.querySelector('[id="' + hash + '"]');
        if (sec) setTimeout(() => sec.scrollIntoView({ block: "start" }), 80);
      }
    }
  }

  document.addEventListener("DOMContentLoaded", () => O.boot("performance", render));
})();
