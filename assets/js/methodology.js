/* Ω OMEGA · Methodology page */
(function () {
  'use strict';
  const O = window.OMEGA;
  const $ = O.$;
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const VIEWS = ['dc45', 'dc90', 'dc180', 'dc360', 'dc720', 'venue', 'form', 'attack', 'defence', 'elo', 'nb', 'base'];
  const state = { perf: null };

  function render() {
    const p = state.perf;
    const w = (p && p.weights) || {};
    const maxW = Math.max(0.01, ...VIEWS.map(k => Number(w[k]) || 0));
    $('#viewsGrid').innerHTML = VIEWS.map((k, i) => {
      const v = w[k];
      const wpct = v != null ? Math.round((Number(v) / maxW) * 100) : 0;
      return `<div class="view-card rv" style="--i:${i};--w:${wpct}%">` +
        `<div class="vh"><span class="vn">${esc(O.t('meth.v.' + k))}</span><span class="vw">${v != null ? '×' + Number(v).toFixed(1) : '—'}</span></div>` +
        `<p>${esc(O.t('meth.v.' + k + '.d'))}</p><div class="vbar"><i></i></div></div>`;
    }).join('');
    O.observeReveals($('#viewsGrid'));

    const meta = $('#methMeta');
    if (meta) {
      if (p && p.backtest) {
        const b = p.backtest;
        meta.textContent = `${O.t('perf.bt.model')}: ${p.preset} · ${O.t('perf.bt.temp')}: ${Number(p.temperature).toFixed(2)} · ` +
          `${O.t('perf.bt.ll')}: ${Number(b.logLoss).toFixed(3)} · ${O.t('perf.bt.top')}: ${O.pct(b.topPick.rate)} (${b.topPick.hits}/${b.topPick.n}) · ` +
          `${O.t('perf.bt.window')}: ${b.window.from} → ${b.window.to}`;
      } else {
        meta.textContent = O.t('perf.bt.wait');
      }
    }
  }

  function bindFaq() {
    const faq = $('#faq');
    if (!faq) return;
    faq.addEventListener('click', (e) => {
      const btn = e.target.closest('.faq-q');
      if (!btn) return;
      const item = btn.closest('.faq-item');
      const panel = item.querySelector('.faq-a');
      const open = !panel.classList.contains('open');
      // close siblings for a clean accordion
      faq.querySelectorAll('.faq-item').forEach(it => {
        if (it !== item) {
          it.querySelector('.faq-a').classList.remove('open');
          it.querySelector('.faq-q').setAttribute('aria-expanded', 'false');
        }
      });
      panel.classList.toggle('open', open);
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }

  async function start() {
    bindFaq();
    document.addEventListener('omega:lang', render);
    try {
      state.perf = await O.fetchJSON('data/performance.json');
    } catch (e) { state.perf = null; }
    render();
    setInterval(async () => {
      try {
        const fresh = await O.fetchJSON('data/performance.json');
        if (fresh.generatedAt !== (state.perf && state.perf.generatedAt)) { state.perf = fresh; render(); }
      } catch (e) { /* keep last good view */ }
    }, 120000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
