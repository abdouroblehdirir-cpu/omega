import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { leagueByCode, leagueName, countryName, type Fixture, type OmegaData } from '../lib/data'
import { fmtDate, fmtNum, fmtPct, fmtKickoffEAT, useT } from '../lib/i18n'
import { marketsFor, picksFor, sideName, toPick, type Pick } from '../lib/markets'
import { FormPills, RiskChip, TriBar, ringStyle } from './ui'

type Tab = 'overview' | 'goals' | 'halves' | 'extras' | 'models'

function OverUnder({ market, mk }: { market: string; mk: ReturnType<typeof marketsFor> }) {
  const { lang } = useT()
  const over = mk.candidates.find((c) => c.key === `${market}:over`)
  const under = mk.candidates.find((c) => c.key === `${market}:under`)
  if (!over || !under) return null
  const hot = over.p >= under.p ? 'over' : 'under'
  return (
    <div className="mk-line">
      <div className="mk-top"><span>{sideLabel(market, lang)}</span></div>
      {[over, under].map((c) => (
        <div key={c.side} className={`mk-opt ${c.side === hot ? 'hot' : ''}`}>
          <span>{c.side === 'over' ? (lang === 'fr' ? 'Plus' : 'Over') : (lang === 'fr' ? 'Moins' : 'Under')}</span>
          <span className="track"><i style={ringStyle(c.p)} /></span>
          <b>{fmtPct(c.p, 1)}</b>
        </div>
      ))}
    </div>
  )
}

function sideLabel(market: string, lang: 'en' | 'fr') {
  const en = lang === 'en'
  const line = market.match(/(\d+)$/)?.[1]
  const l = line ? parseInt(line, 10) / 10 : 2.5
  if (market.startsWith('cn_ou')) return `${en ? 'Total corners' : 'Total corners'} · ${l}`
  if (market.startsWith('yc_ou')) return `${en ? 'Total yellow cards' : 'Total cartons jaunes'} · ${l}`
  if (market.startsWith('ht_ou')) return `${en ? '1st half goals' : 'Buts 1re MT'} · ${l}`
  if (market.startsWith('sh_ou')) return `${en ? '2nd half goals' : 'Buts 2e MT'} · ${l}`
  if (market.startsWith('th')) return `${en ? 'Home team goals' : 'Buts équipe domicile'} · ${l}`
  if (market.startsWith('ta')) return `${en ? 'Away team goals' : 'Buts équipe extérieur'} · ${l}`
  return `${en ? 'Total goals' : 'Total buts'} · ${l}`
}

function OneX2({ p, base, labels, hotIdx, bi }: { p: [number, number, number]; base: [number, number, number]; labels: [string, string, string]; hotIdx: number; bi: (en: string, fr: string) => string }) {
  return (
    <div className="big-1x2">
      {[0, 1, 2].map((i) => (
        <div key={i} className={`cell ${i === hotIdx ? 'hot' : ''}`}>
          <small>{labels[i]}</small>
          <b>{fmtPct(p[i], 1)}</b>
          <i>{bi('baseline', 'moyenne')} {fmtPct(base[i], 1)}</i>
        </div>
      ))}
    </div>
  )
}

function PickDetail({ pk, fx }: { pk: Pick; fx: Fixture }) {
  const { lang, bi } = useT()
  return (
    <div className="pick-detail">
      <div className="pd-top">
        <span className="pd-sel">{sideName(pk.c.market, pk.c.side, fx, lang)}</span>
        <span className="pd-p">{fmtPct(pk.c.p, 1)}</span>
      </div>
      <p>{pk.reason}</p>
      <div className="pd-meta">
        <RiskChip risk={pk.risk} lang={lang} />
        {(pk.c.p - pk.c.base) > 0.005 && <span className="chip good">{bi('Edge', 'Écart')} +{Math.round((pk.c.p - pk.c.base) * 100)} pts</span>}
      </div>
    </div>
  )
}

export function MatchPanel({ fx, data, onClose }: { fx: Fixture | null; data: OmegaData; onClose: () => void }) {
  const { lang, bi } = useT()
  const [shown, setShown] = useState<Fixture | null>(fx)
  const [tab, setTab] = useState<Tab>('overview')
  useEffect(() => {
    if (fx) { setShown(fx); setTab('overview') }
    else { const t = window.setTimeout(() => setShown(null), 780); return () => window.clearTimeout(t) }
  }, [fx])
  useEffect(() => {
    if (!fx) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => { window.removeEventListener('keydown', onKey); document.body.style.overflow = '' }
  }, [fx, onClose])

  const f = fx || shown
  const open = !!fx
  if (!f) return createPortal(<><div className="panel-overlay" /><aside className="panel" /></>, document.body)

  if (!f.p || !f.lam) return null
  const fp = f.p
  const md = f.md
  const lg = leagueByCode(data, f.lg)
  const mk = marketsFor(f, lg)
  const pk = picksFor(f, lg)
  const H = (data.teams[f.lg] || {})[f.h]
  const A = (data.teams[f.lg] || {})[f.a]
  const hotIdx = fp.indexOf(Math.max(...fp))
  const h1 = mk.candidates.find((c) => c.key === 'ht1x2:1')!, hx = mk.candidates.find((c) => c.key === 'ht1x2:X')!, h2 = mk.candidates.find((c) => c.key === 'ht1x2:2')!
  const s1 = mk.candidates.find((c) => c.key === 'sh1x2:1')!, sx = mk.candidates.find((c) => c.key === 'sh1x2:X')!, s2 = mk.candidates.find((c) => c.key === 'sh1x2:2')!
  const htHot = [h1, hx, h2].map((c) => c.p).indexOf(Math.max(h1.p, hx.p, h2.p))
  const shHot = [s1, sx, s2].map((c) => c.p).indexOf(Math.max(s1.p, sx.p, s2.p))
  const btts = mk.candidates.find((c) => c.key === 'btts:yes')!, dcs = mk.candidates.filter((c) => c.market === 'dc')
  const tabs: { id: Tab; en: string; fr: string }[] = [
    { id: 'overview', en: 'Overview', fr: 'Aperçu' },
    { id: 'goals', en: 'Goals', fr: 'Buts' },
    { id: 'halves', en: 'Halves', fr: 'Mi-temps' },
    { id: 'extras', en: 'Corners & cards', fr: 'Corners & cartons' },
    { id: 'models', en: 'Models', fr: 'Modèles' },
  ]
  const ensW = data.models.map((m, i) => ({ m, w: data.backtest.models[i]?.weight ?? 0 }))
  const T = data.backtest.snapshots[data.backtest.snapshots.length - 1]?.T ?? 1

  const tabsEl = (
    <div className="panel-tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={tab === t.id} className={tab === t.id ? 'on' : ''} onClick={() => setTab(t.id)}>{bi(t.en, t.fr)}</button>
      ))}
    </div>
  )

  return createPortal(
    <>
      <div className={`panel-overlay ${open ? 'open' : ''}`} onClick={onClose} />
      <aside className={`panel ${open ? 'open' : ''}`} role="dialog" aria-modal="true" aria-label={`${f.h} vs ${f.a}`}>
        <div className="panel-head">
          <div className="panel-top">
            <div className="panel-league">
              {leagueName(lg, lang)} <span>·</span> {countryName(lg, lang)} {f.r ? <><span>·</span> {bi('Matchday', 'Journée')} {f.r}</> : null}
            </div>
            <button className="panel-close" onClick={onClose} aria-label={bi('Close', 'Fermer')}>✕</button>
          </div>
          <div className="panel-title">
            <div className="tname">{f.h}</div>
            <div className="tvs">{bi('vs', 'vs')}</div>
            <div className="tname away">{f.a}</div>
          </div>
          <div style={{ display: 'flex', justifyContent: 'center', flexWrap: 'wrap', gap: 8, marginTop: 10 }}>
            <span className="mono" style={{ color: 'var(--muted)', fontSize: 10 }}>{fmtDate(f.d, lang, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })} · {fmtKickoffEAT(f.d, f.t, f.tz, f.lg ? leagueByCode(data, f.lg).country_en : '', lang)}</span>
            <span className="chip">{f.src === 'livescore' ? bi('Daily feed · LiveScore', 'Flux quotidien · LiveScore') : f.src === 'thesportsdb' ? bi('Kickoff verified · TheSportsDB', 'Coup d’envoi vérifié · TheSportsDB') : bi('Calendar · openfootball', 'Calendrier · openfootball')}</span>
            {f.k === 'cross' && <span className="chip gold">{bi('Cross-competition ratings model', 'Modèle de notes inter-compétitions')}</span>}
          </div>
          <div className="panel-xg" style={{ marginTop: 12 }}>
            <span>{bi('Model expected goals', 'Buts attendus du modèle')}</span>
            <b>{fmtNum(mk.expH, 2)}</b><span>–</span><b>{fmtNum(mk.expA, 2)}</b>
          </div>
          <div style={{ marginTop: 14 }}><TriBar p={fp} /></div>
          <div className="fx-probs" style={{ marginTop: 8 }}>
            <span>{f.h} <b>{fmtPct(fp[0], 1)}</b></span>
            <span>{bi('Draw', 'Nul')} <b>{fmtPct(fp[1], 1)}</b></span>
            <span>{f.a} <b>{fmtPct(fp[2], 1)}</b></span>
          </div>
          {tabsEl}
        </div>
        <div className="panel-body">
          {tab === 'overview' && (
            <>
              <section>
                <h4>{bi('Result · regular time', 'Résultat · temps réglementaire')} <span>{bi('ensemble, calibrated', 'ensemble, calibré')}</span></h4>
                <OneX2 p={fp} base={mk.baseP} labels={[`1 · ${f.h}`, `X · ${bi('Draw', 'Nul')}`, `2 · ${f.a}`]} hotIdx={hotIdx} bi={bi} />
              </section>
              <section>
                <h4>{bi('Safest picks', 'Paris les plus sûrs')} <span>{bi('high probability, lower risk', 'forte probabilité, risque réduit')}</span></h4>
                {pk.safe.map((c) => <PickDetail key={c.key} pk={toPick(c, f, mk, lg, data, lang)} fx={f} />)}
                {!pk.safe.length && <p className="panel-note">{bi('No selection reaches the 68% safety threshold in this fixture.', 'Aucune sélection n’atteint le seuil de sûreté de 68 % sur ce match.')}</p>}
              </section>
              <section>
                <h4>{bi('Most approved · strongest edge', 'Les plus approuvés · meilleur écart')} <span>{bi('model probability minus league baseline', 'probabilité du modèle moins la moyenne de ligue')}</span></h4>
                {pk.strong.map((c) => <PickDetail key={c.key} pk={toPick(c, f, mk, lg, data, lang)} fx={f} />)}
                {!pk.strong.length && <p className="panel-note">{bi('No selection clears the edge threshold in this fixture.', 'Aucune sélection ne dépasse le seuil d’écart sur ce match.')}</p>}
              </section>
              <section>
                <h4>{bi('Quick markets', 'Marchés rapides')}</h4>
                <div className="mk-grid">
                  <div className="mk-line">
                    <div className="mk-top"><span>{bi('Both teams score', 'Les deux équipes marquent')}</span></div>
                    {['yes', 'no'].map((side) => {
                      const c = mk.candidates.find((x) => x.key === `btts:${side}`)!
                      return (
                        <div key={side} className={`mk-opt ${c.p >= btts.p ? 'hot' : ''}`}>
                          <span>{side === 'yes' ? bi('Yes', 'Oui') : bi('No', 'Non')}</span>
                          <span className="track"><i style={ringStyle(c.p)} /></span><b>{fmtPct(c.p, 1)}</b>
                        </div>
                      )
                    })}
                  </div>
                  <div className="mk-line">
                    <div className="mk-top"><span>{bi('Double chance', 'Double chance')}</span></div>
                    {dcs.map((c) => (
                      <div key={c.key} className="mk-opt">
                        <span>{c.side}</span><span className="track"><i style={ringStyle(c.p)} /></span><b>{fmtPct(c.p, 1)}</b>
                      </div>
                    ))}
                  </div>
                </div>
              </section>
              <section>
                <h4>{bi('Most likely scores', 'Scores les plus probables')}</h4>
                <div className="score-grid">
                  {mk.correct.map((s) => (
                    <div className="score-cell" key={s.score}><b>{s.score}</b><span>{fmtPct(s.p, 1)}</span></div>
                  ))}
                </div>
              </section>
              {H && A && (
                <section>
                  <h4>{bi('Season evidence', 'Éléments de saison')} <span>{bi('2026/27 to date · per match', '2026/27 à ce jour · par match')}</span></h4>
                  <table className="stats-table">
                    <thead><tr><th></th><th>{f.h}</th><th>{f.a}</th></tr></thead>
                    <tbody>
                      <tr><td>{bi('Played · points', 'Joués · points')}</td><td><b>{H.mp} · {H.pts}</b></td><td><b>{A.mp} · {A.pts}</b></td></tr>
                      <tr><td>{bi('Goals for / against', 'Buts pour / contre')}</td><td><b>{fmtNum(H.gf)} / {fmtNum(H.ga)}</b></td><td><b>{fmtNum(A.gf)} / {fmtNum(A.ga)}</b></td></tr>
                      <tr><td>{bi('xG for / against', 'xG pour / contre')}</td><td><b>{fmtNum(H.xgf)} / {fmtNum(H.xga)}</b></td><td><b>{fmtNum(A.xgf)} / {fmtNum(A.xga)}</b></td></tr>
                      <tr><td>{bi('Corners won / conceded', 'Corners gagnés / concédés')}</td><td><b>{fmtNum(H.cgf, 1)} / {fmtNum(H.cga, 1)}</b></td><td><b>{fmtNum(A.cgf, 1)} / {fmtNum(A.cga, 1)}</b></td></tr>
                      <tr><td>{bi('Yellow cards for / against', 'Cartons jaunes pour / contre')}</td><td><b>{fmtNum(H.yf, 1)} / {fmtNum(H.ya, 1)}</b></td><td><b>{fmtNum(A.yf, 1)} / {fmtNum(A.ya, 1)}</b></td></tr>
                      <tr><td>{bi('Form (last 5)', 'Forme (5 derniers)')}</td><td><FormPills form={H.form} /></td><td><FormPills form={A.form} /></td></tr>
                    </tbody>
                  </table>
                </section>
              )}
            </>
          )}

          {tab === 'goals' && (
            <>
              <section>
                <h4>{bi('Total goals', 'Total de buts')} <span>{bi('over / under', 'plus / moins')}</span></h4>
                <div className="mk-grid">
                  <OverUnder market="ou15" mk={mk} />
                  <OverUnder market="ou25" mk={mk} />
                  <OverUnder market="ou35" mk={mk} />
                </div>
              </section>
              <section>
                <h4>{bi('Team goals', 'Buts par équipe')}</h4>
                <div className="mk-grid">
                  <OverUnder market="th05" mk={mk} />
                  <OverUnder market="ta05" mk={mk} />
                  <OverUnder market="th15" mk={mk} />
                  <OverUnder market="ta15" mk={mk} />
                </div>
                <p className="panel-note">{bi('Goals markets come from the ensemble expected-goal scoreline distribution with a Dixon-Coles low-score correction.', 'Les marchés de buts proviennent de la distribution des scores attendus de l’ensemble, avec correction Dixon-Coles des petits scores.')}</p>
              </section>
            </>
          )}

          {tab === 'halves' && (
            <>
              <section>
                <h4>{bi('First half', 'Première mi-temps')} <span>{bi('model expects', 'le modèle attend')} {fmtNum(mk.lamH1 + mk.lamA1)} {bi('goals', 'buts')}</span></h4>
                <OneX2 p={[h1.p, hx.p, h2.p]} base={[h1.base, hx.base, h2.base]} labels={[`1 · ${f.h}`, `X · ${bi('Draw', 'Nul')}`, `2 · ${f.a}`]} hotIdx={htHot} bi={bi} />
                <div className="mk-grid" style={{ marginTop: 10 }}>
                  <OverUnder market="ht_ou05" mk={mk} />
                  <OverUnder market="ht_ou15" mk={mk} />
                </div>
              </section>
              <section>
                <h4>{bi('Second half', 'Deuxième mi-temps')} <span>{bi('model expects', 'le modèle attend')} {fmtNum(mk.lamH2 + mk.lamA2)} {bi('goals', 'buts')}</span></h4>
                <OneX2 p={[s1.p, sx.p, s2.p]} base={[s1.base, sx.base, s2.base]} labels={[`1 · ${f.h}`, `X · ${bi('Draw', 'Nul')}`, `2 · ${f.a}`]} hotIdx={shHot} bi={bi} />
                <div className="mk-grid" style={{ marginTop: 10 }}>
                  <OverUnder market="sh_ou05" mk={mk} />
                  <OverUnder market="sh_ou15" mk={mk} />
                </div>
                <p className="panel-note">{bi('Half splits use each team’s real first-half scoring share from four seasons of half-time scores, shrunk toward the league share. Second half = full time minus first half.', 'La répartition par mi-temps utilise la part réelle de buts en première période de chaque équipe sur quatre saisons de scores à la mi-temps, ramenée vers la moyenne de ligue. Deuxième période = temps complet moins première période.')}</p>
              </section>
            </>
          )}

          {tab === 'extras' && (
            <>
              <section>
                <h4>{bi('Total corners', 'Total corners')} <span>{bi('model expects', 'le modèle attend')} {f.cn ? fmtNum(f.cn[0] + f.cn[1], 1) : '—'}</span></h4>
                {f.cn ? (
                  <div className="mk-grid">
                    <OverUnder market="cn_ou85" mk={mk} />
                    <OverUnder market="cn_ou95" mk={mk} />
                    <OverUnder market="cn_ou105" mk={mk} />
                  </div>
                ) : <p className="panel-note">{bi('No corner data for these teams in the source.', 'Pas de données de corners pour ces équipes dans la source.')}</p>}
              </section>
              <section>
                <h4>{bi('Total yellow cards', 'Total cartons jaunes')} <span>{bi('model expects', 'le modèle attend')} {f.yc ? fmtNum(f.yc[0] + f.yc[1], 1) : '—'}</span></h4>
                {f.yc ? (
                  <div className="mk-grid">
                    {(['yc_ou25', 'yc_ou35', 'yc_ou45', 'yc_ou55'] as const).map((m) => <OverUnder key={m} market={m} mk={mk} />)}
                  </div>
                ) : <p className="panel-note">{bi('No card data for these teams in the source.', 'Pas de données de cartons pour ces équipes dans la source.')}</p>}
                <p className="panel-note">{bi(
                  'Corners and yellow cards use a 50/50 mixture of Poisson and negative-binomial distributions with venue-split, shrunk team rates from four seasons. Only full-time lines are modelled: the free sources do not publish half-time corner or card totals, so no 1H/2H corner or card probabilities are shown.',
                  'Les corners et cartons jaunes utilisent un mélange 50/50 de lois de Poisson et binomiale négative, avec des taux par équipe domicile/extérieur réduits sur quatre saisons. Seules les lignes de fin de match sont modélisées : les sources gratuites ne publient pas les totaux de corners ou cartons à la mi-temps ; aucune probabilité mi-temps n’est donc affichée.'
                )}</p>
              </section>
            </>
          )}

          {tab === 'models' && (
            <>
              <section>
                <h4>{bi('Ensemble and members', 'Ensemble et membres')} <span>{data.models.length} {bi('quantitative models · self-calibrating weights', 'modèles quantitatifs · poids auto-calibrés')}</span></h4>
                <div className="models-list">
                  <div className="model-row ens">
                    <span className="mn">{bi('Ensemble · temperature-calibrated', 'Ensemble · calibré en température')} <span style={{ color: 'var(--dim)' }}>T={fmtNum(T, 2)}</span></span>
                    <span className="model-probs"><b>{fmtPct(fp[0], 1)}</b><b>{fmtPct(fp[1], 1)}</b><b>{fmtPct(fp[2], 1)}</b></span>
                    <span className="mw">100%</span>
                  </div>
                  {!md && <p className="panel-note">{bi('Cross-competition fixture: the probability comes from the cross-league ratings model (each team’s home/away scoring and conceding strength relative to its own league average). The per-model breakdown is computed for same-league fixtures only.', 'Match inter-compétitions : la probabilité vient du modèle de notes inter-ligues (force de marque et de défense domicile/extérieur de chaque équipe par rapport à la moyenne de sa propre ligue). Le détail par modèle n’est calculé que pour les matchs de même ligue.')}</p>}
                  {md && data.models.map((m, i) => {
                    const pr = md[i] || [0, 0, 0]
                    return (
                      <div className="model-row" key={m.id}>
                        <span className="mn">{lang === 'fr' ? m.name_fr : m.name_en}</span>
                        <span className="model-probs"><span>{fmtPct(pr[0], 1)}</span><span>{fmtPct(pr[1], 1)}</span><span>{fmtPct(pr[2], 1)}</span></span>
                        <span className="mw">{fmtPct(ensW[i].w, 1)}</span>
                      </div>
                    )
                  })}
                </div>
                <p className="panel-note">{bi(
                  'Weights come from the walk-forward backtest: each model’s recent composite log-loss drives an exponential weighting, and the 1X2 ensemble is temperature-calibrated online. One weight column = share of the ensemble in the final backtest state. No LLM API is called.',
                  'Les poids viennent du backtest glissant : la perte logarithmique récente de chaque modèle pilote une pondération exponentielle, et l’ensemble 1X2 est calibré en température en ligne. La colonne de poids = part de l’ensemble dans l’état final du backtest. Aucune API de LLM n’est appelée.'
                )}</p>
              </section>
            </>
          )}
        </div>
      </aside>
    </>,
    document.body
  )
}
