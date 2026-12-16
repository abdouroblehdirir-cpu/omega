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
  p: Tri
  lam: Pair
  ht: Pair
  cn: Pair | null
  yc: Pair | null
  md: Tri[]
}

export interface LeagueMeta {
  code: string
  name_en: string
  name_fr: string
  country_en: string
  country_fr: string
  teams: number
  upcoming: number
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

export interface Meta {
  generated_at: string
  snapshot_date: string
  seasons: string[]
  backtest_seasons: string[]
  current_season: string
  leagues: string[]
  models: number
  fixture_count: number
  team_count: number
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
}

let cache: OmegaData | null = null
let pending: Promise<OmegaData> | null = null

async function fetchData(): Promise<OmegaData> {
  if (cache) return cache
  if (!pending) {
    pending = fetch('./data/omega.json')
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json()
      })
      .then((d: OmegaData) => { cache = d; return d })
  }
  return pending
}

export function useOmega() {
  const [data, setData] = useState<OmegaData | null>(cache)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let alive = true
    fetchData().then((d) => { if (alive) setData(d) }).catch((e) => { if (alive) setError(String(e?.message || e)) })
    return () => { alive = false }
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

export function addDays(iso: string, n: number) {
  const d = new Date(iso + 'T00:00:00Z')
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}
