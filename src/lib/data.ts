import { useEffect, useState } from 'react'

export type Tri = [number, number, number]
export type Pair = [number, number]

export interface Fixture {
  id: string
  d: string
  t: string
  tz: string
  src: string
  lg: string
  r: number | null
  h: string
  a: string
  comp?: string
  c?: string
  st?: string
  hs?: number | null
  as?: number | null
  k?: 'lg' | 'cross' | 'none'
  p: Tri | null
  lam: Pair | null
  ht: Pair | null
  cn: Pair | null
  yc: Pair | null
  md: Tri[] | null
}

export interface LeagueMeta {
  code: string
  name_en: string
  name_fr: string
  country_en: string
  country_fr: string
  teams: number
  upcoming: number
  matches: number
  bl: Pair
  cnb: Pair | null
  ycb: Pair | null
  hts: number
}

export interface TeamStat {
  mp: number; w: number; d: number; l: number; pts: number
  gf: number; ga: number; cgf: number; cga: number; yf: number; ya: number
  xgf: number; xga: number; form: string
}

export interface ModelDef {
  id: string; family: string; name_en: string; name_fr: string; desc_en: string; desc_fr: string
}

export interface ModelStat {
  id: string; weight: number; log_loss: number; acc: number
}

export interface Backtest {
  summary: {
    matches: number; seasons: string[]; leagues: number; acc: number; log_loss: number; brier: number
    ou_acc: number; btts_acc: number; market_log_loss: number | null; market_acc: number | null
    market_n: number; ece: number; ece_top: number; candidates: number
  }
  by_league: Record<string, { n: number; acc: number; ll: number; brier: number }>
  by_season: Record<string, { n: number; acc: number; ll: number }>
  models: ModelStat[]
  rules: {
    safe: { n: number; hit_rate: number; avg_p: number }
    strong: { n: number; hit_rate: number; avg_edge: number }
    value: { n: number; hit_rate: number; roi: number; profit: number }
  }
  reliability: { p: number; obs: number; n: number }[]
  reliability_top: { lo: number; n: number; p: number | null; obs: number | null }[]
  series: { n: number; ll: number; mk: number | null; acc: number }[]
  snapshots: { n: number; T: number; w: number[]; acc: number }[]
  recent: { d: string; lg: string; h: string; a: string; hg: number; ag: number; p: Tri; pick: string; hit: number }[]
}

export interface Source { name: string; url: string; detail_en: string; detail_fr: string; count: number }

export interface LiveMatch {
  id: string
  d: string
  t: string
  st: 'NS' | 'LIVE' | 'HT' | 'FT' | 'OFF' | string
  min: number | null
  hs: number | null
  as: number | null
  hth: number | null
  hta: number | null
  comp: string
  c: string
  h: string
  a: string
  lg?: string
  k?: 'lg' | 'cross'
  p?: Tri
  lam?: Pair
  pk?: { m: string; s: string; p: number }
}

export interface DailyMatch {
  id: string
  t: string
  comp: string
  c: string
  h: string
  a: string
  hs: number | null
  as: number | null
  hth: number | null
  hta: number | null
  lg?: string
  k?: 'lg' | 'cross'
  p?: Tri
  pk?: { m: string; s: string; p: number; hit: number | null }
  x1?: { s: string; p: number; hit: number }
}

export interface DailyDay {
  d: string
  m: DailyMatch[]
  hit?: number
  miss?: number
  graded?: number
}

export interface NewsItem {
  id: string
  title: string
  link: string
  src: string
  source: string
  published: string
  summary: string
  img: string | null
}

export interface Meta {
  generated_at: string
  snapshot_date: string
  seasons: string[]
  backtest_seasons: string[]
  current_season: string
  leagues: string[]
  countries: number
  models: number
  fixture_count: number
  predicted_count: number
  unmodelled_count: number
  team_count: number
  live_count: number
  news_count: number
  rl: string
  sources: Source[]
  data_sha256: string
}

export interface OmegaData {
  meta: Meta
  leagues: LeagueMeta[]
  teams: Record<string, Record<string, TeamStat>>
  fixtures: Fixture[]
  models: ModelDef[]
  backtest: Backtest
  live: { date: string; updated_at: string; counts: { all: number; live: number; predicted: number }; m: LiveMatch[] }
  daily: { hit: number; miss: number; days: DailyDay[] }
  news: NewsItem[]
}

let cache: OmegaData | null = null
let pending: Promise<OmegaData> | null = null
const listeners = new Set<() => void>()
let pollStarted = false

async function fetchJson<T>(url: string, bust = false): Promise<T> {
  const r = await fetch(bust ? `${url}?t=${Date.now()}` : url, bust ? { cache: 'no-store' } : undefined)
  if (!r.ok) throw new Error(`HTTP ${r.status}`)
  return r.json() as Promise<T>
}

async function fetchAll(bust = false): Promise<OmegaData> {
  const [core, fx] = await Promise.all([
    fetchJson<Omit<OmegaData, 'fixtures'>>('./data/omega.json', bust),
    fetchJson<{ fixtures: Fixture[] }>('./data/fixtures.json', bust),
  ])
  const merged = { ...core, fixtures: fx.fixtures } as OmegaData
  cache = merged
  return merged
}

async function fetchData(): Promise<OmegaData> {
  if (cache) return cache
  if (!pending) pending = fetchAll()
  return pending
}

function startPolling() {
  if (pollStarted || typeof window === 'undefined') return
  pollStarted = true
  const check = async () => {
    if (document.hidden || !cache) return
    try {
      const meta = await fetchJson<{ data_sha256: string }>('./data/omega.meta.json', true)
      if (meta.data_sha256 && meta.data_sha256 !== cache.meta.data_sha256) {
        const fresh = await fetchAll(true)
        listeners.forEach((fn) => fn())
        void fresh
      }
    } catch { /* offline or mid-deploy: keep showing the current edition */ }
  }
  window.setInterval(check, 60_000)
  document.addEventListener('visibilitychange', () => { if (!document.hidden) void check() })
}

export function useOmega() {
  const [data, setData] = useState<OmegaData | null>(cache)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let alive = true
    const listener = () => { if (alive && cache) setData(cache) }
    listeners.add(listener)
    fetchData()
      .then((d) => { if (alive) setData(d) })
      .catch((e) => { if (alive) setError(String(e?.message || e)) })
    startPolling()
    return () => { alive = false; listeners.delete(listener) }
  }, [])
  return { data, error, loading: !data && !error }
}

export function leagueByCode(data: OmegaData, code: string): LeagueMeta {
  return data.leagues.find((l) => l.code === code) || data.leagues[0]
}

export function leagueName(l: LeagueMeta, lang: 'en' | 'fr') {
  return lang === 'fr' ? l.name_fr : l.name_en
}

export function countryName(l: LeagueMeta, lang: 'en' | 'fr') {
  return lang === 'fr' ? l.country_fr : l.country_en
}

export function fixtureComp(fx: Fixture, data: OmegaData, lang: 'en' | 'fr') {
  if (fx.lg) {
    const l = leagueByCode(data, fx.lg)
    return lang === 'fr' ? (l.name_fr || fx.comp || '') : (l.name_en || fx.comp || '')
  }
  return fx.comp || ''
}

export function addDays(iso: string, n: number) {
  const d = new Date(iso + 'T00:00:00Z')
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}
