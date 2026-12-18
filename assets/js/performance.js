/* Ω OMEGA · Performance page */
(function () {
  'use strict';
  const O = window.OMEGA;
  const $ = O.$;
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const state = { perf: null, index: null, chartRaf: 0 };

  function famRows(rows) {
    const head = `<div class="tr th fam"><span>${esc(O.t('perf.col.family'))}</span><span>${esc(O.t('perf.col.n'))}</span><span></span><span class="r">${esc(O.t('perf.col.rate'))}</span></div>`;
    if (!rows || !rows.length) return head + `<div class="empty-note">${esc(O.t('perf.empty'))}</div>`;
    return head + rows.map(r => {
      const rate = r.rate != null ? r.rate : 0;
      return `<div class="tr fam"><span>${esc(O.familyLabel(r.f))}</span><span class="dim">${r.n}</span>` +
        `<span class="ascii-anim" data-p="${rate}" data-w="10">${O.asciiBar(0, 10)}</span>` +
        `<span class="r num">${r.rate != null ? O.pct(r.rate) : '—'}</span></div>`;
    }).join('');
  }

  function calRows(rows, backtest) {
    const head = `<div class="tr th cal"><span>${esc(O.t('perf.calib.bucket'))}</span><span>${esc(O.t('perf.col.n'))}</span><span>${esc(O.t('perf.calib.actual'))}</span><span class="r">${esc(O.t('perf.calib.pred'))}</span></div>`;
    if (!rows || !rows.length) return head + `<div class="empty-note">${esc(O.t('perf.empty'))}</div>`;
    return head + rows.map(r =>
      `<div class="tr cal"><span>${Math.round(r.lo * 100)}–${Math.round(r.hi * 100)}%</span><span class="dim">${r.n}</span>` +
      `<span class="ascii-anim" data-p="${r.actual}" data-w="10">${O.asciiBar(0, 10)}</span>` +
      `<span class="r"><span class="num">${O.pct(r.actual)}</span> <span class="dim" style="font-size:10px">/ ${O.pct(r.pred)}</span></span></div>`
    ).join('');
  }

  function recentRows(rows) {
    if (!rows || !rows.length) return `<div class="empty-note">${esc(O.t('perf.ledger.wait'))}</div>`;
    return `<div class="tr th" style="grid-template-columns:86px minmax(0,1fr) 62px 56px 64px"><span>${esc(O.t('perf.col.family'))}</span><span></span><span>${esc(O.t('pred.topPick'))}</span><span class="r">${esc(O.t('pred.allmarkets'))}</span><span class="r"></span></div>` +
      rows.map(r => {
        const stamp = r.s === 'hit' ? `<span class="hit-stamp">${esc(O.t('perf.hit'))}</span>` : `<span class="hit-stamp miss">${esc(O.t('perf.miss'))}</span>`;
        return `<div class="recent-row"><span class="dim" style="font-family:var(--pix);font-size:9px;letter-spacing:.04em">${esc(O.fmtDate(r.d, { weekday: undefined, year: undefined }))}</span>` +
          `<span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"><b>${esc(r.h)} vs ${esc(r.a)}</b><small class="mut rc-comp"> · ${esc(O.compName(r.l))}</small></span>` +
          `<span class="rc-pick" style="font-family:var(--pix);font-size:8.5px;letter-spacing:.04em">${esc(O.marketName(r.k))}</span>` +
          `<span class="r rc-conf num" style="font-family:var(--disp);font-size:20px">${O.pct(r.p)}</span>` +
          `<span class="r">${stamp}${r.score ? ` <small class="mut" style="font-family:var(--mono);margin-left:4px">${esc(r.score)}</small>` : ''}</span></div>`;
      }).join('');
  }

  function btGrid(b) {
    if (!b) return `<div class="bt-cell" style="grid-column:1/-1"><span class="k">Ω</span><span class="v" style="font-size:22px">${esc(O.t('perf.bt.wait'))}</span></div>`;
    const cell = (k, v) => `<div class="bt-cell"><span class="k">${esc(k)}</span><span class="v">${v}</span></div>`;
    return cell(O.t('perf.bt.model'), esc(b.preset)) +
      cell(O.t('perf.bt.temp'), Number(b.T).toFixed(2)) +
      cell(O.t('perf.bt.n'), O.num(b.n)) +
      cell(O.t('perf.bt.ll'), Number(b.logLoss).toFixed(3)) +
      cell(O.t('perf.bt.acc'), O.pct(b.accuracy)) +
      cell(O.t('perf.bt.brier'), Number(b.brier).toFixed(3)) +
      cell(O.t('perf.bt.top'), b.topPick && b.topPick.rate != null ? O.pct(b.topPick.rate) + `<small>${b.topPick.hits}/${b.topPick.n}</small>` : '—') +
      cell(O.t('perf.bt.topconf'), b.topPick && b.topPick.avgConf != null ? O.pct(b.topPick.avgConf) : '—') +
      cell(O.t('perf.bt.window'), `<span style="font-size:20px">${esc((b.window.from || '').slice(5))} → ${esc((b.window.to || '').slice(5))}</span>`);
  }

  /* ------------------------------------------------------------- chart */
  function drawChart(progress) {
    const daily = (state.perf && state.perf.ledger && state.perf.ledger.daily) || [];
    const canvas = $('#perfChart');
    if (!canvas) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const cw = canvas.clientWidth || 800, ch = canvas.clientHeight || 280;
    if (canvas.width !== Math.round(cw * dpr) || canvas.height !== Math.round(ch * dpr)) {
      canvas.width = Math.round(cw * dpr); canvas.height = Math.round(ch * dpr);
    }
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cw, ch);
    const pad = { l: 42, r: 10, t: 14, b: 26 };
    const w = Math.max(10, cw - pad.l - pad.r), h = Math.max(10, ch - pad.t - pad.b);
    const n = Math.max(1, daily.length);
    ctx.font = '9px "Silkscreen", monospace';
    ctx.textBaseline = 'middle';
    [0, .25, .5, .75, 1].forEach(v => {
      const y = Math.round(pad.t + h * (1 - v)) + .5;
      ctx.strokeStyle = 'rgba(255,255,255,.12)';
      ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(pad.l + w, y); ctx.stroke();
      ctx.fillStyle = '#777';
      ctx.fillText(Math.round(v * 100) + '%', 2, y);
    });
    const slot = w / n;
    const bw = Math.max(3, Math.floor(slot * 0.6));
    daily.forEach((d, i) => {
      const x = Math.round(pad.l + i * slot + (slot - bw) / 2);
      if (d.n > 0 && d.rate != null) {
        const bh = Math.max(2, h * d.rate * progress);
        ctx.fillStyle = d.rate >= 0.5 ? '#fff' : 'rgba(255,255,255,.5)';
        ctx.fillRect(x, Math.round(pad.t + h - bh), bw, Math.round(bh));
      } else {
        ctx.fillStyle = 'rgba(255,255,255,.2)';
        ctx.fillRect(x, Math.round(pad.t + h - 2), bw, 2);
      }
    });
    const pts = [];
    daily.forEach((d, i) => { if (d.cum != null) pts.push([pad.l + i * slot + slot / 2, pad.t + h * (1 - d.cum)]); });
    const maxPts = Math.max(0, Math.ceil(pts.length * progress));
    if (pts.length > 1 && maxPts > 1) {
      ctx.strokeStyle = '#fff';
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      for (let i = 0; i < maxPts; i++) {
        const p = pts[i];
        if (i === 0) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]);
      }
      ctx.stroke();
      const hp = pts[maxPts - 1];
      ctx.fillStyle = '#fff';
      ctx.fillRect(Math.round(hp[0] - 2), Math.round(hp[1] - 2), 4, 4);
    }
    ctx.fillStyle = '#777';
    ctx.textBaseline = 'top';
    daily.forEach((d, i) => {
      if (i % 5 === 0 || i === n - 1) {
        const label = d.d.slice(8, 10) + '/' + d.d.slice(5, 7);
        const tw = ctx.measureText(label).width;
        const x = pad.l + i * slot + slot / 2;
        ctx.fillText(label, Math.min(cw - tw - 2, Math.max(2, x - tw / 2)), pad.t + h + 8);
      }
    });
  }

  function animateChart() {
    cancelAnimationFrame(state.chartRaf);
    const start = performance.now();
    const step = (now) => {
      const k = Math.min(1, (now - start) / 1100);
      drawChart(1 - Math.pow(1 - k, 3));
      if (k < 1) state.chartRaf = requestAnimationFrame(step);
    };
    state.chartRaf = requestAnimationFrame(step);
  }

  /* ------------------------------------------------------------ render */
  function render() {
    const p = state.perf;
    if (!p) return;
    const led = p.ledger || {};
    $('#pfRate').textContent = led.hitRate != null ? O.pct(led.hitRate) : '—';
    $('#pfRateNote').textContent = led.settled ? `${led.hits} / ${led.settled}` : '';
    O.animateNumber($('#pfSettled'), led.settled || 0);
    O.animateNumber($('#pfHits'), led.hits || 0);
    O.animateNumber($('#pfMisses'), led.misses || 0);
    O.animateNumber($('#pfPending'), led.pending || 0);

    const daily = led.daily || [];
    const hasAny = daily.some(d => d.n > 0);
    $('#chartWait').style.display = hasAny ? 'none' : '';
    animateChart();

    $('#famTable').innerHTML = famRows(led.byFamily || []);
    $('#calTable').innerHTML = calRows(led.calibration || []);
    $('#recentList').innerHTML = recentRows(led.recent || []);
    $('#btGrid').innerHTML = btGrid(p.backtest);
    $('#btFam').innerHTML = p.backtest && p.backtest.byMarket && p.backtest.byMarket.length
      ? `<div class="mk-title" style="margin-top:0">${esc(O.t('perf.families'))} · ${esc(O.t('perf.backtest'))}</div>` + famRows(p.backtest.byMarket)
      : '';
    O.observeReveals($('#famTable'));
    O.observeReveals($('#calTable'));
  }

  async function start() {
    document.addEventListener('omega:lang', render);
    try {
      state.perf = await O.fetchJSON('data/performance.json');
    } catch (e) {
      $('#btGrid').innerHTML = `<div class="bt-cell" style="grid-column:1/-1"><span class="k">Ω</span><span class="v" style="font-size:22px">${esc(O.t('error.title'))} ${esc(O.t('error.body'))}</span></div>`;
      return;
    }
    render();
    let rz = 0;
    window.addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(() => drawChart(1), 200); });
    setInterval(async () => {
      try {
        const fresh = await O.fetchJSON('data/performance.json');
        if (JSON.stringify(fresh).length && fresh.generatedAt !== state.perf.generatedAt) { state.perf = fresh; render(); }
      } catch (e) { /* keep last good view */ }
    }, 60000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
