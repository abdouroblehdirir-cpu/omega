import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Reveal } from '../components/Chrome'
import { MatchPanel } from '../components/MatchPanel'
import { FixtureRow, PickCard, topPicks, windowEnd } from '../components/ui'
import { addDays, leagueByCode, leagueName, type Fixture } from '../lib/data'
import { fmtDate, useT } from '../lib/i18n'

type Win = '3' | '7' | '14' | 'all'

export default function Fixtures({ data }: { data: any }) {
  const { lang, bi } = useT()
  const [params, setParams] = useSearchParams()
  const [win, setWin] = useState<Win>('7')
  const [lg, setLg] = useState<string>(params.get('lg') || 'ALL')
  const [floor, setFloor] = useState<string>('0')
  const [q, setQ] = useState('')
  const [limit, setLimit] = useState(30)
  const [selected, setSelected] = useState<Fixture | null>(() => data.fixtures.find((f: Fixture) => f.id === params.get('m')) || null)

  const snap: string = data.meta.snapshot_date
  const end = windowEnd(data, 14)
  const top = useMemo(() => topPicks(data, snap, end, 5), [data, snap, end])

  const open = (f: Fixture) => {
    setSelected(f)
    const next = new URLSearchParams(params)
    next.set('m', f.id)
    setParams(next, { replace: true })
  }
  const close = () => {
    setSelected(null)
    const next = new URLSearchParams(params)
    next.delete('m')
    setParams(next, { replace: true })
  }

  const filtered = useMemo(() => {
    const upper = win === 'all' ? '9999-12-31' : addDays(snap, parseInt(win, 10))
    const needle = q.trim().toLowerCase()
    return data.fixtures.filter((f: Fixture) => {
      if (f.d < snap || f.d > upper) return false
      if (lg !== 'ALL' && f.lg !== lg) return false
      if (needle && !(f.h.toLowerCase().includes(needle) || f.a.toLowerCase().includes(needle) || leagueName(leagueByCode(data, f.lg), 'en').toLowerCase().includes(needle))) return false
      if (floor !== '0') {
        const p = Math.max(...f.p)
        if (p < parseFloat(floor)) return false
      }
      return true
    })
  }, [data, win, lg, q, floor, snap])

  const shown = filtered.slice(0, limit)
  const groups = useMemo(() => {
    const map: { date: string; items: Fixture[] }[] = []
    for (const f of shown) {
      const last = map[map.length - 1]
      if (last && last.date === f.d) last.items.push(f)
      else map.push({ date: f.d, items: [f] })
    }
    return map
  }, [shown])

  return (
    <div className="page">
      <section className="page-hero">
        <div className="wrap">
          <div className="kicker mono"><span className="label">{bi('Fixture room', 'Salle des matchs')}</span></div>
          <h1>{bi('Every fixture.', 'Chaque match.')}<br /><em className="gold">{bi('Every market.', 'Chaque marché.')}</em></h1>
          <p className="lede">{bi(
            'All remaining 2026/27 fixtures in eight leagues — dates, kickoff times, ensemble probabilities, safest picks, strongest edges and risk levels. Open any match for goals, halves, corners, cards and the ten-model breakdown.',
            'Tous les matchs restants de 2026/27 dans huit ligues — dates, heures de coup d’envoi, probabilités de l’ensemble, paris les plus sûrs, meilleurs écarts et niveaux de risque. Ouvrez un match pour les buts, mi-temps, corners, cartons et le détail des dix modèles.'
          )}</p>
          <div className="hero-meta">
            <span className="chip gold"><i className="dot" /> {bi('Edition', 'Édition')} {snap}</span>
            <span className="chip">{data.fixtures.length} {bi('upcoming fixtures', 'matchs à venir')}</span>
            <span className="chip">{data.meta.leagues.length} {bi('leagues', 'ligues')}</span>
            <span className="chip">{bi('10-model ensemble', 'Ensemble de 10 modèles')}</span>
            <span className="chip">{bi('Self-calibrating', 'Auto-calibré')}</span>
          </div>
        </div>
      </section>

      <div className="wrap">
        <Reveal>
          <div className="board">
            <div className="board-col">
              <div className="board-head">
                <h3>{bi('Safest picks', 'Paris les plus sûrs')}</h3>
                <span className="mono">{bi('next 14 days', '14 prochains jours')} · ≥68%</span>
              </div>
              <p className="board-sub">{bi(
                'Highest calibrated probability first, one pick per market family. Low risk starts at 80%.',
                'Probabilité calibrée la plus élevée d’abord, un pari par famille de marché. Le risque faible commence à 80 %.'
              )}</p>
              {top.safe.map((p: any) => <PickCard key={p.fx.id + p.c.key} fx={p.fx} c={p.c} data={data} onOpen={open} />)}
            </div>
            <div className="board-col">
              <div className="board-head">
                <h3>{bi('Most approved · strongest edge', 'Les plus approuvés · meilleur écart')}</h3>
                <span className="mono">{bi('next 14 days', '14 prochains jours')} · ≥55%</span>
              </div>
              <p className="board-sub">{bi(
                'Largest gap between model probability and the league-average baseline. This is model conviction, not a claim of betting value — value needs a price.',
                'Plus grand écart entre la probabilité du modèle et la moyenne de ligue. C’est la conviction du modèle, pas une promesse de value — la value exige un prix.'
              )}</p>
              {top.strong.map((p: any) => <PickCard key={p.fx.id + p.c.key} fx={p.fx} c={p.c} data={data} onOpen={open} />)}
            </div>
          </div>
        </Reveal>
      </div>

      <div className="filter-bar">
        <div className="wrap filter-in">
          <div className="seg" role="group" aria-label={bi('Date window', 'Fenêtre de dates')}>
            {(['3', '7', '14', 'all'] as Win[]).map((w) => (
              <button key={w} className={win === w ? 'on' : ''} onClick={() => { setWin(w); setLimit(30) }}>
                {w === 'all' ? bi('All season', 'Toute la saison') : `${bi('Next', 'Prochains')} ${w} ${bi('days', 'jours')}`}
              </button>
            ))}
          </div>
          <div className="select-wrap">
            <select value={lg} onChange={(e) => { setLg(e.target.value); setLimit(30) }} aria-label={bi('League', 'Ligue')}>
              <option value="ALL">{bi('All leagues', 'Toutes les ligues')}</option>
              {data.leagues.map((l: any) => <option key={l.code} value={l.code}>{lang === 'fr' ? l.name_fr : l.name_en}</option>)}
            </select>
          </div>
          <div className="select-wrap">
            <select value={floor} onChange={(e) => { setFloor(e.target.value); setLimit(30) }} aria-label={bi('Confidence floor', 'Seuil de confiance')}>
              <option value="0">{bi('Any confidence', 'Toute confiance')}</option>
              <option value="0.6">{bi('Pick ≥ 60%', 'Pari ≥ 60 %')}</option>
              <option value="0.7">{bi('Pick ≥ 70%', 'Pari ≥ 70 %')}</option>
              <option value="0.8">{bi('Pick ≥ 80%', 'Pari ≥ 80 %')}</option>
            </select>
          </div>
          <div className="search-box">
            <svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
            <input value={q} onChange={(e) => { setQ(e.target.value); setLimit(30) }} placeholder={bi('Search team or league', 'Chercher une équipe ou ligue')} aria-label={bi('Search', 'Recherche')} />
          </div>
          <span className="filter-count">{filtered.length} {bi('fixtures', 'matchs')}</span>
        </div>
      </div>

      <div className="wrap" style={{ paddingBottom: 60 }}>
        {!groups.length && (
          <div className="empty-state">
            <b>{bi('No fixtures match these filters.', 'Aucun match ne correspond à ces filtres.')}</b>
            {bi('Widen the date window or clear the search.', 'Élargissez la fenêtre de dates ou effacez la recherche.')}
          </div>
        )}
        {groups.map((g) => (
          <div className="day-group" key={g.date}>
            <div className="day-head">
              <h3>{fmtDate(g.date, lang, { weekday: 'long', day: 'numeric', month: 'long' })}</h3>
              <span className="rule" />
              <span className="mono">{g.items.length} {bi('matches', 'matchs')}</span>
            </div>
            <div className="fx-list">
              {g.items.map((f) => <FixtureRow key={f.id} fx={f} data={data} onOpen={open} />)}
            </div>
          </div>
        ))}
        {filtered.length > limit && (
          <div className="load-more">
            <button className="btn" onClick={() => setLimit((l) => l + 30)}>
              <span>{bi('Load more fixtures', 'Afficher plus de matchs')} ({filtered.length - limit})</span><span className="arr">↓</span>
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
