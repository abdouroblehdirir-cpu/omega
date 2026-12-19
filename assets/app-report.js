/* Ω OMEGA - 2026 — performance and methodology. */
'use strict';
/* ---------- performance and methodology ---------- */
function chartSvg(p) {
  const daily = p.daily || [];
  if (!daily.length) return emptyBox(t('perfEmpty'));
  const W = 760, H = 270, L = 46, R = 18, T = 18, B = 36;
  const iw = W - L - R, ih = H - T - B;
  const x = i => L + (daily.length === 1 ? iw / 2 : (i / (daily.length - 1)) * iw);
  const y = v => T + (1 - clampW(v)) * ih;
  const grid = [0, .25, .5, .75, 1].map(v => `<line class="chart-grid" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="chart-axis" x="${L - 8}" y="${y(v) + 3}" text-anchor="end">${Math.round(v * 100)}%</text>`).join('');
  const bw = Math.min(26, Math.max(8, (iw / Math.max(daily.length, 1)) * 0.42));
  const bars = daily.map((d, i) => { const rate = d.rate == null ? 0 : d.rate; const top = y(rate); return `<rect class="chart-bar" x="${(x(i) - bw / 2).toFixed(1)}" y="${top.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(0, y(0) - top).toFixed(1)}" fill="url(#barGrad)" style="animation-delay:${i * 45}ms"><title>${esc(d.date)} · ${d.hits}/${d.settled}</title></rect>`; }).join('');
  const pts = daily.map((d, i) => `${x(i).toFixed(1)},${y(d.cumulative == null ? 0 : d.cumulative).toFixed(1)}`).join(' ');
  const area = `<polygon class="chart-area" points="${x(0).toFixed(1)},${y(0).toFixed(1)} ${pts} ${x(daily.length - 1).toFixed(1)},${y(0).toFixed(1)}" fill="url(#chartGrad)"/>`;
  const dots = daily.map((d, i) => `<circle class="chart-dot" cx="${x(i).toFixed(1)}" cy="${y(d.cumulative == null ? 0 : d.cumulative).toFixed(1)}" r="3" style="animation-delay:${600 + i * 35}ms"><title>${esc(d.date)} · ${d.hits}/${d.settled}</title></circle>`).join('');
  const labels = daily.map((d, i) => (i === 0 || i === daily.length - 1 || i === Math.floor((daily.length - 1) / 2)) ? `<text class="chart-axis" x="${x(i).toFixed(1)}" y="${H - 12}" text-anchor="${i === 0 ? 'start' : (i === daily.length - 1 ? 'end' : 'middle')}">${esc(fmtDate(d.date, true))}</text>` : '').join('');
  return `<div class="chart-box"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(t('chartSub'))}"><defs><linearGradient id="chartGrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#c8ff3d" stop-opacity=".3"/><stop offset="100%" stop-color="#c8ff3d" stop-opacity="0"/></linearGradient><linearGradient id="barGrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#ff3d9a"/><stop offset="100%" stop-color="#8a6bff" stop-opacity=".35"/></linearGradient></defs>${grid}${area}${bars}<polyline class="chart-line" points="${pts}"/>${dots}${labels}</svg></div><div class="legend"><span><i></i>${esc(t('legendCumulative'))}</span><span><i class="bar"></i>${esc(t('legendDaily'))}</span><span>${esc(t('chartMeta'))}</span></div>`;
}
function renderPerformance() {
  const p = DATA.performance || {};
  const rate = p.topPickHitRate == null ? null : pct(p.topPickHitRate);
  const daily = p.daily || [];
  const byMarket = [...(p.byMarket || [])].sort((a, b) => b.rate - a.rate);
  const cal = p.calibration || [];
  const recent = p.recent || [];
  const dist = confidenceDistribution();
  const cov = coverageByCompetition(9);
  const led = ledgerStats();
  const c = DATA.calibration || {};
  const lastRecon = p.reconciledAt ? fmtUpdated(p.reconciledAt) + ' EAT' : '—';
  const tele = [
    [t('perfSettled'), p.settled || 0, t('perfSettledNote'), 'var(--lime)', '#', true],
    [t('perfRate'), rate, t('perfRateNote'), 'var(--cyan)', '%', false],
    [t('perfHits'), p.hit || 0, t('perfHitsNote'), 'var(--pink)', '+', true],
    [t('perfMisses'), p.miss || 0, t('perfMissesNote'), 'var(--amber)', '×', true]
  ];
  const chips = [
    [t('telemBrier'), p.brier ?? '—', 'var(--violet)'], [t('telemLogLoss'), p.logLoss ?? '—', 'var(--cyan)'],
    [t('telemArchive'), fmtDate(DATA.archiveStart), 'var(--lime)'], [t('telemMarkets'), `${byMarket.length} / 24`, 'var(--pink)'], [t('lReconciled'), lastRecon, 'var(--amber)']
  ];
  const steps = [
    ['01', 'methodStep1Title', 'methodStep1', {}], ['02', 'methodStep2Title', 'methodStep2', { n: Number(DATA.historyMatches || 0).toLocaleString(locale()), w: c.priorWeight ?? 5 }],
    ['03', 'methodStep3Title', 'methodStep3', { windows: (c.windows || []).join(' / '), hf: c.homeFactor ?? '—', af: c.awayFactor ?? '—' }], ['04', 'methodStep4Title', 'methodStep4', {}],
    ['05', 'methodStep5Title', 'methodStep5', { m: c.markets ?? 24, c: c.coreMarkets ?? 14 }], ['06', 'methodStep6Title', 'methodStep6', {}], ['07', 'methodStep7Title', 'methodStep7', {}], ['08', 'methodStep8Title', 'methodStep8', {}]
  ];
  const pipe = `<b>[ LIVESCORE FEED ]</b> ─▶ <b>[ ${Number(DATA.historyMatches || 0).toLocaleString(locale())} RESULTS ]</b> ─▶ <b>[ ${c.views || 12} VIEWS ]</b> ─▶ <b>[ POISSON GRID 0..10 ]</b>\n&nbsp;&nbsp;↳ <b>[ ${c.markets || 24} MARKETS ]</b> ─▶ <b>[ PUBLIC LEDGER ]</b> ─▶ <b>[ GITHUB PAGES ]</b>`;
  return `<div class="page">
    <section class="page-hero">
      <div class="page-copy"><div class="eyebrow"><span class="tag amber">03</span>${esc(t('perfTag'))}</div>${display([t('perfLine1'), t('perfLine2')], 1)}<p class="lede">${esc(t('perfIntro'))}</p></div>
      ${stageBars()}
    </section>
    <section class="section" id="telemetry">
      <div class="section-head reveal"><div><div class="eyebrow"><span class="tag cyan">01</span>${esc(t('telemEyebrow'))}</div><h2 class="section-title">${esc(t('telemTitle'))}</h2></div><div class="section-meta">${esc(t('telemMeta'))}<br>${esc(fmtUpdated(DATA.updatedAt))} EAT</div></div>
      <div class="telemetry reveal">${tele.map(([label, val, note, color, glyph, numeric]) => `<div class="tele tilt" data-glyph="${glyph}" style="--sc:${color}"><span class="tele-k"><i></i><span>${esc(label)}</span></span><strong>${numeric ? `<span data-count="${Number(val) || 0}">0</span>` : (val == null ? '—' : `<span data-count="${Number(val) || 0}">0</span><span style="font-size:.55em;color:var(--sc)">%</span>`)}</strong><small>${esc(note)}</small></div>`).join('')}</div>
      <div class="telemetry-strip reveal reveal-d1">${chips.map(([k, v, color]) => `<span class="tele-chip" style="--tc:${color}">${esc(k)} <b>${esc(v)}</b></span>`).join('')}</div>
    </section>
    <div class="perf-grid">
      <section class="panel reveal" style="--pc:var(--cyan)"><div class="panel-head"><div><span class="panel-kicker">02 / ${esc(t('telemEyebrow'))}</span><h3>${esc(t('distTitle'))}</h3></div><span>${esc(t('distMeta'))}</span></div>
        ${dist.rows.length ? `<div class="dist-list">${dist.rows.map((r, i) => { const c1 = PALETTE[(i + 1) % PALETTE.length], c2 = PALETTE[(i + 2) % PALETTE.length]; return `<div class="dist-row" style="--rc:${c1}"><span>${esc(r.label)}</span>${bar(r.share, c1, c2)}<b>${r.count}</b></div>`; }).join('')}</div>` : emptyBox(t('perfEmpty'))}
        <p class="panel-note">${esc(t('distNote'))} · ${dist.total}</p></section>
      <section class="panel reveal reveal-d1" style="--pc:var(--pink)"><div class="panel-head"><div><span class="panel-kicker">03 / ${esc(t('coverage'))}</span><h3>${esc(t('covTitle'))}</h3></div><span>${esc(t('covMeta'))}</span></div>
        ${cov.length ? `<div class="cov-list">${cov.map(r => `<div class="cov-row"><span class="cov-name">${esc(r.name)}</span><span class="cov-num">${r.full} / ${r.total}</span><div class="cov-bar"><i class="cov-full" style="width:${(r.share * 100).toFixed(1)}%"></i><i class="cov-base" style="width:${((1 - r.share) * 100).toFixed(1)}%"></i></div></div>`).join('')}</div>` : emptyBox(t('perfEmpty'))}
        <p class="panel-note">${esc(t('covNote'))}</p></section>
    </div>
    <div class="perf-grid">
      <section class="panel reveal" style="--pc:var(--lime)"><div class="panel-head"><div><span class="panel-kicker">04 / ${esc(t('chartSub'))}</span><h3>${esc(t('cumTitle'))}</h3></div><span>${esc(t('cumMeta'))}</span></div>
        <div class="cum-band"><div><small>${esc(t('cumLabel'))}</small><strong>${rate == null ? '—' : rate + '%'}</strong><span>${esc(t('cumNote', { h: p.hit ?? 0, s: p.settled ?? 0, d: fmtDate(DATA.archiveStart) }))}</span></div><div class="cum-ascii">${asciiBar(p.topPickHitRate ?? 0, 14)}</div></div>
        <h4 class="subhead">${esc(t('chartSub'))}</h4>
        ${chartSvg(p)}
        <p class="panel-note">${esc(t('perfSample'))} ${esc(t('perfToday', { h: DATA.today.hit ?? 0, m: DATA.today.miss ?? 0 }))}</p></section>
      <section class="panel reveal reveal-d1" style="--pc:var(--amber)"><div class="panel-head"><div><span class="panel-kicker">05 / ${esc(t('telemEyebrow'))}</span><h3>${esc(t('calTitle'))}</h3></div><span>${esc(t('calMeta'))}</span></div>
        ${cal.length ? `<div class="cal-list">${cal.map((r, i) => { const c1 = PALETTE[(i + 3) % PALETTE.length], c2 = PALETTE[(i + 4) % PALETTE.length]; const m = /^(\d+)\D+(\d+)/.exec(r.label || ''); const mid = m ? (Number(m[1]) + Number(m[2])) / 200 : null; return `<div class="cal-row"><span>${esc(r.label)}<small>${esc(t('calSettled', { n: r.settled }))}</small></span><span class="cal-track">${bar(r.rate, c1, c2)}${mid != null ? `<i class="cal-mid" style="left:${(mid * 100).toFixed(1)}%" title="${esc(t('calExpected'))} ${Math.round(mid * 100)}%"></i>` : ''}</span><b>${pct(r.rate)}%</b></div>`; }).join('')}</div>` : emptyBox(t('perfEmpty'))}
        <p class="panel-note">${esc(t('calNote'))}</p></section>
    </div>
    <div class="perf-grid">
      <section class="panel reveal" style="--pc:var(--violet)"><div class="panel-head"><div><span class="panel-kicker">06 / ${esc(t('footTime'))}</span><h3>${esc(t('ledgerTitle'))}</h3></div><span>${esc(t('ledgerMeta'))}</span></div>
        <div class="ledger-list">
          <div class="ledger-row"><span>${esc(t('lPublished'))}</span><b class="info">${led.published}</b></div>
          <div class="ledger-row"><span>${esc(t('lSettled'))}</span><b class="ok">${led.settled}</b></div>
          <div class="ledger-row"><span>${esc(t('lPending'))}</span><b class="warn">${led.pending}</b></div>
          <div class="ledger-row"><span>${esc(t('lBackfilled'))}</span><b class="ok">0</b></div>
          <div class="ledger-row"><span>${esc(t('lArchive'))}</span><b>${esc(fmtDate(DATA.archiveStart))}</b></div>
          <div class="ledger-row"><span>${esc(t('lReconciled'))}</span><b>${esc(lastRecon)}</b></div>
          <div class="ledger-row"><span>${esc(t('lBrier'))}</span><b>${esc(p.brier ?? '—')}</b></div>
          <div class="ledger-row"><span>${esc(t('lLogLoss'))}</span><b>${esc(p.logLoss ?? '—')}</b></div>
        </div>
        <div class="ledger-foot"><a class="btn btn-small btn-ghost" href="./data/ledger.json" target="_blank" rel="noopener">${esc(t('lRaw'))} <span class="arr">↗</span></a><small>${esc(t('lRawNote'))}</small></div></section>
      <section class="panel reveal reveal-d1" style="--pc:var(--cyan)"><div class="panel-head"><div><span class="panel-kicker">07 / Ω</span><h3>${esc(t('recentTitle'))}</h3></div><span>${esc(t('recentMeta'))}</span></div>
        ${recent.length ? `<div class="recent-list">${recent.map(r => `<div class="recent-row"><time>${fmtDateTime(r.kickoff)}<small>EAT</small></time><div class="recent-teams"><b>${esc(r.home)} — ${esc(r.away)}</b><small>${esc(r.country)} / ${esc(r.competition)}</small></div><div class="recent-pick"><b>${esc(marketLabel(r.topPick.market))}</b>${pct(r.topPick.probability)}% · ${r.hit ? '✓' : '×'}</div><div class="recent-score">${r.score[0]}–${r.score[1]}</div><div class="recent-mark ${r.hit ? 'hit' : 'miss'}">${r.hit ? '✓' : '×'}</div></div>`).join('')}</div>` : emptyBox(t('perfEmpty'))}</section>
    </div>
    <section class="section" id="markets">
      <div class="section-head reveal"><div><div class="eyebrow"><span class="tag pink">08</span>${esc(t('marketMeta'))}</div><h2 class="section-title">${esc(t('marketTitle'))}</h2></div><div class="section-meta">${byMarket.length} / 24<br>${esc(t('colRate'))} · EAT</div></div>
      ${byMarket.length ? `<div class="panel reveal" style="--pc:var(--pink)"><div class="market-table"><div class="mtable-row head"><span>${esc(t('colMarket'))}</span><span class="num">${esc(t('colSettled'))}</span><span class="num">${esc(t('colHits'))}</span><span class="ascii-bar"></span><span class="rate">${esc(t('colRate'))}</span></div>${byMarket.map((r, i) => { const c1 = PALETTE[i % PALETTE.length]; return `<div class="mtable-row" style="--rc:${c1}"><b>${esc(marketLabel(r.market))}</b><span class="num">${r.settled}</span><span class="num">${r.hits}</span><span class="ascii-bar">${asciiBar(r.rate, 18)}</span><span class="rate">${pct(r.rate)}%</span></div>`; }).join('')}</div><p class="panel-note">${esc(t('marketNote', { a: byMarket.length }))}</p></div>` : emptyBox(t('perfEmpty'))}
    </section>
    <section class="section" id="methodology">
      <div class="section-head reveal"><div><div class="eyebrow"><span class="tag amber">09</span>${esc(t('methodEyebrow'))}</div><h2 class="section-title">${esc(t('methodTitle'))}</h2></div><div class="section-meta">${esc(t('methodPipeline'))}<br>Ω / ${c.views || 12} × ${c.markets || 24}</div></div>
      <p class="lede reveal" style="margin-top:-4px">${esc(t('methodIntro'))}</p>
      <div class="pipeline reveal" style="margin-top:20px"><div class="eyebrow" style="margin-bottom:12px"><span class="tag amber">Ω</span>${esc(t('methodPipeline'))}</div><pre>${pipe}</pre></div>
      <div class="steps">${steps.map(([n, title, body, vars], i) => `<article class="step reveal${i % 2 ? ' reveal-d1' : ''}" style="--sc:${PALETTE[i % PALETTE.length]}"><div class="step-num">${n}</div><div><h3>${esc(t(title))}</h3><p>${esc(t(body, vars))}</p></div></article>`).join('')}</div>
    </section>
    <section class="section" id="limits">
      <div class="section-head reveal"><div><div class="eyebrow"><span class="tag pink">10</span>${esc(t('limitsMeta'))}</div><h2 class="section-title">${esc(t('limitsTitle'))}</h2></div><div class="section-meta">Ω OMEGA - 2026<br>${esc(t('footProb'))}</div></div>
      <div class="claim-list reveal">${['limit1', 'limit2', 'limit3', 'limit4'].map((k, i) => `<div class="claim${i === 1 ? ' warn' : ''}">${esc(t(k))}</div>`).join('')}</div>
    </section>
    <section class="section reveal">
      <div class="section-head"><div><div class="eyebrow"><span class="tag cyan">11</span>Ω / 2026</div><h2 class="section-title">${esc(t('sourcesTitle'))}</h2></div><div class="section-meta">OPEN SOURCES<br>FREE TO READ</div></div>
      <p class="disclaimer" style="margin-top:0;max-width:820px;font-size:10px">${esc(t('sources'))}</p>
      <div class="sources-box"><a href="https://www.livescore.com" target="_blank" rel="noopener noreferrer"><i>↗</i>LiveScore public match feed</a><a href="https://feeds.bbci.co.uk/sport/football/rss.xml" target="_blank" rel="noopener noreferrer"><i>↗</i>BBC Sport football RSS</a><a href="https://www.skysports.com/rss/11095" target="_blank" rel="noopener noreferrer"><i>↗</i>Sky Sports football RSS</a><a href="https://www.theguardian.com/football/rss" target="_blank" rel="noopener noreferrer"><i>↗</i>The Guardian football RSS</a></div>
    </section>
  </div>`;
}
