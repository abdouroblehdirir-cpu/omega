/* Ω OMEGA - 2026 — prediction centre. */
'use strict';
/* ---------- prediction centre ---------- */
function predDayMatches() {
  const d = dayData(state.date);
  let ms = d?.matches || [];
  if (state.competition) ms = ms.filter(m => m.competition === state.competition);
  const q = state.query.trim().toLowerCase();
  if (q) ms = ms.filter(m => [m.home, m.away, m.country, m.competition, m.id].some(v => String(v ?? '').toLowerCase().includes(q)));
  if (state.safeOnly) ms = ms.filter(m => coverageKey(m) === 'full' && topPick(m) && topPick(m).probability >= 0.70);
  if (state.safeOnly) ms = [...ms].sort((a, b) => topPick(b).probability - topPick(a).probability);
  else ms = [...ms].sort((a, b) => String(a.ts).localeCompare(String(b.ts)));
  return { d, all: d?.matches || [], ms };
}
function dayStripHtml() {
  const today = DATA.today.date;
  const idx = DATA.days.findIndex(d => d.date === today);
  const start = Math.max(0, Math.min(Math.max(0, DATA.days.length - 7), (idx < 0 ? 0 : idx) - 2));
  return DATA.days.slice(start, start + 7).map(d => {
    const wd = new Intl.DateTimeFormat(locale(), { timeZone: EAT, weekday: 'short' }).format(new Date(d.date + 'T12:00:00+03:00'));
    const mo = new Intl.DateTimeFormat(locale(), { timeZone: EAT, month: 'short' }).format(new Date(d.date + 'T12:00:00+03:00'));
    return `<button class="day-chip${d.date === state.date ? ' on' : ''}" data-day="${d.date}"><small>${esc(wd)}</small><b>${esc(d.date.slice(8, 10))} ${esc(mo)}</b><em>${d.predictions} ${esc(lang === 'fr' ? 'préd.' : 'pred.')} · ${d.fixtures} ${esc(lang === 'fr' ? 'renc.' : 'fix.')}</em></button>`;
  }).join('');
}
function todayStripHtml() {
  const day = dayData(DATA.today.date);
  const ms = (day?.matches || []).slice(0, 18);
  if (!ms.length) return `<div class="today-strip"><div class="today-strip-head"><b>${esc(t('todayStripTitle'))}</b><span>${esc(t('todayStripMeta'))}</span></div><div class="notice">${esc(t('todayStripEmpty'))}</div></div>`;
  return `<div class="today-strip"><div class="today-strip-head"><b>${esc(t('todayStripTitle'))}</b><span>${esc(t('todayStripMeta'))}</span></div><div class="today-scroll">${ms.map(m => { const p = topPick(m); return `<button class="today-entry" data-today-entry data-comp="${esc(m.competition)}" data-id="${esc(m.id)}" style="--tc:${accentFor(m.competition)}"><time>${fmtTime(m.ts)}</time><span class="teams">${esc(m.home)} — ${esc(m.away)}<small>${esc(m.competition)} · ${p ? pct(p.probability) + '%' : '—'}</small></span></button>`; }).join('')}</div></div>`;
}
function boardHtml() {
  const { d, all, ms } = predDayMatches();
  const shown = ms.slice(0, state.limit);
  const full = all.filter(m => coverageKey(m) === 'full').length;
  const base = all.length - full;
  const filterTag = state.query.trim() ? t('searchFound', { n: ms.length, q: state.query.trim() }) : (state.safeOnly ? t('safeChip') : (state.competition || t('allComps')));
  const head = `<div class="board-head"><div><div class="eyebrow"><span class="tag">Ω</span>${esc(fmtLongDate(state.date))}</div><h2 class="board-title">${esc(t('boardTitle'))}</h2></div><div class="board-counts"><span>${esc(t('boardMeta', { pred: all.length, full, base, fix: d?.fixtures ?? all.length }))}</span><span>${esc(filterTag)}</span></div></div>`;
  if (!d) return `${head}<div class="board">${emptyBox(t('noDay', { start: fmtDate(DATA.archiveStart) }))}</div>`;
  if (!ms.length) return `${head}<div class="board">${emptyBox(state.query.trim() ? t('noSearch', { q: state.query.trim(), date: fmtLongDate(state.date) }) : t('noFiltered', { date: fmtLongDate(state.date) }))}</div>`;
  return `${head}<div class="board">${shown.map((m, i) => matchCard(m, i)).join('')}</div><div class="board-more">${ms.length > state.limit ? `<button class="btn btn-small btn-ghost" data-more>${esc(t('loadMore'))} <span class="arr">↓</span></button>` : `<span class="section-meta">${esc(t('showing', { a: shown.length, b: ms.length }))}</span>`}</div>`;
}
function renderPredictions() {
  const { d } = predDayMatches();
  const comps = [...new Set((d?.matches || []).map(m => m.competition))].sort((a, b) => a.localeCompare(b));
  const live = d?.live || [];
  const liveInner = live.length ? `<div class="live-grid">${live.map((x, i) => {
    const score = Array.isArray(x.score) ? `<span class="live-score">${Number(x.score[0])}–${Number(x.score[1])}</span>` : '';
    const phase = x.phase ? `<span class="live-phase">${esc(x.phase)}</span>` : '';
    return `<div class="live-card" style="--lc:${PALETTE[i % PALETTE.length]}"><small>${esc(x.country)} / ${esc(x.competition)} · ${fmtTime(x.ts)} EAT</small><b>${esc(x.home)} — ${esc(x.away)}</b>${score || phase ? `<div class="live-state">${score}${phase}</div>` : ''}<em>${esc(t('liveNote'))}</em></div>`;
  }).join('')}</div>` : emptyBox(t('noLive'));
  const lastDay = DATA.days[DATA.days.length - 1]?.date || DATA.today.date;
  return `<div class="page">
    <section class="page-hero">
      <div class="page-copy"><div class="eyebrow"><span class="tag pink">02</span>${esc(t('predLabel'))}</div>${display([t('predLine1'), t('predLine2')], 1)}<p class="lede">${esc(t('predIntro'))}</p></div>
      ${stagePitch()}
    </section>
    <section class="console reveal" aria-label="Board controls">
      <div class="console-grid">
        <div class="control"><label class="ctl-label" for="day"><b>01</b>${esc(t('ctlCalendar'))}</label><div class="date-wrap"><button class="date-btn" data-date-step="-1" aria-label="${esc(t('prevDay'))}">‹</button><input id="day" type="date" value="${esc(state.date)}" min="${esc(DATA.archiveStart)}" max="${esc(lastDay)}"><button class="date-btn" data-date-step="1" aria-label="${esc(t('nextDay'))}">›</button><button class="date-btn" data-date-today title="${esc(t('today'))}" style="width:auto;padding:0 9px;font:700 8px var(--micro);letter-spacing:.03em">${esc(t('today'))}</button></div></div>
        <div class="control"><label class="ctl-label" for="league"><b>02</b>${esc(t('ctlLeague'))}</label><select id="league"><option value="">${esc(t('allComps'))}</option>${comps.map(c => `<option value="${esc(c)}"${state.competition === c ? ' selected' : ''}>${esc(c)}</option>`).join('')}</select></div>
        <div class="control"><div class="ctl-label"><b>03</b>${esc(t('ctlSafe'))}</div><div class="choice-row"><button class="choice${state.safeOnly ? ' on' : ''}" data-choice="safe" aria-pressed="${state.safeOnly}" style="--cc:var(--lime)">${esc(t('safeChip'))}</button><button class="choice${state.liveOpen ? ' on' : ''}" data-choice="live" aria-pressed="${state.liveOpen}" style="--cc:var(--pink)">${esc(t('liveChip'))}</button><button class="choice${state.newsOpen ? ' on' : ''}" data-choice="news" aria-pressed="${state.newsOpen}" style="--cc:var(--cyan)">${esc(t('newsChip'))}</button></div></div>
      </div>
      <div class="console-search">
        <label class="ctl-label" for="search"><b>04</b>${esc(t('ctlSearch'))}</label>
        <div class="search-box">
          <input id="search" type="search" autocomplete="off" spellcheck="false" placeholder="${esc(t('searchPlaceholder'))}" value="${esc(state.query)}" aria-label="${esc(t('searchLabel'))}">
          <button type="button" class="search-clear" data-search-clear aria-label="${esc(t('clearSearch'))}"${state.query ? '' : ' hidden'}>×</button>
        </div>
        <span class="search-hint">${esc(t('searchHint'))}</span>
      </div>
    </section>
    <div class="day-strip reveal">${dayStripHtml()}</div>
    ${todayStripHtml()}
    <div id="board-wrap">${boardHtml()}</div>
    <div class="acc-section">${accordion('pred-live', 'Ω', t('liveTitle'), t('liveCount', { n: live.length }), liveInner, state.liveOpen)}</div>
    <div class="acc-section">${accordion('pred-news', 'Ω', t('feedTitle'), t('feedCount', { n: DATA.news?.length || 0 }), newsHtml(DATA.news), state.newsOpen)}</div>
  </div>`;
}
function refreshBoard() { const w = $('#board-wrap'); if (w) { w.innerHTML = boardHtml(); observe(w); animateCounts(w); if (typeof bindTilt === 'function') bindTilt(w); } }
function setDate(date) { if (!date) return; state.date = date; state.competition = ''; state.limit = 12; renderPage(); }
