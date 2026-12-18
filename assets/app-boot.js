/* Ω OMEGA - 2026 — performance, methodology, about, motion, film, events, boot. */
'use strict';
  /* ---------- performance ---------- */
  function chartSvg(p) {
    const daily = p.daily || [];
    if (!daily.length) return emptyBox(t('perfEmpty'));
    const W = 760, H = 280, L = 44, R = 16, T = 18, B = 38;
    const iw = W - L - R, ih = H - T - B;
    const x = i => L + (daily.length === 1 ? iw / 2 : (i / (daily.length - 1)) * iw);
    const y = v => T + (1 - clampW(v)) * ih;
    const grid = [0, .25, .5, .75, 1].map(v => `<line class="chart-grid" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="chart-axis" x="${L - 8}" y="${y(v) + 3}" text-anchor="end">${Math.round(v * 100)}%</text>`).join('');
    const bars = daily.map((d, i) => { const rate = d.rate == null ? 0 : d.rate; const top = y(rate); return `<rect class="chart-bar" x="${x(i) - 5}" y="${top}" width="10" height="${Math.max(0, y(0) - top)}" style="animation-delay:${(i * 35)}ms"/>`; }).join('');
    const pts = daily.map((d, i) => `${x(i).toFixed(1)},${y(d.cumulative == null ? 0 : d.cumulative).toFixed(1)}`).join(' ');
    const dots = daily.map((d, i) => `<circle class="chart-dot" cx="${x(i).toFixed(1)}" cy="${y(d.cumulative == null ? 0 : d.cumulative).toFixed(1)}" r="2.7" style="animation-delay:${(600 + i * 35)}ms"><title>${esc(d.date)} · ${d.hits}/${d.settled}</title></circle>`).join('');
    const labels = daily.map((d, i) => (i === 0 || i === daily.length - 1 || i === Math.floor((daily.length - 1) / 2)) ? `<text class="chart-axis" x="${x(i)}" y="${H - 14}" text-anchor="${i === 0 ? 'start' : (i === daily.length - 1 ? 'end' : 'middle')}">${esc(fmtDate(d.date, true))}</text>` : '').join('');
    return `<div class="chart-box"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(t('perfChartTitle'))}">${grid}${bars}<polyline class="chart-line" points="${pts}"/>${dots}${labels}</svg></div><div class="legend"><span><i></i>${esc(t('legendCumulative'))}</span><span><i class="bar"></i>${esc(t('legendDaily'))}</span><span>${esc(t('perfChartMeta'))}</span></div>`;
  }
  function renderPerformance() {
    const p = DATA.performance || {};
    const rate = p.topPickHitRate == null ? null : pct(p.topPickHitRate);
    const daily = p.daily || [];
    const byMarket = (p.byMarket || []);
    const cal = p.calibration || [];
    const recent = p.recent || [];
    return `<div class="page">
      <section class="page-hero">
        <div class="eyebrow"><span class="eyebrow-index">03</span> ${esc(t('perfEyebrow'))}</div>
        ${display([t('perfLine1'), t('perfLine2')], 1)}
        <p class="lede">${esc(t('perfIntro'))}</p>
      </section>
      <section class="perf-stats reveal">
        <div class="perf-stat"><strong data-count="${p.settled || 0}">0</strong><span>${esc(t('perfSettled'))}</span><small>${esc(t('perfSettledNote'))}</small></div>
        <div class="perf-stat"><strong>${rate == null ? '—' : rate + '<span style="font-size:.55em">%</span>'}</strong><span>${esc(t('perfRate'))}</span><small>${esc(t('perfRateNote'))}</small></div>
        <div class="perf-stat"><strong data-count="${p.hit || 0}">0</strong><span>${esc(t('perfHits'))}</span><small>${esc(t('perfHitsNote'))}</small></div>
        <div class="perf-stat"><strong data-count="${p.miss || 0}">0</strong><span>${esc(t('perfMisses'))}</span><small>${esc(t('perfMissesNote'))}</small></div>
      </section>
      <p class="disclaimer">${esc(t('perfSample'))} ${esc(t('perfToday', { h: DATA.today.hit ?? 0, m: DATA.today.miss ?? 0 }))}</p>
      <div class="perf-grid">
        <section class="panel reveal"><div class="panel-head"><h3>${esc(t('perfChartTitle'))}</h3><span>${esc(t('perfChartMeta'))}</span></div>${chartSvg(p)}</section>
        <section class="panel reveal reveal-d1"><div class="panel-head"><h3>${esc(t('perfCalTitle'))}</h3><span>${esc(t('perfCalMeta'))}</span></div>${cal.length ? `<div class="cal-list">${cal.map(c => `<div class="cal-row"><span>${esc(c.label)}<small>${esc(t('perfCalSettled', { n: c.settled }))}</small></span>${bar(c.rate)}<b>${pct(c.rate)}%</b></div>`).join('')}</div>` : emptyBox(t('perfEmpty'))}</section>
      </div>
      <section class="section reveal"><div class="section-head"><h2 class="section-title">${esc(t('perfMarketTitle'))}</h2><div class="section-meta">${esc(t('perfMarketMeta'))}</div></div>${byMarket.length ? `<div class="market-table"><div class="mtable-row head"><span>${esc(t('colMarket'))}</span><span class="num">${esc(t('colSettled'))}</span><span class="num">${esc(t('colHits'))}</span><span class="ascii-bar"></span><span class="rate">${esc(t('colRate'))}</span></div>${byMarket.map(r => `<div class="mtable-row"><b>${esc(marketLabel(r.market))}</b><span class="num">${r.settled}</span><span class="num">${r.hits}</span><span class="ascii-bar">${asciiBar(r.rate)}</span><span class="rate">${pct(r.rate)}%</span></div>`).join('')}</div>` : emptyBox(t('perfEmpty'))}</section>
      <section class="section reveal"><div class="section-head"><h2 class="section-title">${esc(t('perfRecentTitle'))}</h2><div class="section-meta">${esc(t('perfRecentMeta'))}</div></div>${recent.length ? `<div class="recent-list">${recent.map(r => `<div class="recent-row"><time>${fmtDateTime(r.kickoff).replace(',', '')}<small>EAT</small></time><div class="recent-teams"><b>${esc(r.home)} — ${esc(r.away)}</b><small>${esc(r.country)} / ${esc(r.competition)}</small></div><div class="recent-pick"><b>${esc(marketLabel(r.topPick.market))}</b>${pct(r.topPick.probability)}% · ${r.hit ? '✓' : '×'}</div><div class="recent-score">${r.score[0]}–${r.score[1]}</div><div class="recent-mark ${r.hit ? 'hit' : 'miss'}">${r.hit ? '✓' : '×'}</div></div>`).join('')}</div>` : emptyBox(t('perfEmpty'))}</section>
      <div class="notice" style="margin-top:26px">${esc(t('perfRawNote', { b: p.brier ?? 'N/A', l: p.logLoss ?? 'N/A', t: fmtUpdated(p.reconciledAt) }))} · <a href="./data/ledger.json" target="_blank" rel="noopener" style="border-bottom:1px solid var(--line-strong)">${esc(t('perfRaw'))}</a></div>
    </div>`;
  }

  /* ---------- methodology ---------- */
  function renderMethodology() {
    const c = DATA.calibration || {};
    const windows = (c.windows || []).join(' / ');
    const pipe = `<b>[ LIV Esource ]</b> ──▶ <b>[ ${DATA.historyMatches.toLocaleString(locale())} RESULTS ]</b> ──▶ <b>[ ${c.views || 12} VIEWS ]</b> ──▶ <b>[ POISSON GRID 0..10 ]</b> ──▶ <b>[ ${c.markets || 24} MARKETS ]</b> ──▶ <b>[ PUBLIC LEDGER ]</b> ──▶ <b>[ GITHUB PAGES ]</b>`;
    const steps = [
      ['01', 'methodStep1Title', 'methodStep1', {}],
      ['02', 'methodStep2Title', 'methodStep2', { n: DATA.historyMatches.toLocaleString(locale()), w: c.priorWeight ?? 5 }],
      ['03', 'methodStep3Title', 'methodStep3', { windows, hf: c.homeFactor ?? '—', af: c.awayFactor ?? '—' }],
      ['04', 'methodStep4Title', 'methodStep4', {}],
      ['05', 'methodStep5Title', 'methodStep5', { m: c.markets ?? 24, c: c.coreMarkets ?? 14 }],
      ['06', 'methodStep6Title', 'methodStep6', {}],
      ['07', 'methodStep7Title', 'methodStep7', {}],
      ['08', 'methodStep8Title', 'methodStep8', {}]
    ];
    return `<div class="page">
      <section class="page-hero">
        <div class="eyebrow"><span class="eyebrow-index">04</span> ${esc(t('methodEyebrow'))}</div>
        ${display([t('methodLine1'), t('methodLine2')], 1)}
        <p class="lede">${esc(t('methodIntro'))}</p>
      </section>
      <section class="pipeline reveal"><div class="eyebrow" style="margin-bottom:14px"><span class="eyebrow-index">Ω</span> ${esc(t('methodPipeline'))}</div><pre>${pipe}</pre></section>
      <section class="steps">${steps.map(([n, title, body, vars], i) => `<article class="step reveal${i % 2 ? ' reveal-d1' : ''}"><div class="step-num">${n}</div><div><h3>${esc(t(title))}</h3><p>${esc(t(body, vars))}</p></div></article>`).join('')}</section>
      <section class="section reveal"><div class="section-head"><h2 class="section-title">${esc(t('methodLimitsTitle'))}</h2><div class="section-meta">READ BEFORE USE<br>NOT BETTING ADVICE</div></div><div class="prose"><ul><li>${esc(t('methodLimits1'))}</li><li>${esc(t('methodLimits2'))}</li><li>${esc(t('methodLimits3'))}</li><li>${esc(t('perfSample'))}</li></ul></div></section>
      <section class="section reveal"><div class="section-head"><h2 class="section-title">${esc(t('methodSourcesTitle'))}</h2><div class="section-meta">OPEN SOURCES<br>FREE TO READ</div></div><div class="prose"><p>${esc(t('methodSources'))}</p><ul><li><a href="https://www.livescore.com" target="_blank" rel="noopener noreferrer">LiveScore public match feed ↗</a></li><li><a href="https://feeds.bbci.co.uk/sport/football/rss.xml" target="_blank" rel="noopener noreferrer">BBC Sport football RSS ↗</a></li><li><a href="https://www.skysports.com/rss/11095" target="_blank" rel="noopener noreferrer">Sky Sports football RSS ↗</a></li><li><a href="https://www.theguardian.com/football/rss" target="_blank" rel="noopener noreferrer">The Guardian football RSS ↗</a></li></ul></div></section>
      <div class="callout">${esc(t('footNote'))}</div>
    </div>`;
  }

  /* ---------- about ---------- */
  function renderAbout() {
    const ps = ['aboutP1', 'aboutP2', 'aboutP3', 'aboutP4', 'aboutP5', 'aboutP6'];
    const how = ['aboutHow1', 'aboutHow2', 'aboutHow3', 'aboutHow4'];
    return `<div class="page">
      <section class="page-hero">
        <div class="eyebrow"><span class="eyebrow-index">05</span> ${esc(t('aboutEyebrow'))}</div>
        ${display([t('aboutLine1'), t('aboutLine2')], 1)}
        <p class="lede">${esc(t('aboutIntro'))}</p>
      </section>
      <section class="about-top reveal">
        <div><div class="eyebrow"><span class="eyebrow-index">Ω</span> ${esc(t('aboutNameTitle'))}</div><div class="about-quote">${esc(t('aboutQuote'))}</div><div class="prose"><p>${esc(t('aboutWhat'))}</p><p>${esc(t('aboutName'))}</p></div><div class="about-links"><a class="btn" href="${HREF.predictions}" data-nav>${esc(t('aboutCtaCenter'))} <span class="arr">→</span></a><a class="btn btn-ghost" href="${HREF.methodology}" data-nav>${esc(t('aboutCtaMethod'))} <span class="arr">→</span></a></div></div>
        <div class="about-omega" aria-hidden="true">Ω</div>
      </section>
      <section class="section reveal"><div class="section-head"><h2 class="section-title">${esc(t('aboutPrinciplesTitle'))}</h2><div class="section-meta">Ω / 06</div></div><div class="principles">${ps.map((k, i) => `<article class="principle"><b>${String(i + 1).padStart(2, '0')}</b><p>${esc(t(k))}</p></article>`).join('')}</div></section>
      <section class="section reveal"><div class="section-head"><h2 class="section-title">${esc(t('aboutHowTitle'))}</h2><div class="section-meta">EAT / UTC+3<br>EN / FR</div></div><div class="howto">${how.map((k, i) => `<article class="step"><div class="step-num">${String(i + 1).padStart(2, '0')}</div><div><p>${esc(t(k))}</p></div></article>`).join('')}</div></section>
      <section class="section reveal"><div class="section-head"><h2 class="section-title">${esc(t('aboutNotTitle'))}</h2><div class="section-meta">Ω OMEGA - 2026</div></div><div class="prose"><p>${esc(t('aboutNot'))}</p></div></section>
      <div class="callout">${esc(t('footNote'))}</div>
    </div>`;
  }

  /* ---------- render / motion ---------- */
  function renderPage() {
    if (!DATA) return;
    const html = ({ home: renderHome, predictions: renderPredictions, performance: renderPerformance, methodology: renderMethodology, about: renderAbout }[PAGE] || renderHome)();
    app.innerHTML = html;
    observe(app);
    animateCounts(app);
  }
  function observe(root) {
    $$('.reveal:not(.in)', root).forEach(el => { if (reduce) el.classList.add('in'); else io.observe(el); });
  }
  const io = 'IntersectionObserver' in window ? new IntersectionObserver(entries => { entries.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }); }, { threshold: .07, rootMargin: '0px 0px -40px 0px' }) : null;
  function animateCounts(root) {
    $$('[data-count]', root).forEach(el => {
      if (el.dataset.done) return; el.dataset.done = '1';
      const target = Number(el.dataset.count) || 0;
      if (reduce || target === 0) { el.textContent = target.toLocaleString(locale()); return; }
      const start = performance.now(), dur = 900;
      const step = now => { const k = Math.min(1, (now - start) / dur); const eased = 1 - Math.pow(1 - k, 3); el.textContent = Math.round(target * eased).toLocaleString(locale()); if (k < 1) requestAnimationFrame(step); };
      requestAnimationFrame(step);
    });
  }
  function renderLoading() {
    renderChrome(); updateFootStatus();
    if (!app.innerHTML.includes('Ω')) app.innerHTML = `<div class="boot"><div class="boot-omega">Ω</div><div class="boot-line"><span></span></div><p>${esc(t('footerStatusLoading'))}</p></div>`;
  }
  function renderError() {
    renderChrome(); updateFootStatus();
    app.innerHTML = `<div class="page"><section class="page-hero"><div class="eyebrow"><span class="eyebrow-index">Ω</span> ERROR</div>${display([t('errorTitle')])}<p class="lede">${esc(t('errorBody'))}</p><div class="hero-actions"><button class="btn" id="retry">${esc(t('retry'))} <span class="arr">↻</span></button></div></section><div class="empty"><span class="empty-omega">Ω</span>OMEGA / 2026</div></div>`;
    $('#retry')?.addEventListener('click', async () => { app.innerHTML = `<div class="boot"><div class="boot-omega">Ω</div><div class="boot-line"><span></span></div><p>${esc(t('footerStatusLoading'))}</p></div>`; DATA = null; await load(); if (DATA) renderPage(); else renderError(); updateFootStatus(); });
  }

  /* ---------- ASCII film ---------- */
  function initFilm() {
    const c = $('#ascii-film'); if (!c) return;
    const ctx = c.getContext('2d'); if (!ctx) return;
    const chars = '01Ω∆∑∏√∞∫≈≠±×÷ABCDEFGHIJKLMNOPQRSTUVWXYZ';
    let W = 0, H = 0, glyphs = [], lastFrame = 0, lastT = 0;
    const build = () => {
      glyphs = [];
      const cellW = W < 640 ? 54 : 76, cellH = W < 640 ? 62 : 70;
      const cols = Math.ceil(W / cellW), rows = Math.ceil(H / cellH);
      for (let y = 0; y < rows; y++) for (let x = 0; x < cols; x++) {
        if (Math.random() > (W < 640 ? .30 : .38)) continue;
        glyphs.push({
          x: x * cellW + (Math.random() - .5) * cellW * .8, y: y * cellH + (Math.random() - .5) * cellH * .8,
          ch: chars[Math.floor(Math.random() * chars.length)], size: 30 + Math.random() * 44,
          speed: 3 + Math.random() * 9, drift: 2 + Math.random() * 7, phase: Math.random() * Math.PI * 2,
          alpha: .04 + Math.random() * .11
        });
      }
    };
    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5); W = window.innerWidth; H = window.innerHeight;
      c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); c.style.width = W + 'px'; c.style.height = H + 'px';
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); build();
    };
    const draw = (tm) => {
      ctx.clearRect(0, 0, W, H); ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      const dt = lastT ? Math.min(0.06, (tm - lastT) / 1000) : 0; lastT = tm;
      for (const g of glyphs) {
        if (!reduce && !document.hidden) { g.y -= g.speed * dt; g.x += Math.sin(tm * 0.00007 + g.phase) * g.drift * dt; if (g.y < -70) { g.y = H + 70; g.x = Math.random() * W; g.ch = chars[Math.floor(Math.random() * chars.length)]; } if (g.x < -60) g.x = W + 60; if (g.x > W + 60) g.x = -60; }
        const pulse = .62 + .38 * Math.sin(tm * 0.00032 + g.phase);
        ctx.font = `${g.size}px "VT323", ui-monospace, monospace`;
        ctx.fillStyle = `rgba(242,242,238,${(g.alpha * pulse).toFixed(3)})`;
        ctx.fillText(g.ch, g.x, g.y);
      }
    };
    const loop = tm => { if (tm - lastFrame > 68) { draw(tm); lastFrame = tm; } requestAnimationFrame(loop); };
    resize(); window.addEventListener('resize', () => { clearTimeout(initFilm._t); initFilm._t = setTimeout(resize, 150); });
    if (reduce) { draw(0); } else { requestAnimationFrame(loop); }
  }

  /* ---------- events ---------- */
  document.addEventListener('click', e => {
    const nav = e.target.closest('a[data-nav]');
    if (nav) {
      const href = nav.getAttribute('href');
      if (href && !nav.target && !e.metaKey && !e.ctrlKey && !e.shiftKey) {
        e.preventDefault();
        document.body.classList.add('page-out');
        setTimeout(() => { window.location.href = href; }, reduce ? 0 : 220);
      }
      return;
    }
    const acc = e.target.closest('[data-acc]');
    if (acc) {
      const fold = $('#acc-' + acc.dataset.acc); if (!fold) return;
      const open = fold.classList.toggle('open'); acc.setAttribute('aria-expanded', String(open));
      if (acc.dataset.acc === 'pred-live') state.liveOpen = open;
      if (acc.dataset.acc === 'pred-news') state.newsOpen = open;
      return;
    }
    const mt = e.target.closest('[data-market-toggle]');
    if (mt) {
      const card = mt.closest('.match-card'), panel = $('.market-panel', card); if (!panel) return;
      const open = panel.classList.toggle('open'); mt.setAttribute('aria-expanded', String(open));
      return;
    }
    const step = e.target.closest('[data-date-step]');
    if (step) {
      const idx = DATA.days.findIndex(d => d.date === state.date);
      const next = DATA.days[Math.max(0, Math.min(DATA.days.length - 1, (idx < 0 ? 0 : idx) + Number(step.dataset.dateStep)))];
      if (next) { setDate(next.date); }
      return;
    }
    if (e.target.closest('[data-date-today]')) { setDate(DATA.today.date); return; }
    const day = e.target.closest('[data-day]');
    if (day) { setDate(day.dataset.day); return; }
    const choice = e.target.closest('[data-choice]');
    if (choice) {
      const k = choice.dataset.choice;
      if (k === 'safe') state.safeOnly = !state.safeOnly;
      if (k === 'live') state.liveOpen = !state.liveOpen;
      if (k === 'news') state.newsOpen = !state.newsOpen;
      state.limit = 12; renderPage();
      return;
    }
    const entry = e.target.closest('[data-today-entry]');
    if (entry) {
      state.date = DATA.today.date; state.competition = entry.dataset.comp || ''; state.safeOnly = false; state.limit = 12; renderPage();
      setTimeout(() => { $('#board-wrap')?.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' }); }, 40);
      return;
    }
    if (e.target.closest('[data-more]')) { state.limit += 12; refreshBoard(); return; }
    if (e.target.closest('.show-top')) { e.preventDefault(); window.scrollTo({ top: 0, behavior: reduce ? 'auto' : 'smooth' }); }
  });
  document.addEventListener('change', e => {
    if (e.target.id === 'day') { setDate(e.target.value); return; }
    if (e.target.id === 'league') { state.competition = e.target.value; state.limit = 12; refreshBoard(); }
  });

  /* ---------- boot ---------- */
  async function load() {
    try {
      const r = await fetch('./data/index.json?ts=' + Date.now(), { cache: 'no-store' });
      if (!r.ok) throw new Error('HTTP ' + r.status);
      DATA = await r.json();
      if (!Array.isArray(DATA.days) || !DATA.today) throw new Error('Invalid data');
      if (!dayData(state.date)) state.date = DATA.today.date;
      return true;
    } catch (err) { console.warn('OMEGA data load failed', err); DATA = null; return false; }
  }
  function init() {
    const legacy = { '#/home': 'index.html', '#/predictions': 'prediction-center.html', '#/performance': 'performance.html', '#/methodology': 'methodology.html', '#/about': 'about.html' };
    if (legacy[location.hash] && PAGES.includes(PAGE) && PAGE === 'home') { location.replace(legacy[location.hash]); return; }
    renderChrome(); clockTick(); setInterval(clockTick, 1000); initFilm();
    load().then(ok => { updateFootStatus(); if (ok) renderPage(); else renderError(); });
    // Keep an open board fresh without a full reload, every 5 minutes.
    setInterval(async () => { if (document.hidden || !DATA) return; const old = DATA.updatedAt; await load(); if (DATA && DATA.updatedAt !== old) { updateFootStatus(); if (PAGE === 'home' || PAGE === 'predictions' || PAGE === 'performance') renderPage(); } }, 300000);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) clockTick(); });
  }
  init();
