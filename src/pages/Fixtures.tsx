import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Reveal } from '../components/Chrome'
import { MatchPanel } from '../components/MatchPanel'
import { FixtureRow, PickCard, topPicks, windowEnd } from '../components/ui'
import { addDays, countryName, fixtureComp, leagueByCode, leagueName, type Fixture, type OmegaData } from '../lib/data'
import { fmtDate, useT } from '../lib/i18n'

type Win = '3' | '7' | 'all'
type PredFilter = 'all' | 'model' | 'none'

export default function Fixtures({ data }: { data: OmegaData }) {
  const { lang, bi } = useT()
  const [params, setParams] = useSearchParams()
  const [win, setWin] = useState<Win>('7')
  const [lg, setLg] = useState<string>(params.get('lg') || 'ALL')
  const [floor, setFloor] = useState<string>('0')
  const [pred, setPred] = useState<PredFilter>('all')
  const [q, setQ] = useState('')
  const [selected, setSelected] = useState<Fixture | null>(() => {
    const found = data.fixtures.find((f: Fixture) => f.id === params.get('m'))
    return found && found.p && found.lam ? found : null
  })

  const snap: string = data.meta.snapshot_date
  const end = windowEnd(data, 14)
  const top = useMemo(() => topPicks(data, snap, end, 5), [data, snap, end])

  const open = (f: Fixture) => {
    if (!f.p || !f.lam) return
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
  }, [data, win, lg, q, floor, pred, snap])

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

  return (
    <div className="page">
      <section className="page-hero">
        <div className="wrap">
          <div className="kicker mono"><span className="label">{bi('Fixture room', 'Salle des matchs')}</span></div>
          <h1>{bi('Every match.', 'Chaque match.')}<br /><em className="gold">{bi('Every day.', 'Chaque jour.')}</em></h1>
          <p className="lede">{bi(
            `All remaining fixtures and every match in the global daily feed — every league we can model (${data.meta.leagues.length} competitions, ${data.meta.countries} countries) plus the rest of the world's listed matches from today's LiveScore feed. Each modelled match shows ensemble probabilities, the safest pick, the strongest edge and risk. Matches outside our modelled competitions stay on the board with live scores and results, marked “No model coverage”.`,
            `Tous les matchs restants et chaque match du flux quotidien mondial — toutes les ligues que nous pouvons modéliser (${data.meta.leagues.length} compétitions, ${data.meta.countries} pays) plus les autres matchs listés dans le flux LiveScore du jour. Chaque match modélisé affiche les probabilités de l'ensemble, le pari le plus sûr, le meilleur écart et le risque. Les matchs hors de nos compétitions modélisées restent au tableau avec scores et résultats, marqués « Hors couverture du modèle ».`
          )}</p>
          <div className="hero-meta">
            <span className="chip gold"><i className="dot" /> {bi('Edition', 'Édition')} {snap} · {data.meta.generated_at.slice(11, 16)} UTC</span>
            <span className="chip">{data.meta.fixture_count.toLocaleString('en-US')} {bi('listed matches', 'matchs listés')}</span>
            <span className="chip">{data.meta.predicted_count.toLocaleString('en-US')} {bi('with model probabilities', 'avec probabilités')}</span>
            <span className="chip">{data.meta.leagues.length} {bi('competitions', 'compétitions')}</span>
            <span className="chip">{data.meta.models} {bi('models · self-calibrating', 'modèles · auto-calibrés')}</span>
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
            {(['3', '7', 'all'] as Win[]).map((w) => (
              <button key={w} className={win === w ? 'on' : ''} onClick={() => setWin(w)}>
                {w === 'all' ? bi('All season', 'Toute la saison') : w === '7' ? bi('Next 7 days', '7 prochains jours') : bi('Next 3 days', '3 prochains jours')}
              </button>
            ))}
          </div>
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
        {!groups.length && (
          <div className="empty-state">
            <b>{bi('No fixtures match these filters.', 'Aucun match ne correspond à ces filtres.')}</b>
            {bi('Widen the date window or clear the search.', 'Élargissez la fenêtre de dates ou effacez la recherche.')}
          </div>
        )}
        {groups.map((g) => {
          const gm = g.items.filter((f) => f.p && f.lam).length
          return (
            <div className="day-group" key={g.date}>
              <div className="day-head">
                <h3>{fmtDate(g.date, lang, { weekday: 'long', day: 'numeric', month: 'long' })}</h3>
                <span className="rule" />
                <span className="mono">{g.items.length} {bi('matches', 'matchs')} · {gm} {bi('modelled', 'modélisés')}</span>
              </div>
              <div className="fx-list">
                {g.items.map((f) => <FixtureRow key={f.id} fx={f} data={data} onOpen={open} />)}
              </div>
            </div>
          )
        })}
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
