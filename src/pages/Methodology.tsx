import { Reveal } from '../components/Chrome'
import { fmtNum, fmtPct, useT } from '../lib/i18n'

const FORMULAS: Record<string, string> = {
  dc_long: 'log λh = μ + γ + αh + δa  ·  w = 0.5^(days/420)',
  dc_mid: 'log λh = μ + γ + αh + δa  ·  w = 0.5^(days/150)',
  dc_short: 'log λh = μ + γ + αh + δa  ·  w = 0.5^(days/60)',
  dc_vlong: 'log λh = μ + γ + αh + δa  ·  w = 0.5^(days/800)',
  dc_reg: 'log λh = μ + γ + αh + δa  ·  w = 0.5^(days/150), ridge = 4.0',
  venue: 'λh = ḡh · (HAh/ḡh)^0.9 · (ADa/ḡh)^0.9',
  elo: 'λh = ḡh · exp(0.34 · (Rh + 65 − Ra)/400)',
  elo_plain: 'λh = ḡh · exp(0.30 · (Rh + 60 − Ra)/400), K = 20, no margin bonus',
  form: 'w = 0.5^(days/45), last 200 days  ·  λ = ḡ · att^0.9 · def^0.9',
  xg: 'λh = 1.07 · ½(xGatt,h + xGdef,a), w = 0.5^(days/90)',
  xg_long: 'xG attack/defence, w = 0.5^(days/300), shrink = 8',
  xg_venue: 'xG home/away split · λh = ḡh · (HAh/ḡh)^0.9 · (ADa/ḡh)^0.9',
  negbin: 'P(k) = C(k+r−1,k)·(r/(r+λ))^r·(λ/(r+λ))^k, r = 7',
  negbin_tail: 'Same negative binomial with r = 4 on 420-day Dixon-Coles means',
  baseline: 'λh = ḡh, λa = ḡa  ·  w = 0.5^(days/365)',
  davidson: 'P(h) = sh/(sh+sa+ν√(sh·sa)), P(d) = ν√(sh·sa)/(…)',
}

export default function Methodology({ data }: { data: any }) {
  const { bi } = useT()
  const meta = data.meta
  const s = data.backtest.summary
  return (
    <div className="page">
      <section className="page-hero">
        <div className="wrap">
          <div className="kicker mono"><span className="label">{bi('Verification & methodology', 'Vérification et méthodologie')}</span></div>
          <h1>{bi('Show your', 'Montrez votre')}<br /><em className="gold">{bi('work.', 'travail.')}</em></h1>
          <p className="lede">{bi(
            'Reproducible evidence, documented models, a walk-forward backtest and a clear list of what this project does not claim. If a number appears on OMEGA, its origin is on this page.',
            'Des preuves reproductibles, des modèles documentés, un backtest glissant et une liste claire de ce que ce projet ne prétend pas être. Si un chiffre apparaît sur OMEGA, son origine est sur cette page.'
          )}</p>
          <div className="hero-meta">
            <span className="chip gold"><i className="dot" /> {bi('Edition', 'Édition')} {meta.snapshot_date}</span>
            <span className="chip">Ω SHA-256 {(meta.data_sha256 || '').slice(0, 16)}…</span>
            <span className="chip">{meta.models} {bi('models', 'modèles')}</span>
            <span className="chip">{bi('No LLM calls', 'Aucun appel LLM')}</span>
          </div>
        </div>
      </section>

      <div className="wrap" style={{ paddingBottom: 70 }}>
        <Reveal>
          <div className="flow">
            <div className="flow-step">
              <div className="n">01 / {bi('FETCH', 'COLLECTE')}</div>
              <h3>{bi('Public sources', 'Sources publiques')}</h3>
              <p>{bi('Four free, keyless sources: football-data.co.uk (38 competitions), openfootball, the LiveScore daily feed and four RSS news feeds. Downloads are refreshed on every automated build.', 'Quatre sources gratuites, sans clé : football-data.co.uk (38 compétitions), openfootball, le flux quotidien LiveScore et quatre flux RSS d’actualité. Les téléchargements sont rafraîchis à chaque build automatique.')}</p>
              <div className="big">4<small>{bi('sources', 'sources')}</small></div>
            </div>
            <div className="flow-step">
              <div className="n">02 / {bi('CLEAN', 'NETTOYAGE')}</div>
              <h3>{bi('Aligned dataset', 'Jeu de données aligné')}</h3>
              <p>{bi('Club names reconciled across sources; invalid rows dropped; duplicates checked. Half-time shares and team rates from four seasons.', 'Noms de clubs harmonisés entre sources ; lignes invalides supprimées ; doublons contrôlés. Parts de mi-temps et taux d’équipe sur quatre saisons.')}</p>
              <div className="big">{s.matches.toLocaleString('en-US')}<small>{bi('backtest matches', 'matchs de backtest')}</small></div>
            </div>
            <div className="flow-step">
              <div className="n">03 / {bi('MODEL', 'MODÉLISATION')}</div>
              <h3>{bi('Self-calibrating ensemble', 'Ensemble auto-calibré')}</h3>
              <p>{bi('Sixteen models scored on every match. Weights and temperature updated after full time, never before kickoff.', 'Seize modèles notés à chaque match. Poids et température mis à jour après le coup de sifflet, jamais avant.')}</p>
              <div className="big">{meta.models}<small>{bi('quantitative models', 'modèles quantitatifs')}</small></div>
            </div>
            <div className="flow-step">
              <div className="n">04 / {bi('VERIFY', 'VÉRIFICATION')}</div>
              <h3>{bi('Public ledger', 'Registre public')}</h3>
              <p>{bi('Walk-forward metrics, calibration bins and the exact dataset hash printed on every build.', 'Métriques glissantes, classes de calibration et empreinte exacte du jeu de données imprimée à chaque build.')}</p>
              <div className="big">{fmtPct(s.ece, 2)}<small>{bi('calibration error (ECE)', 'erreur de calibration (ECE)')}</small></div>
            </div>
          </div>
        </Reveal>

        <Reveal>
          <div className="card" style={{ marginBottom: 18 }}>
            <div className="card-h">
              <h3>{bi('Sources & dataset', 'Sources et jeu de données')}</h3>
              <span className="mono">{bi('fetched', 'collecté')} {meta.generated_at}</span>
            </div>
            <p className="card-sub">{bi(
              'Links open the exact public sources. Counts are the rows that survived validation for this edition.',
              'Les liens ouvrent les sources publiques exactes. Les compteurs correspondent aux lignes validées pour cette édition.'
            )}</p>
            <table className="src-table">
              <tbody>
                {meta.sources.map((src: any) => (
                  <tr key={src.name}>
                    <td><a href={src.url} target="_blank" rel="noreferrer">{src.name} <span>↗</span></a></td>
                    <td><p>{bi(src.detail_en, src.detail_fr)}</p></td>
                    <td className="cnt">{src.count.toLocaleString('en-US')}<br />{bi('rows', 'lignes')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="checklist" style={{ marginTop: 16 }}>
              <div className="check"><i>Ω</i><span><b>{bi('Dataset hash', 'Empreinte du jeu de données')}</b><br /><span className="hash">{meta.data_sha256}</span></span></div>
              <div className="check"><i>Ω</i><span><b>{bi('Editions & seasons', 'Éditions et saisons')}</b><br />2023/24 · 2024/25 · 2025/26 · 2026/27 · {meta.fixture_count.toLocaleString('en-US')} {bi('upcoming fixtures', 'matchs à venir')}<br />{bi('Snapshot (UTC)', 'Instantané (UTC)')}: {meta.generated_at}</span></div>
            </div>
          </div>
        </Reveal>

        <Reveal>
          <div className="section-head" style={{ marginTop: 54 }}>
            <div>
              <span className="label">{bi('Models', 'Modèles')} · 01</span>
              <h2 style={{ marginTop: 14 }}>{`${meta.models} ${bi('models, each', 'modèles, chacun')}`}<br /><em className="italic gold">{bi('individually scored.', 'noté individuellement.')}</em></h2>
            </div>
            <p style={{ maxWidth: 460, color: 'var(--muted)', fontSize: 15 }}>{bi(
              'The ensemble is a weighted average of full scoreline matrices. Every market — 1X2, double chance, totals, team goals, BTTS, halves, correct scores — is derived from the same matrix, so the numbers cannot contradict each other.',
              'L’ensemble est une moyenne pondérée de matrices de scores complètes. Chaque marché — 1X2, double chance, totaux, buts par équipe, BTTS, mi-temps, scores exacts — découle de la même matrice ; les chiffres ne peuvent donc pas se contredire.'
            )}</p>
          </div>
          <div className="model-cards">
            {data.models.map((m: any, i: number) => (
              <Reveal key={m.id} delay={(i % 2) * 80}>
                <div className="model-card">
                  <div className="mc-top">
                    <span className="chip gold">{bi('Model', 'Modèle')} {String(i + 1).padStart(2, '0')}</span>
                    <span className="mono">{m.family.replace('_', ' ')}</span>
                  </div>
                  <h3>{bi(m.name_en, m.name_fr)}</h3>
                  <p>{bi(m.desc_en, m.desc_fr)}</p>
                  <div className="formula">{FORMULAS[m.id]}</div>
                </div>
              </Reveal>
            ))}
          </div>
          <div className="callout" style={{ marginTop: 18 }}>
            <span className="ic">+</span>
            <p><b>{bi('Auxiliary count models (corners & cards).', 'Modèles de comptage auxiliaires (corners et cartons).')}</b>{' '}{bi(
              'Home and away corner and yellow-card rates are estimated from four seasons with venue splits and shrinkage, then turned into over/under probabilities with a 50/50 mixture of Poisson and negative binomial (r = 12 for corners, r = 9 for cards). First- and second-half goal shares come from real half-time scores, shrunk toward the league share.',
              'Les taux de corners et de cartons jaunes domicile/extérieur sont estimés sur quatre saisons avec séparation domicile/extérieur et réduction, puis convertis en probabilités plus/moins avec un mélange 50/50 de Poisson et de binomiale négative (r = 12 pour les corners, r = 9 pour les cartons). Les parts de buts en première et deuxième mi-temps viennent des vrais scores à la mi-temps, ramenées vers la moyenne de ligue.'
            )}</p>
          </div>
        </Reveal>

        <Reveal>
          <div className="section-head" style={{ marginTop: 54 }}>
            <div>
              <span className="label">{bi('Calibration & picking rules', 'Calibration et règles de sélection')} · 02</span>
              <h2 style={{ marginTop: 14 }}>{bi('Learning from', 'Apprendre des')}<br /><em className="italic gold">{bi('every miss.', 'chaque erreur.')}</em></h2>
            </div>
            <p style={{ maxWidth: 460, color: 'var(--muted)', fontSize: 15 }}>{bi(
              'No retraining theatre: the same online rules used in the backtest are the ones frozen into the final state that produces the fixture probabilities.',
              'Pas de mise en scène : les mêmes règles en ligne que dans le backtest sont figées dans l’état final qui produit les probabilités des matchs.'
            )}</p>
          </div>
          <div className="two-col">
            <div className="card">
              <h3 style={{ fontFamily: 'var(--serif)', fontWeight: 360, fontSize: '1.4rem', marginBottom: 12 }}>{bi('Ensemble weights', 'Poids de l’ensemble')}</h3>
              <div className="formula" style={{ whiteSpace: 'normal', marginBottom: 12 }}>wₘ ∝ exp(−η · EMA(ℓₘ)), η = 16, EMA decay 0.995, burn-in 300 matches</div>
              <p style={{ fontSize: 13.5, color: 'var(--muted)', lineHeight: 1.75 }}>{bi(
                'After each settled match, every model receives a composite log-loss: 50% 1X2, 30% over/under 2.5, 20% BTTS. An exponential moving average tracks recent skill, and weights are recomputed from it before the next match. A model that goes cold loses influence; a model that reads the current season well gains it.',
                'Après chaque match réglé, chaque modèle reçoit une perte logarithmique composite : 50 % 1X2, 30 % plus/moins 2,5, 20 % BTTS. Une moyenne mobile exponentielle suit la compétence récente, et les poids sont recalculés avant le match suivant. Un modèle qui refroidit perd de l’influence ; un modèle qui lit bien la saison en cours en gagne.'
              )}</p>
            </div>
            <div className="card">
              <h3 style={{ fontFamily: 'var(--serif)', fontWeight: 360, fontSize: '1.4rem', marginBottom: 12 }}>{bi('Temperature calibration', 'Calibration en température')}</h3>
              <div className="formula" style={{ whiteSpace: 'normal', marginBottom: 12 }}>p′ᵢ ∝ pᵢᵀ  ·  T ← T − 0.0015 · ∂LL/∂T,  T ∈ [0.65, 1.60]</div>
              <p style={{ fontSize: 13.5, color: 'var(--muted)', lineHeight: 1.75 }}>{bi(
                'A single temperature parameter softens or sharpens the ensemble 1X2 distribution after each match by gradient descent on the realised log-loss. It started at 1.000 and ended the backtest at ' + fmtNum(data.backtest.snapshots[data.backtest.snapshots.length - 1]?.T ?? 1, 3) + '. Goals, corners and cards markets stay unadjusted and are reported separately in the reliability diagram.',
                'Un seul paramètre de température adoucit ou accentue la distribution 1X2 de l’ensemble après chaque match par descente de gradient sur la perte logarithmique réalisée. Il a commencé à 1,000 et terminé le backtest à ' + fmtNum(data.backtest.snapshots[data.backtest.snapshots.length - 1]?.T ?? 1, 3) + '. Les marchés buts, corners et cartons ne sont pas ajustés et sont présentés séparément dans le diagramme de fiabilité.'
              )}</p>
            </div>
          </div>
          <div className="card">
            <h3 style={{ fontFamily: 'var(--serif)', fontWeight: 360, fontSize: '1.4rem', marginBottom: 14 }}>{bi('How picks are labelled', 'Comment les paris sont étiquetés')}</h3>
            <table className="data-table">
              <thead><tr><th>{bi('Label', 'Étiquette')}</th><th>{bi('Rule', 'Règle')}</th><th>{bi('Backtest result', 'Résultat backtest')}</th></tr></thead>
              <tbody>
                <tr><td><b>{bi('Safest pick', 'Pari le plus sûr')}</b></td><td style={{ textAlign: 'left' }}>{bi('Highest calibrated probability per match, p ≥ 68%, distinct market family.', 'Probabilité calibrée la plus élevée par match, p ≥ 68 %, famille de marché distincte.')}</td><td><b>{fmtPct(data.backtest.rules.safe.hit_rate, 1)}</b> <small>{data.backtest.rules.safe.n} {bi('picks', 'paris')}</small></td></tr>
                <tr><td><b>{bi('Most approved', 'Plus approuvé')}</b></td><td style={{ textAlign: 'left' }}>{bi('Largest edge over league baseline per match, 55% ≤ p ≤ 93%.', 'Plus grand écart sur la moyenne de ligue par match, 55 % ≤ p ≤ 93 %.')}</td><td><b>{fmtPct(data.backtest.rules.strong.hit_rate, 1)}</b> <small>{data.backtest.rules.strong.n} {bi('picks', 'paris')}</small></td></tr>
                <tr><td><b>{bi('Value vs closing odds', 'Value face aux cotes')}</b></td><td style={{ textAlign: 'left' }}>{bi('Model probability beats closing implied probability by ≥ 4 points on 1X2 or 2.5 goals.', 'La probabilité du modèle dépasse la probabilité implicite de clôture d’au moins 4 points sur 1X2 ou 2,5 buts.')}</td><td><b>{fmtPct(data.backtest.rules.value.hit_rate, 1)}</b> <small>ROI {fmtPct(data.backtest.rules.value.roi, 1)} · {data.backtest.rules.value.n} {bi('bets', 'paris')}</small></td></tr>
              </tbody>
            </table>
            <div className="checklist" style={{ marginTop: 16 }}>
              <div className="check"><i>◆</i><span><b>{bi('Probability bands', 'Bandes de probabilité')}</b><br />{bi('Very high ≥ 80% · High 70–80% · Moderate 60–70% · Speculative < 60%.', 'Très élevé ≥ 80 % · Élevé 70–80 % · Modéré 60–70 % · Spéculatif < 60 %.')}</span></div>
              <div className="check"><i>◆</i><span><b>{bi('Risk levels', 'Niveaux de risque')}</b><br />{bi('Low ≥ 80% · Low–moderate 70–80% · Moderate 60–70% · Elevated < 60%. Corner and card picks move up one level for volatility.', 'Faible ≥ 80 % · Faible–modéré 70–80 % · Modéré 60–70 % · Élevé < 60 %. Les paris corners et cartons montent d’un niveau pour volatilité.')}</span></div>
            </div>
          </div>
        </Reveal>

        <Reveal>
          <div className="section-head" style={{ marginTop: 54 }}>
            <div>
              <span className="label">{bi('Honesty & limits', 'Honnêteté et limites')} · 03</span>
              <h2 style={{ marginTop: 14 }}>{bi('What this is —', 'Ce que c’est —')}<br /><em className="italic gold">{bi('and what it is not.', 'et ce que ce n’est pas.')}</em></h2>
            </div>
          </div>
          <div className="limits">
            <div className="limit"><span className="x">✗</span><span><b>{bi('No 20 frontier AI models.', 'Pas 20 modèles d’IA de pointe.')}</b> {bi('OMEGA makes zero LLM API calls. There is no “AI consensus layer”. No frontier model was available free of charge, and simulating one would be fake. The intelligence here is quantitative and reproducible.', 'OMEGA n’appelle aucune API de LLM. Il n’y a pas de « couche de consensus IA ». Aucun modèle de pointe n’était disponible gratuitement, et en simuler un serait faux. L’intelligence ici est quantitative et reproductible.')}</span></div>
            <div className="limit"><span className="x">✗</span><span><b>{bi('No 100 models.', 'Pas 100 modèles.')}</b> {bi('Sixteen distinct, documented quantitative models, each scored individually. Not one model renamed a hundred times.', 'Seize modèles quantitatifs distincts et documentés, notés individuellement. Pas un modèle renommé cent fois.')}</span></div>
            <div className="limit"><span className="x">✗</span><span><b>{bi('No guaranteed hit rate.', 'Aucun taux de réussite garanti.')}</b> {bi('Every probability is an estimate. A 90% pick loses one time in ten. Nobody can promise “true-best” outcomes in football.', 'Chaque probabilité est une estimation. Un pari à 90 % échoue une fois sur dix. Personne ne peut promettre des résultats « certains » au football.')}</span></div>
            <div className="limit"><span className="x">✗</span><span><b>{bi('No live odds for fixtures.', 'Pas de cotes en direct pour les matchs.')}</b> {bi('“Value” is only tested in the backtest, against real closing odds. Upcoming fixtures show model probabilities and baseline edge, not a bookmaker price.', 'La « value » n’est testée que dans le backtest, face à de vraies cotes de clôture. Les matchs à venir montrent les probabilités du modèle et l’écart à la moyenne, pas une cote bookmaker.')}</span></div>
            <div className="limit"><span className="x">✗</span><span><b>{bi('Not every league on Earth.', 'Pas toutes les ligues du monde.')}</b> {bi('Every competition with reliable free historical data is modelled: 38 competitions in 27 countries. Every other match in the global daily feed is still listed with live scores and results, but has no model probability.', 'Chaque compétition disposant de données historiques gratuites fiables est modélisée : 38 compétitions dans 27 pays. Tous les autres matchs du flux quotidien mondial restent listés avec scores et résultats en direct, mais sans probabilité du modèle.')}</span></div>
            <div className="limit"><span className="x">✗</span><span><b>{bi('No half-time corner or card markets.', 'Pas de marchés corners ou cartons en mi-temps.')}</b> {bi('The free sources do not publish half-time corner or card totals, so those markets are not modelled rather than invented.', 'Les sources gratuites ne publient pas les totaux de corners ou cartons à la mi-temps ; ces marchés ne sont donc pas modélisés plutôt qu’inventés.')}</span></div>
            <div className="limit"><span className="x">✗</span><span><b>{bi('No injuries, lineups or weather.', 'Pas de blessures, compositions ou météo.')}</b> {bi('Those signals are not in the dataset. A surprise lineup can move a true probability by several points.', 'Ces signaux ne figurent pas dans le jeu de données. Une composition surprise peut déplacer une vraie probabilité de plusieurs points.')}</span></div>
            <div className="limit"><span className="x">✗</span><span><b>{bi('No betting facilitation.', 'Aucune incitation aux paris.')}</b> {bi('No bookmaker links, no ads, no accounts. 18+. Gamble only what you can afford to lose.', 'Aucun lien bookmaker, aucune publicité, aucun compte. 18+. Ne jouez que ce que vous pouvez perdre.')}</span></div>
            <div className="limit"><span className="v">✓</span><span><b>{bi('Real data, real dates.', 'De vraies données, de vraies dates.')}</b> {bi(`4 seasons, ${meta.leagues.length} competitions, ${s.matches.toLocaleString('en-US')} walk-forward matches, ${s.candidates.toLocaleString('en-US')} candidate selections evaluated, refreshed every 30 minutes.`, `4 saisons, ${meta.leagues.length} compétitions, ${s.matches.toLocaleString('fr-FR')} matchs évalués en glissant, ${s.candidates.toLocaleString('fr-FR')} sélections candidates évaluées, rafraîchi toutes les 30 minutes.`)}</span></div>
            <div className="limit"><span className="x">✗</span><span><b>{bi('No in-play model.', 'Pas de modèle en direct.')}</b> {bi('Team probabilities are pre-match estimates. The live board shows the current minute and score from the LiveScore feed (it can lag by a few minutes) and does not recompute probabilities for the running score.', 'Les probabilités d’équipe sont des estimations pré-match. Le tableau live affiche la minute et le score actuels du flux LiveScore (quelques minutes de retard possibles) et ne recalcule pas les probabilités selon le score en cours.')}</span></div>
            <div className="limit"><span className="v">✓</span><span><b>{bi('Reproducible & public.', 'Reproductible et public.')}</b> {bi('The data hash, the pipeline and the GitHub Actions workflow (scheduled every 30 minutes) are public. Re-run it yourself and compare.', 'L’empreinte des données, le pipeline et le workflow GitHub Actions (planifié toutes les 30 minutes) sont publics. Relancez-le et comparez.')}</span></div>
          </div>
        </Reveal>

        <Reveal>
          <div className="card" style={{ marginTop: 18 }}>
            <div className="card-h">
              <h3>{bi('Reproduce this edition', 'Reproduire cette édition')}</h3>
              <span className="mono">Ω SHA-256 {(meta.data_sha256 || '').slice(0, 20)}…</span>
            </div>
            <p className="card-sub">{bi(
              'The full pipeline is in the public repository. The scheduled workflow refreshes sources, rebuilds the backtest and releases a new dataset every 30 minutes.',
              'Le pipeline complet est dans le dépôt public. Le workflow planifié rafraîchit les sources, relance le backtest et publie un nouveau jeu de données toutes les 30 minutes.'
            )}</p>
            <div className="checklist">
              <div className="check"><i>01</i><span><b>{bi('Fetch & build data', 'Collecter et construire les données')}</b><br /><span className="hash">python3 scripts/build_data.py</span></span></div>
              <div className="check"><i>02</i><span><b>{bi('Build the site', 'Construire le site')}</b><br /><span className="hash">npm install &amp;&amp; npm run build</span></span></div>
              <div className="check"><i>03</i><span><b>{bi('Compare the hash', 'Comparer l’empreinte')}</b><br /><span className="hash">sha256(omega.json) = {(meta.data_sha256 || '').slice(0, 24)}…</span></span></div>
              <div className="check"><i>04</i><span><b>{bi('Verify the source', 'Vérifier la source')}</b><br /><a href="https://github.com/abdouroblehdirir-cpu/omega" target="_blank" rel="noreferrer" style={{ color: 'var(--gold)' }}>github.com/abdouroblehdirir-cpu/omega ↗</a></span></div>
            </div>
          </div>
        </Reveal>
      </div>
    </div>
  )
}
