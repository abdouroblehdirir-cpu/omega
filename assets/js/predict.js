/* Ω OMEGA · Prediction Centre page */
(function () {
  'use strict';
  const O = window.OMEGA;
  const $ = O.$, $$ = O.$$;
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const MK_ORDER = ['1', 'X', '2', '1X', '12', 'X2', 'DNB1', 'DNB2', 'BTTS_Y', 'BTTS_N', 'O1.5', 'U1.5', 'O2.5', 'U2.5', 'O3.5', 'U3.5', 'TG_0_1', 'TG_2_3', 'TG_4P'];

  const state = {
    index: null, day: null, doc: null, league: 'all', safest: false, live: true, news: false,
    limit: 24, open: new Set(), newsData: null, error: false, first: true, loading: false
  };

  function readURL() {
    const p = new URLSearchParams(location.search);
    if (p.get('d')) state.day = p.get('d');
    if (p.get('league')) state.league = p.get('league');
    state.safest = p.get('safest') === '1';
    state.live = p.get('live') !== '0';
    state.news = p.get('news') === '1';
    if (p.get('match')) state.open.add(p.get('match'));
  }

  function writeURL() {
    if (!state.index) return;
    const p = new URLSearchParams();
    if (state.day && state.day !== state.index.today) p.set('d', state.day);
    if (state.league !== 'all') p.set('league', state.league);
    if (state.safest) p.set('safest', '1');
    if (!state.live) p.set('live', '0');
    if (state.news) p.set('news', '1');
    const q = p.toString();
    try { history.replaceState(null, '', location.pathname + (q ? '?' + q : '')); } catch (e) { /* file:// */ }
  }

  const leagueKey = (m) => m.c + '\u0001' + m.l;
  function splitKey(k) { const i = k.indexOf('\u0001'); return [k.slice(0, i), k.slice(i + 1)]; }

  /* ------------------------------------------------------------ controls */
  function renderControls() {
    const idx = state.index;
    if (!idx) return;
    const days = idx.days || [];
    const first = days.length ? days[0].d : idx.today;
    const last = days.length ? days[days.length - 1].d : idx.today;
    $('#calDate').textContent = O.fmtDate(state.day);
    const di = $('#dateInput');
    di.min = first; di.max = last; di.value = state.day;
    $('#prevDay').disabled = state.day <= first;
    $('#nextDay').disabled = state.day >= last;
    $('#todayBtn').disabled = state.day === idx.today;
    $('#dayStrip').innerHTML = days.map(d => {
      const cls = 'day-chip' + (d.d === state.day ? ' sel' : '') + (d.d === idx.today ? ' today' : '');
      const wd = d.d === idx.today ? O.t('today') : O.fmtWeekday(d.d);
      return `<button type="button" class="${cls}" data-d="${d.d}" title="${esc(O.fmtDate(d.d))}" aria-pressed="${d.d === state.day}">` +
        `<span class="dc-w">${esc(wd)}</span><span class="dc-d">${O.fmtDayNum(d.d)}</span><span class="dc-n">${d.mod}</span></button>`;
    }).join('');
    const sel = $('#dayStrip .sel');
    if (sel && sel.scrollIntoView) { try { sel.scrollIntoView({ block: 'nearest', inline: 'center' }); } catch (e) { /* noop */ } }

    const counts = new Map();
    const list = (state.doc && state.doc.matches) || [];
    list.forEach(m => { const k = leagueKey(m); counts.set(k, (counts.get(k) || 0) + 1); });
    if (state.league !== 'all' && !counts.has(state.league)) state.league = 'all';
    const opts = Array.from(counts.entries()).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
    const selEl = $('#leagueSelect');
    selEl.innerHTML = `<option value="all">${esc(O.t('pred.league.count', { n: list.length }))}</option>` +
      opts.map(([k, n]) => {
        const [c, l] = splitKey(k);
        return `<option value="${esc(k)}">${esc(O.countryName(c))} · ${esc(O.compName(l))} (${n})</option>`;
      }).join('');
    selEl.value = state.league;
    $('#safestToggle').checked = state.safest;
    $('#liveToggle').checked = state.live;
    $('#newsToggle').checked = state.news;
  }

  /* -------------------------------------------------------------- cards */
  function cardHTML(m, i, minP) {
    const p = m.pick[1];
    const stCls = (m.st === 'LIVE' || m.st === 'HT') ? 'live' : (m.st === 'FT' ? 'ft' : '');
    const hasScore = (m.st === 'FT' || m.st === 'LIVE' || m.st === 'HT') && m.hs != null && m.as != null;
    const xgTxt = `${Number(m.xg[0]).toFixed(2)} : ${Number(m.xg[1]).toFixed(2)}`;
    const mid = hasScore
      ? `<div class="xg score-live">${m.hs} – ${m.as}<small>score · xG ${xgTxt}</small></div>`
      : `<div class="xg">${xgTxt}<small>xG · ${esc(O.t('pred.xg'))}</small></div>`;
    const wrH = (m.wr && m.wr[0] != null) ? `<b>${Math.round(m.wr[0] * 100)}%</b> ${esc(O.t('pred.winrate'))}` : `— ${esc(O.t('pred.winrate'))}`;
    const wrA = (m.wr && m.wr[1] != null) ? `<b>${Math.round(m.wr[1] * 100)}%</b> ${esc(O.t('pred.winrate'))}` : `— ${esc(O.t('pred.winrate'))}`;
    const mk = MK_ORDER.map(code => {
      const v = m.mk[code];
      if (v == null) return '';
      const cls = (v >= 0.7 ? ' hot' : '') + (code === m.pick[0] ? ' picked' : '');
      return `<div class="mk${cls}"><span>${esc(O.marketName(code))}</span><b>${Math.round(v * 100)}%</b></div>`;
    }).join('');
    const cs = (m.cs || []).map(row => `<span class="cs">${esc(row[0])}<small>${Math.round(row[1] * 100)}%</small></span>`).join('');
    const isOpen = state.open.has(m.id);
    const safestChip = p >= minP ? `<span class="chip safest">★ ${esc(O.t('pred.safest.badge'))}</span>` : '';
    return `<article class="mcard${isOpen ? ' open' : ''}" data-id="${esc(m.id)}" style="--d:${Math.min(i, 10) * 35}ms">` +
      `<div class="mcard-top">` +
        `<span class="time">${esc(O.eatTime(m.ts))}</span><span class="tz">EAT</span>` +
        `<span class="comp">${esc(O.countryName(m.c))} · ${esc(O.compName(m.l))}</span>` +
        `<span class="chip ${stCls}">${esc(O.statusLabel(m.st))}</span>${safestChip}` +
        `<span class="fx">${esc(m.id)}</span>` +
      `</div>` +
      `<div class="mcard-body">` +
        `<div class="team home"><div class="team-name">${esc(m.h)}</div><div class="team-sub">${wrH}</div></div>` +
        `<div class="mid">${mid}</div>` +
        `<div class="team away"><div class="team-name">${esc(m.a)}</div><div class="team-sub">${wrA}</div></div>` +
      `</div>` +
      `<div class="mcard-pick">` +
        `<div><span class="pk-label">${esc(O.t('pred.topPick'))}</span><span class="pk-name">${esc(O.marketName(m.pick[0]))}</span></div>` +
        `<div class="pk-bar"><div class="pk-bar-line"><span class="ascii-anim" data-p="${p}" data-w="12">${O.asciiBar(0, 12)}</span><span class="pk-prob">${O.pct(p)}</span></div></div>` +
      `</div>` +
      `<div class="mcard-foot">` +
        `<span class="coverage">${esc(O.t(m.cov === 2 ? 'pred.coverage.full' : 'pred.coverage.base'))}</span>` +
        `<button class="mk-toggle" type="button" data-mk="${esc(m.id)}" aria-expanded="${isOpen ? 'true' : 'false'}"><span>${esc(O.t(isOpen ? 'pred.hideMarkets' : 'pred.markets'))}</span> <span class="plus">[${isOpen ? '−' : '+'}]</span></button>` +
      `</div>` +
      `<div class="collapse mk-collapse${isOpen ? 'open' : ''}"><div class="collapse-in"><div class="markets">` +
        `<div class="mk-title">${esc(O.t('pred.allmarkets'))}</div><div class="mk-grid">${mk}</div>` +
        `<div class="mk-title">${esc(O.t('pred.cs'))}</div><div class="cs-row">${cs}</div>` +
      `</div></div></div>` +
    `</article>`;
  }

  function filtered() {
    const idx = state.index, doc = state.doc;
    if (!doc) return [];
    const minP = (idx && idx.safestMin) || 0.68;
    let list = (doc.matches || []).slice();
    if (state.league !== 'all') list = list.filter(m => leagueKey(m) === state.league);
    if (state.safest) list = list.filter(m => m.pick[1] >= minP).sort((a, b) => b.pick[1] - a.pick[1]);
    return list;
  }

  function renderBoard() {
    const idx = state.index;
    $('#boardWrap').style.display = state.live ? '' : 'none';
    if (!idx) return;
    $('#boardDate').textContent = O.fmtDate(state.day);
    const board = $('#board');
    if (state.error || !state.doc) {
      $('#boardCounts').textContent = '';
      $('#boardUpdated').textContent = '';
      $('#boardNotes').innerHTML = '';
      board.innerHTML = `<div class="err-box"><h3>${esc(O.t('error.title'))}</h3><p>${esc(O.t('error.body'))}</p>` +
        `<button class="btn" type="button" data-retry><span>${esc(O.t('retry'))}</span><span class="arr">↻</span></button></div>`;
      $('#loadMoreWrap').style.display = 'none';
      return;
    }
    const doc = state.doc;
    const minP = idx.safestMin || 0.68;
    const list = filtered();
    $('#boardCounts').innerHTML = state.safest
      ? `<b>${list.length}</b> ${esc(O.t('pred.safest.badge').toLowerCase())} <span class="dim">/</span> <b>${doc.mod}</b> ${esc(O.t('pred.modelled'))} <span class="dim">/</span> <b>${doc.fx}</b> ${esc(O.t('pred.fixtures'))}`
      : `<b>${doc.mod}</b> ${esc(O.t('pred.modelled'))} <span class="dim">/</span> <b>${doc.fx}</b> ${esc(O.t('pred.fixtures'))}`;
    $('#boardUpdated').textContent = O.t('pred.updatedAt', { t: O.eatTime(doc.updatedAt || idx.generatedAt) });

    let notes = '';
    if (doc.retro) notes += `<div class="retro-note">◷ ${esc(O.t('pred.retro'))}</div>`;
    if (doc.date === idx.today && doc.unmod > 0) notes += `<div class="unmod-note">▢ ${esc(O.t('pred.unmod', { n: doc.unmod }))}</div>`;
    $('#boardNotes').innerHTML = notes;

    if (!list.length) {
      const isS = state.safest;
      board.innerHTML = `<div class="empty-state"><span class="es-glyph">Ω</span>` +
        `<h3>${esc(O.t(isS ? 'pred.empty.safest.title' : 'pred.empty.title'))}</h3>` +
        `<p>${esc(O.t(isS ? 'pred.empty.safest.body' : 'pred.empty.body'))}</p></div>`;
      $('#loadMoreWrap').style.display = 'none';
      return;
    }
    const shown = list.slice(0, state.limit);
    board.innerHTML = shown.map((m, i) => cardHTML(m, i, minP)).join('');
    $$('.mcard .ascii-anim', board).forEach(el => O.animateAsciiBar(el, parseFloat(el.dataset.p), parseInt(el.dataset.w || '12', 10)));

    const more = list.length - shown.length;
    if (more > 0) {
      $('#loadMoreWrap').style.display = '';
      $('#loadMoreCount').textContent = '· ' + O.t('pred.remaining', { n: more });
    } else {
      $('#loadMoreWrap').style.display = 'none';
    }

    if (state.first && state.open.size) {
      const first = Array.from(state.open)[0];
      const el = board.querySelector('.mcard[data-id="' + (window.CSS && CSS.escape ? CSS.escape(first) : first) + '"]');
      if (el) {
        setTimeout(() => {
          const y = el.getBoundingClientRect().top + window.scrollY - 190;
          window.scrollTo({ top: Math.max(0, y), behavior: 'smooth' });
        }, 350);
      }
    }
  }

  /* --------------------------------------------------------------- news */
  async function renderNews() {
    const panel = $('#newsPanel');
    panel.style.display = state.news ? '' : 'none';
    if (!state.news) return;
    const box = $('#predNews');
    if (!state.newsData) {
      try { state.newsData = await O.fetchJSON('data/news.json'); } catch (e) { state.newsData = { items: [] }; }
    }
    const notes = O.autoNotes(state.index, state.doc);
    const rss = (state.newsData.items || []).slice(0, 8);
    const stamp = state.doc && state.doc.updatedAt ? O.eatTime(state.doc.updatedAt) : O.eatTime((state.index && state.index.generatedAt) || new Date().toISOString());
    const html = notes.map(n => `<div class="news-row"><div class="news-time"><span class="tag">${esc(O.t(n.tag))}</span><span>${esc(stamp)} EAT</span></div>` +
      `<div><div class="news-title">${esc(n.text)}</div><div class="news-src">Ω OMEGA ENGINE</div></div></div>`).join('') +
      rss.map(it => `<div class="news-row"><div class="news-time"><span class="tag">${esc(O.t('note.news'))}</span><span>${esc(O.eatTime(it.d))} EAT</span></div>` +
        `<div><div class="news-title"><a href="${esc(it.u)}" target="_blank" rel="noopener noreferrer">${esc(it.t)}</a></div><div class="news-src">${esc(it.s)} · ${esc(O.fmtDate(String(it.d).slice(0, 10), { weekday: undefined, year: undefined }))}</div></div></div>`).join('');
    box.innerHTML = html || `<div class="empty-note">${esc(O.t('pred.news.empty'))}</div>`;
  }

  /* --------------------------------------------------------------- load */
  async function loadDay() {
    state.error = false;
    try {
      state.doc = await O.fetchJSON('data/days/' + state.day + '.json');
    } catch (e) {
      state.doc = null;
      state.error = true;
    }
    state.loading = false;
    renderControls();
    renderBoard();
    await renderNews();
  }

  async function goDay(d) {
    if (!d) return;
    state.day = d; state.limit = 24;
    writeURL();
    await loadDay();
  }

  async function refresh(manual) {
    const btn = $('#retryBtn');
    if (btn) { btn.classList.add('spin'); setTimeout(() => btn.classList.remove('spin'), 900); }
    try {
      const idx = await O.fetchJSON('data/index.json');
      const oldToday = state.index ? state.index.today : null;
      state.index = idx;
      if (state.day === oldToday && idx.today !== oldToday) state.day = idx.today;
      if (!state.day || !(idx.days || []).some(d => d.d === state.day)) state.day = idx.today;
      state.newsData = null;
      await loadDay();
      writeURL();
    } catch (e) {
      if (manual) { state.error = true; renderBoard(); }
    }
  }

  function bind() {
    $('#prevDay').addEventListener('click', () => { if (!state.index) return; goDay(O.addDays(state.day, -1)); });
    $('#nextDay').addEventListener('click', () => { if (!state.index) return; goDay(O.addDays(state.day, 1)); });
    $('#todayBtn').addEventListener('click', () => { if (state.index) goDay(state.index.today); });
    $('#dateInput').addEventListener('change', (e) => { if (e.target.value) goDay(e.target.value); });
    $('#dayStrip').addEventListener('click', (e) => {
      const chip = e.target.closest('.day-chip');
      if (chip) goDay(chip.dataset.d);
    });
    $('#leagueSelect').addEventListener('change', (e) => { state.league = e.target.value; state.limit = 24; writeURL(); renderBoard(); });
    $('#safestToggle').addEventListener('change', (e) => { state.safest = e.target.checked; state.limit = 24; writeURL(); renderBoard(); });
    $('#liveToggle').addEventListener('change', (e) => { state.live = e.target.checked; writeURL(); renderBoard(); });
    $('#newsToggle').addEventListener('change', (e) => { state.news = e.target.checked; writeURL(); renderNews(); });
    $('#retryBtn').addEventListener('click', () => refresh(true));
    $('#loadMore').addEventListener('click', () => { state.limit += 40; renderBoard(); });
    $('#board').addEventListener('click', (e) => {
      const rt = e.target.closest('[data-retry]');
      if (rt) { refresh(true); return; }
      const btn = e.target.closest('[data-mk]');
      if (!btn) return;
      const card = btn.closest('.mcard');
      if (!card) return;
      const id = card.dataset.id;
      const col = card.querySelector('.mk-collapse');
      const open = !col.classList.contains('open');
      col.classList.toggle('open', open);
      card.classList.toggle('open', open);
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
      btn.innerHTML = `<span>${esc(O.t(open ? 'pred.hideMarkets' : 'pred.markets'))}</span> <span class="plus">[${open ? '−' : '+'}]</span>`;
      if (open) state.open.add(id); else state.open.delete(id);
    });
    document.addEventListener('omega:lang', () => {
      renderControls();
      renderBoard();
      renderNews();
    });
  }

  async function start() {
    readURL();
    bind();
    try {
      state.index = await O.fetchJSON('data/index.json');
    } catch (e) {
      state.error = true;
      renderBoard();
      return;
    }
    if (!state.day || !(state.index.days || []).some(d => d.d === state.day)) state.day = state.index.today;
    await loadDay();
    state.first = false;
    writeURL();
    setInterval(async () => {
      try {
        const idx = await O.fetchJSON('data/index.json');
        if (!state.index || idx.generatedAt !== state.index.generatedAt || idx.today !== state.index.today) {
          const oldToday = state.index.today;
          state.index = idx;
          if (state.day === oldToday && idx.today !== oldToday) state.day = idx.today;
          if (!(idx.days || []).some(d => d.d === state.day)) state.day = idx.today;
          state.newsData = null;
          await loadDay();
          writeURL();
        }
      } catch (e) { /* keep last good view */ }
    }, 60000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
