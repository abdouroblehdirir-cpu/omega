/* OMEGA core: background, chrome (header/footer), data loading, refresh cycle, helpers. */
(function () {
  const I = window.OMEGA_I18N;
  const t = I.t;

  const state = {
    data: { meta: null, predictions: null, performance: null, news: null, ledger: null, health: null },
    offline: false,
    partial: false,
    lastLoad: 0,
    lastAttempt: 0,
    loading: false,
    nextRefresh: 0,
    auto: true,
    render: null,
    page: document.body ? document.body.dataset.page || "home" : "home",
    ready: false,
  };
  try { state.auto = localStorage.getItem("omega_auto") !== "0"; } catch (e) { /* ignore */ }

  // ------------------------------------------------------------ helpers
  const mq = (q) => (window.matchMedia ? window.matchMedia(q) : { matches: false });
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function pct(x, d) { return x == null || isNaN(x) ? "—" : (x * 100).toFixed(d == null ? 1 : d) + "%"; }
  function num(x, d) { return x == null || isNaN(x) ? "—" : Number(x).toFixed(d == null ? 2 : d); }
  function int(x) { return x == null ? "—" : Number(x).toLocaleString("en-US"); }
  function fair(p) { return p ? (1 / p).toFixed(2) : "—"; }
  function asciiBar(p, width, cls) {
    width = width || 10;
    const f = Math.max(0, Math.min(width, Math.round((p || 0) * width)));
    return '<span class="ascii-bar ' + (cls || "") + '" aria-hidden="true"><b>' + "█".repeat(f) + "</b><span>" + "░".repeat(width - f) + "</span></span>";
  }
  function pbar(p, cls) {
    const w = Math.max(0, Math.min(100, Math.round((p || 0) * 100)));
    return '<span class="pbar ' + (cls || "") + '" style="--w:' + w + '%" role="img" aria-label="' + w + '%"><i></i></span>';
  }
  function stars(n) { n = Math.max(0, Math.min(5, n || 0)); return '<span class="stars" aria-label="' + n + '/5">' + "★".repeat(n) + "☆".repeat(5 - n) + "</span>"; }
  function pickLabel(p) { return I.pickLabel(p); }
  function marketLabel(key) { return t("mkt_" + key); }
  function lname(obj, field) {
    const fr = I.getLang() === "fr";
    if (field === "league") return fr ? (obj.league_fr || obj.league_en || obj.comp) : (obj.league_en || obj.league_fr || obj.comp);
    if (field === "country") return fr ? (obj.country_fr || obj.country_en || "") : (obj.country_en || obj.country_fr || "");
    return fr ? (obj.name_fr || obj.name_en || obj.key) : (obj.name_en || obj.name_fr || obj.key);
  }
  const FLAGS = { England: "🏴󠁧󠁢󠁥󠁮󠁧󠁿", Scotland: "🏴󠁧󠁢󠁳󠁣󠁴󠁿", Germany: "🇩🇪", Italy: "🇮🇹", Spain: "🇪🇸", France: "🇫🇷", Netherlands: "🇳🇱", Belgium: "🇧🇪", Portugal: "🇵🇹", "Türkiye": "🇹🇷", Greece: "🇬🇷", Argentina: "🇦🇷", Austria: "🇦🇹", Brazil: "🇧🇷", China: "🇨🇳", Denmark: "🇩🇰", Finland: "🇫🇮", Ireland: "🇮🇪", Japan: "🇯🇵", Mexico: "🇲🇽", Norway: "🇳🇴", Poland: "🇵🇱", Romania: "🇷🇴", Russia: "🇷🇺", Sweden: "🇸🇪", Switzerland: "🇨🇭", USA: "🇺🇸" };
  function flag(country) { return FLAGS[country] || "⚽"; }
  function pad2(n) { return String(n).padStart(2, "0"); }
  function fmtEAT(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (isNaN(d)) return "—";
    const parts = new Intl.DateTimeFormat("en-GB", { timeZone: "Africa/Nairobi", year: "numeric", month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }).formatToParts(d);
    const o = {}; parts.forEach((p) => { o[p.type] = p.value; });
    return o.day + " " + o.month + " " + o.year + " · " + o.hour + ":" + o.minute;
  }
  function fmtEATShort(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    const parts = new Intl.DateTimeFormat("en-GB", { timeZone: "Africa/Nairobi", hour: "2-digit", minute: "2-digit", hour12: false, timeZoneName: "short" }).formatToParts(d);
    const o = {}; parts.forEach((p) => { o[p.type] = p.value; });
    return o.hour + ":" + o.minute;
  }
  function fmtDateShort(dateStr) {
    if (!dateStr) return "—";
    const d = new Date(dateStr + "T12:00:00+03:00");
    const lang = I.getLang() === "fr" ? "fr-FR" : "en-GB";
    return new Intl.DateTimeFormat(lang, { timeZone: "Africa/Nairobi", weekday: "short", day: "2-digit", month: "short" }).format(d);
  }
  function toast(msg) {
    let el = $("#toast");
    if (!el) { el = document.createElement("div"); el.id = "toast"; document.body.appendChild(el); }
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.remove("show"), 3200);
  }
  function todayEAT() {
    const p = new Intl.DateTimeFormat("en-CA", { timeZone: "Africa/Nairobi", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
    return p;
  }
  function freshness() {
    const m = state.data.meta;
    if (state.offline) return state.partial
      ? { cls: "warn", key: "data_partial" }
      : { cls: "bad", key: "data_offline" };
    if (!m || !m.generated_at) return { cls: "warn", key: "data_aging" };
    const generated = Date.parse(m.generated_at);
    if (!Number.isFinite(generated)) return { cls: "warn", key: "data_aging" };
    const ageMin = (Date.now() - generated) / 60000;
    if (ageMin < -5) return { cls: "warn", key: "data_aging" };
    if (ageMin < 45) return { cls: "ok", key: "data_fresh" };
    if (ageMin < 100) return { cls: "warn", key: "data_aging" };
    return { cls: "bad", key: "data_stale" };
  }
  function qualityStatus() {
    const m = state.data.meta;
    return m && m.pipeline_status === "degraded"
      ? { cls: "warn", key: "data_degraded",
          issues: Array.isArray(m.pipeline_issues) ? m.pipeline_issues.slice() : [] }
      : null;
  }

  function qualityIssueTitle(issues) {
    const labels = {
      historical_feed_errors: "quality_issue_historical_feed_errors",
      historical_feeds_incomplete: "quality_issue_historical_feeds_incomplete",
      historical_rows_quarantined: "quality_issue_historical_rows_quarantined",
      historical_results_quarantined: "quality_issue_historical_results_quarantined",
      model_or_fixture_gate_failed: "quality_issue_model_or_fixture_gate_failed",
    };
    const rows = Array.isArray(issues) ? issues : [];
    if (!rows.length) return t("quality_issue_other");
    return rows.map((issue) => {
      if (typeof issue === "string" && issue.indexOf("fixture_source:") === 0) {
        return t("quality_issue_fixture_source", { source: issue.slice("fixture_source:".length) });
      }
      const key = Object.prototype.hasOwnProperty.call(labels, issue) ? labels[issue] : "quality_issue_other";
      return t(key);
    }).join(" · ");
  }
  function howto(page) {
    const rows = I.D.howto;
    const idx = I.getLang() === "fr" ? 1 : 0;
    const h = rows && rows[idx] && rows[idx][page];
    if (!h) return "";
    return '<details class="howto card">' +
      '<summary><span class="howto-ico" aria-hidden="true">?</span><span class="howto-sum">' + esc(t("howto_title")) + '</span><span class="howto-tag">' + esc(t("howto_tag")) + '</span><span class="chev" aria-hidden="true">›</span></summary>' +
      '<div class="howto-body"><p class="howto-lead">' + esc(h.lead) + '</p><ul class="howto-list">' +
      h.items.map((it) => '<li><b>' + esc(it[0]) + '</b><span>' + esc(it[1]) + '</span></li>').join("") + '</ul></div></details>';
  }
  function setTilt(root) {
    $$(".tilt", root).forEach((card) => {
      if (card._tilt) return;
      card._tilt = true;
      card.addEventListener("pointermove", (e) => {
        if (mq("(prefers-reduced-motion: reduce)").matches) return;
        const r = card.getBoundingClientRect();
        const px = (e.clientX - r.left) / r.width - 0.5;
        const py = (e.clientY - r.top) / r.height - 0.5;
        card.style.setProperty("--ry", (px * 7).toFixed(2) + "deg");
        card.style.setProperty("--rx", (-py * 6).toFixed(2) + "deg");
      });
      card.addEventListener("pointerleave", () => { card.style.setProperty("--ry", "0deg"); card.style.setProperty("--rx", "0deg"); });
    });
  }

  // ----------------------------------------------------- ASCII 3D sphere
  function sphereFrames(count, R) {
    const frames = [];
    const ramp = " .:-=+*#%@";
    for (let f = 0; f < count; f++) {
      const a = (f / count) * Math.PI * 2;
      const rows = [];
      for (let y = -R; y <= R; y++) {
        let line = "";
        for (let x = -R; x <= R; x++) {
          const r2 = x * x + y * y;
          if (r2 > R * R + 0.4) { line += " "; continue; }
          const z = Math.sqrt(Math.max(0, R * R - r2));
          const nx = x / R, ny = y / R, nz = z / R;
          const lon = Math.atan2(nx, nz) + a;
          const lat = Math.asin(Math.max(-1, Math.min(1, ny)));
          const pattern = Math.sin(lon * 3) * Math.cos(lat * 3.5) + Math.sin(lon * 2 - lat * 4 + a) * 0.6;
          const shade = 0.55 + 0.45 * nz;
          let idx = Math.floor((pattern * 0.5 + 0.5) * (ramp.length - 1) * shade + (1 - shade) * 2);
          idx = Math.max(0, Math.min(ramp.length - 1, idx));
          line += ramp[idx];
        }
        rows.push(line);
      }
      frames.push(rows.join("\n"));
    }
    return frames;
  }
  function mountBall() {
    const pre = $("#ascii-ball");
    if (!pre) return;
    const frames = sphereFrames(8, 10);
    let i = 0;
    pre.textContent = frames[0];
    if (mq("(prefers-reduced-motion: reduce)").matches) return;
    setInterval(() => { i = (i + 1) % frames.length; pre.textContent = frames[i]; }, 130);
  }

  // -------------------------------------------------------- background
  function initBackground() {
    const cv = $("#bg");
    if (!cv) return;
    const ctx = cv.getContext ? cv.getContext("2d") : null;
    if (!ctx) return;
    const reduce = mq("(prefers-reduced-motion: reduce)").matches;
    const light = state.page !== "home";
    const G = "0123456789+-×÷=≠≈∑∫√∞πΔΩ%^&*()[]{}<>/|αβγλμσφΣΠθ∂ABCXYZabcxyzπ√∑∞≠±≥≤";
    const COLORS = ["#7fe9f5", "#9bd95a", "#8a6bff", "#5fbfae"];
    let W = 0, H = 0, glyphs = [], last = 0, acc = 0, phase = 0;
    function build() {
      const n = Math.max(18, Math.round((W * H) / (light ? 620 : 340)));
      glyphs = [];
      for (let i = 0; i < n; i++) {
        glyphs.push({
          x: Math.random() * W, y: Math.random() * H, z: 0.35 + Math.random() * 0.65,
          vx: (Math.random() - 0.5) * 5.5, vy: 1.6 + Math.random() * 6.5,
          ch: G[Math.floor(Math.random() * G.length)], c: COLORS[Math.floor(Math.random() * COLORS.length)],
          ph: Math.random() * 6.28, size: Math.random() < 0.22 ? 12 : 9,
        });
      }
    }
    function resize() {
      W = Math.max(150, Math.round(window.innerWidth / 8));
      H = Math.max(90, Math.round(window.innerHeight / 8));
      cv.width = W; cv.height = H;
      build();
      draw(0.016);
    }
    function draw(dt) {
      phase += dt;
      const g = ctx.createLinearGradient(0, 0, W, H);
      g.addColorStop(0, "#1d0b52"); g.addColorStop(0.45, "#0b1440"); g.addColorStop(1, "#04344a");
      ctx.globalAlpha = 1; ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
      // soft colour clouds
      const clouds = [[0.2, 0.25, "#6a2cff"], [0.78, 0.2, "#00b3c8"], [0.55, 0.8, "#ff2fa8"], [0.1, 0.85, "#2ee6a8"]];
      clouds.forEach((c, k) => {
        const cx = (c[0] + 0.07 * Math.sin(phase * 0.25 + k)) * W, cy = (c[1] + 0.06 * Math.cos(phase * 0.21 + k * 1.7)) * H;
        const rg = ctx.createRadialGradient(cx, cy, 0, cx, cy, Math.max(W, H) * 0.42);
        rg.addColorStop(0, c[2]); rg.addColorStop(1, "rgba(0,0,0,0)");
        ctx.globalAlpha = 0.14; ctx.fillStyle = rg; ctx.fillRect(0, 0, W, H);
      });
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      for (const gl of glyphs) {
        gl.x += gl.vx * dt * gl.z; gl.y += gl.vy * dt * gl.z;
        if (gl.y > H + 10) { gl.y = -8; gl.x = Math.random() * W; }
        if (gl.x < -10) gl.x = W + 8; else if (gl.x > W + 10) gl.x = -8;
        const base = light ? 0.05 : 0.1, amp = light ? 0.12 : 0.22;
        ctx.globalAlpha = (base + amp * gl.z) * (0.65 + 0.35 * Math.sin(phase * 1.1 + gl.ph));
        ctx.fillStyle = gl.c;
        ctx.font = "bold " + Math.round(gl.size * (0.7 + 0.5 * gl.z)) + "px 'Courier New', monospace";
        ctx.fillText(gl.ch, gl.x, gl.y);
      }
      ctx.globalAlpha = 1;
    }
    function loop(ts) {
      requestAnimationFrame(loop);
      if (document.hidden) { last = ts; return; }
      const dt = Math.min(0.08, (ts - last) / 1000 || 0.016); last = ts;
      acc += dt;
      if (acc < 0.045) return;             // ~22 fps is plenty for a blurred backdrop
      draw(Math.min(acc, 0.12)); acc = 0;
    }
    window.addEventListener("resize", resize, { passive: true });
    resize();
    if (!reduce) requestAnimationFrame(loop);
  }

  function readingKeyHTML() {
    const rows = [["key_conf", "confidence"], ["key_fair", "fair odds"], ["key_safest", "safest pick"], ["key_value", "value edge"]].map((r) =>
      "<li><b>" + esc(t(r[0] + "_t")) + "</b><span>" + esc(t(r[0] + "_d")) + "</span></li>").join("");
    return '<h3 class="rk-title pixel">' + esc(t("key_title")) + '</h3><p class="rk-lead">' + esc(t("key_intro")) + '</p><ul class="rk-list">' + rows +
      '<li><b>' + esc(t("key_gate_t")) + "</b><span>" + esc(t("key_gate_d")) + "</span></li></ul>" +
      '<button type="button" class="btn small ghost" id="readkey-close">' + esc(t("key_close")) + "</button>";
  }

  // ---------------------------------------------------------- header
  function headerHTML() {
    const p = state.page;
    const f = freshness();
    const q = qualityStatus();
    const m = state.data.meta;
    const g = state.data.performance && state.data.performance.gate;
    const gateCls = g ? (g.ok ? "ok" : "bad") : "info";
    const gateTxt = g ? (g.ok ? t("gate_pass_short") : t("gate_fail_short")) : "…";
    const nav = [["home", "index.html", "nav_home", "nav_home"], ["prediction", "prediction-center.html", "nav_pred", "nav_pred_short"], ["performance", "performance.html", "nav_perf", "nav_perf_short"]];
    return '' +
      '<div class="header-in">' +
      '<a class="brand" href="index.html" aria-label="OMEGA home">' +
      '<span class="brand-omega" aria-hidden="true">Ω</span>' +
      '<span><span class="brand-name grad-text">OMEGA</span><span class="brand-sub">' + esc(t("brand_sub")) + "</span></span></a>" +
      '<nav class="nav" aria-label="' + esc(t("brand")) + '">' +
      nav.map((n) => '<a href="' + n[1] + '" class="' + (p === n[0] ? "active" : "") + '"' + (p === n[0] ? ' aria-current="page"' : "") + '><span class="nav-full">' + esc(t(n[2])) + '</span><span class="nav-short">' + esc(t(n[3])) + "</span></a>").join("") +
      "</nav>" +
      '<div class="header-controls">' +
      '<a class="badge gate-pill ' + gateCls + '" href="performance.html#gate" title="' + esc(t("gate_title")) + '"><span class="dot"></span>' + esc(t("gate_pill", { s: gateTxt })) + "</a>" +
      '<details class="readkey" id="readkey"><summary class="icon-btn" aria-label="' + esc(t("key_btn")) + '" title="' + esc(t("key_btn")) + '">?<span class="readkey-lab"> ' + esc(t("key_btn")) + '</span></summary><div class="readkey-panel" role="dialog" aria-label="' + esc(t("key_title")) + '">' + readingKeyHTML() + "</div></details>" +
      '<div class="lang-toggle" role="group" aria-label="Language / Langue">' +
      '<button type="button" data-lang="en" class="' + (I.getLang() === "en" ? "on" : "") + '" aria-pressed="' + (I.getLang() === "en") + '">EN</button>' +
      '<button type="button" data-lang="fr" class="' + (I.getLang() === "fr" ? "on" : "") + '" aria-pressed="' + (I.getLang() === "fr") + '">FR</button></div>' +
      '<div class="clock" title="' + esc(t("eat_zone")) + '"><span class="time" id="eat-time">--:--:--</span><span class="date" id="eat-date">EAT · UTC+3</span></div>' +
      '<span class="badge ' + f.cls + '" id="fresh-badge" title="' + esc(m ? t("updated", { t: m.generated_at_eat }) : "") + '"><span class="dot" aria-hidden="true"></span><span id="fresh-text">' + esc(t(f.key)) + "</span></span>" +
      (q ? '<span class="badge ' + q.cls + '" id="quality-badge" title="' + esc(qualityIssueTitle(q.issues)) + '"><span class="dot" aria-hidden="true"></span>' + esc(t(q.key)) + '</span>' : "") +
      '<button type="button" class="icon-btn" id="refresh-btn" title="' + esc(t("refresh_now_title")) + '" aria-label="' + esc(t("refresh_now")) + '">↻</button>' +
      "</div></div>";
  }
  function renderHeader() {
    const h = $("#site-header");
    if (!h) return;
    h.className = "site-header";
    h.innerHTML = headerHTML();
  }
  function updateClock() {
    const now = new Date();
    const parts = new Intl.DateTimeFormat("en-GB", { timeZone: "Africa/Nairobi", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }).formatToParts(now);
    const o = {}; parts.forEach((p) => { o[p.type] = p.value; });
    const tm = $("#eat-time"); if (tm) tm.textContent = o.hour + ":" + o.minute + ":" + o.second;
    const dt = $("#eat-date");
    if (dt) {
      const dparts = new Intl.DateTimeFormat("en-GB", { timeZone: "Africa/Nairobi", weekday: "short", day: "2-digit", month: "short" }).format(now);
      dt.textContent = dparts + " · EAT";
    }
    updateFreshness();
    updateCountdown();
  }
  function updateFreshness() {
    const f = freshness();
    const b = $("#fresh-badge");
    if (!b) return;
    b.className = "badge " + f.cls;
    const txt = $("#fresh-text"); if (txt) txt.textContent = t(f.key);
    const m = state.data.meta;
    b.title = state.offline
      ? t(state.partial ? "partial_note" : "offline_note")
      : (m ? t("updated", { t: m.generated_at_eat }) : "");
    const q = qualityStatus();
    const qb = $("#quality-badge");
    if (qb) {
      qb.hidden = !q;
      qb.title = q ? qualityIssueTitle(q.issues) : "";
    }
  }
  function updateCountdown() {
    const el = $("#countdown");
    if (!el) return;
    if (!state.auto) { el.textContent = "AUTO · OFF"; return; }
    const remain = Math.max(0, state.nextRefresh - Date.now());
    const mm = Math.floor(remain / 60000), ss = Math.floor((remain % 60000) / 1000);
    el.textContent = t("next_refresh", { t: pad2(mm) + ":" + pad2(ss) });
    if (remain <= 0 && !state.loading && state.ready) loadData(false);
  }

  // ---------------------------------------------------------- footer
  function tickerText() {
    const parts = [];
    const news = state.data.news && state.data.news.items ? state.data.news.items : [];
    news.slice(0, 6).forEach((n) => parts.push("<i>" + esc(t("news_kinds")[n.kind] ? t("news_kinds")[n.kind][I.getLang() === "fr" ? 1 : 0] : n.kind) + "</i> " + esc(I.getLang() === "fr" ? n.fr : n.en)));
    if (!parts.length) parts.push(esc(t("brand_sub")) + " · Ω OMEGA");
    const one = parts.map((p) => "<span>" + p + "</span>").join('<span aria-hidden="true"> ◆ </span>');
    return one + '<span aria-hidden="true"> ◆ </span>' + one;
  }
  function renderFooter() {
    const f = $("#site-footer");
    if (!f) return;
    const m = state.data.meta;
    f.className = "site-footer";
    f.innerHTML = '' +
      '<div class="ticker" aria-hidden="true"><div class="ticker-track" id="ticker-track">' + tickerText() + "</div></div>" +
      '<div class="footer-in">' +
      '<div class="footer-col"><span class="footer-brand">Ω OMEGA</span><p>' + esc(t("footer_note")) + "</p><p class=\"small dim\">" + esc(t("footer_built")) + "</p><p class=\"small dim\">Bundesliga data: <a href=\"https://www.openligadb.de/\" rel=\"noopener\">OpenLigaDB</a> · <a href=\"https://openleaguedb.net/en/license\" rel=\"noopener\">ODbL 1.0</a></p></div>" +
      '<div class="footer-col"><h4>' + esc(t("sec_ledger")) + '</h4><ul><li><a href="data/predictions.json">' + esc(t("raw_predictions")) + '</a></li><li><a href="data/performance.json">' + esc(t("raw_performance")) + '</a></li><li><a href="data/ledger.json">' + esc(t("raw_ledger")) + '</a></li><li><a href="data/meta.json">' + esc(t("raw_meta")) + "</a></li></ul></div>" +
      '<div class="footer-col"><h4>OMEGA</h4><ul><li><a href="index.html">' + esc(t("nav_home")) + '</a></li><li><a href="prediction-center.html">' + esc(t("nav_pred")) + '</a></li><li><a href="performance.html">' + esc(t("nav_perf")) + '</a></li><li><a href="' + "https://github.com/" + ((m && m.repo) || "abdouroblehdirir-cpu/omega") + '" rel="noopener">GitHub ↗</a></li></ul></div>' +
      "</div>" +
      '<div class="footer-bottom"><span>' + esc(m ? t("updated", { t: m.generated_at_eat }) : t("loading")) + " · ω v1</span>" +
      '<div class="footer-ctls">' +
      '<label class="switch"><input type="checkbox" id="auto-toggle"' + (state.auto ? " checked" : "") + '><span class="track" aria-hidden="true"></span><span class="sw-lab">' + esc(t("auto_refresh")) + "</span></label>" +
      '<span class="countdown" id="countdown" aria-live="off">—</span>' +
      '<button type="button" class="icon-btn" id="to-top">' + esc(t("back_top")) + "</button>" +
      "</div></div>";
    const tt = $("#to-top");
    if (tt) tt.addEventListener("click", () => window.scrollTo({ top: 0, behavior: "smooth" }));
    const at = $("#auto-toggle");
    if (at) at.addEventListener("change", () => {
      state.auto = at.checked;
      try { localStorage.setItem("omega_auto", state.auto ? "1" : "0"); } catch (e) { /* ignore */ }
      if (state.auto) { state.nextRefresh = Date.now() + (state.refreshMinutes || 30) * 60000; }
      updateCountdown();
      toast(state.auto ? t("auto_refresh") + " · ON" : t("auto_refresh") + " · OFF");
    });
  }
  function renderChrome() {
    renderHeader();
    renderFooter();
    updateClock();
    bindChrome();
    setTilt(document);
  }
  function bindChrome() {
    $$(".lang-toggle button").forEach((b) => b.addEventListener("click", () => {
      const l = b.dataset.lang;
      if (l === I.getLang()) return;
      I.setLang(l);
      rerender();
      toast(l === "fr" ? "Langue : Français" : "Language: English");
    }));
    const rb = $("#refresh-btn");
    if (rb) rb.addEventListener("click", () => loadData(true));
    const rk = $("#readkey");
    if (rk) {
      const close = $("#readkey-close");
      if (close) close.addEventListener("click", () => { rk.open = false; const s = $("summary", rk); if (s) s.focus(); });
      if (!state.keyBound) {
        state.keyBound = true;
        document.addEventListener("click", (e) => { const d = $("#readkey"); if (d && d.open && !d.contains(e.target)) d.open = false; });
        document.addEventListener("keydown", (e) => { const d = $("#readkey"); if (e.key === "Escape" && d && d.open) { d.open = false; const s = $("summary", d); if (s) s.focus(); } });
      }
    }
  }
  function rerender() {
    renderChrome();
    if (state.render) state.render();
  }

  // ------------------------------------------------------------- data
  const KEYS = ["meta", "predictions", "performance", "news", "ledger", "health"];
  function coherentSnapshot(data) {
    if (!data || !data.meta || typeof data.meta.generated_at !== "string") return false;
    // Accept only canonical UTC ISO timestamps emitted by the snapshot pipeline.
    if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{3})?Z$/.test(data.meta.generated_at)) return false;
    const stamp = Date.parse(data.meta.generated_at);
    if (!Number.isFinite(stamp) || new Date(stamp).toISOString().replace(".000Z", "Z") !== data.meta.generated_at.replace(".000Z", "Z")) return false;
    if (stamp > Date.now() + 5 * 60 * 1000) return false;
    for (const key of ["predictions", "performance", "news", "ledger"]) {
      if (!data[key] || data[key].generated_at !== data.meta.generated_at) return false;
    }
    return !!data.health && data.health.status === "ok" &&
      data.health.last_run_utc === data.meta.generated_at;
  }
  function cacheSave() { try { localStorage.setItem("omega_cache_v1", JSON.stringify({ at: Date.now(), data: state.data })); } catch (e) { /* ignore */ } }
  function cacheLoad() { try { const raw = localStorage.getItem("omega_cache_v1"); if (raw) return JSON.parse(raw).data; } catch (e) { /* ignore */ } return null; }
  async function loadData(manual) {
    if (state.loading) return;
    state.loading = true;
    state.lastAttempt = Date.now();
    const rb = $("#refresh-btn"); if (rb) rb.classList.add("spin");
    const candidate = {};
    const failures = [];
    let successes = 0;
    const q = "?t=" + Date.now();
    await Promise.all(KEYS.map(async (k) => {
      try {
        const r = await fetch("data/" + k + ".json" + q, { cache: "no-store" });
        if (!r.ok) throw new Error(k + " " + r.status);
        candidate[k] = await r.json();
        successes += 1;
      } catch (err) {
        failures.push(k + ": " + (err && err.message ? err.message : "request failed"));
      }
    }));
    if (failures.length === 0 && coherentSnapshot(candidate)) {
      state.data = candidate;
      cacheSave();
    } else {
      if (failures.length === 0) failures.push("snapshot: generation timestamps or health status do not match");
      if (!coherentSnapshot(state.data)) {
        const cached = cacheLoad();
        if (coherentSnapshot(cached)) state.data = cached;
      }
    }
    state.offline = failures.length > 0;
    state.partial = failures.length > 0 && (successes > 0 || coherentSnapshot(state.data));
    state.dataErrors = failures;
    KEYS.forEach((k) => { state[k] = state.data[k]; });
    state.loading = false;
    if (rb) rb.classList.remove("spin");
    state.ready = true;
    state.lastLoad = Date.now();
    state.refreshMinutes = (state.data.meta && state.data.meta.refresh_minutes) || 30;
    state.nextRefresh = Date.now() + state.refreshMinutes * 60000;
    if (manual) {
      const stamp = state.data.meta ? " · " + state.data.meta.generated_at_eat : "";
      if (failures.length) {
        const details = failures.slice(0, 3).join(", ");
        toast(t(successes ? "refresh_partial" : "refresh_failed", { details: details }));
      } else toast(t("data_fresh") + stamp);
    }
    updateFreshness();
    updateCountdown();
    rerender();
  }

  // ------------------------------------------------------------- boot
  function boot(page, renderFn) {
    state.page = page;
    state.render = renderFn;
    initBackground();
    document.documentElement.lang = I.getLang();
    renderChrome();
    mountBall();
    setInterval(updateClock, 1000);
    bindTiltAll();
    loadData(false);
  }
  function bindTiltAll() {
    // re-apply tilt binding after each page render
    const obs = new MutationObserver(() => setTilt(document));
    obs.observe($("#main") || document.body, { childList: true, subtree: true });
  }

  window.OMEGA = {
    boot, loadData, rerender, state, $, $$, esc, pct, num, int, fair, asciiBar, pbar, stars, pickLabel, marketLabel,
    lname, flag, fmtEAT, fmtEATShort, fmtDateShort, fmtEAT, toast, todayEAT, setTilt, howto, freshness, qualityStatus, tickerText, renderFooter, renderHeader, bindChrome,
  };
})();
