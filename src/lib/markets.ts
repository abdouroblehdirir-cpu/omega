import type { Fixture, LeagueMeta, OmegaData, Pair, Tri } from './data'
import type { Lang } from './i18n'

export const GRID = 11

const FACT = Array.from({ length: GRID }, (_, i) => {
  let f = 1
  for (let k = 2; k <= i; k++) f *= k
  return f
})

function lgamma(x: number): number {
  // Lanczos approximation, enough precision for small non-integers
  const g = 7
  const c = [0.99999999999980993, 676.5203681218851, -1259.1392167224028, 771.32342877765313,
    -176.61502916214059, 12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7]
  if (x < 0.5) return Math.log(Math.PI / Math.sin(Math.PI * x)) - lgamma(1 - x)
  x -= 1
  let a = c[0]
  const t = x + g + 0.5
  for (let i = 1; i < g + 2; i++) a += c[i] / (x + i)
  return 0.5 * Math.log(2 * Math.PI) + (x + 0.5) * Math.log(t) - t + Math.log(a)
}

function poisVec(lam: number): number[] {
  lam = Math.min(Math.max(lam, 0.03), 6)
  const out: number[] = []
  let s = 0
  for (let k = 0; k < GRID; k++) {
    const p = Math.exp(-lam) * Math.pow(lam, k) / FACT[k]
    out.push(p); s += p
  }
  return out.map((p) => p / s)
}

function nbVec(lam: number, r: number): number[] {
  lam = Math.min(Math.max(lam, 0.03), 8)
  const out: number[] = []
  let s = 0
  for (let k = 0; k < GRID; k++) {
    const lp = lgamma(k + r) - lgamma(r) - lgamma(k + 1) + r * Math.log(r / (r + lam)) + k * Math.log(lam / (r + lam))
    const p = Math.exp(lp)
    out.push(p); s += p
  }
  return out.map((p) => p / s)
}

function mixVec(lam: number, r: number): number[] {
  const a = poisVec(lam), b = nbVec(lam, r)
  return a.map((p, i) => 0.5 * p + 0.5 * b[i])
}

function conv(v1: number[], v2: number[], max = 44): number[] {
  const out = new Array(max + 1).fill(0)
  for (let i = 0; i < v1.length; i++) {
    for (let j = 0; j < Math.min(v2.length, max + 1 - i); j++) out[i + j] += v1[i] * v2[j]
  }
  return out
}

function overDist(dist: number[], line: number): number {
  const k = Math.floor(line) + 1
  let s = 0
  for (let i = k; i < dist.length; i++) s += dist[i]
  return s
}

export function scoreMatrix(lh: number, la: number, rho = -0.06): number[][] {
  const ph = poisVec(lh), pa = poisVec(la)
  const M: number[][] = []
  for (let i = 0; i < GRID; i++) M.push(pa.map((q) => ph[i] * q))
  if (rho) {
    M[0][0] *= Math.max(1 - lh * la * rho, 0.05)
    M[0][1] *= Math.max(1 + lh * rho, 0.05)
    M[1][0] *= Math.max(1 + la * rho, 0.05)
    M[1][1] *= Math.max(1 - rho, 0.05)
    let s = 0
    for (let i = 0; i < GRID; i++) for (let j = 0; j < GRID; j++) s += M[i][j]
    for (let i = 0; i < GRID; i++) for (let j = 0; j < GRID; j++) M[i][j] /= s
  }
  return M
}

export function mat1x2(M: number[][]): Tri {
  let h = 0, d = 0, a = 0
  for (let i = 0; i < GRID; i++) for (let j = 0; j < GRID; j++) {
    if (i > j) h += M[i][j]; else if (i === j) d += M[i][j]; else a += M[i][j]
  }
  return [h, d, a]
}

function overMat(M: number[][], line: number): number {
  const k = Math.floor(line) + 1
  let s = 0
  for (let i = 0; i < GRID; i++) for (let j = 0; j < GRID; j++) if (i + j >= k) s += M[i][j]
  return s
}

function bttsMat(M: number[][]): number {
  let s = 0
  for (let i = 1; i < GRID; i++) for (let j = 1; j < GRID; j++) s += M[i][j]
  return s
}

function teamVec(M: number[][]): { h: number[]; a: number[] } {
  const h = new Array(GRID).fill(0), a = new Array(GRID).fill(0)
  for (let i = 0; i < GRID; i++) for (let j = 0; j < GRID; j++) { h[i] += M[i][j]; a[j] += M[i][j] }
  return { h, a }
}

export type Family = 'result' | 'double' | 'goals' | 'btts' | 'team' | 'halves' | 'corners' | 'cards'

export interface Cand {
  key: string
  market: string
  side: string
  p: number
  base: number
  family: Family
}

export interface Markets {
  p: Tri
  baseP: Tri
  M: number[][]
  baseM: number[][]
  hM: number[][]
  sM: number[][]
  baseHM: number[][]
  baseSM: number[][]
  lamH1: number; lamA1: number; lamH2: number; lamA2: number
  correct: { score: string; p: number }[]
  cnOver: Record<string, number> | null
  ycOver: Record<string, number> | null
  candidates: Cand[]
  expH: number; expA: number
}

const cache = new Map<string, Markets>()

export function lineOf(market: string): number {
  const m = market.match(/(\d+)$/)
  return m ? parseInt(m[1], 10) / 10 : 2.5
}

export function marketsFor(fx: Fixture, lg: LeagueMeta): Markets {
  const hit = cache.get(fx.id)
  if (hit) return hit
  const [lh, la] = fx.lam as Pair
  const M = scoreMatrix(lh, la)
  const baseM = scoreMatrix(lg.bl[0], lg.bl[1])
  const baseP = mat1x2(baseM)
  const hM = scoreMatrix((fx.ht as Pair)[0], (fx.ht as Pair)[1])
  const sM = scoreMatrix(Math.max(lh - (fx.ht as Pair)[0], 0.08), Math.max(la - (fx.ht as Pair)[1], 0.08))
  const baseHM = scoreMatrix(lg.bl[0] * lg.hts, lg.bl[1] * lg.hts)
  const baseSM = scoreMatrix(lg.bl[0] * (1 - lg.hts), lg.bl[1] * (1 - lg.hts))

  const cands: Cand[] = []
  const add = (market: string, side: string, p: number, base: number, family: Family) =>
    cands.push({ key: `${market}:${side}`, market, side, p, base, family })

  add('ft1x2', '1', (fx.p as Tri)[0], baseP[0], 'result')
  add('ft1x2', 'X', (fx.p as Tri)[1], baseP[1], 'result')
  add('ft1x2', '2', (fx.p as Tri)[2], baseP[2], 'result')
  add('dc', '1X', (fx.p as Tri)[0] + (fx.p as Tri)[1], baseP[0] + baseP[1], 'double')
  add('dc', '12', (fx.p as Tri)[0] + (fx.p as Tri)[2], baseP[0] + baseP[2], 'double')
  add('dc', 'X2', (fx.p as Tri)[1] + (fx.p as Tri)[2], baseP[1] + baseP[2], 'double')

  const mb = bttsMat(M), bb = bttsMat(baseM)
  add('btts', 'yes', mb, bb, 'btts')
  add('btts', 'no', 1 - mb, 1 - bb, 'btts')
  for (const [line, key] of [[1.5, 'ou15'], [2.5, 'ou25'], [3.5, 'ou35']] as [number, string][]) {
    const po = overMat(M, line), pb = overMat(baseM, line)
    add(key, 'over', po, pb, 'goals')
    add(key, 'under', 1 - po, 1 - pb, 'goals')
  }
  const tv = teamVec(M), btv = teamVec(baseM)
  for (const [name, vec, bvec] of [['th', tv.h, btv.h], ['ta', tv.a, btv.a]] as [string, number[], number[]][]) {
    for (const line of [0.5, 1.5]) {
      const k = Math.floor(line) + 1
      const po = vec.slice(k).reduce((a, b) => a + b, 0)
      const pb = bvec.slice(k).reduce((a, b) => a + b, 0)
      const key = `${name}${line.toString().replace('.', '')}`
      add(key, 'over', po, pb, 'team')
      add(key, 'under', 1 - po, 1 - pb, 'team')
    }
  }
  for (const [Mx, BMx, prefix, lines] of [[hM, baseHM, 'ht', [0.5, 1.5]], [sM, baseSM, 'sh', [0.5, 1.5]]] as [number[][], number[][], string, number[]][]) {
    const x = mat1x2(Mx), xb = mat1x2(BMx)
    add(prefix + '1x2', '1', x[0], xb[0], 'halves')
    add(prefix + '1x2', 'X', x[1], xb[1], 'halves')
    add(prefix + '1x2', '2', x[2], xb[2], 'halves')
    for (const line of lines) {
      const po = overMat(Mx, line), pb = overMat(BMx, line)
      const key = `${prefix}_ou${line.toString().replace('.', '')}`
      add(key, 'over', po, pb, 'halves')
      add(key, 'under', 1 - po, 1 - pb, 'halves')
    }
  }

  let cnOver: Record<string, number> | null = null
  if (fx.cn && lg.cnb) {
    cnOver = {}
    const dist = conv(mixVec(fx.cn[0], 12), mixVec(fx.cn[1], 12))
    const bdist = conv(mixVec(lg.cnb[0], 12), mixVec(lg.cnb[1], 12))
    for (const line of [8.5, 9.5, 10.5]) {
      const po = overDist(dist, line), pb = overDist(bdist, line)
      const key = `cn_ou${line.toString().replace('.', '')}`
      cnOver[key] = po
      add(key, 'over', po, pb, 'corners')
      add(key, 'under', 1 - po, 1 - pb, 'corners')
    }
  }
  let ycOver: Record<string, number> | null = null
  if (fx.yc && lg.ycb) {
    ycOver = {}
    const dist = conv(mixVec(fx.yc[0], 9), mixVec(fx.yc[1], 9))
    const bdist = conv(mixVec(lg.ycb[0], 9), mixVec(lg.ycb[1], 9))
    for (const line of [2.5, 3.5, 4.5, 5.5]) {
      const po = overDist(dist, line), pb = overDist(bdist, line)
      const key = `yc_ou${line.toString().replace('.', '')}`
      ycOver[key] = po
      add(key, 'over', po, pb, 'cards')
      add(key, 'under', 1 - po, 1 - pb, 'cards')
    }
  }

  const correct: { score: string; p: number }[] = []
  for (let i = 0; i < 6; i++) for (let j = 0; j < 6; j++) correct.push({ score: `${i}–${j}`, p: M[i][j] })
  correct.sort((a, b) => b.p - a.p)

  const expH = M.reduce((s, row, i) => s + i * row.reduce((a, b) => a + b, 0), 0)
  const expA = M.reduce((s, row, i) => s + row.reduce((a, b, j) => a + j * b, 0), 0)

  const mk: Markets = {
    p: fx.p as Tri, baseP, M, baseM, hM, sM, baseHM, baseSM,
    lamH1: (fx.ht as Pair)[0], lamA1: (fx.ht as Pair)[1], lamH2: Math.max(lh - (fx.ht as Pair)[0], 0.08), lamA2: Math.max(la - (fx.ht as Pair)[1], 0.08),
    correct: correct.slice(0, 6), cnOver, ycOver, candidates: cands, expH, expA,
  }
  cache.set(fx.id, mk)
  return mk
}

export interface Pick {
  c: Cand
  risk: 0 | 1 | 2 | 3
  confidence: 0 | 1 | 2 | 3
  reason: string
}

export function riskOf(p: number, volatile = false): 0 | 1 | 2 | 3 {
  let lvl: 0 | 1 | 2 | 3 = p >= 0.8 ? 0 : p >= 0.7 ? 1 : p >= 0.6 ? 2 : 3
  if (volatile && lvl < 3) lvl = (lvl + 1) as 0 | 1 | 2 | 3
  return lvl
}

export function confidenceOf(p: number): 0 | 1 | 2 | 3 {
  return p >= 0.8 ? 3 : p >= 0.7 ? 2 : p >= 0.6 ? 1 : 0
}

function pickSortDistinct(list: Cand[], score: (c: Cand) => number, limit: number): Cand[] {
  const sorted = [...list].sort((a, b) => score(b) - score(a))
  const fams = new Set<string>()
  const out: Cand[] = []
  for (const c of sorted) {
    if (fams.has(c.family)) continue
    fams.add(c.family); out.push(c)
    if (out.length >= limit) break
  }
  return out
}

export function picksFor(fx: Fixture, lg: LeagueMeta): { safe: Cand[]; strong: Cand[]; all: Cand[] } {
  const mk = marketsFor(fx, lg)
  const all = mk.candidates.filter((c) => c.p >= 0.34 && c.p <= 0.972)
  const safe = pickSortDistinct(all.filter((c) => c.p >= 0.68 && c.p <= 0.965), (c) => c.p - (c.family === 'corners' || c.family === 'cards' ? 0.02 : 0), 3)
  const strong = pickSortDistinct(all.filter((c) => c.p >= 0.55 && c.p <= 0.93 && c.p - c.base > 0.01), (c) => c.p - c.base, 3)
  return { safe, strong, all }
}

// ---------- labels

function n2(x: number, lang: Lang, d = 2) {
  const s = x.toFixed(d)
  return lang === 'fr' ? s.replace('.', ',') : s
}
function pct(x: number, lang: Lang, d = 0) {
  return lang === 'fr' ? `${(x * 100).toFixed(d).replace('.', ',')} %` : `${(x * 100).toFixed(d)}%`
}

export function sideName(market: string, side: string, fx: Fixture, lang: Lang): string {
  const en = lang === 'en'
  const H = fx.h, A = fx.a
  if (market === 'ft1x2') return side === '1' ? (en ? `${H} to win` : `Victoire ${H}`) : side === 'X' ? (en ? 'Draw' : 'Match nul') : (en ? `${A} to win` : `Victoire ${A}`)
  if (market === 'dc') {
    if (side === '1X') return en ? `${H} or draw` : `${H} ou nul`
    if (side === '12') return en ? 'No draw' : 'Pas de match nul'
    return en ? `${A} or draw` : `${A} ou nul`
  }
  if (market === 'btts') return side === 'yes' ? (en ? 'Both teams score' : 'Les deux équipes marquent') : (en ? 'At least one team blanks' : 'Au moins une équipe ne marque pas')
  if (market.startsWith('ou')) {
    const line = lineOf(market)
    return side === 'over' ? (en ? `Over ${n2(line, lang, 1)} goals` : `Plus de ${n2(line, lang, 1)} buts`) : (en ? `Under ${n2(line, lang, 1)} goals` : `Moins de ${n2(line, lang, 1)} buts`)
  }
  if (market.startsWith('th') || market.startsWith('ta')) {
    const team = market.startsWith('th') ? H : A
    const line = lineOf(market)
    return side === 'over'
      ? (en ? `${team} over ${n2(line, lang, 1)} goals` : `${team} plus de ${n2(line, lang, 1)} but(s)`)
      : (en ? `${team} under ${n2(line, lang, 1)} goals` : `${team} moins de ${n2(line, lang, 1)} but(s)`)
  }
  if (market === 'ht1x2' || market === 'sh1x2') {
    const half = market === 'ht1x2' ? (en ? '1st half' : '1re mi-temps') : (en ? '2nd half' : '2e mi-temps')
    const base = side === '1' ? (en ? `${H} win` : `Victoire ${H}`) : side === 'X' ? (en ? 'Draw' : 'Match nul') : (en ? `${A} win` : `Victoire ${A}`)
    return `${half} · ${base}`
  }
  if (market.startsWith('ht_ou') || market.startsWith('sh_ou')) {
    const half = market.startsWith('ht') ? (en ? '1st half' : '1re mi-temps') : (en ? '2nd half' : '2e mi-temps')
    const line = lineOf(market)
    return side === 'over'
      ? (en ? `${half} · over ${n2(line, lang, 1)} goals` : `${half} · plus de ${n2(line, lang, 1)} buts`)
      : (en ? `${half} · under ${n2(line, lang, 1)} goals` : `${half} · moins de ${n2(line, lang, 1)} buts`)
  }
  if (market.startsWith('cn_ou')) {
    const line = lineOf(market)
    return side === 'over' ? (en ? `Over ${n2(line, lang, 1)} corners` : `Plus de ${n2(line, lang, 1)} corners`) : (en ? `Under ${n2(line, lang, 1)} corners` : `Moins de ${n2(line, lang, 1)} corners`)
  }
  if (market.startsWith('yc_ou')) {
    const line = lineOf(market)
    return side === 'over' ? (en ? `Over ${n2(line, lang, 1)} yellow cards` : `Plus de ${n2(line, lang, 1)} cartons jaunes`) : (en ? `Under ${n2(line, lang, 1)} yellow cards` : `Moins de ${n2(line, lang, 1)} cartons jaunes`)
  }
  return side
}

export function marketShort(market: string, lang: Lang): string {
  const en = lang === 'en'
  if (market === 'ft1x2') return '1X2'
  if (market === 'dc') return en ? 'Double chance' : 'Double chance'
  if (market === 'btts') return 'BTTS'
  if (market.startsWith('ou')) return `${en ? 'Goals' : 'Buts'} ${lineOf(market).toFixed(1)}`
  if (market.startsWith('th')) return `${en ? 'Home team' : 'Équipe dom.'} ${lineOf(market).toFixed(1)}`
  if (market.startsWith('ta')) return `${en ? 'Away team' : 'Équipe ext.'} ${lineOf(market).toFixed(1)}`
  if (market === 'ht1x2') return en ? '1st half 1X2' : '1re MT 1X2'
  if (market === 'sh1x2') return en ? '2nd half 1X2' : '2e MT 1X2'
  if (market.startsWith('ht_ou')) return `${en ? '1st half' : '1re MT'} ${lineOf(market).toFixed(1)}`
  if (market.startsWith('sh_ou')) return `${en ? '2nd half' : '2e MT'} ${lineOf(market).toFixed(1)}`
  if (market.startsWith('cn_ou')) return `${en ? 'Corners' : 'Corners'} ${lineOf(market).toFixed(1)}`
  if (market.startsWith('yc_ou')) return `${en ? 'Yellow cards' : 'Cartons jaunes'} ${lineOf(market).toFixed(1)}`
  return market
}

function signed(x: number, lang: Lang, d = 0) {
  const s = Math.abs(x * 100).toFixed(d).replace('.', lang === 'fr' ? ',' : '.')
  return `${x >= 0 ? '+' : '−'}${s}${lang === 'fr' ? ' pts' : ' pts'}`
}

export function reasonFor(c: Cand, fx: Fixture, mk: Markets, lg: LeagueMeta, data: OmegaData, lang: Lang): string {
  const en = lang === 'en'
  const st = data.teams[fx.lg] || {}
  const H = st[fx.h], A = st[fx.a]
  const P = pct(c.p, lang, 1)
  const Hn = fx.h, An = fx.a
  if (!H || !A) return en ? `Model probability ${P}; edge over league baseline ${signed(c.p - c.base, lang, 1)}.` : `Probabilité du modèle ${P} ; écart sur la moyenne de ligue ${signed(c.p - c.base, lang, 1)}.`
  const edge = en ? `Edge vs league baseline ${signed(c.p - c.base, lang, 1)}.` : `Écart sur la moyenne de ligue ${signed(c.p - c.base, lang, 1)}.`
  const m = c.market
  if (m === 'ft1x2') {
    if (c.side === '1') return en
      ? `${Hn} at home: ${P} model probability. ${Hn} average ${n2(H.gf, lang)} goals scored and ${n2(H.ga, lang)} conceded; ${An} average ${n2(A.ga, lang)} conceded. ${edge}`
      : `${Hn} à domicile : ${P} de probabilité. ${Hn} marque ${n2(H.gf, lang)} but et en encaisse ${n2(H.ga, lang)} par match ; ${An} en encaisse ${n2(A.ga, lang)}. ${edge}`
    if (c.side === '2') return en
      ? `${An} away: ${P} model probability. ${An} average ${n2(A.gf, lang)} goals scored; ${Hn} concede ${n2(H.ga, lang)} per match at home. ${edge}`
      : `${An} à l'extérieur : ${P} de probabilité. ${An} marque ${n2(A.gf, lang)} but par match ; ${Hn} en encaisse ${n2(H.ga, lang)} chez lui. ${edge}`
    return en
      ? `Draw: ${P} model probability. Both attacks average ${n2(H.gf, lang)} and ${n2(A.gf, lang)} goals per match. ${edge}`
      : `Match nul : ${P} de probabilité. Les attaques moyennent ${n2(H.gf, lang)} et ${n2(A.gf, lang)} buts par match. ${edge}`
  }
  if (m === 'dc') {
    const team = c.side === '1X' ? Hn : c.side === 'X2' ? An : null
    return en
      ? `${team ? `${team} not to lose` : 'Neither side to draw'}: ${P} model probability. Covers the draw and the ${c.side === '12' ? 'two win outcomes' : 'selected win'}. ${edge}`
      : `${team ? `${team} ne perd pas` : 'Aucun match nul'} : ${P} de probabilité. Couvre le nul et ${c.side === '12' ? 'les deux victoires' : 'la victoire sélectionnée'}. ${edge}`
  }
  if (m === 'btts') {
    return c.side === 'yes'
      ? (en ? `Both teams score: ${P}. ${Hn} average ${n2(H.gf, lang)} goals and ${An} average ${n2(A.gf, lang)} per match. ${edge}` : `Les deux marquent : ${P}. ${Hn} marque ${n2(H.gf, lang)} but et ${An} ${n2(A.gf, lang)} par match. ${edge}`)
      : (en ? `At least one team blanks: ${P}. ${An} concede ${n2(A.ga, lang)} and ${Hn} concede ${n2(H.ga, lang)} per match. ${edge}` : `Au moins une équipe ne marque pas : ${P}. ${An} encaisse ${n2(A.ga, lang)} et ${Hn} ${n2(H.ga, lang)} par match. ${edge}`)
  }
  if (m.startsWith('ou')) {
    const line = lineOf(m)
    const exp = mk.expH + mk.expA
    return c.side === 'over'
      ? (en ? `Expected total ${n2(exp, lang)} goals. ${Hn} + ${An} combine for ${n2(H.gf + A.gf, lang)} goals per match. ${edge}` : `Total attendu ${n2(exp, lang)} buts. ${Hn} + ${An} cumulent ${n2(H.gf + A.gf, lang)} buts par match. ${edge}`)
      : (en ? `Expected total ${n2(exp, lang)} goals. Line set at ${n2(line, lang, 1)}. ${edge}` : `Total attendu ${n2(exp, lang)} buts. Ligne fixée à ${n2(line, lang, 1)}. ${edge}`)
  }
  if (m.startsWith('th') || m.startsWith('ta')) {
    const home = m.startsWith('th')
    const T = home ? H : A, O = home ? A : H
    const line = lineOf(m)
    return c.side === 'over'
      ? (en ? `${home ? Hn : An} score ${n2(T.gf, lang)} per match; opponent concedes ${n2(O.ga, lang)}. Line ${n2(line, lang, 1)}. ${edge}` : `${home ? Hn : An} marque ${n2(T.gf, lang)} but par match ; l'adversaire en encaisse ${n2(O.ga, lang)}. Ligne ${n2(line, lang, 1)}. ${edge}`)
      : (en ? `${home ? Hn : An} average ${n2(T.gf, lang)} goals per match; line at ${n2(line, lang, 1)}. ${edge}` : `${home ? Hn : An} moyenne ${n2(T.gf, lang)} but par match ; ligne à ${n2(line, lang, 1)}. ${edge}`)
  }
  if (m === 'ht1x2' || m.startsWith('ht_ou')) {
    const share = ((fx.ht as Pair)[0] + (fx.ht as Pair)[1]) / ((fx.lam as Pair)[0] + (fx.lam as Pair)[1])
    return en
      ? `First-half model expects ${n2((fx.ht as Pair)[0] + (fx.ht as Pair)[1], lang)} goals (${pct(share, lang)} of the full-time total). ${edge}`
      : `Le modèle attend ${n2((fx.ht as Pair)[0] + (fx.ht as Pair)[1], lang)} but en 1re mi-temps (${pct(share, lang)} du total). ${edge}`
  }
  if (m === 'sh1x2' || m.startsWith('sh_ou')) {
    const tot = mk.lamH2 + mk.lamA2
    return en
      ? `Second-half model expects ${n2(tot, lang)} goals (${n2(mk.lamH2, lang)} – ${n2(mk.lamA2, lang)}). ${edge}`
      : `Le modèle attend ${n2(tot, lang)} but en 2e mi-temps (${n2(mk.lamH2, lang)} – ${n2(mk.lamA2, lang)}). ${edge}`
  }
  if (m.startsWith('cn_ou')) {
    const exp = (fx.cn?.[0] || 0) + (fx.cn?.[1] || 0)
    const line = lineOf(m)
    return en
      ? `Expected corners ${n2(exp, lang)}. ${Hn} win ${n2(H.cgf, lang)} per match, ${An} win ${n2(A.cgf, lang)}. Line ${n2(line, lang, 1)}. Corners are volatile; risk is raised.`
      : `Corners attendus ${n2(exp, lang)}. ${Hn} en obtient ${n2(H.cgf, lang)} par match, ${An} ${n2(A.cgf, lang)}. Ligne ${n2(line, lang, 1)}. Les corners sont volatils ; le risque est relevé.`
  }
  if (m.startsWith('yc_ou')) {
    const exp = (fx.yc?.[0] || 0) + (fx.yc?.[1] || 0)
    const line = lineOf(m)
    return en
      ? `Expected yellow cards ${n2(exp, lang)}. ${Hn} receive ${n2(H.yf, lang)} per match, ${An} ${n2(A.yf, lang)}. Line ${n2(line, lang, 1)}. Referee and game state can shift this.`
      : `Cartons jaunes attendus ${n2(exp, lang)}. ${Hn} en reçoit ${n2(H.yf, lang)} par match, ${An} ${n2(A.yf, lang)}. Ligne ${n2(line, lang, 1)}. L'arbitre et le scénario peuvent faire varier ce total.`
  }
  return en ? `Model probability ${P}. ${edge}` : `Probabilité du modèle ${P}. ${edge}`
}

export function toPick(c: Cand, fx: Fixture, mk: Markets, lg: LeagueMeta, data: OmegaData, lang: Lang): Pick {
  const volatile = c.family === 'corners' || c.family === 'cards'
  return { c, risk: riskOf(c.p, volatile), confidence: confidenceOf(c.p), reason: reasonFor(c, fx, mk, lg, data, lang) }
}
