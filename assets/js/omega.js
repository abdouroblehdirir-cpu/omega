/* Ω OMEGA - 2026 · shared front-end (no dependencies, no tracking) */
(function () {
  'use strict';

  const EAT_MS = 3 * 3600 * 1000;
  const LANGS = ['en', 'fr'];
  let lang = 'en';
  try { lang = localStorage.getItem('omega.lang') || 'en'; } catch (e) { lang = 'en'; }
  if (!LANGS.includes(lang)) lang = 'en';

  /* ------------------------------------------------------------------ i18n */
  const LIB = window.OMEGA_I18N || { I18N: {}, COUNTRY_FR: {}, COMP_FR: {} };
  const I18N = LIB.I18N, COUNTRY_FR = LIB.COUNTRY_FR, COMP_FR = LIB.COMP_FR;

  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

  function t(key, vars) {
    const dict = I18N[lang] || I18N.en;
    let s = dict[key];
    if (s === undefined) s = I18N.en[key];
    if (s === undefined) s = key;
    if (vars) for (const k of Object.keys(vars)) s = s.split('{' + k + '}').join(String(vars[k]));
    return s;
  }

  function countryName(c) {
    if (!c) return '—';
    if (lang === 'fr') { const f = COUNTRY_FR[String(c).toLowerCase()]; if (f) return f; }
    return c;
  }
  function compName(l) {
    if (!l) return '';
    if (lang === 'fr') { const f = COMP_FR[String(l).toLowerCase()]; if (f) return f; }
    return l;
  }
  function marketName(code) { return t('mk.' + code); }
  function statusLabel(st) { return t('status.' + (st || 'NS')); }
  function familyLabel(f) { return t('perf.fam.' + f); }

  function eatDate(d) { return new Date((d ? new Date(d).getTime() : Date.now()) + EAT_MS); }
  function todayEAT() { return eatDate().toISOString().slice(0, 10); }
  function eatTime(ts) {
    const ms = new Date(ts).getTime();
    if (isNaN(ms)) return '--:--';
    return new Date(ms + EAT_MS).toISOString().slice(11, 16);
  }
  function eatStamp() { return eatDate().toISOString().slice(11, 16); }
  function parseDay(ds) { return new Date(ds + 'T12:00:00Z'); }
  function addDays(ds, n) {
    const d = parseDay(ds); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10);
  }
  function fmtDate(ds, opts) {
    const o = Object.assign({ weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' }, opts || {});
    try {
      const s = new Intl.DateTimeFormat(lang === 'fr' ? 'fr-FR' : 'en-GB', Object.assign({ timeZone: 'UTC' }, o)).format(parseDay(ds));
      return s.charAt(0).toUpperCase() + s.slice(1);
    } catch (e) { return ds; }
  }
  function fmtWeekday(ds) {
    try { return new Intl.DateTimeFormat(lang === 'fr' ? 'fr-FR' : 'en-GB', { weekday: 'short', timeZone: 'UTC' }).format(parseDay(ds)).replace('.', ''); }
    catch (e) { return ''; }
  }
  function fmtDayNum(ds) { return ds.slice(8, 10); }
  function pct(p, digits) { return (Math.round(p * 1000) / 10).toFixed(digits === 0 ? 0 : 1).replace('.0', '') + '%'; }
  function num(n) { try { return Number(n).toLocaleString(lang === 'fr' ? 'fr-FR' : 'en-GB'); } catch (e) { return String(n); } }

  function asciiBar(p, width) {
    const w = width || 12;
    const f = Math.max(0, Math.min(w, Math.round(p * w)));
    return '█'.repeat(f) + '░'.repeat(w - f);
  }

  async function fetchJSON(path) {
    const res = await fetch(path + (path.includes('?') ? '&' : '?') + 'v=' + Date.now(), { cache: 'no-store' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    return res.json();
  }

  /* ------------------------------------------------------------ animation */
  function animateNumber(el, to, opts) {
    const o = opts || {};
    const from = o.from || 0;
    const dur = o.dur || 900;
    const dec = o.decimals || 0;
    const suffix = o.suffix || '';
    const start = performance.now();
    if (el._raf) cancelAnimationFrame(el._raf);
    function frame(now) {
      const k = Math.min(1, (now - start) / dur);
      const e = 1 - Math.pow(1 - k, 3);
      const v = from + (to - from) * e;
      el.textContent = (dec ? v.toFixed(dec) : num(Math.round(v))) + suffix;
      if (k < 1) el._raf = requestAnimationFrame(frame);
    }
    el._raf = requestAnimationFrame(frame);
  }

  function animateAsciiBar(el, p, width) {
    const w = width || 12;
    if (el._barRaf) cancelAnimationFrame(el._barRaf);
    const start = performance.now();
    const dur = 650;
    function frame(now) {
      const k = Math.min(1, (now - start) / dur);
      const e = 1 - Math.pow(1 - k, 3);
      el.textContent = asciiBar(p * e, w);
      if (k < 1) el._barRaf = requestAnimationFrame(frame);
    }
    el._barRaf = requestAnimationFrame(frame);
  }

  let revealIO = null;
  function observeReveals(root) {
    if (!('IntersectionObserver' in window)) {
      $$('.rv', root).forEach(el => el.classList.add('in'));
      return;
    }
    if (!revealIO) {
      revealIO = new IntersectionObserver((entries) => {
        entries.forEach(en => {
          if (en.isIntersecting) {
            en.target.classList.add('in');
            revealIO.unobserve(en.target);
            if (en.target.dataset.count !== undefined) {
              const el = en.target;
              animateNumber(el, parseFloat(el.dataset.count), { decimals: parseInt(el.dataset.dec || '0', 10), suffix: el.dataset.suffix || '' });
            }
            $$('.ascii-anim', en.target).forEach(b => {
              if (!b.dataset.done) { b.dataset.done = '1'; animateAsciiBar(b, parseFloat(b.dataset.p), parseInt(b.dataset.w || '12', 10)); }
            });
          }
        });
      }, { rootMargin: '0px 0px -8% 0px', threshold: 0.08 });
    }
    $$('.rv:not(.in)', root).forEach(el => revealIO.observe(el));
  }

  function splitTitle(el) {
    if (!el) return;
    const text = el.dataset.raw || el.textContent;
    el.dataset.raw = text;
    el.setAttribute('aria-label', text);
    el.textContent = '';
    let idx = 0;
    const words = text.split(' ');
    words.forEach((word, wi) => {
      if (word) {
        const w = document.createElement('span');
        w.className = 'word';
        w.setAttribute('aria-hidden', 'true');
        Array.from(word).forEach(ch => {
          const s = document.createElement('span');
          s.className = 'ch';
          s.textContent = ch;
          s.style.setProperty('--d', (idx * 34) + 'ms');
          idx++;
          w.appendChild(s);
        });
        el.appendChild(w);
      }
      if (wi < words.length - 1) { el.appendChild(document.createTextNode(' ')); idx++; }
    });
  }
  function initTitles(root) { $$('.split', root || document).forEach(splitTitle); }

  /* ------------------------------------------------------- ASCII background */
  function startAsciiField(canvas) {
    if (!canvas) return;
    const ctx = canvas.getContext('2d', { alpha: false });
    if (!ctx) return;
    const GLYPHS = 'ABCDEFGHJKLMNPQRSTUVWXYZ0123456789+-×÷=∑∫π√∞≠≈<>%Δ∂^=0123456789';
    let W = 0, H = 0, cellW = 14, cellH = 16, cols = 0, rows = 0, streams = [], last = 0;
    const rnd = (n) => Math.floor(Math.random() * n);
    const glyph = () => GLYPHS[rnd(GLYPHS.length)];

    function makeStream(anyY) {
      const trail = 2 + rnd(6);
      const chars = [];
      for (let i = 0; i < trail; i++) chars.push(glyph());
      return {
        col: rnd(cols), y: anyY ? Math.random() * rows : -rnd(5) - 1, trail,
        speed: 0.55 + Math.random() * 1.7, chars, acc: 0, tick: Math.random() * 200
      };
    }
    function setup() {
      const small = window.innerWidth < 720;
      const scale = small ? 0.56 : 0.5;
      W = Math.max(160, Math.floor(window.innerWidth * scale));
      H = Math.max(140, Math.floor(window.innerHeight * scale));
      canvas.width = W; canvas.height = H;
      cellW = small ? 13 : 15; cellH = small ? 15 : 17;
      cols = Math.ceil(W / cellW) + 1; rows = Math.ceil(H / cellH) + 1;
      const density = small ? 0.17 : 0.24;
      const n = Math.max(12, Math.round(cols * density));
      streams = [];
      for (let i = 0; i < n; i++) streams.push(makeStream(true));
      ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H);
    }
    function frame(now) {
      const dt = Math.min(64, now - last || 16); last = now;
      ctx.fillStyle = 'rgba(0,0,0,0.20)';
      ctx.fillRect(0, 0, W, H);
      ctx.font = (cellW - 1) + 'px "JetBrains Mono", ui-monospace, monospace';
      ctx.textBaseline = 'top';
      for (let si = 0; si < streams.length; si++) {
        const s = streams[si];
        s.acc += dt * s.speed * 0.0016;
        while (s.acc >= 1) {
          s.acc -= 1; s.y += 1; s.chars.shift(); s.chars.push(glyph());
          if (s.y - s.trail > rows) { streams[si] = makeStream(false); break; }
        }
        s.tick += dt;
        if (s.tick > 160) { s.tick = 0; s.chars[rnd(s.chars.length)] = glyph(); }
        const y0 = Math.floor(s.y);
        for (let k = 0; k < s.trail; k++) {
          const row = y0 - s.trail + k;
          if (row < 0 || row >= rows) continue;
          const x = s.col * cellW, y = row * cellH;
          const a = 0.12 + 0.78 * ((k + 1) / s.trail);
          ctx.fillStyle = 'rgba(0,0,0,0.62)';
          ctx.fillRect(x, y, cellW, cellH);
          ctx.fillStyle = 'rgba(255,255,255,' + a.toFixed(3) + ')';
          ctx.fillText(s.chars[k], x + 1, y + 1);
        }
      }
      requestAnimationFrame(frame);
    }
    setup();
    let rz = 0;
    window.addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(setup, 180); });
    requestAnimationFrame(frame);
  }

  /* ------------------------------------------------------------- chrome */
  function applyI18n(root) {
    $$('[data-i18n]', root || document).forEach(el => {
      if (el.dataset.raw) return; // split titles handle themselves
      el.textContent = t(el.dataset.i18n);
    });
    $$('[data-i18n-attr]', root || document).forEach(el => {
      el.dataset.i18nAttr.split(';').forEach(pair => {
        const idx = pair.indexOf(':');
        if (idx < 0) return;
        el.setAttribute(pair.slice(0, idx).trim(), t(pair.slice(idx + 1).trim()));
      });
    });
    $$('.split', root || document).forEach(el => {
      const key = el.dataset.i18n;
      if (key) el.dataset.raw = t(key);
      splitTitle(el);
    });
    $$('[data-ticker]', root || document).forEach(el => {
      const unit = t('ticker');
      el.textContent = (unit + unit + unit).repeat(3);
    });
    const lb = $('#langBtn');
    if (lb) lb.textContent = lang === 'en' ? 'FR' : 'EN';
    $$('[data-lang-label]').forEach(el => { el.textContent = lang === 'en' ? 'Français' : 'English'; });
  }

  function setLang(next) {
    if (!LANGS.includes(next) || next === lang) return;
    lang = next;
    try { localStorage.setItem('omega.lang', lang); } catch (e) { /* private mode */ }
    document.documentElement.lang = lang;
    applyI18n();
    document.dispatchEvent(new CustomEvent('omega:lang', { detail: { lang } }));
  }

  function autoNotes(index, day) {
    const out = [];
    if (!day) return out;
    const m = day.matches || [];
    const minP = (index && index.safestMin) || 0.68;
    out.push({ tag: 'note.auto', text: t('note.sourced', { n: day.fx }) });
    if (m.length) {
      const comps = new Set(m.map(x => x.c + '|' + x.l)).size;
      out.push({ tag: 'note.auto', text: t('note.sourced2', { mod: day.mod, comps: comps }) });
    }
    if (day.unmod > 0) out.push({ tag: 'note.auto', text: t('note.unmod', { n: day.unmod }) });
    const picks = m.filter(x => x.pick[1] >= minP).sort((a, b) => b.pick[1] - a.pick[1]);
    if (picks.length) {
      const p = picks[0];
      out.push({ tag: 'note.auto', text: t('note.safest', { h: p.h, a: p.a, pick: marketName(p.pick[0]), p: Math.round(p.pick[1] * 100) }) });
    }
    const live = m.filter(x => x.st === 'LIVE' || x.st === 'HT').length;
    if (live) out.push({ tag: 'note.auto', text: t('note.live', { live: live }) });
    if (index && index.todayStats && day.date === index.today) {
      out.push({ tag: 'note.auto', text: t('note.settled', { hit: index.todayStats.hit, miss: index.todayStats.miss }) });
    }
    return out;
  }

  function boot() {
    document.documentElement.lang = lang;
    startAsciiField(document.getElementById('asciiBg'));
    applyI18n();
    initTitles();
    const lb = $('#langBtn');
    if (lb) lb.addEventListener('click', () => setLang(lang === 'en' ? 'fr' : 'en'));
    const head = $('#siteHead');
    const onScroll = () => { if (head) head.classList.toggle('scrolled', window.scrollY > 12); };
    window.addEventListener('scroll', onScroll, { passive: true }); onScroll();
    const mb = $('#menuBtn'), mm = $('#mobileMenu');
    if (mb && mm) {
      const setOpen = (open) => {
        mm.classList.toggle('open', open);
        mb.setAttribute('aria-expanded', open ? 'true' : 'false');
        mb.querySelector('.menu-ico').textContent = open ? '[−]' : '[+]';
        document.body.classList.toggle('menu-open', open);
        $$('.m-link', mm).forEach((a, i) => a.style.setProperty('--i', (open ? i * 55 + 80 : 0) + 'ms'));
      };
      mb.addEventListener('click', () => setOpen(!mm.classList.contains('open')));
      $$('.m-link, .m-close', mm).forEach(a => a.addEventListener('click', () => setOpen(false)));
    }
    // EAT clock
    const clock = $('#headClock'), mclock = $('#menuClock');
    const tickClock = () => {
      const s = eatDate().toISOString().slice(11, 19);
      if (clock) clock.textContent = s.slice(0, 5);
      if (mclock) mclock.textContent = s + ' EAT';
    };
    tickClock(); setInterval(tickClock, 1000);
    // reveal everything marked .rv
    observeReveals(document);
    // boot screen
    const bootEl = $('#boot');
    if (bootEl) {
      const kill = () => { bootEl.classList.add('done'); setTimeout(() => bootEl.remove(), 500); };
      if (document.readyState === 'complete') setTimeout(kill, 700);
      else window.addEventListener('load', () => setTimeout(kill, 500));
      setTimeout(kill, 3200);
    }
  }

  window.OMEGA = {
    t, get lang() { return lang; }, setLang, countryName, compName, marketName, statusLabel, familyLabel,
    eatDate, todayEAT, eatTime, eatStamp, addDays, fmtDate, fmtWeekday, fmtDayNum, pct, num,
    asciiBar, fetchJSON, animateNumber, animateAsciiBar, observeReveals, initTitles, splitTitle,
    applyI18n, startAsciiField, autoNotes, $, $$, boot, PICK_MIN_DEFAULT: 0.68
  };
  window.OMEGA.boot();
})();
