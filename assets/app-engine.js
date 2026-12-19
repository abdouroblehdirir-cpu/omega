/* Ω OMEGA - 2026 — config, shared constants and helpers. */
'use strict';

const CONFIG = {
  dataUrl: 'data/index.json',
  ledgerUrl: 'data/ledger.json',
  refreshMinutes: 30,
  langKey: 'omega.lang'
};
const EAT = 'Africa/Nairobi';
const META = {
  version: 'Omega 4.1',
  organization: 'Ω OMEGA - 2026',
  updated: '18 Dec 2026, 22:40 EAT',
  sources: 4,
  history: 45376,
  modelViews: 12,
  marketsPerMatch: 24,
  refreshMinutes: 30
};
const MARKETS = {
  result: { title: 'Match result (1X2)', short: '1X2', color: '#c8ff3d', group: 'result' },
  doubleChance: { title: 'Double chance', short: 'DC', color: '#34e7ff', group: 'double' },
  drawNoBet: { title: 'Draw no bet', short: 'DNB', color: '#ff3d9a', group: 'result' },
  btts: { title: 'Both teams to score', short: 'BTTS', color: '#ffb52e', group: 'goals' },
  over15: { title: 'Total goals over 1.5', short: 'Over 1.5', color: '#8a6bff', group: 'goals' },
  over25: { title: 'Total goals over 2.5', short: 'Over 2.5', color: '#ff5f4a', group: 'goals' },
  under25: { title: 'Total goals under 2.5', short: 'Under 2.5', color: '#57a6ff', group: 'goals' },
  over35: { title: 'Total goals over 3.5', short: 'Over 3.5', color: '#4dffb8', group: 'goals' },
  homeOver15: { title: 'Home team over 1.5', short: 'Home 1.5+', color: '#c8ff3d', group: 'team' },
  awayOver15: { title: 'Away team over 1.5', short: 'Away 1.5+', color: '#34e7ff', group: 'team' },
  homeOver05: { title: 'Home team over 0.5', short: 'Home o0.5', color: '#ff3d9a', group: 'team' },
  awayOver05: { title: 'Away team over 0.5', short: 'Away o0.5', color: '#ffb52e', group: 'team' },
  teamToScore: { title: 'Team to score', short: 'Team score', color: '#b5ff2e', group: 'team' },
  cleanSheet: { title: 'Clean sheet', short: 'Clean sheet', color: '#6fe7ff', group: 'team' },
  oddEven: { title: 'Odd / even total goals', short: 'Odd/EVEN', color: '#ff7ad9', group: 'goals' },
  bttsAndOver25: { title: 'BTTS and over 2.5', short: 'BTTS+o2.5', color: '#ffcf3d', group: 'goals' },
  winAndOver25: { title: 'Team win and over 2.5', short: 'Win+o2.5', color: '#a98bff', group: 'result' },
  winBtts: { title: 'Team win and BTTS', short: 'Win+BTTS', color: '#ff7a63', group: 'result' },
  valencia: { title: 'Valencia half-time/result', short: 'Valencia HT/FT', color: '#7dbaff', group: 'combo' },
  halfTime: { title: 'Half-time result', short: 'HT 1X2', color: '#79ffcc', group: 'combo' },
  htOver05: { title: 'Half-time over 0.5', short: 'HT o0.5', color: '#c8ff3d', group: 'combo' },
  htUnder15: { title: 'Half-time under 1.5', short: 'HT u1.5', color: '#34e7ff', group: 'combo' },
  winToNil: { title: 'Team win to nil', short: 'Win to nil', color: '#ff3d9a', group: 'result' },
  euroHandicap: { title: 'European handicap (−1 / +1)', short: 'EH −1/+1', color: '#ffb52e', group: 'combo' }
};
const MARKET_GROUPS = [
  { key: 'result', label: 'Match result', color: '#c8ff3d' },
  { key: 'double', label: 'Double chance', color: '#34e7ff' },
  { key: 'goals', label: 'Goals', color: '#ffb52e' },
  { key: 'team', label: 'Team goals', color: '#ff3d9a' },
  { key: 'combo', label: 'Half-time & combo', color: '#8a6bff' }
];
const PALETTE = ['#c8ff3d', '#34e7ff', '#ff3d9a', '#ffb52e', '#8a6bff', '#ff5f4a', '#57a6ff', '#4dffb8'];
const DATA_SOURCES = [
  { name: 'LiveScore public feed', url: 'https://www.livescore.com/', note: 'Fixtures, live status and final scores' },
  { name: 'BBC Sport', url: 'https://feeds.bbci.co.uk/sport/football/rss.xml', note: 'Football headlines' },
  { name: 'Sky Sports', url: 'https://www.skysports.com/rss/12040', note: 'Football headlines' },
  { name: 'The Guardian', url: 'https://www.theguardian.com/football/rss', note: 'Football headlines' }
];

const state = { page: '', lang: 'en', date: '', dateInitialized: false, competition: '', safeOnly: false, liveOpen: false, newsOpen: false, limit: 12, open: {}, autoRefresh: true, nextSlot: null, updatedAt: '' };
let DATA = null;
let T = window.T || { en: {}, fr: {} };

function lang() { return state.lang; }
function locale() { return lang() === 'fr' ? 'fr-FR' : 'en-GB'; }
function t(key, vars) {
  let s = (T[lang()] && T[lang()][key]) || (T.en && T.en[key]) || key;
  if (vars) for (const k of Object.keys(vars)) s = s.replace(new RegExp('\\{' + k + '\\}', 'g'), vars[k]);
  return s;
}
function esc(v) { return String(v == null ? '' : v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
function num(v, d = 1) { return Number(v || 0).toFixed(d); }
function pct(v, d = 0) { return (Number(v || 0) * 100).toFixed(d) + '%'; }
function fmtNum(v) { return new Intl.NumberFormat(locale()).format(v); }
function fmtDate(value) {
  const d = new Date(String(value).length <= 10 ? value + 'T12:00:00+03:00' : value);
  return new Intl.DateTimeFormat(locale(), { timeZone: EAT, day: '2-digit', month: 'short', year: 'numeric' }).format(d);
}
function fmtLongDate(value) {
  const d = new Date(String(value).length <= 10 ? value + 'T12:00:00+03:00' : value);
  return new Intl.DateTimeFormat(locale(), { timeZone: EAT, weekday: 'short', day: '2-digit', month: 'short', year: 'numeric' }).format(d).replace(',', '');
}
function fmtTime(ts) {
  return new Intl.DateTimeFormat(locale(), { timeZone: EAT, hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(ts));
}
function fmtDateTime(ts) {
  return new Intl.DateTimeFormat(locale(), { timeZone: EAT, day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(ts));
}
function fmtRelative(iso) {
  const ms = Date.now() - new Date(iso).getTime();
  if (!isFinite(ms)) return '';
  const m = Math.max(0, Math.round(ms / 60000));
  if (m < 1) return lang() === 'fr' ? 'à l\'instant' : 'just now';
  if (m < 60) return (lang() === 'fr' ? 'il y a ' : '') + m + ' min';
  const h = Math.round(m / 60);
  return (lang() === 'fr' ? 'il y a ' : '') + h + ' h';
}
function todayEAT() {
  const p = new Intl.DateTimeFormat('en-CA', { timeZone: EAT, year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
  return p;
}
function nowEAT() {
  return new Intl.DateTimeFormat(locale(), { timeZone: EAT, day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date()).replace(',', ' ·') + ' EAT';
}
function dayData(date) { return DATA?.days?.find(d => d.date === date) || null; }
function allDays() {
  const days = DATA?.days || [];
  return days.find(d => d.date === DATA.today.date) ? days : days;
}
function topPick(m) {
  const cells = Object.entries(m.markets || {}).map(([k, v]) => ({ key: k, ...v }));
  if (!cells.length) return null;
  return cells.reduce((a, b) => (b.probability > a.probability ? b : a));
}
function coverageKey(m) { return m.coverage === 'full' || m.model === 'full' ? 'full' : 'baseline'; }
function coverageLabel(m) { return coverageKey(m) === 'full' ? t('coverageFull') : t('coverageBaseline'); }
function coverageDesc(m) { return coverageKey(m) === 'full' ? t('coverageFullDesc') : t('coverageBaselineDesc'); }
function accentFor(comp) { let h = 0; for (let i = 0; i < String(comp || '').length; i++) h = (h * 31 + comp.charCodeAt(i)) >>> 0; return PALETTE[h % PALETTE.length]; }
function outcomeColor(key) { return /home|1/.test(key) ? '#c8ff3d' : /away|2/.test(key) ? '#ff3d9a' : /draw|X/i.test(key) ? '#34e7ff' : '#8a6bff'; }
