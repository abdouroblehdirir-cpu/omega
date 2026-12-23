/* OMEGA — Home page renderer */
(function () {
  const O = window.OMEGA;
  const I = window.OMEGA_I18N;
  const t = I.t;
  const $ = O.$, esc = O.esc;

  function slate() {
    const pred = O.state.predictions;
    if (!pred || !pred.fixtures) return null;
    const today = O.todayEAT();
    const dates = (pred.dates || []).slice().sort();
    const date = dates.includes(today) ? today : (dates.find((d) => d >= today) || dates[dates.length - 1] || today);
    const all = pred.fixtures.filter((f) => f.date_eat === date);
    const rated = all.filter((f) => f.rated).sort((a, b) => (b.safest ? b.safest.p : 0) - (a.safest ? a.safest.p : 0));
    return { date: date, isToday: date === today, all: all, rated: rated };
  }

  function modelSplit(f) {
    if (!f.model_1x2) return "";
    const order = ["poisson", "dixon_coles", "bivariate_poisson", "elo", "trueskill", "form"];
    return '<div class="tbl-wrap" style="margin-top:10px"><table class="tbl" style="min-width:0"><thead><tr><th>' + esc(t("col_model")) + '</th><th class="num">1</th><th class="num">X</th><th class="num">2</th></tr></thead><tbody>' +
      order.filter((k) => f.model_1x2[k]).map((k) => {
        const p = f.model_1x2[k];
        return "<tr><td>" + esc(I.mname(k)) + '</td><td class="num lime">' + O.pct(p[0]) + '</td><td class="num">' + O.pct(p[1]) + '</td><td class="num cyan">' + O.pct(p[2]) + "</td></tr>";
      }).join("") + "</tbody></table></div>";
  }

  function safestItem(f, i) {
    const s = f.safest;
    const rankCls = i === 0 ? "" : (i === 1 ? " r2" : (i === 2 ? " r3" : " rn"));
    const ko = f.kickoff_eat ? f.kickoff_eat.slice(11) + " EAT" : t("tbc");
    const vals = (f.value || []).map((v) => '<span class="chip">' + esc(O.pickLabel(v.pick)) + " @ " + O.num(v.odds) + " · EV +" + O.pct(v.ev) + "</span>").join("");
    return '' +
      '<details class="acc"' + (i === 0 ? " open" : "") + ">" +
      '<summary><span class="rank' + rankCls + '">' + (i + 1) + "</span>" +
      '<span class="acc-sum-text">' + esc(f.home) + " vs " + esc(f.away) +
      "<small>" + O.flag(f.country_en) + " " + esc(O.lname(f, "league")) + " · " + esc(O.fmtDateShort(f.date_eat)) + " · " + esc(ko) + "</small></span>" +
      '<span class="acc-sum-right">' + O.pct(s.p) + " " + O.asciiBar(s.p, 10) + " " + O.stars(f.stars) + "</span>" +
      '<span class="chev" aria-hidden="true">›</span></summary>' +
      '<div class="acc-body">' +
      '<div class="kv">' +
      '<div><span class="k">' + esc(t("safest_pick")) + '</span><span class="v lime">' + esc(O.pickLabel(s.pick)) + "</span></div>" +
      '<div><span class="k">' + esc(t("confidence")) + '</span><span class="v">' + O.pct(s.p) + " · " + esc(t("fair_odds")) + " " + O.num(s.fair) + "</span></div>" +
      '<div><span class="k">' + esc(t("top_pick")) + '</span><span class="v">' + esc(O.pickLabel(f.top_pick.pick)) + " (" + O.pct(f.top_pick.p) + ")</span></div>" +
      '<div><span class="k">' + esc(t("xg_label")) + " (Ω)</span><span class=\"v cyan\">" + O.num(f.xg.home) + " – " + O.num(f.xg.away) + "</span></div>" +
      "</div>" +
      '<p class="small muted" style="margin-top:10px"><b class="lime">' + esc(O.pickLabel(s.pick)) + "</b> — " + esc(O.pct(s.p)) + " " + esc(t("confidence")) +
      " · " + esc(t("fair_odds")) + " <b class=\"cyan\">" + O.num(s.fair) + "</b> · " + esc(O.lname(f, "league")) + ", " + esc(f.date_eat) + " " + esc(f.kickoff_eat ? f.kickoff_eat.slice(11) + " EAT" : t("tbc")) + ".</p>" +
      modelSplit(f) +
      '<div class="value-strip">' + (vals || '<span class="chip">' + esc(t("no_value")) + "</span>") + "</div>" +
      '<div class="fx-actions"><a class="btn small ghost" href="prediction-center.html?date=' + encodeURIComponent(f.date_eat) + "&match=" + encodeURIComponent(f.id) + '">' + esc(t("open_in_center")) + "</a></div>" +
      "</div></details>";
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
    const slTitle = sl.isToday ? t("slate_today", { d: O.fmtDateShort(sl.date) }) : t("slate_next", { d: O.fmtDateShort(sl.date) });
    const verified = sl.all.filter((f) => f.verified);
    const upcoming = pred.fixtures.filter((f) => f.verified && f.rated && f.date_eat >= sl.date).slice().sort((a, b) => String(a.kickoff_utc || "9").localeCompare(String(b.kickoff_utc || "9"))).slice(0, 8);
    const newsItems = (news && news.items) || [];
    const models = (perf.models || []).slice().sort((a, b) => b.weight - a.weight);
    const nextRated = (function () {
      const by = {};
      (pred.fixtures || []).forEach((f) => { if (f.rated && f.date_eat > sl.date) by[f.date_eat] = (by[f.date_eat] || 0) + 1; });
      const ds = Object.keys(by).sort();
      return ds.find((d) => by[d] > sl.rated.length) || ds[0] || null;
    })();
    const sparseBlock = (function () {
      const unratedN = sl.all.length;
      return '<div class="card panel-cyan sparse-card"><h3 class="sparse-title">' + esc(unratedN ? t("sparse_thin_title") : t("sparse_none_title")) + "</h3>" +
        "<p>" + esc(unratedN ? t("sparse_thin_text", { rated: 0, total: unratedN, unrated: unratedN }) : t("sparse_none_text", { d: O.fmtDateShort(sl.date) })) + "</p>" +
        (unratedN ? '<p class="small muted">' + esc(t("sparse_thin_why")) + "</p>" : "") +
        '<div class="fx-actions">' +
        (nextRated ? '<a class="btn small" href="prediction-center.html?date=' + encodeURIComponent(nextRated) + '">' + esc(t("home_next_rated_btn", { d: O.fmtDateShort(nextRated) })) + "</a>" : "") +
        '<a class="btn small ghost" href="prediction-center.html?date=' + encodeURIComponent(sl.date) + '">' + esc(t("nav_pred")) + " →</a>" +
        "</div></div>";
    })();

    main.innerHTML = '' +
      // ------------------------------------------------------------- hero
      '<section class="hero" aria-labelledby="hero-title">' +
      '<div class="hero-copy">' +
      '<span class="kicker">▸ ' + esc(t("hero_kicker")) + "</span>" +
      '<h1 class="hero-title" id="hero-title"><span class="omega grad-text">Ω</span><span class="word grad-text">OMEGA</span></h1>' +
      '<p class="hero-sub" id="hero-sub"><span id="typed"></span><span class="cursor" aria-hidden="true">&nbsp;</span></p>' +
      '<div class="hero-cta"><a class="btn" href="prediction-center.html">' + esc(t("hero_cta1")) + '</a><a class="btn ghost" href="performance.html">' + esc(t("hero_cta2")) + "</a></div>" +
      "</div>" +
      '<div class="hero-art" aria-hidden="true">' +
      '<div class="float-glyphs">' + ["∑", "π", "√", "∞", "Δ", "λ", "θ", "∫", "≠", "Ω", "÷", "≈"].map((g, i) => '<span style="left:' + (6 + i * 8) + "%;animation-duration:" + (9 + (i % 5) * 2.2) + "s;animation-delay:-" + (i * 1.3) + 's">' + g + "</span>").join("") + "</div>" +
      '<pre class="ascii-ball" id="ascii-ball" aria-hidden="true"></pre><div class="ball-shadow"></div>' +
      "</div></section>" +
      O.howto("home") +

      // -------------------------------------------------------- slate tiles
      '<section class="section" aria-labelledby="slate-title">' +
      '<div class="sec-head"><h2 class="sec-title grad-text" id="slate-title">' + esc(slTitle) + "</h2>" +
      '<span class="badge ' + (sl.isToday ? "ok" : "info") + '"><span class="dot"></span>' + esc(sl.date) + " · EAT</span>" +
      (verified.length ? '<span class="badge hot"><span class="dot"></span>' + esc(t("summary_verified", { n: verified.length })) + "</span>" : "") +
      "</div>" +
      '<div class="tiles">' +
      '<div class="tile tilt"><span class="t-label">' + esc(t("stat_fixtures")) + '</span><span class="t-val pop">' + sl.all.length + '</span><span class="t-sub">' + esc(O.fmtDateShort(sl.date)) + " · EAT</span></div>" +
      '<div class="tile tilt"><span class="t-label">' + esc(t("stat_rated")) + '</span><span class="t-val cyan pop">' + sl.rated.length + '</span><span class="t-sub">' + esc(t("summary_verified", { n: verified.length })) + "</span></div>" +
      '<div class="tile tilt"><span class="t-label">' + esc(t("stat_hit")) + '</span><span class="t-val pop">' + O.pct(rate) + '</span><span class="t-sub">' + O.int(perf.omega.matches) + " " + esc(t("col_matches")).toLowerCase() + " · " + esc(meta.current_season) + "</span></div>" +
      '<div class="tile tilt"><span class="t-label">' + esc(t("stat_ll")) + '</span><span class="t-val magenta pop">' + O.num(perf.omega.logloss, 4) + '</span><span class="t-sub">' + esc(t("league_baseline")) + ": " + O.num(perf.league_baseline.logloss, 4) + " · " + esc(t("prev12_name")).split(" (")[0] + ": " + O.num(perf.prev12.logloss, 4) + "</span></div>" +
      '<div class="tile tilt"><span class="t-label">' + esc(t("stat_hist")) + '</span><span class="t-val orange pop">' + O.int(c.historical_matches) + '</span><span class="t-sub">' + c.competitions_total + " " + esc(t("stat_comps")).toLowerCase() + " · " + O.int(c.walkforward_matches) + " walk-forward</span></div>" +
      '<div class="tile tilt"><span class="t-label">' + esc(t("stat_ece")) + '</span><span class="t-val cyan pop">' + O.num(perf.omega.ece, 4) + '</span><span class="t-sub">' + esc(t("gate_title")) + ": " + esc(perf.gate.ok ? t("gate_pass_short") : t("gate_fail_short")) + "</span></div>" +
      "</div></section>" +

      // ----------------------------------------------------------- safest
      '<section class="section" aria-labelledby="safest-title">' +
      '<div class="sec-head"><h2 class="sec-title grad-text" id="safest-title">' + esc(t("safest_title")) + '</h2></div>' +
      '<p class="sec-sub">' + esc(t("safest_sub")) + "</p>" +
      (sl.rated.length ? sl.rated.slice(0, 8).map(safestItem).join("") : sparseBlock) +
      "</section>" +

      // ------------------------------------------------ verified fixtures
      (upcoming.length ? '<section class="section" aria-labelledby="next-title">' +
        '<div class="sec-head"><h2 class="sec-title grad-text" id="next-title">' + esc(t("next_matches")) + '</h2><span class="badge ok"><span class="dot"></span>' + esc(t("b_verified")) + "</span></div>" +
        '<p class="sec-sub">' + esc(t("next_matches_sub")) + "</p>" +
        '<div class="next-list">' + upcoming.map((f) => '<div class="next-item"><b>' + O.flag(f.country_en) + " " + esc(f.home) + " vs " + esc(f.away) + "</b> " + esc(O.fmtDateShort(f.date_eat)) + " " + esc(f.kickoff_eat ? f.kickoff_eat.slice(11) + " EAT" : t("tbc")) +
          "<small>" + esc(O.lname(f, "league")) + " · " + esc(O.pickLabel(f.safest.pick)) + " " + O.pct(f.safest.p) + " · " + O.asciiBar(f.safest.p, 8) + "</small></div>").join("") + "</div>" +
        "</section>" : "") +

      // ------------------------------------------------------------- news
      '<section class="section" aria-labelledby="news-title">' +
      '<div class="sec-head"><h2 class="sec-title grad-text" id="news-title">' + esc(t("news_title")) + '</h2><span class="badge hot"><span class="dot"></span>LIVE</span></div>' +
      '<p class="sec-sub">' + esc(t("news_sub")) + "</p>" +
      '<div class="card tilt panel-cyan">' + (newsItems.length ? '<ul class="news-list">' + newsItems.map((n, i) => {
        const k = t("news_kinds")[n.kind];
        return "<li style=\"animation-delay:" + (i * 0.05) + 's"><span class="news-kind">' + esc(k ? k[I.getLang() === "fr" ? 1 : 0] : n.kind) + '</span><span class="news-text">' + esc(I.getLang() === "fr" ? n.fr : n.en) + '</span><span class="news-date">' + esc(O.fmtDateShort(n.date)) + "</span></li>";
      }).join("") + "</ul>" : '<div class="empty">' + esc(t("no_data")) + "</div>") + "</div>" +
      "</section>" +

      // ----------------------------------------------------------- models
      '<section class="section" aria-labelledby="models-title">' +
      '<div class="sec-head"><h2 class="sec-title grad-text" id="models-title">' + esc(t("models_title")) + "</h2></div>" +
      '<p class="sec-sub">' + esc(t("models_sub")) + "</p>" +
      '<div class="models-grid">' + models.map((m) => '<div class="card model-card tilt"><h3>' + esc(I.mname(m.key)) + "</h3><p>" + esc(I.mdesc(m.key)) + "</p>" +
        '<div class="model-weight">' + esc(t("weight")) + " " + O.asciiBar(m.weight, 12) + " <b>" + O.pct(m.weight) + "</b></div>" +
        '<div class="small dim" style="margin-top:6px">Log loss ' + O.num(m.logloss, 4) + " · Brier " + O.num(m.brier, 4) + "</div></div>").join("") + "</div>" +
      "</section>";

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
