import type { CSSProperties } from 'react'
import { addDays, leagueByCode, leagueName, type Fixture, type LeagueMeta, type OmegaData, type Tri } from '../lib/data'
import { fmtDate, fmtPct, useT, type Lang } from '../lib/i18n'
import { picksFor, sideName, marketShort, type Cand } from '../lib/markets'

export function TriBar({ p, thin = false }: { p: Tri | number[]; thin?: boolean }) {
  const s = p[0] + p[1] + p[2] || 1
  return (
    <div className="tribar" style={{ height: thin ? 3 : 5 }}>
      <i className="b1" style={{ width: `${(p[0] / s) * 100}%` }} />
      <i className="b2" style={{ width: `${(p[1] / s) * 100}%` }} />
      <i className="b3" style={{ width: `${(p[2] / s) * 100}%` }} />
    </div>
  )
}

export const RISK_EN = ['Low', 'Low–moderate', 'Moderate', 'Elevated']
export const RISK_FR = ['Faible', 'Faible–modéré', 'Modéré', 'Élevé']
export const CONF_EN = ['Speculative', 'Moderate', 'High', 'Very high']
export const CONF_FR = ['Spéculatif', 'Modéré', 'Élevé', 'Très élevé']

export function RiskChip({ risk, lang }: { risk: number; lang: Lang }) {
  const label = lang === 'fr' ? RISK_FR[risk] : RISK_EN[risk]
  const cls = risk === 0 ? 'good' : risk === 1 ? 'gold' : risk === 2 ? 'warn' : 'bad'
  return <span className={`chip ${cls}`}>{label} {lang === 'fr' ? 'risque' : 'risk'}</span>
}

export function ConfChip({ conf, lang }: { conf: number; lang: Lang }) {
  const label = lang === 'fr' ? CONF_FR[conf] : CONF_EN[conf]
  return <span className="chip">{label}</span>
}

/* ---------------- pick card ---------------- */
export function PickCard({ fx, c, data, onOpen, ring = true }: { fx: Fixture; c: Cand; data: OmegaData; onOpen?: (fx: Fixture) => void; ring?: boolean }) {
  const { lang, bi } = useT()
  const lg = leagueByCode(data, fx.lg)
  const r = 20, circ = 2 * Math.PI * r
  const volatile = c.family === 'corners' || c.family === 'cards'
  const risk = c.p >= 0.8 && !volatile ? 0 : c.p >= 0.7 && !volatile ? 1 : c.p >= 0.6 || (c.p >= 0.8 && volatile) ? 2 : 3
  return (
    <div className="pick" role="button" tabIndex={0} onClick={() => onOpen?.(fx)} onKeyDown={(e) => { if (e.key === 'Enter') onOpen?.(fx) }}>
      {ring && (
        <div className="pick-rings">
          <svg viewBox="0 0 48 48">
            <circle cx="24" cy="24" r={r} fill="none" stroke="rgba(242,232,213,0.08)" strokeWidth="3" />
            <circle cx="24" cy="24" r={r} fill="none" stroke="var(--gold)" strokeWidth="3" strokeLinecap="round" strokeDasharray={`${circ * c.p} ${circ}`} />
          </svg>
          <span>{Math.round(c.p * 100)}%</span>
        </div>
      )}
      <div className="pick-mid">
        <div className="pick-fixture">{fmtDate(fx.d, lang, { weekday: 'short', day: 'numeric', month: 'short' })} · {fmtKickoffEAT(fx.d, fx.t, fx.tz, lg.country_en, lang)} · {leagueName(lg, lang)}</div>
        <div className="pick-sel">{sideName(c.market, c.side, fx, lang)}</div>
        <div className="pick-meta">
          <span className="mono" style={{ fontSize: 9, color: 'var(--muted)' }}>{fx.h} – {fx.a}</span>
          <RiskChip risk={risk} lang={lang} />
          {c.p - c.base > 0.02 && <span className="edge">{bi('Edge', 'Écart')} +{Math.round((c.p - c.base) * 100)} pts</span>}
        </div>
      </div>
      <span className="pick-go" aria-hidden="true">→</span>
    </div>
  )
}

/* ---------------- top picks ---------------- */
export interface TopPick { fx: Fixture; c: Cand }

export function topPicks(data: OmegaData, fromDate: string, toDate: string, limit = 6): { safe: TopPick[]; strong: TopPick[] } {
  const safe: TopPick[] = [], strong: TopPick[] = []
  for (const fx of data.fixtures) {
    if (fx.d < fromDate || fx.d > toDate || !fx.p || !fx.lam) continue
    if (fx.st === 'FT') continue
    const lg = leagueByCode(data, fx.lg)
    const pk = picksFor(fx, lg)
    for (const c of pk.safe) safe.push({ fx, c })
    for (const c of pk.strong) strong.push({ fx, c })
  }
  safe.sort((a, b) => b.c.p - a.c.p)
  strong.sort((a, b) => (b.c.p - b.c.base) - (a.c.p - a.c.base))
  return { safe: safe.slice(0, limit), strong: strong.slice(0, limit) }
}

export function statusLabel(st: string | undefined, min: number | null | undefined, bi: (en: string, fr: string) => string) {
  if (st === 'LIVE') return min != null ? `${min}'` : bi('Live', 'En direct')
  if (st === 'HT') return bi('HT', 'Mi-temps')
  if (st === 'FT') return bi('FT', 'Terminé')
  if (st === 'OFF') return bi('Off', 'Reporté')
  return ''
}

/* ---------------- fixture row ---------------- */
export function FixtureRow({ fx, data, onOpen }: { fx: Fixture; data: OmegaData; onOpen: (fx: Fixture) => void }) {
  const { lang, bi } = useT()
  const modelled = !!(fx.p && fx.lam)
  const league = fx.lg ? leagueByCode(data, fx.lg) : null
  const comp = league ? leagueName(league, lang) : (fx.comp || '')
  const suffix = fx.r ? `${bi('MD', 'J')} ${fx.r}` : (fx.c && !comp.toLowerCase().includes(fx.c.toLowerCase()) ? fx.c : '')
  const pk = modelled ? picksFor(fx, leagueByCode(data, fx.lg)) : null
  const pick = pk ? (pk.safe[0] || pk.strong[0]) : null
  const live = fx.st === 'LIVE' || fx.st === 'HT'
  const finished = fx.st === 'FT'
  const hasScore = (live || finished) && fx.hs != null && fx.as != null
  const stText = statusLabel(fx.st, null, bi)
  const inner = (
    <>
      <div className="fx-time">
        {hasScore ? <span className="fx-score">{fx.hs}–{fx.as}</span> : fmtKickoffEAT(fx.d, fx.t, fx.tz, league?.country_en || '', lang)}
        <small>{live ? <span className="live-min">{stText}</span> : finished ? stText : bi('EAT', 'EAT')}</small>
      </div>
      <div className="fx-teams">
        <div className="fx-league">{comp} <span>{suffix}</span></div>
        <div className="fx-names">{fx.h} <em>vs</em> {fx.a}</div>
      </div>
      {modelled && fx.p ? (
        <div className="fx-mid">
          <TriBar p={fx.p} thin />
          <div className="fx-probs">
            <span>1 <b>{fmtPct(fx.p[0])}</b></span>
            <span>X <b>{fmtPct(fx.p[1])}</b></span>
            <span>2 <b>{fmtPct(fx.p[2])}</b></span>
          </div>
        </div>
      ) : (
        <div className="fx-mid fx-nomodel">
          <span className="chip">{bi('No model coverage', 'Hors couverture du modèle')}</span>
        </div>
      )}
      <div className="fx-pick">
        {modelled && fx.p ? (
          <>
            <span className="lbl">{fx.k === 'cross' ? bi('Cross-league model', 'Modèle inter-ligues') : bi('Safest', 'Plus sûr')}</span>
            <span className="val">{pick ? sideName(pick.market, pick.side, fx, lang) : '—'}{pick && <small>{fmtPct(pick.p)}</small>}</span>
          </>
        ) : (
          <>
            <span className="lbl">{bi('Listed only', 'Listé seulement')}</span>
            <span className="val">{live ? bi('Live score', 'Score en direct') : finished ? bi('Final score', 'Score final') : bi('Fixture', 'Match')}</span>
          </>
        )}
      </div>
    </>
  )
  if (!modelled) {
    return <div className="fx-row fx-unmodelled" aria-label={`${fx.h} vs ${fx.a}`}>{inner}</div>
  }
  return (
    <button className={`fx-row ${live ? 'fx-live' : ''}`} onClick={() => onOpen(fx)} aria-label={`${fx.h} vs ${fx.a}`}>
      {inner}
    </button>
  )
}

/* ---------------- charts ---------------- */
export function ReliabilityChart({ bins, height = 270 }: { bins: { p: number; obs: number; n: number }[]; height?: number }) {
  const W = 460, H = height, l = 42, r = 16, t = 16, b = 38
  const x = (v: number) => l + (v - 0.4) / 0.65 * (W - l - r)
  const y = (v: number) => H - b - v * (H - t - b)
  const maxN = Math.max(1, ...bins.map((d) => d.n))
  const ticks = [0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Reliability diagram: predicted probability versus observed frequency">
      {[0, 0.25, 0.5, 0.75, 1].map((v) => (
        <g key={v}>
          <line className="gridline" x1={l} x2={W - r} y1={y(v)} y2={y(v)} />
          <text x={l - 8} y={y(v) + 3} textAnchor="end">{Math.round(v * 100)}%</text>
        </g>
      ))}
      {ticks.map((v) => <text key={v} x={x(v)} y={H - b + 16} textAnchor="middle">{Math.round(v * 100)}%</text>)}
      <line className="diag" x1={x(0.4)} y1={y(0.4)} x2={x(1)} y2={y(1)} />
      <text x={W - r} y={H - 6} textAnchor="end" style={{ fontSize: 8 }}>PREDICTED →</text>
      <text x={l - 8} y={9} textAnchor="end" style={{ fontSize: 8 }}>OBSERVED</text>
      {bins.map((d, i) => (
        <g key={i}>
          <line x1={x(d.p)} y1={y(d.obs)} x2={x(d.p)} y2={y(d.p)} stroke="rgba(226,178,92,0.25)" strokeWidth="1" />
          <circle className="rel" cx={x(d.p)} cy={y(d.obs)} r={3 + 6 * Math.sqrt(d.n / maxN)}>
            <title>{`${Math.round(d.p * 100)}% predicted · ${Math.round(d.obs * 100)}% observed · n=${d.n}`}</title>
          </circle>
        </g>
      ))}
    </svg>
  )
}

export function RollingChart({ series, height = 260 }: { series: { n: number; ll: number; mk: number | null; acc: number }[]; height?: number }) {
  const W = 640, H = height, l = 44, r = 18, t = 18, b = 34
  if (!series.length) return null
  const vals = series.flatMap((d) => [d.ll, ...(d.mk != null ? [d.mk] : [])])
  const lo = Math.floor((Math.min(...vals) - 0.02) * 50) / 50
  const hi = Math.ceil((Math.max(...vals) + 0.02) * 50) / 50
  const n0 = 0, n1 = series[series.length - 1].n
  const x = (n: number) => l + (n - n0) / Math.max(1, n1 - n0) * (W - l - r)
  const y = (v: number) => H - b - (v - lo) / Math.max(0.0001, hi - lo) * (H - t - b)
  const line = (key: 'll' | 'mk') => series.filter((d) => d[key] != null).map((d, i) => `${i ? 'L' : 'M'}${x(d.n).toFixed(1)},${y(d[key] as number).toFixed(1)}`).join(' ')
  const area = `${line('ll')} L${x(n1).toFixed(1)},${H - b} L${x(series[0].n).toFixed(1)},${H - b} Z`
  const yTicks = [lo, (lo + hi) / 2, hi]
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Rolling log-loss: ensemble versus closing market">
      <defs>
        <linearGradient id="goldArea" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#e2b25c" stopOpacity="0.55" />
          <stop offset="100%" stopColor="#e2b25c" stopOpacity="0" />
        </linearGradient>
      </defs>
      {yTicks.map((v, i) => (
        <g key={i}>
          <line className="gridline" x1={l} x2={W - r} y1={y(v)} y2={y(v)} />
          <text x={l - 8} y={y(v) + 3} textAnchor="end">{v.toFixed(2)}</text>
        </g>
      ))}
      {[0, 0.25, 0.5, 0.75, 1].map((f) => (
        <text key={f} x={x(n1 * f)} y={H - b + 18} textAnchor="middle">{Math.round(n1 * f)}</text>
      ))}
      <path className="area" d={area} />
      <path className="series b" d={line('mk')} />
      <path className="series a" d={line('ll')} />
      {series.filter((_, i) => i % Math.max(1, Math.floor(series.length / 10)) === 0 || i === series.length - 1).map((d) => (
        <circle key={d.n} className="dot" cx={x(d.n)} cy={y(d.ll)} r="3">
          <title>{`${d.n} matches · log-loss ${d.ll.toFixed(3)} · accuracy ${Math.round(d.acc * 100)}%`}</title>
        </circle>
      ))}
      <text x={W - r} y={H - 4} textAnchor="end" style={{ fontSize: 8 }}>MATCHES EVALUATED →</text>
    </svg>
  )
}

/* ---------------- small helpers ---------------- */
export function FormPills({ form }: { form: string }) {
  return (
    <span className="form-pills">
      {form.split('').map((c, i) => <i key={i} className={c}>{c}</i>)}
    </span>
  )
}

export function StatRow({ label, h, a }: { label: string; h: number | string; a: number | string }) {
  return (
    <tr>
      <td>{label}</td>
      <td><b>{h}</b></td>
      <td><b>{a}</b></td>
    </tr>
  )
}

export function ringStyle(p: number): CSSProperties {
  return { ['--w' as string]: `${Math.max(0, Math.min(1, p)) * 100}%` }
}

export function windowEnd(data: OmegaData, days = 14) {
  return addDays(data.meta.snapshot_date, days - 1)
}

export function shortPick(pk: { fx: Fixture; c: Cand }, lg: LeagueMeta, lang: Lang) {
  return `${marketShort(pk.c.market, lang)} · ${sideName(pk.c.market, pk.c.side, pk.fx, lang)}`
}
