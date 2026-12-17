import { Link } from 'react-router-dom'
import { Reveal } from '../components/Chrome'
import { ReliabilityChart, RollingChart } from '../components/ui'
import { leagueByCode, leagueName } from '../lib/data'
import { fmtDate, fmtNum, fmtPct, useT } from '../lib/i18n'

export default function Intelligence({ data }: { data: any }) {
  const { lang, bi } = useT()
  const bt = data.backtest
  const s = bt.summary
  const byLeague = Object.entries(bt.by_league) as [string, { n: number; acc: number; ll: number; brier: number }][]
  byLeague.sort((a, b) => b[1].acc - a[1].acc)
  const snaps = bt.snapshots
  const firstSnap = snaps[0], lastSnap = snaps[snaps.length - 1]
  const modelById = Object.fromEntries(data.models.map((m: any) => [m.id, m]))

  return (
    <div className="page">
      <section className="page-hero">
        <div className="wrap">
          <div className="kicker mono"><span className="label">{bi('Walk-forward ledger', 'Registre glissant')}</span></div>
          <h1>{bi('Intelligence', 'Intelligence')}<br /><em className="gold">& {bi('performance.', 'performance.')}</em></h1>
          <p className="lede">{bi(
            `Every number on this page comes from a strict walk-forward backtest: the model predicts a match using only data available before kickoff, then learns from the result. ${s.matches.toLocaleString('en-US')} matches in ${s.leagues} competitions, no peeking.`,
            `Chaque chiffre de cette page provient d’un backtest strictement glissant : le modèle prédit un match avec uniquement les données disponibles avant le coup d’envoi, puis apprend du résultat. ${s.matches.toLocaleString('fr-FR')} matchs dans ${s.leagues} compétitions, aucune anticipation.`
          )}</p>
          <div className="hero-meta">
            <span className="chip gold">2025/26 – 2026/27</span>
            <span className="chip">{s.matches.toLocaleString('en-US')} {bi('matches', 'matchs')}</span>
            <span className="chip">{s.candidates.toLocaleString('en-US')} {bi('candidate selections', 'sélections candidates')}</span>
            <span className="chip">{data.meta.models} {bi('models', 'modèles')}</span>
          </div>
        </div>
      </section>

      <div className="wrap" style={{ paddingBottom: 70 }}>
        <Reveal>
          <div className="intel-kpis">
            <div className="kpi"><div className="v">{fmtPct(s.acc, 1)}</div><div className="k">1X2 {bi('accuracy', 'précision')}</div><div className="s">{bi('market favourite', 'favori du marché')}: {fmtPct(s.market_acc || 0, 1)}</div></div>
            <div className="kpi"><div className="v">{fmtNum(s.log_loss, 3)}</div><div className="k">1X2 {bi('log-loss', 'perte logarithmique')}</div><div className="s">{bi('market', 'marché')}: {fmtNum(s.market_log_loss || 0, 3)} · Δ {fmtNum(s.log_loss - (s.market_log_loss || 0), 3)}</div></div>
            <div className="kpi"><div className="v">{fmtNum(s.brier, 3)}</div><div className="k">Brier {bi('score', 'score')}</div><div className="s">{bi('lower is better', 'plus bas est mieux')}</div></div>
            <div className="kpi"><div className="v">{fmtPct(s.ece, 2)}</div><div className="k">ECE · {bi('calibration', 'calibration')}</div><div className="s">{bi('all candidate selections', 'toutes sélections candidates')}</div></div>
            <div className="kpi"><div className="v">{fmtPct(s.ou_acc, 1)}</div><div className="k">Over / Under 2.5</div><div className="s">{bi('pick accuracy', 'précision du choix')}</div></div>
            <div className="kpi"><div className="v">{fmtPct(s.btts_acc, 1)}</div><div className="k">BTTS</div><div className="s">{bi('pick accuracy', 'précision du choix')}</div></div>
            <div className="kpi"><div className="v">{fmtPct(bt.rules.safe.hit_rate, 1)}</div><div className="k">“{bi('Safest pick', 'Plus sûr')}” {bi('hit rate', 'réussite')}</div><div className="s">{bt.rules.safe.n.toLocaleString('en-US')} {bi('picks · avg. stated', 'paris · proba moy.')} {fmtPct(bt.rules.safe.avg_p, 1)}</div></div>
            <div className="kpi"><div className="v" style={{ color: bt.rules.value.roi < 0 ? 'var(--clay)' : 'var(--good)' }}>{fmtPct(bt.rules.value.roi, 1)}</div><div className="k">{bi('Value rule ROI', 'ROI règle value')}</div><div className="s">{bt.rules.value.n} {bi('bets at closing odds', 'paris aux cotes de clôture')}</div></div>
          </div>
        </Reveal>

        <Reveal>
          <div className="callout" style={{ marginBottom: 18 }}>
            <span className="ic">Ω</span>
            <p>{bi(
              'Read this first: ',
              'À lire d’abord : '
            )}<b>{bi(
              `the ensemble does not beat the closing market. Its 1X2 log-loss (${fmtNum(s.log_loss, 3)}) is ${fmtNum(s.log_loss - (s.market_log_loss || 0), 3)} worse than the market average (${fmtNum(s.market_log_loss || 0, 3)}), and a naive value rule against closing odds lost ${fmtPct(Math.abs(bt.rules.value.roi), 1)} on ${bt.rules.value.n} bets.`,
              `l’ensemble ne bat pas le marché de clôture. Sa perte logarithmique 1X2 (${fmtNum(s.log_loss, 3)}) est supérieure de ${fmtNum(s.log_loss - (s.market_log_loss || 0), 3)} à la moyenne du marché (${fmtNum(s.market_log_loss || 0, 3)}), et une règle value naïve face aux cotes de clôture a perdu ${fmtPct(Math.abs(bt.rules.value.roi), 1)} sur ${bt.rules.value.n} paris.`
            )}</b>{' '}{bi(
              'What the model does deliver is near-market accuracy, strong calibration and a fully documented, continuously self-correcting process. Everything below is shown whether it flatters us or not. The “last two days” ledger in the Live board toggle on the Match centre adds an out-of-sample, pre-match record that is never edited.',
              'Ce que le modèle apporte : une précision proche du marché, une forte calibration et un processus documenté qui s’auto-corrige en continu. Tout ce qui suit est affiché, que cela nous flatte ou non. Le registre « deux derniers jours » du tableau live, dans le centre des matchs, ajoute un historique hors échantillon, pré-match, qui n’est jamais modifié.'
            )}</p>
          </div>
        </Reveal>

        <div className="intel-grid">
          <Reveal>
            <div className="card">
              <div className="card-h">
                <h3>{bi('Rolling log-loss', 'Perte logarithmique glissante')}</h3>
                <span className="mono">{bi('400-match buckets', 'blocs de 400 matchs')}</span>
              </div>
              <p className="card-sub">{bi(
                'Lower is better. Each point is the average 1X2 log-loss over the preceding 400 matches. The line is the closing market average — the benchmark we have not beaten.',
                'Plus bas est mieux. Chaque point est la perte logarithmique 1X2 moyenne sur les 400 matchs précédents. La ligne est la moyenne du marché de clôture — la référence que nous n’avons pas battue.'
              )}</p>
              <RollingChart series={bt.series} />
              <div className="legend" style={{ marginTop: 10 }}>
                <span><i style={{ background: 'var(--gold)' }} />{bi('OMEGA ensemble', 'Ensemble OMEGA')}</span>
                <span><i style={{ background: 'rgba(242,232,213,0.5)', borderTop: '1px dashed' }} />{bi('Closing market', 'Marché de clôture')}</span>
              </div>
            </div>
          </Reveal>
          <Reveal delay={100}>
            <div className="card">
              <div className="card-h">
                <h3>{bi('Reliability', 'Fiabilité')}</h3>
                <span className="mono">ECE {fmtPct(s.ece, 2)}</span>
              </div>
              <p className="card-sub">{bi(
                'When the model says 70%, how often does it happen? Dot size is sample count. On the diagonal = perfect calibration.',
                'Quand le modèle annonce 70 %, à quelle fréquence cela arrive-t-il ? La taille du point est l’effectif. Sur la diagonale = calibration parfaite.'
              )}</p>
              <ReliabilityChart bins={bt.reliability} />
            </div>
          </Reveal>
        </div>

        <div className="rules-grid">
          <Reveal>
            <div className="rule-card">
              <span className="mono">RULE 01</span>
              <h3>{bi('Safest pick', 'Pari le plus sûr')}</h3>
              <p>{bi(
                `Per match: the candidate selection with the highest calibrated probability of at least 68%, one per market family. Backtested on all ${s.matches.toLocaleString('en-US')} matches.`,
                `Par match : la sélection à la probabilité calibrée la plus élevée, au moins 68 %, une par famille de marché. Testé sur les ${s.matches.toLocaleString('fr-FR')} matchs.`
              )}</p>
              <div className="rule-figs">
                <div><b>{fmtPct(bt.rules.safe.hit_rate, 1)}</b>{bi('hit rate', 'taux de réussite')}</div>
                <div><b>{fmtPct(bt.rules.safe.avg_p, 1)}</b>{bi('avg. stated probability', 'proba annoncée moy.')}</div>
              </div>
              <span className="chip good">{bi('Calibrated within', 'Calibré à')} {fmtNum(Math.abs(bt.rules.safe.hit_rate - bt.rules.safe.avg_p) * 100, 1)} pts</span>
            </div>
          </Reveal>
          <Reveal delay={90}>
            <div className="rule-card">
              <span className="mono">RULE 02</span>
              <h3>{bi('Most approved · strongest edge', 'Plus approuvé · meilleur écart')}</h3>
              <p>{bi(
                'Per match: the selection with the largest gap between model probability and league-baseline probability, with at least 55% probability. Model conviction — not a promise of value.',
                'Par match : la sélection au plus grand écart entre probabilité du modèle et moyenne de ligue, avec au moins 55 % de probabilité. Conviction du modèle — pas une promesse de value.'
              )}</p>
              <div className="rule-figs">
                <div><b>{fmtPct(bt.rules.strong.hit_rate, 1)}</b>{bi('hit rate', 'taux de réussite')}</div>
                <div><b>+{fmtNum(bt.rules.strong.avg_edge * 100, 1)}</b>{bi('avg. edge (pts)', 'écart moyen (pts)')}</div>
              </div>
              <span className="chip gold">{bi('Model conviction', 'Conviction du modèle')}</span>
            </div>
          </Reveal>
          <Reveal delay={180}>
            <div className="rule-card">
              <span className="mono">RULE 03</span>
              <h3>{bi('Value vs closing odds', 'Value face aux cotes')}</h3>
              <p>{bi(
                'Any 1X2 or 2.5-goals selection where the model probability beats the closing implied probability by at least 4 points. Equal stakes. This is the honest test of “value” — and it loses.',
                'Toute sélection 1X2 ou 2,5 buts où la probabilité du modèle dépasse la probabilité implicite de clôture d’au moins 4 points. Mises égales. C’est le vrai test de la « value » — et il perd.'
              )}</p>
              <div className="rule-figs">
                <div><b className={bt.rules.value.roi < 0 ? 'neg' : 'pos'}>{fmtPct(bt.rules.value.roi, 1)}</b>ROI</div>
                <div><b>{fmtPct(bt.rules.value.hit_rate, 1)}</b>{bi('hit rate', 'réussite')}</div>
                <div><b>{bt.rules.value.n}</b>{bi('bets', 'paris')}</div>
              </div>
              <span className="chip bad">{bi('Lost', 'Perte')} {fmtNum(Math.abs(bt.rules.value.profit), 1)} {bi('units', 'unités')}</span>
            </div>
          </Reveal>
        </div>

        <div className="two-col">
          <Reveal>
            <div className="card" style={{ height: '100%' }}>
              <div className="card-h">
                <h3>{bi('Model weights & scores', 'Poids et scores des modèles')}</h3>
                <span className="mono">{bi('final backtest state', 'état final du backtest')}</span>
              </div>
              <p className="card-sub">{bi(
                'Weights are exponential of recent composite log-loss (effective half-life ≈ 140 matches). Each model is scored on 1X2, over/under 2.5 and BTTS.',
                'Les poids sont l’exponentielle de la perte logarithmique composite récente (demi-vie effective ≈ 140 matchs). Chaque modèle est noté sur 1X2, plus/moins 2,5 et BTTS.'
              )}</p>
              <div className="weights">
                {bt.models.map((m: any, i: number) => (
                  <div className="w-row" key={m.id}>
                    <span className="nm">{lang === 'fr' ? modelById[m.id]?.name_fr : modelById[m.id]?.name_en}</span>
                    <b>{fmtPct(m.weight, 1)}</b>
                    <span className="ll">{fmtNum(m.log_loss, 3)} LL</span>
                    <span className="hit">{fmtPct(m.acc, 1)}</span>
                    <span className="track"><i style={{ ['--w' as any]: `${Math.min(100, m.weight * 780)}%`, animationDelay: `${i * 60}ms` }} /></span>
                  </div>
                ))}
              </div>
              <p className="panel-note">{bi(
                'Columns: weight, composite log-loss, 1X2 top-pick accuracy. The ensemble’s temperature is adjusted online: start T = 1.000 → end T = ' + fmtNum(lastSnap?.T ?? 1, 3) + '.',
                'Colonnes : poids, perte logarithmique composite, précision du choix 1X2. La température de l’ensemble est ajustée en ligne : début T = 1,000 → fin T = ' + fmtNum(lastSnap?.T ?? 1, 3) + '.'
              )}</p>
            </div>
          </Reveal>
          <Reveal delay={100}>
            <div className="card" style={{ height: '100%' }}>
              <div className="card-h">
                <h3>{bi('Accuracy by league', 'Précision par ligue')}</h3>
                <span className="mono">{bi('walk-forward', 'glissant')}</span>
              </div>
              <table className="data-table" style={{ marginTop: 10 }}>
                <thead><tr><th>{bi('League', 'Ligue')}</th><th>{bi('Matches', 'Matchs')}</th><th>1X2 {bi('acc.', 'préc.')}</th><th>{bi('Log-loss', 'Perte log')}</th><th>Brier</th></tr></thead>
                <tbody>
                  {byLeague.map(([code, v]) => {
                    const l = leagueByCode(data, code)
                    return (
                      <tr key={code}>
                        <td><span className="lg-name">{leagueName(l, lang)}</span><small>{code}</small></td>
                        <td>{v.n}</td>
                        <td><b>{fmtPct(v.acc, 1)}</b></td>
                        <td>{fmtNum(v.ll, 3)}</td>
                        <td>{fmtNum(v.brier, 3)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
              <p className="panel-note">{bi(
                'Every one of the modelled competitions is scored separately. Smaller samples (second divisions, cups and cross-league fixtures) swing more; read them with that in mind.',
                'Chaque compétition modélisée est notée séparément. Les petits échantillons (deuxièmes divisions, coupes et matchs inter-ligues) varient davantage ; lisez-les avec cette réserve.'
              )}</p>
            </div>
          </Reveal>
        </div>

        <div className="two-col">
          <Reveal>
            <div className="card" style={{ height: '100%' }}>
              <div className="card-h">
                <h3>{bi('Self-calibration trace', 'Trace d’auto-calibration')}</h3>
                <span className="mono">{bi('real snapshots', 'instantanés réels')}</span>
              </div>
              <p className="card-sub">{bi(
                'The model updates after every match. These snapshots show how the temperature and the largest model weights moved as the season unfolded.',
                'Le modèle se met à jour après chaque match. Ces instantanés montrent l’évolution de la température et des principaux poids tout au long de la saison.'
              )}</p>
              <table className="data-table">
                <thead><tr><th>{bi('After match', 'Après match')}</th><th>{bi('Running acc.', 'Préc. cumulée')}</th><th>T</th><th>{bi('Top model', 'Meilleur modèle')}</th><th>{bi('Top weight', 'Poids max')}</th></tr></thead>
                <tbody>
                  {[firstSnap, snaps[Math.floor(snaps.length / 2)], lastSnap].filter(Boolean).map((sn: any, i: number) => {
                    const mi = sn.w.indexOf(Math.max(...sn.w))
                    return (
                      <tr key={i}>
                        <td><b>{sn.n.toLocaleString('en-US')}</b></td>
                        <td>{fmtPct(sn.acc, 1)}</td>
                        <td>{fmtNum(sn.T, 3)}</td>
                        <td><span className="lg-name" style={{ fontSize: 13 }}>{modelById[data.models[mi].id]?.id}</span></td>
                        <td><b>{fmtPct(sn.w[mi], 1)}</b></td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
              <p className="panel-note">{bi(
                'Weight rule: wₘ ∝ exp(−η · EMA(log-lossₘ)), η = 16, EMA decay = 0.995, after a 300-match burn-in. Temperature gradient step: −0.0015 per match, clamped to [0.65, 1.60].',
                'Règle des poids : wₘ ∝ exp(−η · EMA(perteₘ)), η = 16, décroissance EMA = 0,995, après 300 matchs d’amorçage. Pas de gradient de température : −0,0015 par match, borné à [0,65 ; 1,60].'
              )}</p>
            </div>
          </Reveal>
          <Reveal delay={100}>
            <div className="card" style={{ height: '100%' }}>
              <div className="card-h">
                <h3>{bi('Recently settled', 'Derniers résultats réglés')}</h3>
                <span className="mono">{bi('model pick vs truth', 'choix du modèle vs vérité')}</span>
              </div>
              <div style={{ overflowX: 'auto', marginTop: 10 }}>
                <table className="data-table" style={{ minWidth: 480 }}>
                  <thead><tr><th>{bi('Date', 'Date')}</th><th>{bi('Match', 'Match')}</th><th>{bi('Score', 'Score')}</th><th>{bi('Pick', 'Choix')}</th><th></th></tr></thead>
                  <tbody>
                    {[...bt.recent].reverse().slice(0, 9).map((r: any, i: number) => (
                      <tr key={i}>
                        <td style={{ fontFamily: 'var(--mono)', fontSize: 10 }}>{fmtDate(r.d, lang, { day: '2-digit', month: 'short' })}</td>
                        <td><span style={{ fontFamily: 'var(--serif)', fontSize: 14 }}>{r.h} – {r.a}</span><small>{r.lg}</small></td>
                        <td><b>{r.hg}–{r.ag}</b></td>
                        <td>{r.pick} <small>{fmtPct(Math.max(...r.p), 0)}</small></td>
                        <td><span className={`hit-mark ${r.hit ? 'y' : 'n'}`}>{r.hit ? '✓' : '✗'}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="panel-note">{bi(
                'Pick = the ensemble’s most likely 1X2 outcome. ✓ / ✗ shows whether it landed. Misses stay in the table.',
                'Choix = issue 1X2 la plus probable de l’ensemble. ✓ / ✗ indique si elle est arrivée. Les erreurs restent dans le tableau.'
              )}</p>
            </div>
          </Reveal>
        </div>

        <Reveal>
          <div className="callout">
            <span className="ic">→</span>
            <p>{bi(
              'Want the formulas, the data protocol and the list of things this model cannot do? ',
              'Vous voulez les formules, le protocole de données et la liste de ce que ce modèle ne sait pas faire ? '
            )}<Link to="/methodology" style={{ color: 'var(--gold)', textDecoration: 'underline' }}>{bi('Read the methodology', 'Lire la méthodologie')}</Link>.</p>
          </div>
        </Reveal>
      </div>
    </div>
  )
}
