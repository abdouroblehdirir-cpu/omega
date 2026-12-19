/* Ω OMEGA - 2026 — render, tilt, ASCII film, events, countdown, boot. */
'use strict';
function renderPage() {
  if (!DATA) return;
  const renderer = ({ home: renderHome, predictions: renderPredictions, performance: renderPerformance }[PAGE]) || renderHome;
  app.innerHTML = renderer();
  observe(app); animateCounts(app); bindTilt(app);
}
function observe(root) {
  $$('.reveal:not(.in)', root).forEach(el => { if (reduce || !io) el.classList.add('in'); else io.observe(el); });
}
const io = 'IntersectionObserver' in window ? new IntersectionObserver(entries => {
  entries.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } });
}, { threshold: 0.06, rootMargin: '0px 0px -36px 0px' }) : null;

function animateCounts(root) {
  $$('[data-count]', root).forEach(el => {
    if (el.dataset.done) return; el.dataset.done = '1';
    const target = Number(el.dataset.count) || 0;
    if (reduce || target === 0) { el.textContent = target.toLocaleString(locale()); return; }
    const start = performance.now(), dur = 900, fmt = () => target.toLocaleString(locale());
    const step = now => { const k = Math.min(1, (now - start) / dur), eased = 1 - Math.pow(1 - k, 3); el.textContent = Math.round(target * eased).toLocaleString(locale()); if (k < 1) requestAnimationFrame(step); else el.textContent = fmt(); };
    requestAnimationFrame(step);
  });
}
function bindTilt(root) {
  if (reduce) return;
  $$('.tilt', root).forEach(el => {
    if (el.dataset.tilt) return; el.dataset.tilt = '1';
    el.addEventListener('pointermove', e => {
      if (e.pointerType === 'touch') return;
      const r = el.getBoundingClientRect(); if (!r.width || !r.height) return;
      const px = (e.clientX - r.left) / r.width - 0.5, py = (e.clientY - r.top) / r.height - 0.5;
      el.classList.add('tilting');
      el.style.setProperty('--ry', (px * 7).toFixed(2) + 'deg');
      el.style.setProperty('--rx', (-py * 6).toFixed(2) + 'deg');
    });
    el.addEventListener('pointerleave', () => { el.classList.remove('tilting'); el.style.removeProperty('--rx'); el.style.removeProperty('--ry'); });
  });
}

/* ---------- refresh countdown ---------- */
function nextSlot(now) {
  const d = new Date(now); d.setSeconds(0, 0);
  if (d.getMinutes() < 30) d.setMinutes(30); else d.setHours(d.getHours() + 1, 0, 0, 0);
  return d.getTime();
}
function syncAlways() {
  const sw = $('#always-switch'); if (!sw) return;
  sw.setAttribute('aria-checked', String(state.alwaysOn));
  const sub = $('#always-sub'), label = $('#countdown-label'), cd = $('#countdown'), bar = $('#refresh-bar i');
  if (sub) sub.textContent = t(state.alwaysOn ? 'footAlwaysSub' : 'footPausedSub');
  if (label) label.textContent = t(state.alwaysOn ? 'footNext' : 'footPaused');
  if (!state.alwaysOn) { if (cd) cd.textContent = t('footPaused'); if (bar) bar.style.setProperty('--p', 0); return; }
  if (!state.nextRefresh || state.nextRefresh <= Date.now()) state.nextRefresh = nextSlot(Date.now());
  tickCountdown();
}
function tickCountdown() {
  if (!state.alwaysOn) return;
  const cd = $('#countdown'), bar = $('#refresh-bar i'); if (!cd) return;
  const now = Date.now(); if (!state.nextRefresh) state.nextRefresh = nextSlot(now);
  let rem = state.nextRefresh - now;
  if (rem <= 0) { if (!state.refreshing) autoRefresh(); state.nextRefresh = nextSlot(now); rem = state.nextRefresh - now; }
  cd.textContent = String(Math.floor(rem / 60000)).padStart(2, '0') + ':' + String(Math.floor((rem % 60000) / 1000)).padStart(2, '0');
  if (bar) bar.style.setProperty('--p', String(Math.max(0, Math.min(1, 1 - rem / 1800000))));
}
async function autoRefresh() {
  if (state.refreshing) return;
  state.refreshing = true;
  const wrapper = $('.refresh-track'); wrapper?.classList.add('loading');
  const oldData = DATA, old = DATA?.updatedAt;
  const ok = await load();
  state.refreshing = false; wrapper?.classList.remove('loading');
  if (!ok && oldData) DATA = oldData;
  updateFootStatus();
  if (ok && DATA && DATA.updatedAt !== old) renderPage();
}

/* ---------- loading and error ---------- */
function renderError() {
  renderChrome(); updateFootStatus();
  app.innerHTML = `<div class="page"><section class="page-hero"><div class="page-copy"><div class="eyebrow"><span class="tag pink">!</span>Ω OMEGA - 2026</div>${display([t('errorTitle')])}<p class="lede">${esc(t('errorBody'))}</p><div class="hero-actions"><button class="btn" id="retry">${esc(t('retry'))} <span class="arr">↻</span></button></div></div><div class="stage" aria-hidden="true"><div class="stage-grid"></div><div class="orbit o1"></div><div class="orbit o2"></div><div class="boot-omega">Ω</div></div></section></div>`;
  $('#retry')?.addEventListener('click', async () => {
    app.innerHTML = `<div class="boot"><div class="boot-omega">Ω</div><div class="boot-line"><span></span></div><p>${esc(t('loading'))}</p></div>`;
    DATA = undefined; await load(); updateFootStatus();
    if (DATA) { renderPage(); syncAlways(); } else renderError();
  });
}

/* ---------- background ASCII film ---------- */
function hexA(hex, a) { const n = parseInt(hex.replace('#', ''), 16); return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`; }
function initFilm() {
  const c = $('#ascii-film'); if (!c) return;
  const ctx = c.getContext('2d'); if (!ctx) return;
  const chars = '0123456789Σ∆∑∏√∞∫≈≠±×÷πΩαβλμXYZABCDEFGHIJKLMNOPQRSTUVWXYZ+=<>/';
  const rand = (a, b) => a + Math.random() * (b - a);
  let W = 0, H = 0, glyphs = [], streaks = [], last = 0, prev = 0;
  const makeGlyph = anyY => ({
    x: rand(0, W), y: anyY ? rand(0, H) : H + rand(20, 90), size: rand(28, 62), color: PALETTE[Math.floor(Math.random() * PALETTE.length)],
    alpha: rand(0.26, 0.58), speed: rand(5, 15), drift: rand(3, 11), phase: rand(0, 6.28), ch: chars[Math.floor(Math.random() * chars.length)], swap: rand(1.2, 4.2)
  });
  const build = () => {
    const vw = window.innerWidth, vh = window.innerHeight, sc = vw < 700 ? 0.44 : 0.5;
    W = c.width = Math.max(220, Math.round(vw * sc)); H = c.height = Math.max(220, Math.round(vh * sc));
    c.style.width = vw + 'px'; c.style.height = vh + 'px';
    const count = vw < 700 ? 15 : Math.round(Math.min(34, Math.max(22, (vw * vh) / 52000)));
    glyphs = Array.from({ length: count }, () => makeGlyph(true));
    streaks = Array.from({ length: 6 }, (_, i) => ({ x: rand(-W, W), y: rand(0, H), w: rand(W * 0.08, W * 0.28), h: rand(1.2, 2.6), v: rand(14, 34), c: PALETTE[i % PALETTE.length], a: rand(0.07, 0.17) }));
  };
  const draw = tm => {
    const dt = prev ? Math.min(0.08, (tm - prev) / 1000) : 0; prev = tm;
    ctx.clearRect(0, 0, W, H);
    for (const b of streaks) {
      if (!reduce && !document.hidden) { b.x += b.v * dt; if (b.x > W + b.w) b.x = -b.w; }
      const g = ctx.createLinearGradient(b.x, 0, b.x + b.w, 0);
      g.addColorStop(0, hexA(b.c, 0)); g.addColorStop(0.5, hexA(b.c, b.a)); g.addColorStop(1, hexA(b.c, 0));
      ctx.fillStyle = g; ctx.fillRect(b.x, b.y, b.w, b.h);
    }
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    for (let i = 0; i < glyphs.length; i++) {
      const g = glyphs[i];
      if (!reduce && !document.hidden) {
        g.y -= g.speed * dt; g.x += Math.sin(tm * 0.00045 + g.phase) * g.drift * dt; g.swap -= dt;
        if (g.swap <= 0) { g.ch = chars[Math.floor(Math.random() * chars.length)]; g.swap = rand(1.2, 4.2); }
        if (g.y < -50) { glyphs[i] = makeGlyph(false); continue; }
        if (g.x < -40) g.x = W + 40; if (g.x > W + 40) g.x = -40;
      }
      const pulse = 0.65 + 0.35 * Math.sin(tm * 0.0009 + g.phase);
      ctx.font = `bold ${g.size}px "VT323", monospace`;
      ctx.fillStyle = hexA(g.color, (g.alpha * pulse).toFixed(3));
      ctx.fillText(g.ch, g.x, g.y);
    }
  };
  const loop = tm => { if (tm - last > 42) { draw(tm); last = tm; } requestAnimationFrame(loop); };
  build();
  let rt; window.addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(() => { build(); if (reduce) draw(0); }, 160); });
  if (reduce) draw(0); else requestAnimationFrame(loop);
}

/* ---------- scroll effects ---------- */
function initScrollFx() {
  const bar = $('#scroll-progress');
  const update = () => {
    const top = window.scrollY || document.documentElement.scrollTop;
    const max = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
    if (bar) bar.style.transform = `scaleX(${Math.min(1, Math.max(0, top / max)).toFixed(4)})`;
    $('.topbar')?.classList.toggle('scrolled', top > 12);
  };
  update(); window.addEventListener('scroll', update, { passive: true }); window.addEventListener('resize', update);
}

/* ---------- events ---------- */
document.addEventListener('click', e => {
  const nav = e.target.closest('a[data-nav]');
  if (nav) {
    const href = nav.getAttribute('href');
    if (href && !nav.target && !e.metaKey && !e.ctrlKey && !e.shiftKey) {
      e.preventDefault(); document.body.classList.add('page-out');
      setTimeout(() => { window.location.href = href; }, reduce ? 0 : 210);
    }
    return;
  }
  if (e.target.closest('[data-search-clear]')) {
    state.query = ''; state.limit = 12;
    const inp = $('#search'); if (inp) { inp.value = ''; inp.focus(); }
    const clear = $('[data-search-clear]'); if (clear) clear.hidden = true;
    refreshBoard(); return;
  }
  const acc = e.target.closest('[data-acc]');
  if (acc) {
    const id = acc.dataset.acc, fold = $('#acc-' + id); if (!fold) return;
    const open = fold.classList.toggle('open'); acc.setAttribute('aria-expanded', String(open));
    if (id === 'pred-live' || id === 'pred-news') {
      const key = id === 'pred-live' ? 'liveOpen' : 'newsOpen', chipKey = id === 'pred-live' ? 'live' : 'news';
      state[key] = open; const chip = $(`[data-choice="${chipKey}"]`); chip?.classList.toggle('on', open); chip?.setAttribute('aria-pressed', String(open));
    }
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
    if (next) setDate(next.date);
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
    if ((k === 'live' && state.liveOpen) || (k === 'news' && state.newsOpen)) {
      setTimeout(() => { $('#acc-' + (k === 'live' ? 'pred-live' : 'pred-news'))?.closest('.acc-section')?.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' }); }, 80);
    }
    return;
  }
  const entry = e.target.closest('[data-today-entry]');
  if (entry) {
    state.date = DATA.today.date; state.competition = entry.dataset.comp || ''; state.query = ''; state.safeOnly = false; state.limit = 12; renderPage();
    setTimeout(() => { $('#board-wrap')?.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' }); }, 50);
    return;
  }
  if (e.target.closest('[data-more]')) { state.limit += 12; refreshBoard(); return; }
  if (e.target.closest('[data-top]')) { window.scrollTo({ top: 0, behavior: reduce ? 'auto' : 'smooth' }); return; }
});
document.addEventListener('change', e => {
  if (e.target.id === 'day') { setDate(e.target.value); return; }
  if (e.target.id === 'league') { state.competition = e.target.value; state.limit = 12; refreshBoard(); }
});
let searchTimer = 0;
document.addEventListener('input', e => {
  if (e.target.id !== 'search') return;
  state.query = e.target.value || ''; state.limit = 12;
  const clear = $('[data-search-clear]'); if (clear) clear.hidden = !state.query;
  clearTimeout(searchTimer); searchTimer = setTimeout(refreshBoard, 110);
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    if (document.activeElement?.id === 'search' && state.query) {
      state.query = ''; document.activeElement.value = ''; state.limit = 12;
      const clear = $('[data-search-clear]'); if (clear) clear.hidden = true;
      refreshBoard(); return;
    }
    $('#nav')?.classList.remove('open'); $('#menu')?.classList.remove('open'); $('#menu')?.setAttribute('aria-expanded', 'false');
  }
});

/* ---------- boot ---------- */
async function load() {
  try {
    const r = await fetch('./data/index.json?ts=' + Date.now(), { cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json();
    if (!Array.isArray(d.days) || !d.today) throw new Error('Invalid data');
    DATA = d;
    if (!state.dateInitialized) { state.date = DATA.today.date; state.dateInitialized = true; }
    else if (!dayData(state.date)) state.date = DATA.today.date;
    return true;
  } catch (err) { console.warn('OMEGA data load failed', err); DATA = null; return false; }
}
function init() {
  const legacy = { '#/home': 'index.html', '#/predictions': 'prediction-center.html', '#/performance': 'performance.html', '#/methodology': 'performance.html#methodology', '#/about': 'index.html' };
  if (legacy[location.hash] && PAGE === 'home') { location.replace(legacy[location.hash]); return; }
  renderChrome(); clockTick(); initFilm(); initScrollFx();
  setInterval(clockTick, 1000); setInterval(tickCountdown, 1000);
  load().then(ok => {
    updateFootStatus();
    if (ok) { renderPage(); } else { renderError(); }
    syncAlways(); initScrollFx();
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { clockTick(); tickCountdown(); } });
}
init();
