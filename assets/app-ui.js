/* Ω OMEGA - 2026 — pages part A: chrome, shared pieces, 3D ASCII scenes. */
'use strict';
function renderChrome() {
  const header = $('#site-header');
  const footer = $('#site-footer');
  if (header) {
    header.innerHTML = `<header class="topbar">
      <a class="brand" href="${HREF.home}" data-nav aria-label="OMEGA home"><span class="brand-mark">Ω</span><span class="brand-text"><b>OMEGA</b><small>${esc(t('brandSub'))}</small></span></a>
      <nav id="nav" class="nav" aria-label="Main navigation">
        ${PAGES.map((p, i) => `<a href="${HREF[p]}" data-nav data-route="${p}" class="${p === PAGE ? 'active' : ''}"><i>0${i + 1}</i>${esc(t('nav' + p[0].toUpperCase() + p.slice(1)))}</a>`).join('')}
      </nav>
      <div class="tools">
        <button id="lang" class="tool-btn" aria-label="${esc(t('langLabel'))}">${lang === 'en' ? 'EN <i>/</i> FR' : 'FR <i>/</i> EN'}</button>
        <span class="clock" id="clock">--:--:-- EAT</span>
        <button id="menu" class="menu-btn" aria-label="${esc(t('openMenu'))}" aria-expanded="false"><span></span><span></span></button>
      </div>
    </header>`;
    $('#lang')?.addEventListener('click', () => { lang = lang === 'en' ? 'fr' : 'en'; localStorage.setItem('omega-lang', lang); renderChrome(); if (DATA) renderPage(); updateFootStatus(); });
    $('#menu')?.addEventListener('click', () => {
      const nav = $('#nav'), btn = $('#menu'); const open = nav.classList.toggle('open'); btn.classList.toggle('open', open); btn.setAttribute('aria-expanded', String(open)); btn.setAttribute('aria-label', t(open ? 'closeMenu' : 'openMenu'));
    });
    $('#nav')?.addEventListener('click', e => { if (e.target.closest('a')) { $('#nav')?.classList.remove('open'); $('#menu')?.classList.remove('open'); $('#menu')?.setAttribute('aria-expanded', 'false'); } });
  }
  if (footer) {
    const m = t('footMarquee');
    const repeated = Array.from({ length: 4 }, () => m.map(x => `<span>${esc(x)}</span>`).join('')).join('');
    footer.innerHTML = `<footer class="site-footer">
      <div class="footer-marquee" aria-hidden="true"><div class="marquee-track">${repeated}</div></div>
      <div class="footnote">
        <div class="footnote-brand">
          <div class="fn-label">Ω OMEGA - 2026 / ${esc(t('brandSub'))}</div>
          <div class="fn-omega"><span class="o">Ω</span><span>OMEGA</span></div>
          <div class="fn-line">${esc(t('footProb'))}</div>
          <div class="fn-line"><b>${esc(t('footSim'))}</b></div>
        </div>
        <div class="footnote-right">
          <div class="fn-ready"><span class="pixel-dot"></span><span id="foot-ready">${esc(t('footerStatusLoading'))}</span></div>
          <div class="always-row">
            <div class="always-left">
              <button id="always-switch" class="switch" role="switch" aria-checked="${state.alwaysOn}" aria-label="${esc(t('footAlways'))}"></button>
              <div><b>${esc(t('footAlways'))}</b><small id="always-sub">${esc(t(state.alwaysOn ? 'footAlwaysSub' : 'footPausedSub'))}</small></div>
            </div>
            <div class="count-wrap"><span id="countdown-label">${esc(t(state.alwaysOn ? 'footNext' : 'footPaused'))}</span><b id="countdown">--:--</b></div>
          </div>
          <div class="refresh-track" id="refresh-bar" aria-hidden="true"><i></i></div>
          <small class="fn-note">${esc(t('footAlwaysSub'))} · ${esc(t('footNextSub'))} · EAT (UTC+3)</small>
        </div>
      </div>
      <div class="footer-base"><span>${esc(t('footRights'))}</span><span>${esc(t('footTime'))}</span><span>${esc(t('footRuntime'))}</span></div>
    </footer>`;
    $('#always-switch')?.addEventListener('click', () => {
      state.alwaysOn = !state.alwaysOn; localStorage.setItem('omega-always', state.alwaysOn ? 'on' : 'off');
      if (state.alwaysOn) state.nextRefresh = nextSlot(Date.now());
      syncAlways();
    });
  }
  document.documentElement.lang = lang;
  const meta = META[PAGE] || META.home;
  document.title = meta.title[lang] || meta.title.en;
  const desc = $('meta[name="description"]'); if (desc) desc.setAttribute('content', meta.desc[lang] || meta.desc.en);
  if (typeof syncAlways === 'function') syncAlways();
}
function updateFootStatus() {
  const el = $('#foot-ready'); if (!el) return;
  if (DATA) el.innerHTML = `<b>${esc(t('footerStatusReady'))}</b> · ${esc(fmtUpdated(DATA.updatedAt))} EAT`;
  else if (DATA === null && app && !app.querySelector('.boot')) el.textContent = t('footerStatusError');
  else el.textContent = t('footerStatusLoading');
}
function clockTick() { const el = $('#clock'); if (el) el.textContent = new Intl.DateTimeFormat('en-GB', { timeZone: EAT, hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false }).format(new Date()) + ' EAT'; }
function scrollTopPage() { window.scrollTo({ top: 0, behavior: 'instant' }); }

/* ---------- shared pieces ---------- */
function display(lines, grad = -1) {
  return `<h1 class="display">${lines.map((line, li) => `<span class="line">${line.split(' ').map((w, wi) => `<span${li === grad ? ' class="grad-text"' : ''} style="animation-delay:${(li * 0.09 + wi * 0.07).toFixed(2)}s">${esc(w)}</span>`).join(' ')}</span>`).join('')}</h1>`;
}
function ticker(items) {
  const content = items.map(x => `<span>${x}</span>`).join('');
  return `<div class="ticker" aria-hidden="true"><div class="ticker-track">${content}${content}</div></div>`;
}
function emptyBox(msg) { return `<div class="empty"><span class="empty-omega">Ω</span>${esc(msg)}</div>`; }
function accordion(id, num, title, count, inner, open = false) {
  return `<div class="acc-section">
    <div class="acc">
      <button class="toggle-row" data-acc="${id}" aria-expanded="${open ? 'true' : 'false'}" aria-controls="acc-${id}"><span class="toggle-left"><span class="toggle-num">${esc(num)}</span><span class="toggle-title">${esc(title)}</span></span><span class="toggle-right"><span class="toggle-count">${esc(count)}</span><span class="plus">+</span></span></button>
      <div class="fold${open ? ' open' : ''}" id="acc-${id}"><div class="fold-inner"><div class="fold-pad">${inner}</div></div></div>
    </div>
  </div>`;
}
function newsHtml(items) {
  if (!items?.length) return emptyBox(t('noNews'));
  return `<div class="news-list">${items.map((n, i) => `<a class="news-item" href="${safeUrl(n.url)}" target="_blank" rel="noopener noreferrer" style="--nc:${PALETTE[i % PALETTE.length]}"><span class="news-idx">${String(i + 1).padStart(2, '0')}</span><b>${esc(n.title)}</b><span class="news-meta"><small>${esc(n.source || 'SOURCE')}</small>${n.publishedAt ? `<time>${esc(fmtDateTime(n.publishedAt))} EAT</time>` : ''}</span></a>`).join('')}</div>`;
}
function pickRows(list, limit) {
  return `<div class="pick-list">${list.slice(0, limit).map((m, i) => {
    const p = topPick(m); const c1 = PALETTE[i % PALETTE.length], c2 = PALETTE[(i + 1) % PALETTE.length];
    return `<div class="pick-row" style="--rc:${c1}">
      <span class="pick-rank">${String(i + 1).padStart(2, '0')}</span>
      <span class="pick-when"><b>${fmtTime(m.ts)}</b>${esc(t('kickoff'))}</span>
      <span class="pick-teams"><b>${esc(m.home)} — ${esc(m.away)}</b><small>${esc(m.country)} / ${esc(m.competition)}</small></span>
      <span class="pick-market">${esc(marketLabel(p.market))}</span>
      ${bar(p.probability, c1, c2)}
      <span class="pick-conf">${pct(p.probability)}%</span>
    </div>`;
  }).join('')}</div>`;
}
function marketGroupsHtml(markets) {
  return MARKET_GROUPS.map(g => {
    const cells = g.keys.filter(k => markets[k] != null).map(k => `<div class="market-cell"><span>${esc(marketLabel(k))}</span><b>${pct(markets[k])}%</b>${bar(markets[k], g.color, 'rgba(255,255,255,.65)')}</div>`).join('');
    return cells ? `<div class="market-group" style="--gc:${g.color}"><h4>${esc(t(g.label))}</h4>${cells}</div>` : '';
  }).join('');
}
function matchCard(m, idx = 0) {
  const p = topPick(m);
  const mk = m.markets || {};
  const full = coverageKey(m) === 'full';
  const xg = m.expectedGoals || [];
  const nMarkets = Object.keys(mk).length;
  const legacy = nMarkets > 0 && nMarkets < 20;
  const resultClass = m.topHit === true ? 'result-hit' : (m.topHit === false ? 'result-miss' : '');
  const resultText = m.topHit === true ? t('resultHit') : (m.topHit === false ? t('resultMiss') : '');
  const score = Array.isArray(m.actualScore) ? `<div class="mc-score">${m.actualScore[0]}–${m.actualScore[1]}<small>${esc(t('ft'))}</small></div>` : `<div class="mc-vs">VS</div>`;
  const xgLine = xg.length ? `<div class="mc-xg"><span>${esc(t('expectedGoals'))}</span><b class="xg-val">${Number(xg[0]).toFixed(2)}</b><span>:</span><b class="xg-val">${Number(xg[1]).toFixed(2)}</b></div>` : '';
  const triLine = (mk.home != null && mk.draw != null && mk.away != null) ? `<div class="mc-tri" role="img" aria-label="${esc(t('triLabel'))}: 1 ${pct(mk.home)}%, X ${pct(mk.draw)}%, 2 ${pct(mk.away)}%">
        <div class="tri-track"><i style="width:${pct(mk.home)}%;background:var(--lime)"></i><i style="width:${pct(mk.draw)}%;background:var(--amber)"></i><i style="width:${pct(mk.away)}%;background:var(--cyan)"></i></div>
        <div class="tri-lbl"><span title="${esc(t('m_home'))}"><i style="background:var(--lime)"></i>1 ${pct(mk.home)}%</span><span title="${esc(t('m_draw'))}"><i style="background:var(--amber)"></i>X ${pct(mk.draw)}%</span><span title="${esc(t('m_away'))}"><i style="background:var(--cyan)"></i>2 ${pct(mk.away)}%</span></div>
      </div>` : '';
  return `<article class="match-card tilt" data-id="${esc(m.id)}" style="--ac:${accentFor(m.competition)};--i:${idx}">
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
        ${bar(p ? p.probability : 0, 'var(--ac)', 'var(--cyan)')}
        <div class="mc-conf">${p ? pct(p.probability) + '%' : '—'}</div>
      </div>
      ${xgLine}
      ${triLine}
      <div class="mc-foot">
        <span class="badge ${full ? 'full' : 'baseline'}">${esc(t(full ? 'covFull' : 'covBase'))}</span>
        ${resultText ? `<span class="badge ${resultClass}">${esc(resultText)}</span>` : ''}
        <button class="market-toggle" data-market-toggle aria-expanded="false" aria-label="${esc(t('allMarkets'))}" aria-controls="panel-${esc(m.id)}">${esc(t('allMarkets'))} <span class="plus">+</span></button>
      </div>
    </div>
    <div class="market-panel" id="panel-${esc(m.id)}"><div class="market-inner"><div class="market-pad">
      <div class="market-groups">${marketGroupsHtml(mk)}</div>
      ${m.correctScores?.length ? `<div class="cs-line"><span>${esc(t('topScores'))}</span>${m.correctScores.map(c => `<span class="cs-chip">${esc(c.score)}<small>${pct(c.probability)}%</small></span>`).join('')}</div>` : ''}
      ${legacy ? `<div class="cs-line">${esc(t('earlySchema', { n: nMarkets }))}</div>` : ''}
    </div></div></div>
  </article>`;
}

/* ---------- 3D ASCII scenes ---------- */
function stageHome() {
  const today = DATA.today || {};
  const day = dayData(today.date || todayEAT());
  const safe = safeList(day)[0];
  const top = safe ? topPick(safe) : null;
  const faces = ['front', 'back', 'right', 'left', 'top', 'bottom'].map(f => `<div class="face ${f}"><pre>${esc(t('cube' + f[0].toUpperCase() + f.slice(1)))}</pre></div>`).join('');
  return `<div class="stage stage-home" aria-hidden="true">
    <div class="stage-grid"></div><div class="orbit o1"></div><div class="orbit o2"></div><div class="orbit o3"></div>
    <div class="cube-scene"><div class="cube">${faces}</div></div>
    <div class="chip chip-a"><i></i><div><small>${esc(t('chipToday'))}</small><b>${Number(today.fixtures) || 0} ${esc(t('chipFixtures'))}</b></div></div>
    <div class="chip chip-b"><i></i><div><small>${esc(t('chipFull'))}</small><b>${Number(today.modelled) || 0} ${esc(t('chipFullUnit'))}</b></div></div>
    <div class="chip chip-c"><i></i><div><small>${esc(t('chipSafest'))}</small>${safe && top ? `<b>${pct(top.probability)}%</b><em>${esc(safe.home)} v ${esc(safe.away)}</em>` : `<b>—</b><em>${esc(t('pitchHudEmpty'))}</em>`}</div></div>
  </div>`;
}
function stagePitch() {
  const day = dayData(state.date) || dayData(DATA.today.date);
  const all = day?.matches || [];
  const full = all.filter(m => coverageKey(m) === 'full').length;
  const safe = safeList(day)[0];
  const top = safe ? topPick(safe) : null;
  return `<div class="stage stage-pitch" aria-hidden="true">
    <div class="stage-grid"></div><div class="orbit o1"></div><div class="orbit o2"></div>
    <div class="pitch-wrap">
      <div class="pitch3d">
        <span class="pitch-half"></span><span class="pitch-circle"></span>
        <span class="pitch-box left"></span><span class="pitch-box right"></span>
        <span class="pitch-goal left"></span><span class="pitch-goal right"></span>
        <span class="pitch-dot d1" style="--x:30%;--y:40%;--dc:var(--lime)"></span>
        <span class="pitch-dot d2" style="--x:68%;--y:60%;--dc:var(--pink)"></span>
        <span class="pitch-dot d3" style="--x:50%;--y:50%;--dc:var(--amber)"></span>
      </div>
      <div class="chip chip-a"><i></i><div><small>${esc(t('pitchChipA'))}</small><b>${all.length}</b></div></div>
      <div class="chip chip-b"><i></i><div><small>${esc(t('pitchChipB'))}</small><b>${full} / ${all.length}</b></div></div>
      <div class="chip chip-c"><i></i><div><small>${esc(t('pitchChipC'))}</small><b>${DATA.calibration?.markets ?? 24}</b></div></div>
      <div class="pitch-hud"><b class="ph-prob">${safe && top ? pct(top.probability) + '%' : '—'}</b><div><small>${esc(t('pitchHudTitle'))}</small><b class="ph-pick">${safe && top ? esc(safe.home + ' v ' + safe.away + ' · ' + marketLabel(top.market)) : esc(t('pitchHudEmpty'))}</b></div></div>
    </div>
  </div>`;
}
function stageBars() {
  const p = DATA.performance || {};
  const rows = [...(p.byMarket || [])].sort((a, b) => b.rate - a.rate).slice(0, 6);
  const max = Math.max(...rows.map(r => r.rate), 0.01);
  const cols = rows.map((r, i) => `<div class="col3d" style="--h:${Math.round(36 + (r.rate / max) * 88)}px;--bc:${PALETTE[i % PALETTE.length]};--i:${i}"><span class="front"></span><span class="top"></span><span class="side"></span></div>`).join('');
  return `<div class="stage stage-bars" aria-hidden="true">
    <div class="stage-grid"></div><div class="orbit o1"></div><div class="orbit o2"></div>
    <div class="bars-wrap">
      <div class="bars-scene">${cols || '<div class="bars-empty">Ω</div>'}</div>
      <div class="chip chip-a"><i></i><div><small>${esc(t('perfSettled'))}</small><b>${p.settled ?? 0}</b></div></div>
      <div class="chip chip-b"><i></i><div><small>${esc(t('perfRate'))}</small><b>${p.topPickHitRate == null ? '—' : pct(p.topPickHitRate) + '%'}</b></div></div>
      <div class="chip chip-c"><i></i><div><small>BRIER</small><b>${p.brier ?? '—'}</b></div></div>
    </div>
    <div class="bars-legend">${rows.map((r, i) => `<span style="--lc:${PALETTE[i % PALETTE.length]}"><i></i>${esc(SHORT_MARKET[r.market] || marketLabel(r.market))} ${pct(r.rate)}%</span>`).join('')}</div>
  </div>`;
}

/* ---------- home ---------- */
function renderHome() {
  const today = DATA.today || {};
  const day = dayData(today.date || todayEAT());
  const allSafe = safeList(day);
  const homeSafe = allSafe.slice(0, 8);
  const stats = [
    ['statMatches', today.predictions ?? 0, 'statMatchesNote', 'var(--lime)', '#'],
    ['statFixtures', today.fixtures ?? 0, 'statFixturesNote', 'var(--cyan)', '[]'],
    ['statHit', today.hit ?? 0, 'statHitNote', 'var(--pink)', '+'],
    ['statMiss', today.miss ?? 0, 'statMissNote', 'var(--amber)', '×']
  ];
  const mrq = [
    `<b>${Number(DATA.historyMatches || 0).toLocaleString(locale())}</b> ${esc(t('statMatches').toUpperCase())}`,
    `<em>${today.fixtures ?? 0}</em> ${esc(t('statFixtures').toUpperCase())}`,
    `<b>${today.predictions ?? 0}</b> ${esc((lang === 'fr' ? 'PRÉVISIONS' : 'FORECASTS'))}`,
    'EAT UTC+3', esc(t('homePill1').toUpperCase()), `24 ${esc(t('homePill2').toUpperCase())}`, 'Ω OMEGA - 2026'
  ];
  return `<div class="page home-page">
    <section class="home-hero">
      <div class="hero-copy">
        <div class="eyebrow"><span class="tag">Ω</span>${esc(t('homeTag'))}</div>
        ${display([t('homeLine1'), t('homeLine2')], 1)}
        <p class="lede">${esc(t('homeIntro'))}</p>
        <div class="hero-actions"><a class="btn" href="${HREF.predictions}" data-nav>${esc(t('homeCta'))} <span class="arr">→</span></a></div>
        <div class="hero-pills"><span class="hero-pill"><i style="--pc:var(--lime)"></i>${esc(t('homePill1'))}</span><span class="hero-pill"><i style="--pc:var(--cyan)"></i>${esc(t('homePill2'))}</span><span class="hero-pill"><i style="--pc:var(--pink)"></i>${esc(t('homePill3'))}</span></div>
      </div>
      ${stageHome()}
      <a class="scroll-cue" href="#today" aria-label="${esc(t('scroll'))}"><span class="mouse"></span>${esc(t('scroll'))}<span class="chev">↓</span></a>
    </section>
    ${ticker(mrq)}
    <section class="section" id="today">
      <div class="section-head reveal"><div><div class="eyebrow"><span class="tag cyan">01</span>${esc(t('homeStatsEyebrow'))}</div><h2 class="section-title">${esc(t('homeStatsTitle'))}</h2></div><div class="section-meta">${esc(fmtLongDate(today.date || todayEAT()))}<br>${esc(t('homeStatsMeta', { t: fmtTime(DATA.updatedAt) }))}</div></div>
      <div class="stats reveal">${stats.map(([label, val, note, color, glyph]) => `<div class="stat" data-glyph="${glyph}" style="--sc:${color}"><span class="stat-k"><span>${esc(t(label))}</span><i></i></span><strong data-count="${Number(val) || 0}">0</strong><small>${esc(t(note))}</small></div>`).join('')}</div>
    </section>
    <section class="section reveal">
      <div class="eyebrow"><span class="tag pink">02</span>${esc(t('safestEyebrow'))}</div>
      <div style="margin-top:10px">${accordion('safe', '02', t('safestTitle'), allSafe.length ? `${homeSafe.length} / ${allSafe.length}` : '00 / 00', allSafe.length ? `${pickRows(homeSafe, 8)}<div style="margin-top:14px;padding:0 16px 14px"><a class="btn btn-small btn-ghost" href="${HREF.predictions}" data-nav>${esc(t('safestMore', { n: allSafe.length }))} <span class="arr">→</span></a></div>` : emptyBox(t('noPicks')))}</div>
      <p class="disclaimer">${esc(t('safestNote'))}</p>
    </section>
    <section class="section reveal">
      <div class="eyebrow"><span class="tag amber">03</span>${esc(t('newsEyebrow'))}</div>
      <div style="margin-top:10px">${accordion('news', '03', t('newsTitle'), `${DATA.news?.length || 0} / ${String(DATA.news?.length || 0).padStart(2, '0')}`, newsHtml(DATA.news))}</div>
      <p class="disclaimer">${esc(t('newsNote'))}</p>
    </section>
    <section class="brand-end reveal">
      <div class="eyebrow"><span class="tag violet">Ω</span>${esc(t('brandEndNote'))}</div>
      <div class="brand-big" style="margin-top:14px">Ω OMEGA - <span>2026.</span></div>
      <div class="brand-sub"><span>${esc(t('brandSubline'))}</span><button class="show-top" data-top>${esc(t('backTop'))} ↑</button></div>
    </section>
  </div>`;
}
