import { Link } from 'react-router-dom'
import { Reveal } from '../components/Chrome'
import { TriBar } from '../components/ui'
import type { DailyMatch, Fixture, LiveMatch, OmegaData } from '../lib/data'
import { fmtDate, fmtDateTime, fmtPct, useT } from '../lib/i18n'
import { sideName } from '../lib/markets'

function statusText(st: string, min: number | null, bi: (en: string, fr: string) => string) {
  if (st === 'LIVE') return min != null ? `${min}'` : bi('Live', 'En direct')
  if (st === 'HT') return bi('HT', 'Mi-temps')
  if (st === 'FT') return bi('FT', 'Terminé')
  if (st === 'OFF') return bi('Off', 'Reporté')
  return ''
}

function order(st: string) {
  if (st === 'LIVE' || st === 'HT') return 0
  if (st === 'NS') return 1
  if (st === 'FT') return 2
  return 3
}

function LiveRow({ m, modelled, data, lang, bi }: { m: LiveMatch; modelled: boolean; data: OmegaData; lang: 'en' | 'fr'; bi: (en: string, fr: string) => string }) {
  const isLive = m.st === 'LIVE' || m.st === 'HT'
  const isFT = m.st === 'FT'
  const hasScore = m.hs != null && m.as != null
  const inner = (
    <>
      <div className="lv-time">
        {isLive || isFT ? (
          <>
            <span className="lv-score">{hasScore ? `${m.hs}–${m.as}` : '–'}</span>
            <small className={isLive ? 'live-min' : ''}>{statusText(m.st, m.min, bi)}</small>
          </>
        ) : (
          <>
            <b>{m.t || 'TBC'}</b>
            <small>UTC</small>
          </>
        )}
      </div>
      <div className="lv-teams">
        <div className="lv-league">{m.comp}{m.c && !m.comp.toLowerCase().includes(m.c.toLowerCase()) ? <span> · {m.c}</span> : null}</div>
        <div className="lv-names">{m.h} <em>vs</em> {m.a}</div>
      </div>
      <div className="lv-mid">
        {m.p ? (
          <>
            <TriBar p={m.p} thin />
            <div className="fx-probs">
              <span>1 <b>{fmtPct(m.p[0])}</b></span>
              <span>X <b>{fmtPct(m.p[1])}</b></span>
              <span>2 <b>{fmtPct(m.p[2])}</b></span>
            </div>
          </>
        ) : <span className="chip">{bi('No model', 'Pas de modèle')}</span>}
      </div>
      <div className="lv-pick">
        {m.pk ? (
          <>
            <span className="lbl">{bi('Safest pick', 'Plus sûr')}</span>
            <span className="val">{sideName(m.pk.m, m.pk.s, { h: m.h, a: m.a } as Fixture, lang)} <small>{fmtPct(m.pk.p)}</small></span>
          </>
        ) : <span className="lbl">—</span>}
      </div>
    </>
  )
  if (modelled) {
    return <Link to={`/fixtures?m=${m.id}`} className={`lv-row ${isLive ? 'lv-is-live' : ''}`}>{inner}</Link>
  }
  void data
  return <div className={`lv-row lv-plain ${isLive ? 'lv-is-live' : ''}`}>{inner}</div>
}

function pickText(m: DailyMatch, lang: 'en' | 'fr') {
  if (!m.pk) return '—'
  return sideName(m.pk.m, m.pk.s, { h: m.h, a: m.a } as Fixture, lang)
}

function DailyRow({ m, lang, bi }: { m: DailyMatch; lang: 'en' | 'fr'; bi: (en: string, fr: string) => string }) {
  const pk = m.pk
  const hit = pk?.hit
  return (
    <div className={`dl-row ${pk ? (hit === 1 ? 'dl-hit' : hit === 0 ? 'dl-miss' : '') : 'dl-plain'}`}>
      <div className="dl-score">{m.hs}–{m.as}</div>
      <div className="dl-teams">
        <div className="lv-league">{m.comp}{m.c && !m.comp.toLowerCase().includes(m.c.toLowerCase()) ? <span> · {m.c}</span> : null}</div>
        <div className="lv-names">{m.h} <em>vs</em> {m.a}</div>
      </div>
      <div className="dl-pick">
        {pk ? (
          <>
            <span className="dl-sel">{pickText(m, lang)} <small>{fmtPct(pk.p)}</small></span>
            {hit === 1 && <span className="chip good dl-badge">✓ {bi('Hit', 'Réussi')}</span>}
            {hit === 0 && <span className="chip bad dl-badge">✗ {bi('Miss', 'Manqué')}</span>}
            {hit == null && <span className="chip dl-badge">{bi('Not graded', 'Non noté')}</span>}
          </>
        ) : (
          <span className="mono" style={{ fontSize: 9.5, color: 'var(--dim)' }}>{bi('Not modelled', 'Non modélisé')}</span>
        )}
      </div>
    </div>
  )
}

export default function Live({ data }: { data: OmegaData }) {
  const { lang, bi } = useT()
  const live = data.live
  const matches = [...live.m].sort((a, b) => order(a.st) - order(b.st) || a.t.localeCompare(b.t) || a.comp.localeCompare(b.comp))
  const fxIds = new Set(data.fixtures.filter((f) => f.p && f.lam).map((f) => f.id))
  const days = [...data.daily.days].sort((a, b) => b.d.localeCompare(a.d))
  const nLive = matches.filter((m) => m.st === 'LIVE' || m.st === 'HT').length
  const nPred = matches.filter((m) => m.p).length

  return (
    <div className="page">
      <section className="page-hero">
        <div className="wrap">
          <div className="kicker mono"><span className="label">{bi('Live board & daily ledger', 'Tableau live et registre quotidien')}</span></div>
          <h1>{bi('Today live.', 'Aujourd’hui en direct.')}<br /><em className="gold">{bi('Yesterday graded.', 'Hier noté.')}</em></h1>
          <p className="lede">{bi(
            'Every football match in the global daily feed — live minutes, scores, model probabilities where we have team history, and a public hit/miss ledger for yesterday’s picks. The board refreshes automatically when a new edition is published.',
            'Tous les matchs de football du flux quotidien mondial — minutes en direct, scores, probabilités du modèle quand nous avons l’historique des équipes, et un registre public réussite/échec pour les paris d’hier. Le tableau se rafraîchit automatiquement dès qu’une nouvelle édition est publiée.'
          )}</p>
          <div className="hero-meta">
            <span className="chip gold"><i className="dot" /> {bi('Live feed', 'Flux live')} {live.date}</span>
            <span className="chip">{matches.length} {bi('matches today', 'matchs aujourd’hui')}</span>
            <span className="chip">{nLive} {bi('in play now', 'en cours')}</span>
            <span className="chip">{nPred} {bi('with model probabilities', 'avec probabilités')}</span>
            <span className="chip">{bi('Updated', 'Mis à jour')} {fmtDateTime(live.updated_at, lang).replace(' UTC', '')} UTC</span>
          </div>
        </div>
      </section>

      <div className="wrap" style={{ paddingBottom: 70 }}>
        <Reveal>
          <div className="sec-head-row">
            <div>
              <span className="label">{bi('Today', 'Aujourd’hui')} · {fmtDate(live.date, lang, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}</span>
              <h2 className="sec-title">{bi('All matches, one board.', 'Tous les matchs, un seul tableau.')}</h2>
            </div>
            <p className="sec-note">{bi(
              'Sorted live first, then upcoming, then finished. Probabilities are pre-match model estimates (they do not update for the current score). Refreshed by the automated workflow; live scores can lag behind the source by a few minutes.',
              'Triés en direct d’abord, puis à venir, puis terminés. Les probabilités sont des estimations pré-match (elles ne tiennent pas compte du score en cours). Rafraîchi par le workflow automatique ; les scores en direct peuvent avoir quelques minutes de retard sur la source.'
            )}</p>
          </div>
        </Reveal>
        {!matches.length && (
          <div className="empty-state"><b>{bi('No matches in today’s feed yet.', 'Aucun match dans le flux du jour pour l’instant.')}</b></div>
        )}
        <div className="lv-list">
          {matches.map((m) => <LiveRow key={m.id} m={m} modelled={!!(m.p && fxIds.has(m.id))} data={data} lang={lang} bi={bi} />)}
        </div>

        <Reveal>
          <div className="sec-head-row" style={{ marginTop: 64 }}>
            <div>
              <span className="label">{bi('Daily ledger', 'Registre quotidien')}</span>
              <h2 className="sec-title">{bi('What hit. What missed.', 'Ce qui a réussi. Ce qui a manqué.')}</h2>
            </div>
            <p className="sec-note">{bi(
              'Every settled day is graded from the safest pick the model made before kickoff (data available before that matchday). A hit means the selection came true in regular time. Matches outside our 38 modelled competitions stay on the board without a pick.',
              'Chaque journée terminée est notée sur le pari le plus sûr fait par le modèle avant le coup d’envoi (données disponibles avant cette journée). Réussi signifie que la sélection s’est réalisée en temps réglementaire. Les matchs hors de nos 38 compétitions modélisées restent au tableau sans pari.'
            )}</p>
          </div>
        </Reveal>
        <div className="dl-summary">
          <div className="kpi"><div className="v" style={{ color: 'var(--good)' }}>{data.daily.hit}</div><div className="k">{bi('safest picks hit (last two days)', 'paris plus sûrs réussis (deux derniers jours)')}</div></div>
          <div className="kpi"><div className="v" style={{ color: 'var(--clay)' }}>{data.daily.miss}</div><div className="k">{bi('safest picks missed', 'paris plus sûrs manqués')}</div></div>
          <div className="kpi"><div className="v">{data.daily.hit + data.daily.miss > 0 ? fmtPct(data.daily.hit / (data.daily.hit + data.daily.miss), 1) : '—'}</div><div className="k">{bi('observed hit rate on graded picks', 'taux de réussite observé sur les paris notés')}</div></div>
        </div>
        {days.map((day) => {
          const graded = day.m.filter((m) => m.pk && m.pk.hit != null)
          const others = day.m.filter((m) => !(m.pk && m.pk.hit != null))
          return (
            <div className="day-group" key={day.d}>
              <div className="day-head">
                <h3>{fmtDate(day.d, lang, { weekday: 'long', day: 'numeric', month: 'long' })}</h3>
                <span className="rule" />
                <span className="mono">{graded.length} {bi('graded', 'notés')} · {day.hit ?? 0} ✓ · {day.miss ?? 0} ✗ · {day.m.length} {bi('results', 'résultats')}</span>
              </div>
              <div className="dl-list">
                {graded.map((m) => <DailyRow key={m.id} m={m} lang={lang} bi={bi} />)}
                {!graded.length && <div className="empty-state" style={{ padding: 20 }}>{bi('No modelled matches finished on this day in the feed.', 'Aucun match modélisé terminé ce jour dans le flux.')}</div>}
              </div>
              {others.length > 0 && (
                <details className="dl-more">
                  <summary>{bi('Other results in the global feed', 'Autres résultats du flux mondial')} ({others.length})</summary>
                  <div className="dl-list dl-other">
                    {others.map((m) => <DailyRow key={m.id} m={m} lang={lang} bi={bi} />)}
                  </div>
                </details>
              )}
            </div>
          )
        })}
        <div className="callout" style={{ marginTop: 30 }}>
          <span className="ic">Ω</span>
          <p>{bi(
            'No odds are sold or linked here. Probabilities are model estimates, not certainties. A published hit or miss is never removed or edited. 18+.',
            'Aucune cote n’est vendue ni liée ici. Les probabilités sont des estimations, pas des certitudes. Un résultat réussi ou manqué n’est jamais supprimé ni modifié. 18+.'
          )}</p>
        </div>
      </div>
    </div>
  )
}
