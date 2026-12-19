/* Ω OMEGA - 2026 — core: config, bilingual dictionary, helpers. No dependencies. */
'use strict';
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const app = $('#app');
const PAGE = document.body.dataset.page || 'home';
const PAGES = ['home', 'predictions', 'performance'];
const HREF = { home: 'index.html', predictions: 'prediction-center.html', performance: 'performance.html' };
const EAT = 'Africa/Nairobi';
const PALETTE = ['#c8ff3d', '#34e7ff', '#ff3d9a', '#ffb52e', '#8a6bff', '#ff5f4a', '#57a6ff', '#4dffb8'];
const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
let lang = localStorage.getItem('omega-lang') === 'fr' ? 'fr' : 'en';
let DATA = null;
const state = {
  date: todayEAT(), competition: '', query: '', safeOnly: false, liveOpen: false, newsOpen: false, limit: 12,
  alwaysOn: localStorage.getItem('omega-always') !== 'off', nextRefresh: 0, refreshing: false, dateInitialized: false
};

const META = {
  home: {
    title: { en: 'Ω OMEGA - 2026 — The game, measured.', fr: 'Ω OMEGA - 2026 — Le jeu, mesuré.' },
    desc: { en: 'OMEGA — a colorful pixel and ASCII 3D football match engine. Every sourced fixture, measured daily in East Africa Time.', fr: 'OMEGA — un moteur de matchs de football 3D en pixel et ASCII couleur. Chaque rencontre sourcée, mesurée chaque jour en heure d’Afrique de l’Est.' }
  },
  predictions: {
    title: { en: 'Prediction Centre — Ω OMEGA - 2026', fr: 'Centre de prédictions — Ω OMEGA - 2026' },
    desc: { en: 'Every day, every sourced football fixture, every market probability, in East Africa Time.', fr: 'Chaque jour, chaque rencontre sourcée, chaque marché, en heure d’Afrique de l’Est.' }
  },
  performance: {
    title: { en: 'Performance & Methodology — Ω OMEGA - 2026', fr: 'Performance & Méthodologie — Ω OMEGA - 2026' },
    desc: { en: 'Every published forecast settled by the final score, with the full methodology and limits.', fr: 'Chaque prévision publiée, réglée par le score final, avec la méthodologie complète et les limites.' }
  }
};

const MARKET_ORDER = ['home', 'draw', 'away', 'dc1x', 'dc12', 'dcx2', 'dnb_home', 'dnb_away', 'btts', 'btts_no', 'over15', 'under15', 'over25', 'under25', 'over35', 'under35', 'over45', 'under45', 'home_over05', 'home_over15', 'away_over05', 'away_over15', 'home_cs', 'away_cs'];
const MARKET_GROUPS = [
  { label: 'g_result', keys: ['home', 'draw', 'away', 'dc1x', 'dc12', 'dcx2'], color: 'var(--lime)' },
  { label: 'g_goals', keys: ['over15', 'under15', 'over25', 'under25', 'over35', 'under35', 'over45', 'under45'], color: 'var(--cyan)' },
  { label: 'g_btts', keys: ['btts', 'btts_no', 'dnb_home', 'dnb_away'], color: 'var(--pink)' },
  { label: 'g_teams', keys: ['home_over05', 'home_over15', 'away_over05', 'away_over15', 'home_cs', 'away_cs'], color: 'var(--amber)' }
];
const LEGACY = { 'HOME WIN': 'home', 'DRAW': 'draw', 'AWAY WIN': 'away', 'OVER 15': 'over15', 'UNDER 15': 'under15', 'OVER 25': 'over25', 'UNDER 25': 'under25', 'OVER 35': 'over35', 'UNDER 35': 'under35', 'BTTS': 'btts', 'BTTS NO': 'btts_no' };
const SHORT_MARKET = { home: '1', draw: 'X', away: '2', btts: 'BTTS', btts_no: 'BTTS NO', over15: 'O1.5', under15: 'U1.5', over25: 'O2.5', under25: 'U2.5', over35: 'O3.5', under35: 'U3.5', over45: 'O4.5', under45: 'U4.5' };

function t(key, vars) {
  let s = (T[lang] && T[lang][key] !== undefined) ? T[lang][key] : (T.en[key] !== undefined ? T.en[key] : key);
  if (vars && typeof s === 'string') Object.keys(vars).forEach(k => { s = s.replaceAll('{' + k + '}', vars[k]); });
  return s;
}
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const safeUrl = u => /^https?:\/\//i.test(String(u || '')) ? esc(u) : '#';
function todayEAT() { return new Intl.DateTimeFormat('en-CA', { timeZone: EAT, year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date()); }
const locale = () => lang === 'fr' ? 'fr-FR' : 'en-GB';
const fmtDate = (iso, short) => { try { return new Intl.DateTimeFormat(locale(), { timeZone: EAT, weekday: short ? 'short' : 'short', day: '2-digit', month: short ? 'short' : 'short', year: short ? undefined : 'numeric' }).format(new Date(iso + 'T12:00:00+03:00')); } catch { return iso; } };
const fmtLongDate = iso => { try { return new Intl.DateTimeFormat(locale(), { timeZone: EAT, weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).format(new Date(iso + 'T12:00:00+03:00')); } catch { return iso; } };
const fmtTime = ts => { try { return new Intl.DateTimeFormat(locale(), { timeZone: EAT, hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(ts)); } catch { return '--:--'; } };
const fmtDateTime = ts => { try { return new Intl.DateTimeFormat(locale(), { timeZone: EAT, day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(ts)); } catch { return '—'; } };
const fmtUpdated = ts => { try { return new Intl.DateTimeFormat(locale(), { timeZone: EAT, day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(ts)); } catch { return '—'; } };
const dayData = date => DATA?.days?.find(d => d.date === date);
const normMarket = k => LEGACY[String(k || '').toUpperCase()] || k;
const marketLabel = k => t('m_' + normMarket(k));
const coverageKey = m => ['full', '12 statistical views', 'Both teams · all markets'].includes(m?.coverage) ? 'full' : 'baseline';
function topPick(m) {
  if (m?.topPick?.market) return { market: normMarket(m.topPick.market), probability: Number(m.topPick.probability) || 0 };
  const p = m?.picks?.[0];
  if (p?.market) return { market: normMarket(p.market), probability: Number(p.probability) || 0 };
  const mk = m?.markets || {};
  let best = null;
  ['home', 'draw', 'away', 'dc1x', 'dc12', 'dcx2', 'btts', 'btts_no', 'over15', 'under15', 'over25', 'under25', 'over35', 'under35'].forEach(k => {
    if (mk[k] != null && (!best || mk[k] > best.probability)) best = { market: k, probability: mk[k] };
  });
  return best;
}
const pct = p => Math.round((Number(p) || 0) * 100);
const clampW = p => Math.max(0, Math.min(1, Number(p) || 0));
function bar(p, c1, c2, cls = '') {
  const styles = `--w:${clampW(p)}` + (c1 ? `;--bc:${c1}` : '') + (c2 ? `;--bc2:${c2}` : '');
  return `<div class="bar ${cls}" style="${styles}"><i></i></div>`;
}
function asciiBar(p, n = 18) { const k = Math.round(clampW(p) * n); return '█'.repeat(k) + '<span>' + '░'.repeat(n - k) + '</span>'; }
const safeList = day => (day?.matches || []).filter(m => coverageKey(m) === 'full' && topPick(m) && topPick(m).probability >= 0.70).sort((a, b) => topPick(b).probability - topPick(a).probability);
function accentFor(str) { let h = 0; for (const c of String(str || '')) h = (h * 31 + c.charCodeAt(0)) >>> 0; return PALETTE[h % PALETTE.length]; }
function marketColor(k) { const key = normMarket(k); const g = MARKET_GROUPS.find(x => x.keys.includes(key)); return g ? g.color : 'var(--lime)'; }
function confidenceDistribution() {
  const low = [0.5, 0.6, 0.7, 0.8, 0.9];
  const counts = low.map(() => 0); let total = 0;
  (DATA?.days || []).forEach(d => (d.matches || []).forEach(m => {
    const p = topPick(m)?.probability; if (p == null) return;
    total++; let i = low.findIndex(x => p >= x && p < x + 0.1); if (p >= 1) i = low.length - 1; if (i < 0) return; counts[i]++;
  }));
  return { total, rows: low.map((x, i) => ({ label: `${Math.round(x * 100)}–${Math.round((x + 0.1) * 100)}%`, count: counts[i], share: total ? counts[i] / total : 0 })).filter(r => r.count > 0) };
}
function coverageByCompetition(limit = 9) {
  const map = new Map();
  (DATA?.days || []).forEach(d => (d.matches || []).forEach(m => {
    const key = m.competition || '—'; if (!map.has(key)) map.set(key, { name: key, total: 0, full: 0 });
    const r = map.get(key); r.total++; if (coverageKey(m) === 'full') r.full++;
  }));
  return [...map.values()].sort((a, b) => b.total - a.total || b.full - a.full).slice(0, limit).map(r => ({ ...r, share: r.total ? r.full / r.total : 0 }));
}
function ledgerStats() {
  let published = 0, settled = 0;
  (DATA?.days || []).forEach(d => (d.matches || []).forEach(m => { published++; if (Array.isArray(m.actualScore)) settled++; }));
  return { published, settled, pending: published - settled };
}
