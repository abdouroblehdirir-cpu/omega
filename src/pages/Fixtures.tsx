import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Reveal } from '../components/Chrome'
import { MatchPanel } from '../components/MatchPanel'
import { FixtureRow, PickCard, topPicks, windowEnd } from '../components/ui'
import { countryName, leagueByCode, leagueName, type Fixture, type OmegaData } from '../lib/data'
import { fmtDate, useT } from '../lib/i18n'
import LiveBoard from './Live'
import NewsFeed from './News'

type PredFilter = 'all' | 'model' | 'none'
const PAGE_DAYS = 10

/* Fixture list is memoised so toggling Live / News does not re-render hundreds of rows. */
const DayGroups = memo(function DayGroups({ groups, shown, data, lang, bi, onOpen }: {
  groups: { date: string; items: Fixture[] }[]
  shown: number
  data: OmegaData
  lang: 'en' | 'fr'
  bi: (en: string, fr: string) => string
  onOpen: (f: Fixture) => void
}) {
  return (
    <>
      {groups.slice(0, shown).map((g) => {
        const gm = g.items.filter((f) => f.p && f.lam).length
        return (
          <div className="day-group" key={g.date}>
            <div className="day-head">
              <h3>{fmtDate(g.date, lang, { weekday: 'long', day: 'numeric', month: 'long' })}</h3>
              <span className="rule" />
              <span className="mono">{g.items.length} {bi('matches', 'matchs')} · {gm} {bi('modelled', 'modélisés')}</span>
            </div>
            <div className="fx-list">
              {g.items.map((f) => <FixtureRow key={f.id} fx={f} data={data} onOpen={onOpen} />)}
            </div>
          </div>
        )
      })}
    </>
  )
})

export default function Fixtures({ data }: { data: OmegaData }) {
  const { lang, bi } = useT()
  const [params, setParams] = useSearchParams()
  const [lg, setLg] = useState<string>(params.get('lg') || 'ALL')
  const [floor, setFloor] = useState<string>('0')
  const [pred, setPred] = useState<PredFilter>('all')
  const [q, setQ] = useState('')
  const [calOpen, setCalOpen] = useState(false)
  const [shownGroups, setShownGroups] = useState(PAGE_DAYS)
  const [selected, setSelected] = useState<Fixture | null>(() => {
    const found = data.fixtures.find((f: Fixture) => f.id === params.get('m'))
    return found && found.p && found.lam ? found : null
  })
  const calRef = useRef<HTMLDivElement>(null)
  const listRef = useRef<HTMLDivElement>(null)

  const snap: string = data.meta.snapshot_date
  const end = windowEnd(data, 14)

  /* every match day in the data, with counts */
  const dayCounts = useMemo(() => {
    const m = new Map<string, { all: number; model: number }>()
    for (const f of data.fixtures) {
      const e = m.get(f.d) || { all: 0, model: 0 }
      e.all += 1
      if (f.p && f.lam) e.model += 1
      m.set(f.d, e)
    }
    return m
  }, [data])
  const dayList = useMemo(() => [...dayCounts.keys()].sort(), [dayCounts])
  const firstDay = dayList[0] || snap
  const lastDay = dayList[dayList.length - 1] || snap

  const dayParam = params.get('d')
  const day = dayParam && dayCounts.has(dayParam) ? dayParam : null
  const liveOn = params.get('live') === '1'
  const newsOn = params.get('news') === '1'

  const setParamsSoft = (mut: (p: URLSearchParams) => void) => {
    const next = new URLSearchParams(params)
    mut(next)
    setParams(next, { replace: true })
  }
  const setDay = (d: string | null) => {
    setParamsSoft((p) => { if (d) p.set('d', d); else p.delete('d') })
    setShownGroups(PAGE_DAYS)
  }
  const toggleLive = () => setParamsSoft((p) => { if (liveOn) p.delete('live'); else p.set('live', '1') })
  const toggleNews = () => setParamsSoft((p) => { if (newsOn) p.delete('news'); else p.set('news', '1') })

  /* calendar months that contain fixtures */
  const months = useMemo(() => {
    const out: string[] = []
    const [sy, sm] = firstDay.slice(0, 7).split('-').map(Number)
    const [ey, em] = lastDay.slice(0, 7).split('-').map(Number)
    let y = sy
    let m = sm
    while (y < ey || (y === ey && m <= em)) {
      out.push(`${y}-${String(m).padStart(2, '0')}`)
      m += 1
      if (m > 12) { m = 1; y += 1 }
    }
    return out
  }, [firstDay, lastDay])
  const [calMonth, setCalMonth] = useState<string>(() => (day || snap).slice(0, 7))
  useEffect(() => {
    if (!calOpen) return
    const want = (day || snap).slice(0, 7)
    setCalMonth(months.includes(want) ? want : months[0])
  }, [calOpen, day, snap, months])

  /* close the calendar on outside click or Escape */
  useEffect(() => {
    if (!calOpen) return
    const onDown = (e: PointerEvent) => {
      if (calRef.current && !calRef.current.contains(e.target as Node)) setCalOpen(false)
    }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setCalOpen(false) }
    window.addEventListener('pointerdown', onDown)
    window.addEventListener('keydown', onKey)
    return () => { window.removeEventListener('pointerdown', onDown); window.removeEventListener('keydown', onKey) }
  }, [calOpen])

  useEffect(() => { setShownGroups(PAGE_DAYS) }, [day, lg, pred, floor, q])

  const dayIdx = day ? dayList.indexOf(day) : -1
  const prevDay = dayIdx > 0 ? dayList[dayIdx - 1] : null
  const nextDay = dayIdx >= 0 && dayIdx < dayList.length - 1 ? dayList[dayIdx + 1] : null

  const openRef = useRef<(f: Fixture) => void>(() => {})
  openRef.current = (f: Fixture) => {
    if (!f.p || !f.lam) return
    setSelected(f)
    const next = new URLSearchParams(params)
    next.set('m', f.id)
    setParams(next, { replace: true })
  }
  const open = useCallback((f: Fixture) => openRef.current(f), [])
  const close = () => {
    setSelected(null)
    const next = new URLSearchParams(params)
    next.delete('m')
    setParams(next, { replace: true })
  }
  /* pick a day from the calendar: filter, close the popover and jump to the list */
  const pickDay = (iso: string) => {
    setDay(iso)
    setCalOpen(false)
    window.setTimeout(() => listRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 80)
  }

  const top = useMemo(() => topPicks(data, day ?? snap, day ?? end, 5), [data, day, snap, end])

  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase()
    return data.fixtures.filter((f: Fixture) => {
      if (day ? f.d !== day : f.d < snap) return false
      if (lg !== 'ALL' && f.lg !== lg) return false
      const modelled = !!(f.p && f.lam)
      if (pred === 'model' && !modelled) return false
      if (pred === 'none' && modelled) return false
      if (needle) {
        const hay = `${f.h} ${f.a} ${f.comp || ''} ${f.c || ''} ${f.lg ? leagueName(leagueByCode(data, f.lg), 'en') + ' ' + countryName(leagueByCode(data, f.lg), 'en') : ''}`.toLowerCase()
        if (!hay.includes(needle)) return false
      }
      if (floor !== '0') {
        if (!f.p) return false
        if (Math.max(...f.p) < parseFloat(floor)) return false
      }
      return true
    })
  }, [data, day, lg, q, floor, pred, snap])

  const groups = useMemo(() => {
    const map: { date: string; items: Fixture[] }[] = []
    for (const f of filtered) {
      const last = map[map.length - 1]
      if (last && last.date === f.d) last.items.push(f)
      else map.push({ date: f.d, items: [f] })
    }
    return map
  }, [filtered])

  const nModel = filtered.filter((f: Fixture) => f.p && f.lam).length
  const sortedLeagues = useMemo(() => [...data.leagues].sort((a, b) => a.country_en.localeCompare(b.country_en) || a.name_en.localeCompare(b.name_en)), [data])

  /* calendar grid for the current month */
  const calCur = months.includes(calMonth) ? calMonth : months[0]
  const calY = Number(calCur.slice(0, 4))
  const calM = Number(calCur.slice(5, 7))
  const calOffset = (new Date(Date.UTC(calY, calM - 1, 1)).getUTCDay() + 6) % 7
  const calDays = new Date(Date.UTC(calY, calM, 0)).getUTCDate()
  const calCells: (string | null)[] = [
    ...Array.from({ length: calOffset }, () => null),
    ...Array.from({ length: calDays }, (_, i) => `${calCur}-${String(i + 1).padStart(2, '0')}`),
  ]
  const calMonthIdx = months.indexOf(calCur)
  const wk = lang === 'fr' ? ['lun', 'mar', 'mer', 'jeu', 'ven', 'sam', 'dim'] : ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
  const dayInfo = day ? dayCounts.get(day) : null
  const spanLabel = day ? fmtDate(day, lang, { day: 'numeric', month: 'short' }) : bi('next 14 days', '14 prochains jours')

  return (
    <div className="page">
      <section className="page-hero compact">
        <div className="wrap">
          <div className="kicker mono"><span className="label">{bi('Match centre', 'Centre des matchs')}</span></div>
          <h1>{bi('Every match.', 'Chaque match.')}<br /><em className="gold">{bi('Every day.', 'Chaque jour.')}</em></h1>
          <p className="lede">{bi(
            `All remaining fixtures and every match in the global daily feed — ${data.meta.leagues.length} competitions across ${data.meta.countries} countries, plus the rest of the world’s listed matches. Open the calendar to pick any day and see all its predictions. Toggle the live board and the news feed right here.`,
            `Tous les matchs restants et chaque match du flux quotidien mondial — ${data.meta.leagues.length} compétitions dans ${data.meta.countries} pays, plus tous les autres matchs listés dans le monde. Ouvrez le calendrier pour choisir un jour et voir toutes ses prédictions. Affichez le tableau live et les actualités directement ici.`
          )}</p>
          <div className="hero-meta">
            <span className="chip gold"><i className="dot" /> {bi('Edition', 'Édition')} {snap} · {data.meta.generated_at.slice(11, 16)} UTC</span>
            <span className="chip">{data.meta.fixture_count.toLocaleString('en-US')} {bi('listed matches', 'matchs listés')}</span>
            <span className="chip">{data.meta.predicted_count.toLocaleString('en-US')} {bi('with model probabilities', 'avec probabilités')}</span>
            <span className="chip">{dayList.length} {bi('match days', 'jours de match')}</span>
            <span className="chip">{data.meta.models} {bi('models · self-calibrating', 'modèles · auto-calibrés')}</span>
          </div>
        </div>
      </section>

      {/* ---------------- toggle deck: Live, News, calendar ---------------- */}
      <div className="wrap tg-deck">
        <div className="tg-row">
          <button type="button" className={`tg-switch ${liveOn ? 'on' : ''}`} aria-pressed={liveOn} onClick={toggleLive}>
            <span className="tg-ico live" aria-hidden="true" />
            <b>{bi('Live board', 'Tableau live')}</b>
            <small>{data.live.counts.live} {bi('now', 'en cours')} · {data.live.counts.all} {bi('today', 'aujourd’hui')}</small>
          </button>
          <button type="button" className={`tg-switch ${newsOn ? 'on' : ''}`} aria-pressed={newsOn} onClick={toggleNews}>
            <span className="tg-ico" aria-hidden="true" />
            <b>{bi('News', 'Actus')}</b>
            <small>{data.news.length} {bi('headlines', 'titres')}</small>
          </button>
          <span className="tg-spacer" />
          <div className="cal-wrap" ref={calRef}>
            <button type="button" className={`cal-btn ${calOpen ? 'open' : ''}`} aria-expanded={calOpen} aria-haspopup="dialog" onClick={() => setCalOpen((v) => !v)}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M3 10h18M8 3v4M16 3v4" /></svg>
              <span>{day ? fmtDate(day, lang, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' }) : bi('All days', 'Tous les jours')}</span>
              <i className="caret" aria-hidden="true">▾</i>
            </button>
            {calOpen && (
              <div className="cal-pop" role="dialog" aria-label={bi('Match calendar', 'Calendrier des matchs')}>
                <div className="cal-head">
                  <b>{fmtDate(`${calCur}-01`, lang, { month: 'long', year: 'numeric' })}</b>
                  <div className="cal-nav">
                    <button type="button" disabled={calMonthIdx <= 0} onClick={() => setCalMonth(months[calMonthIdx - 1])} aria-label={bi('Previous month', 'Mois précédent')}>←</button>
                    <button type="button" disabled={calMonthIdx >= months.length - 1} onClick={() => setCalMonth(months[calMonthIdx + 1])} aria-label={bi('Next month', 'Mois suivant')}>→</button>
                  </div>
                </div>
                <div className="cal-week">{wk.map((d) => <span key={d}>{d}</span>)}</div>
                <div className="cal-grid">
                  {calCells.map((iso, i) => {
                    if (!iso) return <span key={`b${i}`} />
                    const info = dayCounts.get(iso)
                    const has = !!info && iso >= snap
                    return (
                      <button
                        key={iso}
                        type="button"
                        disabled={!has}
                        className={`cal-cell ${has ? 'has' : ''} ${iso === day ? 'sel' : ''} ${iso === snap ? 'today' : ''}`}
                        onClick={() => pickDay(iso)}
                        aria-pressed={iso === day}
                        aria-label={`${fmtDate(iso, lang, { weekday: 'long', day: 'numeric', month: 'long' })}${has ? ` — ${info!.all} ${bi('matches', 'matchs')}` : ''}`}
                        title={has ? `${info!.all} ${bi('matches', 'matchs')} · ${info!.model} ${bi('modelled', 'modélisés')}` : undefined}
                      >
                        <span className="cal-n">{Number(iso.slice(8))}{has && <i className="cal-ct">{info!.all}</i>}</span>
                      </button>
                    )
                  })}
                </div>
                <div className="cal-foot">
                  <button type="button" onClick={() => pickDay(snap)}>{bi('Today', 'Aujourd’hui')}</button>
                  <span>{dayList.length} {bi('match days', 'jours de match')}</span>
                  <button type="button" onClick={() => { setDay(null); setCalOpen(false) }}>{bi('All days', 'Tous les jours')}</button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {liveOn && (
        <section className="wrap tg-panel" key={`live-${liveOn}`} aria-label={bi('Live board', 'Tableau live')}>
          <LiveBoard data={data} onOpen={open} />
        </section>
      )}
      {newsOn && (
        <section className="wrap tg-panel" key={`news-${newsOn}`} aria-label={bi('News feed', 'Fil actu')}>
          <NewsFeed data={data} />
        </section>
      )}

      <div className="wrap" style={{ marginTop: 30 }}>
        <Reveal>
          <div className="board">
            <div className="board-col">
              <div className="board-head">
                <h3>{bi('Safest picks', 'Paris les plus sûrs')}</h3>
                <span className="mono">{spanLabel} · ≥68%</span>
              </div>
              <p className="board-sub">{bi(
                'Highest calibrated probability first, one pick per market family. Low risk starts at 80%.',
                'Probabilité calibrée la plus élevée d’abord, un pari par famille de marché. Le risque faible commence à 80 %.'
              )}</p>
              {top.safe.map((p: any) => <PickCard key={p.fx.id + p.c.key} fx={p.fx} c={p.c} data={data} onOpen={open} />)}
              {!top.safe.length && <div className="empty-state" style={{ padding: 24 }}>{bi('No qualifying pick for this selection.', 'Aucun pari qualifié pour cette sélection.')}</div>}
            </div>
            <div className="board-col">
              <div className="board-head">
                <h3>{bi('Most approved · strongest edge', 'Les plus approuvés · meilleur écart')}</h3>
                <span className="mono">{spanLabel} · ≥55%</span>
              </div>
              <p className="board-sub">{bi(
                'Largest gap between model probability and the league-average baseline. This is model conviction, not a claim of betting value — value needs a price.',
                'Plus grand écart entre la probabilité du modèle et la moyenne de ligue. C’est la conviction du modèle, pas une promesse de value — la value exige un prix.'
              )}</p>
              {top.strong.map((p: any) => <PickCard key={p.fx.id + p.c.key} fx={p.fx} c={p.c} data={data} onOpen={open} />)}
              {!top.strong.length && <div className="empty-state" style={{ padding: 24 }}>{bi('No qualifying pick for this selection.', 'Aucun pari qualifié pour cette sélection.')}</div>}
            </div>
          </div>
        </Reveal>
      </div>

      <div className="filter-bar">
        <div className="wrap filter-in">
          <div className="select-wrap">
            <select value={lg} onChange={(e) => setLg(e.target.value)} aria-label={bi('League', 'Ligue')}>
              <option value="ALL">{bi('All leagues & competitions', 'Toutes ligues et compétitions')}</option>
              {sortedLeagues.map((l: any) => (
                <option key={l.code} value={l.code}>{countryName(l, lang)} — {leagueName(l, lang)}</option>
              ))}
            </select>
          </div>
          <div className="select-wrap">
            <select value={pred} onChange={(e) => setPred(e.target.value as PredFilter)} aria-label={bi('Prediction filter', 'Filtre de prédiction')}>
              <option value="all">{bi('All matches', 'Tous les matchs')}</option>
              <option value="model">{bi('With model prediction', 'Avec prédiction')}</option>
              <option value="none">{bi('No model coverage', 'Sans modèle')}</option>
            </select>
          </div>
          <div className="select-wrap">
            <select value={floor} onChange={(e) => setFloor(e.target.value)} aria-label={bi('Confidence floor', 'Seuil de confiance')}>
              <option value="0">{bi('Any confidence', 'Toute confiance')}</option>
              <option value="0.6">{bi('Pick ≥ 60%', 'Pari ≥ 60 %')}</option>
              <option value="0.7">{bi('Pick ≥ 70%', 'Pari ≥ 70 %')}</option>
              <option value="0.8">{bi('Pick ≥ 80%', 'Pari ≥ 80 %')}</option>
            </select>
          </div>
          <div className="search-box">
            <svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={bi('Search team, league or country', 'Chercher équipe, ligue ou pays')} aria-label={bi('Search', 'Recherche')} />
          </div>
          <span className="filter-count">{filtered.length.toLocaleString('en-US')} {bi('matches', 'matchs')} · {nModel.toLocaleString('en-US')} {bi('modelled', 'modélisés')}</span>
        </div>
      </div>

      <div className="wrap" style={{ paddingBottom: 60 }}>
        <div className="day-nav" ref={listRef}>
          <button type="button" className="day-arrow" disabled={!prevDay} onClick={() => prevDay && setDay(prevDay)} aria-label={bi('Previous match day', 'Jour de match précédent')}>←</button>
          <div className="day-now">
            <span className="label">{day ? fmtDate(day, lang, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }) : bi('All match days', 'Tous les jours de match')}</span>
            <span className="mono">
              {day
                ? `${dayInfo?.all ?? 0} ${bi('matches', 'matchs')} · ${dayInfo?.model ?? 0} ${bi('modelled', 'modélisés')}`
                : `${dayList.length} ${bi('match days', 'jours de match')} · ${filtered.length.toLocaleString('en-US')} ${bi('matches', 'matchs')}`}
            </span>
          </div>
          <button type="button" className="day-arrow" disabled={!nextDay} onClick={() => nextDay && setDay(nextDay)} aria-label={bi('Next match day', 'Jour de match suivant')}>→</button>
          {day && <button type="button" className="day-quick" onClick={() => setDay(null)}>{bi('All days', 'Tous les jours')}</button>}
          {day !== snap && <button type="button" className="day-quick gold" onClick={() => setDay(snap)}>{bi('Today', 'Aujourd’hui')}</button>}
        </div>

        {!groups.length && (
          <div className="empty-state">
            <b>{bi('No fixtures match these filters.', 'Aucun match ne correspond à ces filtres.')}</b>
            {bi('Pick another day in the calendar or clear the search.', 'Choisissez un autre jour dans le calendrier ou effacez la recherche.')}
          </div>
        )}
        <DayGroups groups={groups} shown={shownGroups} data={data} lang={lang} bi={bi} onOpen={open} />
        {groups.length > shownGroups && (
          <div className="load-more">
            <button type="button" className="btn" onClick={() => setShownGroups((v) => v + PAGE_DAYS)}>
              <span>{bi(`Show more days (${groups.length - shownGroups} left)`, `Afficher plus de jours (${groups.length - shownGroups} restants)`)}</span><span className="arr">↓</span>
            </button>
          </div>
        )}
        <div className="callout" style={{ marginTop: 30 }}>
          <span className="ic">Ω</span>
          <p>{bi(
            'No odds are sold or linked here. Probabilities are model estimates from public data; “strongest edge” compares the model with its own league baseline, not with a bookmaker price. Gamble only what you can afford to lose. 18+.',
            'Aucune cote n’est vendue ni liée ici. Les probabilités sont des estimations du modèle à partir de données publiques ; « meilleur écart » compare le modèle à sa propre moyenne de ligue, pas à une cote bookmaker. Ne jouez que ce que vous pouvez perdre. 18+.'
          )}</p>
        </div>
      </div>

      <MatchPanel fx={selected} data={data} onClose={close} />
    </div>
  )
}
