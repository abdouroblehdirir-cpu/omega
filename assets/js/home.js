/* OMEGA — Home page renderer */
(function () {
  const O = window.OMEGA;
  const I = window.OMEGA_I18N;
  const t = I.t;
  const $ = O.$, esc = O.esc;

  function renderableRatedFixture(f) {
    if (!f || f.rated !== true || f.selection_eligible !== true) return false;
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
      typeof f.safest.fair === "number" && Number.isFinite(f.safest.fair) && f.safest.fair > 0 &&
      !!k && ["ou15", "ou25", "ou35", "btts", "cs", "1x2", "dc", "dnb"].every((x) => pair(k[x]));
  }

  function slate() {
    const pred = O.state.predictions;
    if (!pred || !pred.fixtures) return null;
    const today = O.todayEAT();
    const dates = (pred.dates || []).slice().sort();
    const date = dates.includes(today) ? today : (dates.find((d) => d >= today) || dates[dates.length - 1] || today);
    const all = pred.fixtures.filter((f) => f.date_eat === date);
    const rated = all.filter(renderableRatedFixture).sort((a, b) => (b.safest ? b.safest.p : 0) - (a.safest ? a.safest.p : 0));
    return { date: date, isToday: date === today, all: all, rated: rated };
  }

  function shortPrice(s) { return s && s.fair != null && s.fair <= 1.15; }

  // Top 7 for the slate: positive value first, then best-priced safest picks.
  function edgePicks(sl) {
    const used = new Set();
    const picks = [];
    const vals = [];
    sl.rated.forEach((f) => {
      let best = null;
      (f.selection_eligible === true && f.odds_provenance && f.odds_provenance.eligible === true ? (f.value || []) : []).forEach((v) => { if (!best || v.ev > best.ev) best = v; });
      if (best && best.ev > 0) vals.push({ f: f, v: best });
    });
    vals.sort((a, b) => b.v.ev - a.v.ev);
    vals.slice(0, 5).forEach((x) => { used.add(x.f.id); picks.push({ kind: "value", f: x.f, v: x.v }); });
    // Do not label below-threshold predictions as safest homepage picks.
    const safe = sl.rated.filter((f) => f.safest && f.safest.qualified === true).slice().sort((a, b) => b.safest.p - a.safest.p);
    for (let i = 0; i < safe.length && picks.length < 7; i++) {
      const f = safe[i];
      if (used.has(f.id)) continue;
      used.add(f.id);
      picks.push({ kind: "safe", f: f });
    }
    return picks;
  }

  function edgeRow(p, i) {
    const f = p.f, s = f.safest;
    const ko = f.kickoff_eat ? f.kickoff_eat.slice(11) + " EAT" : t("tbc");
    let tag, pick, pval, fair, reason;
    if (p.kind === "value") {
      const v = p.v;
      tag = '<span class="edge-tag value">' + esc(t("edge_value_tag")) + "</span>";
      pick = O.pickLabel(v.pick);
      pval = v.p;
      fair = v.fair != null ? v.fair : 1 / v.p;
      reason = t("edge_reason_value", { p: O.pct(v.p), imp: O.pct(1 / v.odds), ev: O.pct(v.ev), odds: O.num(v.odds), book: v.book || "—" });
    } else {
      tag = '<span class="edge-tag safe">' + esc(t("edge_safe_tag")) + "</span>";
      pick = O.pickLabel(s.pick);
      pval = s.p;
      fair = s.fair;
      if (shortPrice(s)) reason = t("edge_reason_short", { fair: O.num(s.fair) });
      else if (f.xg) reason = t("edge_reason_safe_xg", { fair: O.num(s.fair), h: O.num(f.xg.home), a: O.num(f.xg.away) });
      else reason = t("edge_reason_safe", { fair: O.num(s.fair) });
    }
    return '<li class="edge-item"><a class="edge-row" href="prediction-center.html?date=' + encodeURIComponent(f.date_eat) + "&match=" + encodeURIComponent(f.id) + '#fx-' + esc(f.id) + '">' +
      '<span class="edge-rank" aria-hidden="true">' + (i + 1) + "</span>" +
      '<span class="edge-match"><b>' + esc(f.home) + " vs " + esc(f.away) + "</b><small>" + O.flag(f.country_en) + " " + esc(O.lname(f, "league")) + " · " + esc(O.fmtDateShort(f.date_eat)) + " · " + esc(ko) + "</small></span>" +
      '<span class="edge-pick">' + tag + "<b>" + esc(pick) + "</b></span>" +
      '<span class="edge-stats"><span>' + O.pct(pval) + " " + esc(t("confidence")) + "</span><span>" + esc(t("fair_odds")) + " <b>" + O.num(fair) + "</b></span></span>" +
      '<span class="edge-reason">' + esc(reason) + "</span>" +
      '<span class="edge-go" aria-hidden="true">›</span></a></li>';
  }

  function render() {
    const main = $("#main");
    const meta = O.state.meta || (O.state.data && O.state.data.meta);
    const pred = O.state.predictions;
    const perf = O.state.performance;
    const news = O.state.news;
    if (!main) return;
    if (!pred || !meta || !perf) {
      main.innerHTML = O.state.offline && !meta
        ? '<div class="empty"><span class="big">Ω</span>' + esc(t("load_error")) + ' <button class="btn small" id="retry">' + esc(t("retry")) + "</button></div>"
        : '<div class="loader"><span class="spin-glyph">Ω</span><br>' + esc(t("loading")) + "</div>";
      const rb = $("#retry"); if (rb) rb.addEventListener("click", () => O.loadData(true));
      return;
    }
    const sl = slate();
    const c = meta.counts;
    const rate = perf.omega.hit_rate;
    const lr = perf.live_record || {};
    const gate = perf.gate || { ok: false, checks: [] };
    const slTitle = sl.isToday ? t("slate_today", { d: O.fmtDateShort(sl.date) }) : t("slate_next", { d: O.fmtDateShort(sl.date) });
    const verified = sl.all.filter((f) => f.verified);
    const upcoming = pred.fixtures.filter((f) => f.verified === true && renderableRatedFixture(f) && f.date_eat >= sl.date).slice().sort((a, b) => String(a.kickoff_utc || "9").localeCompare(String(b.kickoff_utc || "9"))).slice(0, 8);
    const newsItems = (news && news.items) || [];
    const models = (perf.models || []).slice().sort((a, b) => b.weight - a.weight);
    const ledgerLive = ((O.state.ledger && O.state.ledger.live) || []).filter((e) => e.selection_eligible === true);
    const pendingLive = ledgerLive.filter((e) => e.status === "pending").slice().sort((a, b) => String(a.kickoff_eat || a.date_eat).localeCompare(String(b.kickoff_eat || b.date_eat)));
    const fp = pendingLive[0] || null;
    const firstKo = fp ? O.fmtDateShort(fp.date_eat) + (fp.kickoff_eat ? " · " + fp.kickoff_eat.slice(11) + " EAT" : "") : "—";
    const liveMetricsValid = lr.metrics_validated === true;
    const pend = liveMetricsValid ? (lr.pending || 0) : "—";
    const settled = liveMetricsValid ? (lr.settled || 0) : "—";
    const nextRated = (function () {
      const by = {};
      (pred.fixtures || []).forEach((f) => { if (renderableRatedFixture(f) && f.date_eat > sl.date) by[f.date_eat] = (by[f.date_eat] || 0) + 1; });
      const ds = Object.keys(by).sort();
      return ds.find((d) => by[d] > sl.rated.length) || ds[0] || null;
    })();
    const picks = edgePicks(sl);
    const sparseBlock = '<div class="card panel-cyan sparse-card"><h3 class="sparse-title">' + esc(t("sparse_thin_title")) + "</h3>" +
      "<p>" + esc(sl.all.length ? t("sparse_thin_text", { rated: sl.rated.length, total: sl.all.length, unrated: sl.all.length - sl.rated.length }) : t("sparse_none_text", { d: O.fmtDateShort(sl.date) })) + "</p>" +
      '<div class="fx-actions">' +
      (nextRated ? '<a class="btn small" href="prediction-center.html?date=' + encodeURIComponent(nextRated) + '">' + esc(t("home_next_rated_btn", { d: O.fmtDateShort(nextRated) })) + "</a>" : "") +
      '<a class="btn small ghost" href="prediction-center.html?date=' + encodeURIComponent(sl.date) + '">' + esc(t("nav_pred")) + " →</a>" +
      "</div></div>";
    const liveLine = liveMetricsValid && settled > 0
      ? t("live_strip_settled", { settled: settled, hits: lr.hits || 0, rate: O.pct(lr.hit_rate), pending: pend })
      : t("live_strip_started", { pending: pend, settled: settled });

    main.innerHTML = "" +
      // ------------------------------------------------------------- hero
      '<section class="hero" aria-labelledby="hero-title">' +
      '<div class="hero-copy">' +
      '<span class="kicker">▸ ' + esc(t("hero_kicker")) + "</span>" +
      '<h1 class="hero-title" id="hero-title"><span class="omega grad-text">Ω</span><span class="word grad-text">OMEGA</span></h1>' +
      '<p class="hero-sub" id="hero-sub"><span id="typed"></span><span class="cursor" aria-hidden="true">&nbsp;</span></p>' +
      '<div class="hero-cta"><a class="btn" href="#edge">' + esc(t("hero_cta1")) + '</a><a class="btn ghost" href="performance.html">' + esc(t("hero_cta2")) + "</a></div>" +
      '<p class="hero-trust">' + esc(t("hero_trust")) + "</p>" +
      '<p class="last-run"><span class="dot-live' + (O.state.offline ? " offline" : "") + '" aria-hidden="true"></span><b>' + esc(t("last_run", { t: meta.generated_at_eat })) + "</b>" + (O.state.offline ? '<span class="last-run-warning">' + esc(t(O.state.partial ? "partial_note" : "offline_note")) + "</span>" : "") + " · " +
      '<a href="data/meta.json">meta.json</a> · <a href="data/predictions.json">predictions.json</a></p>' +
      "</div>" +
      '<div class="hero-art" aria-hidden="true">' +
      '<div class="float-glyphs">' + ["∑", "π", "√", "∞", "Δ", "λ", "θ", "∫", "≠", "Ω", "÷", "≈"].map((g, i) => '<span style="left:' + (6 + i * 8) + "%;animation-duration:" + (9 + (i % 5) * 2.2) + "s;animation-delay:-" + (i * 1.3) + 's">' + g + "</span>").join("") + "</div>" +
      '<pre class="ascii-ball" id="ascii-ball" aria-hidden="true"></pre><div class="ball-shadow"></div>' +
      "</div></section>" +
      O.howto("home") +

      // ------------------------------------------------ live track record
      '<section class="section live-strip-sec" id="live" aria-labelledby="live-strip-title">' +
      '<div class="live-strip ' + (liveMetricsValid && settled > 0 ? "has" : "waiting") + '">' +
      '<div class="ls-main"><span class="kicker">▸ ' + esc(t("live_record_title")) + '</span>' +
      '<h2 class="ls-title" id="live-strip-title">' + esc(t("live_strip_title")) + "</h2>" +
      '<p class="ls-line">' + esc(liveLine) + "</p>" +
      (liveMetricsValid && settled > 0 ? "" : '<p class="ls-sub">' + esc(t("live_strip_first", { d: firstKo })) + "</p>") + "</div>" +
      '<div class="ls-side">' +
      '<a class="badge ' + (gate.ok ? "ok" : "bad") + '" href="performance.html#gate"><span class="dot"></span>' + esc(t("gate_title")) + ": " + esc(gate.ok ? t("gate_pass_short") : t("gate_fail_short")) + "</a>" +
      '<span class="badge warn"><span class="dot"></span>' + pend + " " + esc(t("pending")) + "</span>" +
      '<a class="btn small ghost" href="performance.html#live">' + esc(t("live_strip_cta")) + "</a></div></div></section>" +

      // -------------------------------------------------------- today's edge
      '<section class="section" id="edge" aria-labelledby="edge-title">' +
      '<div class="sec-head"><h2 class="sec-title grad-text" id="edge-title">' + esc(t("today_edge_title")) + "</h2>" +
      '<span class="badge ' + (sl.isToday ? "ok" : "info") + '"><span class="dot"></span>' + esc(slTitle) + "</span>" +
      (verified.length ? '<span class="badge info"><span class="dot"></span>' + esc(t("summary_verified", { n: verified.length })) + "</span>" : "") +
      "</div>" +
      '<p class="sec-sub">' + esc(t("today_edge_sub")) + "</p>" +
      (picks.length ? '<ol class="edge-list">' + picks.map(edgeRow).join("") + "</ol>" : sparseBlock) +
      '<div class="edge-foot"><a class="btn small ghost" href="prediction-center.html?date=' + encodeURIComponent(sl.date) + '">' + esc(t("edge_more")) + '</a><a class="btn small ghost" href="performance.html">' + esc(t("perf_link")) + "</a></div>" +
      "</section>" +

      // ------------------------------------------------- what this is / is not
      '<section class="section" id="what" aria-labelledby="what-title">' +
      '<div class="sec-head"><h2 class="sec-title grad-text" id="what-title">' + esc(t("what_title")) + "</h2></div>" +
      '<div class="what-grid">' +
      '<div class="card panel-cyan"><h3 class="what-h lime">' + esc(t("what_is_t")) + '</h3><ul class="what-list">' + [1, 2, 3].map((i) => "<li>" + esc(t("what_is_" + i)) + "</li>").join("") + "</ul></div>" +
      '<div class="card"><h3 class="what-h orange">' + esc(t("what_not_t")) + '</h3><ul class="what-list">' + [1, 2, 3].map((i) => "<li>" + esc(t("what_not_" + i)) + "</li>").join("") + "</ul></div>" +
      "</div></section>" +

      // ------------------------------------------------ verified fixtures
      (upcoming.length ? '<section class="section" aria-labelledby="next-title">' +
        '<div class="sec-head"><h2 class="sec-title grad-text" id="next-title">' + esc(t("next_matches")) + '</h2><span class="badge ok"><span class="dot"></span>' + esc(t("b_verified")) + "</span></div>" +
        '<p class="sec-sub">' + esc(t("next_matches_sub")) + "</p>" +
        '<div class="next-list">' + upcoming.map((f) => '<div class="next-item"><b>' + O.flag(f.country_en) + " " + esc(f.home) + " vs " + esc(f.away) + "</b> " + esc(O.fmtDateShort(f.date_eat)) + " " + esc(f.kickoff_eat ? f.kickoff_eat.slice(11) + " EAT" : t("tbc")) +
          "<small>" + esc(O.lname(f, "league")) + " · " + esc(O.pickLabel(f.safest.pick)) + " " + O.pct(f.safest.p) + " · " + esc(t("fair_odds")) + " " + O.num(f.safest.fair) + " · " + O.asciiBar(f.safest.p, 8) + "</small></div>").join("") + "</div>" +
        "</section>" : "") +

      // ------------------------------------------------------------- news
      '<section class="section" aria-labelledby="news-title">' +
      '<div class="sec-head"><h2 class="sec-title grad-text" id="news-title">' + esc(t("news_title")) + '</h2><span class="badge hot"><span class="dot"></span>LIVE</span></div>' +
      '<p class="sec-sub">' + esc(t("news_sub")) + "</p>" +
      '<div class="card panel-cyan">' + (newsItems.length ? '<ul class="news-list">' + newsItems.map((n, i) => {
        const k = t("news_kinds")[n.kind];
        return "<li style=\"animation-delay:" + (i * 0.05) + 's"><span class="news-kind">' + esc(k ? k[I.getLang() === "fr" ? 1 : 0] : n.kind) + '</span><span class="news-text">' + esc(I.getLang() === "fr" ? n.fr : n.en) + '</span><span class="news-date">' + esc(O.fmtDateShort(n.date)) + "</span></li>";
      }).join("") + "</ul>" : '<div class="empty">' + esc(t("no_data")) + "</div>") + "</div>" +
      "</section>" +

      // ------------------------------------- method & audit (collapsed)
      '<section class="section" id="method" aria-label="' + esc(t("sec_method")) + '">' +
      '<details class="acc method-fold">' +
      '<summary><span class="chev" aria-hidden="true">›</span><span class="acc-sum-text">' + esc(t("method_fold_title")) + "</span>" +
      '<span class="acc-sum-right"><span class="badge ' + (gate.ok ? "ok" : "bad") + '"><span class="dot"></span>' + esc(t("gate_title")) + ": " + esc(gate.ok ? t("gate_pass_short") : t("gate_fail_short")) + "</span></span></summary>" +
      '<div class="acc-body">' +
      '<p class="sec-sub">' + esc(t("method_fold_lead")) + "</p>" +
      '<div class="kv">' +
      '<div><span class="k">' + esc(t("stat_hit")) + '</span><span class="v lime">' + O.pct(rate) + '</span></div>' +
      '<div><span class="k">' + esc(t("stat_ll")) + '</span><span class="v cyan">' + O.num(perf.omega.logloss, 4) + " / " + O.num(perf.league_baseline.logloss, 4) + '</span></div>' +
      '<div><span class="k">' + esc(t("stat_ece")) + '</span><span class="v cyan">' + O.num(perf.omega.ece, 4) + '</span></div>' +
      '<div><span class="k">' + esc(t("stat_hist")) + '</span><span class="v orange">' + O.int(c.historical_matches) + '</span></div>' +
      '<div><span class="k">' + esc(t("col_matches")) + " · " + esc(t("sec_backtest")) + '</span><span class="v">' + O.int(c.walkforward_matches) + '</span></div>' +
      "</div>" +
      '<div class="tbl-wrap" style="margin-top:12px"><table class="tbl" style="min-width:0"><thead><tr><th>' + esc(t("col_model")) + '</th><th class="num">' + esc(t("col_weight")) + '</th><th class="num">' + esc(t("col_logloss")) + "</th></tr></thead><tbody>" +
      models.map((m) => "<tr><td>" + esc(I.mname(m.key)) + '</td><td class="num">' + O.pct(m.weight) + '</td><td class="num">' + O.num(m.logloss, 4) + "</td></tr>").join("") +
      "</tbody></table></div>" +
      '<div class="fx-actions"><a class="btn small" href="performance.html">' + esc(t("method_fold_cta")) + '</a><a class="btn small ghost" href="performance.html#gate">' + esc(t("gate_title")) + "</a></div>" +
      "</div></details></section>";

    // typing effect
    const full = t("hero_typing");
    const typed = $("#typed");
    if (typed) {
      if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) typed.textContent = full;
      else {
        let i = 0;
        clearInterval(window._typeTimer);
        window._typeTimer = setInterval(() => {
          i += 1; typed.textContent = full.slice(0, i);
          if (i >= full.length) clearInterval(window._typeTimer);
        }, 22);
      }
    }
  }

  document.addEventListener("DOMContentLoaded", () => O.boot("home", render));
})();
