/* Ω OMEGA - 2026 — pages (chrome, home, prediction centre). */
'use strict';
  /* ---------- chrome ---------- */
  function renderChrome() {
    const header = $('#site-header');
    const footer = $('#site-footer');
    if (header) {
      header.innerHTML = `<header class="topbar">
        <a class="brand" href="${HREF.home}" data-nav aria-label="OMEGA home"><span class="brand-omega">Ω</span><span class="brand-text">OMEGA<small>${esc(t('brandSub'))}</small></span></a>
        <nav id="nav" class="nav" aria-label="Main navigation">
          ${PAGES.map(p => `<a href="${HREF[p]}" data-nav data-route="${p}" class="${p === PAGE ? 'active' : ''}">${esc(t('nav' + p[0].toUpperCase() + p.slice(1)))}</a>`).join('')}
        </nav>
        <div class="tools">
          <button id="lang" class="tool-btn" aria-label="${esc(t('langToggle'))}">${lang === 'en' ? 'EN <i>/</i> FR' : 'FR <i>/</i> EN'}</button>
          <span class="clock" id="clock">--:--:-- EAT</span>
          <button id="menu" class="menu-btn" aria-label="${esc(t('openMenu'))}" aria-expanded="false"><span></span><span></span></button>
        </div>
      </header>`;
      $('#lang')?.addEventListener('click', () => { lang = lang === 'en' ? 'fr' : 'en'; localStorage.setItem('omega-lang', lang); renderChrome(); renderPage(); updateFootStatus(); });
      $('#menu')?.addEventListener('click', () => {
        const nav = $('#nav'), btn = $('#menu'); const open = nav.classList.toggle('open'); btn.classList.toggle('open', open); btn.setAttribute('aria-expanded', String(open)); btn.setAttribute('aria-label', t(open ? 'closeMenu' : 'openMenu'));
      });
      $('#nav')?.addEventListener('click', e => { if (e.target.closest('a')) { $('#nav')?.classList.remove('open'); $('#menu')?.classList.remove('open'); } });
    }
    if (footer) {
      const m = t('marquee');
      const repeated = Array.from({ length: 4 }, () => m.map(x => `<span>${esc(x)}</span>`).join('')).join('');
      footer.innerHTML = `<footer class="site-footer">
        <div class="footer-marquee" aria-hidden="true"><div class="marquee-track">${repeated}</div></div>
        <div class="footer-main">
          <div><div class="footer-brand">Ω OMEGA - 2026.</div><p>${esc(t('footerTagline'))}</p></div>
          <div class="footer-col"><h4>${esc(t('footerColNavigate'))}</h4>${PAGES.map(p => `<a href="${HREF[p]}" data-nav>${esc(t('nav' + p[0].toUpperCase() + p.slice(1)))}</a>`).join('')}</div>
          <div class="footer-col"><h4>${esc(t('footerColSystem'))}</h4><div class="footer-status"><span class="dot"></span><span id="foot-status">${esc(t('footerStatusLoading'))}</span></div><div class="footer-status" style="margin-top:10px">${esc(t('footerSource'))}<br>${esc(t('footerFree'))}<br>${esc(t('footerAuto'))}</div></div>
        </div>
        <div class="footer-base"><span>${esc(t('footerRights'))}</span><span>${esc(t('footerTime'))}</span><span>${esc(t('footerRuntime'))}</span></div>
      </footer>`;
    }
    document.documentElement.lang = lang;
    const meta = META[PAGE] || META.home;
    document.title = meta.title[lang] || meta.title.en;
    const desc = $('meta[name="description"]'); if (desc) desc.setAttribute('content', meta.desc[lang] || meta.desc.en);
  }
  function updateFootStatus() {
    const el = $('#foot-status'); if (!el) return;
    if (DATA) el.textContent = `${t('footerStatusReady')} · ${fmtUpdated(DATA.updatedAt)} EAT`;
    else if (DATA === null) el.textContent = t('footerStatusError');
  }
  function clockTick() { const el = $('#clock'); if (el) el.textContent = new Intl.DateTimeFormat('en-GB', { timeZone: EAT, hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false }).format(new Date()) + ' EAT'; }

  /* ---------- shared pieces ---------- */
  function display(lines, outline = -1) {
    return `<h1 class="display">${lines.map((line, li) => `<span class="line">${line.split(' ').map((w, wi) => `<span${li === outline ? ' class="outline"' : ''} style="animation-delay:${(li * 0.09 + wi * 0.07).toFixed(2)}s">${esc(w)}</span>`).join(' ')}</span>`).join('')}</h1>`;
  }
  function ticker(items) {
    const content = items.map(x => `<span>${x}</span>`).join('');
    return `<div class="ticker" aria-hidden="true"><div class="ticker-track">${content}${content}</div></div>`;
  }
  function emptyBox(msg) { return `<div class="empty"><span class="empty-omega">Ω</span>${esc(msg)}</div>`; }
  function accordion(id, num, title, count, inner, open = false) {
    return `<div class="acc-section">
      <button class="toggle-row" data-acc="${id}" aria-expanded="${open ? 'true' : 'false'}"><span class="toggle-left"><span class="toggle-num">${esc(num)}</span><span class="toggle-title">${esc(title)}</span></span><span class="toggle-right"><span class="toggle-count">${esc(count)}</span><span class="plus">+</span></span></button>
      <div class="fold${open ? ' open' : ''}" id="acc-${id}"><div class="fold-inner"><div class="fold-pad">${inner}</div></div></div>
    </div>`;
  }
  function newsHtml(items) {
    if (!items?.length) return emptyBox(t('noNews'));
    return `<div class="news-list">${items.map((n, i) => `<a class="news-item" href="${safeUrl(n.url)}" target="_blank" rel="noopener noreferrer"><span class="news-idx">${String(i + 1).padStart(2, '0')}</span><b>${esc(n.title)}</b><small>${esc(n.source || 'SOURCE')}</small></a>`).join('')}</div>`;
  }
  function pickRows(list, limit) {
    return `<div class="pick-list">${list.slice(0, limit).map((m, i) => {
      const p = topPick(m);
      return `<div class="pick-row">
        <span class="pick-rank">${String(i + 1).padStart(2, '0')}</span>
        <span class="pick-when"><b>${fmtTime(m.ts)}</b>${esc(t('kickoff'))}</span>
        <span class="pick-teams"><b>${esc(m.home)} — ${esc(m.away)}</b><small>${esc(m.country)} / ${esc(m.competition)}</small></span>
        <span class="pick-market">${esc(marketLabel(p.market))}</span>
        ${bar(p.probability)}
        <span class="pick-conf">${pct(p.probability)}%</span>
      </div>`;
    }).join('')}</div>`;
  }
  function marketGroupsHtml(markets) {
    return MARKET_GROUPS.map(g => {
      const cells = g.keys.filter(k => markets[k] != null).map(k => `<div class="market-cell"><span>${esc(marketLabel(k))}</span><b>${pct(markets[k])}%</b>${bar(markets[k])}</div>`).join('');
      return cells ? `<div class="market-group"><h4>${esc(t(g.label))}</h4>${cells}</div>` : '';
    }).join('');
  }
  function matchCard(m) {
    const p = topPick(m);
    const mk = m.markets || {};
    const full = coverageKey(m) === 'full';
    const xg = m.expectedGoals || [];
    const nMarkets = Object.keys(mk).length;
    const legacy = nMarkets > 0 && nMarkets < 20;
    const resultClass = m.topHit === true ? 'result-hit' : (m.topHit === false ? 'result-miss' : '');
    const resultText = m.topHit === true ? t('resultHit') : (m.topHit === false ? t('resultMiss') : '');
    const score = Array.isArray(m.actualScore) ? `<div class="mc-score">${m.actualScore[0]}–${m.actualScore[1]}<small>${esc(t('ft'))}</small></div>` : `<div class="mc-vs">VS</div>`;
    const winRates = m.markets ? `<div class="mc-xg"><span>${esc(t('expectedGoals'))}</span><b class="xg-val">${xg[0] != null ? Number(xg[0]).toFixed(2) : '—'}</b><span>:</span><b class="xg-val">${xg[1] != null ? Number(xg[1]).toFixed(2) : '—'}</b><span>· ${esc(t('homeWinRate'))} <b>${pct(mk.home)}%</b> · ${esc(t('awayWinRate'))} <b>${pct(mk.away)}%</b></span></div>` : '';
    return `<article class="match-card" data-id="${esc(m.id)}">
      <div class="mc-top">
        <span class="mc-time">${fmtTime(m.ts)}<small>${esc(t('kickoff'))}</small></span>
        <span class="mc-meta"><span>${esc(m.country)}</span><i>/</i><span>${esc(m.competition)}</span></span>
        <span class="mc-id">${esc(t('fixtureId'))} Ω-${esc(m.id)}</span>
      </div>
      <div class="mc-body">
        <div class="mc-teams">
          <div class="mc-team home"><b>${esc(m.home)}</b><small>${esc(t('homeWinRate'))} ${pct(mk.home)}%</small></div>
          ${score}
          <div class="mc-team away"><b>${esc(m.away)}</b><small>${esc(t('awayWinRate'))} ${pct(mk.away)}%</small></div>
        </div>
        <div class="mc-pick-row">
          <div class="mc-pick-label"><small>${esc(t('topPick'))} · ${esc(t('modelProb'))}</small><b>${p ? esc(marketLabel(p.market)) : esc(t('noTopPick'))}</b></div>
          ${bar(p ? p.probability : 0)}
          <div class="mc-conf">${p ? pct(p.probability) + '%' : '—'}</div>
        </div>
        ${winRates}
        <div class="mc-foot">
          <span class="badge ${full ? 'full' : 'baseline'}">${esc(t(full ? 'covFull' : 'covBase'))}</span>
          ${resultText ? `<span class="badge ${resultClass}">${esc(resultText)}</span>` : ''}
          <button class="market-toggle" data-market-toggle aria-expanded="false">${esc(t('allMarkets'))} <span class="plus">+</span></button>
        </div>
      </div>
      <div class="market-panel"><div class="market-inner"><div class="market-pad">
        <div class="market-groups">${marketGroupsHtml(mk)}</div>
        ${m.correctScores?.length ? `<div class="cs-line"><span>${esc(t('topScores'))}</span>${m.correctScores.map(c => `<span class="cs-chip">${esc(c.score)}<small>${pct(c.probability)}%</small></span>`).join('')}</div>` : ''}
        ${legacy ? `<div class="cs-line">${esc(t('earlySchema', { n: nMarkets }))}</div>` : ''}
      </div></div></div>
    </article>`;
  }

  /* ---------- home ---------- */
  function renderHome() {
    const today = DATA.today || {};
    const day = dayData(today.date || todayEAT());
    const allSafe = safeList(day);
    const homeSafe = allSafe.slice(0, 8);
    const stats = [
      ['statMatches', today.predictions ?? 0, 'statMatchesNote'],
      ['statFixtures', today.fixtures ?? 0, 'statFixturesNote'],
      ['statHit', today.hit ?? 0, 'statHitNote'],
      ['statMiss', today.miss ?? 0, 'statMissNote']
    ];
    const mrq = [`<b>${DATA.historyMatches.toLocaleString(locale())}</b> MATCHES READ`, `${esc(today.fixtures ?? 0)} FIXTURES TODAY`, `<b>${esc(today.predictions ?? 0)}</b> FORECASTS TODAY`, 'EAT UTC+3', 'NO BACKFILL', 'NO SIMULATION'];
    return `<div class="page home-page">
      <section class="home-hero">
        <div class="eyebrow"><span class="eyebrow-index">Ω</span> ${esc(t('homeEyebrow'))}</div>
        ${display([t('homeLine1'), t('homeLine2')], 1)}
        <p class="lede">${esc(t('homeIntro'))}</p>
        <div class="hero-actions"><a class="btn" href="${HREF.predictions}" data-nav>${esc(t('homeCta'))} <span class="arr">→</span></a><span class="hero-note">${esc(t('homeHeroNote'))}</span></div>
        <a class="scroll-cue" href="#today" aria-label="${esc(t('scroll'))}">${esc(t('scroll'))}</a>
      </section>
      ${ticker(mrq)}
      <section class="section" id="today">
        <div class="section-head reveal"><div><div class="eyebrow"><span class="eyebrow-index">01</span> ${esc(t('todayEyebrow'))}</div><h2 class="section-title" style="margin-top:14px">${esc(t('todayTitle'))}</h2></div><div class="section-meta">${esc(fmtLongDate(today.date || todayEAT()))}<br>${esc(t('todayMeta'))} · ${esc(fmtUpdated(DATA.updatedAt))} EAT</div></div>
        <div class="stats reveal">${stats.map(([label, val, note]) => `<div class="stat"><strong data-count="${Number(val) || 0}">0</strong><span>${esc(t(label))}</span><small>${esc(t(note))}</small></div>`).join('')}</div>
      </section>
      <section class="section reveal">
        <div class="eyebrow"><span class="eyebrow-index">02</span> ${esc(t('safestNote'))}</div>
        ${accordion('safe', '02', t('safestTitle'), `${allSafe.length} / 08`, allSafe.length ? `${pickRows(homeSafe, 8)}<div style="margin-top:16px"><a class="btn btn-small btn-ghost" href="${HREF.predictions}" data-nav>${esc(t('safestMore', { n: allSafe.length }))} <span class="arr">→</span></a></div>` : emptyBox(t('noPicks')))}
      </section>
      <section class="section reveal">
        <div class="eyebrow"><span class="eyebrow-index">03</span> ${esc(t('newsNote'))}</div>
        ${accordion('news', '03', t('newsTitle'), `${DATA.news?.length || 0} / ${String(DATA.news?.length || 0).padStart(2, '0')}`, newsHtml(DATA.news))}
      </section>
      <section class="brand-end reveal">
        <div class="eyebrow"><span class="eyebrow-index">Ω</span> ${esc(t('brandEndNote'))}</div>
        <div class="brand-big" style="margin-top:18px">Ω OMEGA - <span>2026.</span></div>
        <div class="brand-sub"><span>${esc(t('brandSubline'))}</span><a href="#top" class="show-top">${esc(t('backTop'))} ↑</a></div>
      </section>
      <p class="disclaimer">${esc(t('footNote'))}</p>
    </div>`;
  }

  /* ---------- prediction centre ---------- */
  function predDayMatches() {
    const d = dayData(state.date);
    let ms = d?.matches || [];
    if (state.competition) ms = ms.filter(m => m.competition === state.competition);
    if (state.safeOnly) ms = ms.filter(m => coverageKey(m) === 'full' && topPick(m));
    if (state.safeOnly) ms = [...ms].sort((a, b) => topPick(b).probability - topPick(a).probability);
    else ms = [...ms].sort((a, b) => String(a.ts).localeCompare(String(b.ts)));
    return { d, all: d?.matches || [], ms };
  }
  function dayStripHtml() {
    const today = DATA.today.date;
    const idx = DATA.days.findIndex(d => d.date === today);
    const start = Math.max(0, Math.min(DATA.days.length - 7, (idx < 0 ? 0 : idx) - 2));
    return DATA.days.slice(start, start + 7).map(d => `<button class="day-chip${d.date === state.date ? ' on' : ''}" data-day="${d.date}"><small>${esc(new Intl.DateTimeFormat(locale(), { timeZone: EAT, weekday: 'short' }).format(new Date(d.date + 'T12:00:00+03:00')))}</small><b>${esc(d.date.slice(8, 10))} ${esc(new Intl.DateTimeFormat(locale(), { timeZone: EAT, month: 'short' }).format(new Date(d.date + 'T12:00:00+03:00')))}</b><em>${d.predictions} ${esc(lang === 'fr' ? 'préd.' : 'pred.')} · ${d.fixtures} ${esc(lang === 'fr' ? 'renc.' : 'fix.')}</em></button>`).join('');
  }
  function todayStripHtml() {
    const day = dayData(DATA.today.date);
    const ms = (day?.matches || []).slice(0, 18);
    if (!ms.length) return `<div class="today-strip"><div class="today-strip-head"><b>${esc(t('todayStripTitle'))}</b><span>${esc(t('todayStripMeta'))}</span></div><div class="notice">${esc(t('todayStripEmpty'))}</div></div>`;
    return `<div class="today-strip"><div class="today-strip-head"><b>${esc(t('todayStripTitle'))}</b><span>${esc(t('todayStripMeta'))}</span></div><div class="today-scroll">${ms.map(m => `<button class="today-entry" data-today-entry data-comp="${esc(m.competition)}" data-id="${esc(m.id)}"><time>${fmtTime(m.ts)}</time><span>${esc(m.home)} — ${esc(m.away)}<small>${esc(m.competition)}</small></span></button>`).join('')}</div></div>`;
  }
  function boardHtml() {
    const { d, all, ms } = predDayMatches();
    const shown = ms.slice(0, state.limit);
    const comps = [...new Set(all.map(m => m.competition))].sort((a, b) => a.localeCompare(b));
    const full = all.filter(m => coverageKey(m) === 'full').length;
    const base = all.length - full;
    if (!d) return `<div class="board-head"><h2 class="board-title">${esc(t('boardTitle'))}</h2><div class="board-counts">${esc(fmtLongDate(state.date))}</div></div><div class="board">${emptyBox(t('noDay', { start: fmtDate(DATA.archiveStart) }))}</div>`;
    if (!ms.length) return `<div class="board-head"><h2 class="board-title">${esc(t('boardTitle'))}</h2><div class="board-counts"><span>${esc(t('boardMeta', { pred: 0, full: 0, base: 0, fix: d.fixtures }))}</span></div></div><div class="board">${emptyBox(t('noFiltered', { date: fmtLongDate(state.date) }))}</div>`;
    return `<div class="board-head"><div><div class="eyebrow"><span class="eyebrow-index">Ω</span> ${esc(fmtLongDate(state.date))}</div><h2 class="board-title" style="margin-top:8px">${esc(t('boardTitle'))}</h2></div><div class="board-counts"><span>${esc(t('boardMeta', { pred: all.length, full, base, fix: d.fixtures }))}</span><span>${state.safeOnly ? esc(t('safeChip')) : esc(state.competition || t('allCompetitions'))}</span></div></div>
      <div class="board">${shown.map(matchCard).join('')}</div>
      <div class="board-more">${ms.length > state.limit ? `<button class="btn btn-small btn-ghost" data-more>${esc(t('loadMore'))} <span class="arr">↓</span></button>` : `<span class="section-meta">${esc(t('showing', { a: shown.length, b: ms.length }))}</span>`}</div>`;
  }
  function renderPredictions() {
    const { d, all } = predDayMatches();
    const comps = [...new Set((d?.matches || []).map(m => m.competition))].sort((a, b) => a.localeCompare(b));
    const live = d?.live || [];
    const liveInner = live.length ? `<div class="live-grid">${live.map(x => `<div class="live-card"><small>${esc(x.country)} / ${esc(x.competition)} · ${fmtTime(x.ts)} EAT</small><b>${esc(x.home)} — ${esc(x.away)}</b><em>${esc(t('liveNote'))}</em></div>`).join('')}</div>` : emptyBox(t('noLive'));
    return `<div class="page">
      <section class="page-hero">
        <div class="eyebrow"><span class="eyebrow-index">02</span> ${esc(t('predEyebrow'))}</div>
        ${display([t('predLine1'), t('predLine2')], 1)}
        <p class="lede">${esc(t('predIntro'))}</p>
      </section>
      <section class="controls reveal" aria-label="Board controls">
        <div class="control"><label for="day">${esc(t('ctlCalendar'))}</label><div class="date-wrap"><button class="date-btn" data-date-step="-1" aria-label="${esc(t('prevDay'))}">‹</button><input id="day" type="date" value="${esc(state.date)}" min="${esc(DATA.archiveStart)}" max="${esc(DATA.days[DATA.days.length - 1].date)}"><button class="date-btn" data-date-step="1" aria-label="${esc(t('nextDay'))}">›</button><button class="date-btn" data-date-today title="${esc(t('today'))}" style="width:auto;padding:0 9px;font:500 9px var(--mono);letter-spacing:.08em">${esc(t('today'))}</button></div></div>
        <div class="control"><label for="league">${esc(t('ctlLeague'))}</label><select id="league"><option value="">${esc(t('allCompetitions'))}</option>${comps.map(c => `<option value="${esc(c)}"${state.competition === c ? ' selected' : ''}>${esc(c)}</option>`).join('')}</select></div>
        <div class="control"><div class="ctl-label">${esc(t('ctlSafe'))}</div><div class="choice-row"><button class="choice${state.safeOnly ? ' on' : ''}" data-choice="safe" aria-pressed="${state.safeOnly}">${esc(t('safeChip'))}</button><button class="choice${state.liveOpen ? ' on' : ''}" data-choice="live" aria-pressed="${state.liveOpen}">${esc(t('liveChip'))}</button><button class="choice${state.newsOpen ? ' on' : ''}" data-choice="news" aria-pressed="${state.newsOpen}">${esc(t('newsChip'))}</button></div></div>
      </section>
      <div class="day-strip reveal">${dayStripHtml()}</div>
      ${todayStripHtml()}
      <div id="board-wrap">${boardHtml()}</div>
      ${accordion('pred-live', 'Ω', t('liveTitle'), t('liveCount', { n: live.length }), liveInner, state.liveOpen)}
      ${accordion('pred-news', 'Ω', t('feedTitle'), t('feedCount', { n: DATA.news?.length || 0 }), newsHtml(DATA.news), state.newsOpen)}
      <p class="disclaimer">${esc(t('footNote'))}</p>
    </div>`;
  }
  function refreshBoard() { const w = $('#board-wrap'); if (w) { w.innerHTML = boardHtml(); observe(w); } }
  function setDate(date) {
    if (!date) return;
    state.date = date; state.competition = ''; state.limit = 12;
    renderPage();
  }
