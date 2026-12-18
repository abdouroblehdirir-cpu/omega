/* Ω OMEGA · Home page */
(function () {
  'use strict';
  const O = window.OMEGA;
  const $ = O.$;
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const state = { index: null, doc: null, news: [], open: { picks: false, news: false }, loadedAt: null };

  function clock() {
    const c = $('#heroClock');
    if (c) c.textContent = O.eatDate().toISOString().slice(11, 19);
  }

  async function loadAll() {
    const [idx, news] = await Promise.all([
      O.fetchJSON('data/index.json'),
      O.fetchJSON('data/news.json').catch(() => ({ items: [] }))
    ]);
    state.index = idx;
    state.news = news.items || [];
    if (!state.doc || (state.doc.date !== idx.today)) {
      state.doc = await O.fetchJSON('data/days/' + idx.today + '.json');
    } else {
      // refresh today's doc if index changed
      if (state.loadedAt !== idx.generatedAt) state.doc = await O.fetchJSON('data/days/' + idx.today + '.json');
    }
    state.loadedAt = idx.generatedAt;
    render();
  }

  function pickRow(m, i) {
    const href = 'prediction-center.html?d=' + encodeURIComponent(state.index.today) + '&safest=1&match=' + encodeURIComponent(m.id);
    const p = m.pick[1];
    return `<a class="pick-row rv" style="--i:${Math.min(i, 8)}" href="${href}" title="${esc(O.t('home.scroll.picks'))}">` +
      `<span class="rk">${String(i + 1).padStart(2, '0')}</span>` +
      `<span class="pick-teams">${esc(m.h)} <span class="mut">vs</span> ${esc(m.a)}<small>${esc(O.countryName(m.c))} · ${esc(O.compName(m.l))} · ${esc(O.eatTime(m.ts))} EAT</small></span>` +
      `<span class="pick-name">${esc(O.marketName(m.pick[0]))}</span>` +
      `<span class="pick-bar"><span class="ascii-anim" data-p="${p}" data-w="10">${O.asciiBar(0, 10)}</span></span>` +
      `<span class="pick-prob">${O.pct(p)}</span></a>`;
  }

  function newsRow(n, isAuto) {
    if (isAuto) {
      return `<div class="news-row"><div class="news-time"><span class="tag">${esc(O.t(n.tag))}</span><span>${esc(O.eatTime(state.doc.updatedAt))} EAT</span></div>` +
        `<div><div class="news-title">${esc(n.text)}</div><div class="news-src">Ω OMEGA ENGINE</div></div></div>`;
    }
    return `<div class="news-row"><div class="news-time"><span class="tag">${esc(O.t('note.news'))}</span><span>${esc(O.eatTime(n.d))} EAT</span></div>` +
      `<div><div class="news-title"><a href="${esc(n.u)}" target="_blank" rel="noopener noreferrer">${esc(n.t)}</a></div><div class="news-src">${esc(n.s)}</div></div></div>`;
  }

  function render() {
    const idx = state.index, doc = state.doc;
    if (!idx || !doc) return;
    const minP = idx.safestMin || 0.68;

    // stats
    const ts = idx.todayStats || {};
    const setNum = (sel, v) => { const el = $(sel); if (el && el.dataset.v !== String(v)) { el.dataset.v = String(v); O.animateNumber(el, v, { dur: 1100 }); } };
    setNum('#stMatches', ts.matches || 0);
    setNum('#stFixtures', ts.fixtures || 0);
    setNum('#stHit', ts.hit || 0);
    setNum('#stMiss', ts.miss || 0);
    $('#statDate').textContent = O.fmtDate(idx.today) + ' · ' + O.eatTime(idx.generatedAt) + ' EAT';

    // safest picks
    const picks = (doc.matches || []).filter(m => m.pick[1] >= minP).sort((a, b) => b.pick[1] - a.pick[1]);
    const top = picks.slice(0, 8);
    $('#picksCount').textContent = picks.length;
    $('#picksList').innerHTML = top.length
      ? top.map((m, i) => pickRow(m, i)).join('')
      : `<div class="empty-note">${esc(O.t('home.picks.empty'))}</div>`;
    $('#picksNote').textContent = O.t('home.picks.note', { p: Math.round(minP * 100) });
    $('#picksToggleLabel').textContent = O.t(state.open.picks ? 'home.picks.hide' : 'home.picks.show');
    $('#picksPlus').textContent = state.open.picks ? '[−]' : '[+]';

    // news
    const auto = O.autoNotes(idx, doc);
    const rss = state.news.slice(0, 5);
    const rows = auto.map(n => newsRow(n, true)).concat(rss.map(n => newsRow(n, false)));
    $('#newsCount').textContent = rows.length;
    $('#newsList').innerHTML = rows.length ? rows.join('') : `<div class="empty-note">${esc(O.t('home.news.empty'))}</div>`;
    $('#newsToggleLabel').textContent = O.t(state.open.news ? 'home.news.hide' : 'home.news.show');
    $('#newsPlus').textContent = state.open.news ? '[−]' : '[+]';

    O.observeReveals($('#picksList'));
  }

  function bindToggle(btnSel, panelSel, key) {
    const btn = $(btnSel), panel = $(panelSel);
    if (!btn || !panel) return;
    btn.addEventListener('click', () => {
      state.open[key] = !state.open[key];
      panel.classList.toggle('open', state.open[key]);
      btn.setAttribute('aria-expanded', state.open[key] ? 'true' : 'false');
      render();
    });
  }

  async function start() {
    clock(); setInterval(clock, 1000);
    bindToggle('#picksToggle', '#picksPanel', 'picks');
    bindToggle('#newsToggle', '#newsPanel', 'news');
    document.addEventListener('omega:lang', render);
    try {
      await loadAll();
    } catch (e) {
      $('#picksList').innerHTML = `<div class="empty-note">${esc(O.t('error.title'))} ${esc(O.t('error.body'))}</div>`;
      $('#newsList').innerHTML = `<div class="empty-note">${esc(O.t('error.title'))}</div>`;
    }
    setInterval(async () => {
      try {
        const idx = await O.fetchJSON('data/index.json');
        if (!state.index || idx.generatedAt !== state.index.generatedAt || idx.today !== state.index.today) await loadAll();
      } catch (e) { /* keep the last good view */ }
    }, 60000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
