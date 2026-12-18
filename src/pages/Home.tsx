import { Link, useNavigate } from 'react-router-dom'
import { Counter, GoldCanvas, Magnetic, Reveal, RevealMask, useHotSpot } from '../components/Chrome'
import { PickCard, ReliabilityChart, TriBar, windowEnd, topPicks } from '../components/ui'
import { leagueByCode, leagueName } from '../lib/data'
import { fmtDate, fmtNum, fmtPct, useT } from '../lib/i18n'

export default function Home({ data }: { data: any }) {
  const { lang, bi } = useT()
  const nav = useNavigate()
  const hot = useHotSpot()
  const meta = data.meta
  const bt = data.backtest
  const s = bt.summary
  const featured = data.fixtures.filter((f: any) => ['E0', 'SP1', 'I1', 'D1', 'F1'].includes(f.lg) && f.p && f.lam && f.d >= meta.snapshot_date && f.st !== 'FT').slice(0, 3)
  const tickerItems = data.fixtures.filter((f: any) => f.p && f.lam && f.d >= meta.snapshot_date).slice(0, 14)
  const liveNow = [...data.live.m].sort((a: any, b: any) => {
    const o = (st: string) => (st === 'LIVE' || st === 'HT' ? 0 : st === 'NS' ? 1 : 2)
    return o(a.st) - o(b.st) || a.t.localeCompare(b.t)
  }).slice(0, 6)
  const yesterday = data.daily.days[data.daily.days.length - 1]
  const hitList = yesterday ? yesterday.m.filter((m: any) => m.pk && m.pk.hit != null).slice(0, 4) : []
  const top = topPicks(data, meta.snapshot_date, meta.snapshot_date, 3)
  const openFixture = (fx: any) => nav(`/fixtures?m=${fx.id}`)
  const maxUpcoming = Math.max(1, ...data.leagues.map((l: any) => l.upcoming))

  const onMove = (e: React.PointerEvent<HTMLElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    e.currentTarget.style.setProperty('--mx', `${((e.clientX - r.left) / r.width) * 100}%`)
    e.currentTarget.style.setProperty('--my', `${((e.clientY - r.top) / r.height) * 100}%`)
  }

  return (
    <div className="page">
      {/* ---------------- HERO ---------------- */}
      <section className="hero" onPointerMove={onMove}>
        <GoldCanvas className="hero-canvas" />
        <div className="hero-grid-lines" />
        <div className="hero-spot" />
        <div className="hero-emblem" aria-hidden="true">
          <svg className="spin" viewBox="0 0 400 400">
            <circle cx="200" cy="200" r="196" fill="none" stroke="rgba(226,178,92,0.16)" strokeWidth="1" />
            <circle cx="200" cy="200" r="150" fill="none" stroke="rgba(226,178,92,0.12)" strokeWidth="1" strokeDasharray="2 7" />
            {Array.from({ length: 72 }).map((_, i) => {
              const a = (i / 72) * Math.PI * 2
              const r1 = i % 6 === 0 ? 172 : 182
              return <line key={i} x1={200 + Math.cos(a) * r1} y1={200 + Math.sin(a) * r1} x2={200 + Math.cos(a) * 196} y2={200 + Math.sin(a) * 196} stroke="rgba(226,178,92,0.35)" strokeWidth={i % 6 === 0 ? 1.4 : 0.8} />
            })}
            <circle cx="200" cy="4" r="4" fill="#e2b25c" />
          </svg>
          <svg className="spin-rev" viewBox="0 0 400 400">
            <circle cx="200" cy="200" r="198" fill="none" stroke="rgba(184,95,63,0.25)" strokeWidth="1" strokeDasharray="40 260" />
            <circle cx="200" cy="200" r="198" fill="none" stroke="rgba(226,178,92,0.35)" strokeWidth="1.5" strokeDasharray="12 300" strokeDashoffset="120" />
          </svg>
          <div className="core">Ω</div>
          <div className="pulse-dot" />
        </div>
        <div className="hero-cue"><span>{bi('Scroll', 'Défiler')}</span><i /></div>

        <div className="wrap hero-inner">
          <div>
            <div className="hero-kicker mono"><span className="bar" /> Ω {bi('Independent football intelligence', 'Intelligence football indépendante')} · 2026</div>
            <h1 className="hero-title">
              <span className="ln"><span>{bi('The game,', 'Le jeu,')}</span></span>
              <span className="ln"><span><em className="gold">{bi('measured.', 'mesuré.')}</em></span></span>
              <span className="ln"><span className="small-line">{bi('Evidence over noise.', 'La preuve avant le bruit.')}</span></span>
            </h1>
          </div>
          <div className="hero-side">
            <p>{bi(
              'A free global football intelligence desk. Real fixture data, twenty quantitative models in a self-calibrating ensemble, live scores and a daily hit/miss ledger. Every miss stays on the record. No bookmaker links. No hype. No guarantees.',
              'Une cellule mondiale gratuite d’intelligence football. De vraies données de matchs, vingt modèles quantitatifs en ensemble auto-calibré, scores en direct et registre quotidien réussite/échec. Chaque erreur reste consignée. Aucun lien bookmaker. Aucune promesse. Aucune garantie.'
            )}</p>
            <div className="hero-ctas">
              <Magnetic><Link to="/fixtures" className="btn btn-solid"><span>{bi('Enter the fixture room', 'Entrer dans la salle des matchs')}</span><span className="arr">→</span></Link></Magnetic>
              <Magnetic><Link to="/methodology" className="btn"><span>{bi('Read the method', 'Lire la méthode')}</span></Link></Magnetic>
            </div>
            <div className="hero-tags">
              <span className="chip gold"><i className="dot" /> {bi('Free forever', 'Gratuit pour toujours')}</span>
              <span className="chip">{data.meta.models} {bi('models', 'modèles')}</span>
              <span className="chip">{bi('4 seasons of data', '4 saisons de données')}</span>
              <span className="chip">{bi('EN / FR', 'EN / FR')}</span>
            </div>
          </div>
        </div>

        <div className="wrap hero-stats">
          <div className="hero-stat"><div className="v"><Counter value={data.live.counts.all} /> <small>M</small></div><div className="k">{bi('Matches today · global feed', 'Matchs du jour · flux mondial')}</div></div>
          <div className="hero-stat"><div className="v"><Counter value={meta.predicted_count} /> <small>FX</small></div><div className="k">{bi('Modelled fixtures', 'Matchs modélisés')}</div></div>
          <div className="hero-stat"><div className="v"><Counter value={data.daily.hit} /> <small>✓</small></div><div className="k">{bi('Settled hits · daily ledger', 'Réussites réglées · registre quotidien')}</div></div>
          <div className="hero-stat"><div className="v"><Counter value={data.daily.miss} /> <small>×</small></div><div className="k">{bi('Settled misses · daily ledger', 'Échecs réglés · registre quotidien')}</div></div>
        </div>

        <div className="hero-ticker ticker" aria-hidden="true">
          <div className="ticker-track">
            {[0, 1].map((g) => (
              <div className="ticker-group" key={g}>
                {tickerItems.map((f: any) => (
                  <span className="ticker-item" key={f.id}><b>{fmtDate(f.d, lang, { day: '2-digit', month: 'short' })}</b> {f.h} – {f.a} <i /></span>
                ))}
                <span className="ticker-item"><b>Ω</b> {bi('Football, measured.', 'Le football, mesuré.')} <i /></span>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ---------------- MANIFESTO ---------------- */}
      <section className="manifesto">
        <div className="wrap">
          <Reveal>
            <div className="label">{bi('The premise', 'La prémisse')}</div>
          </Reveal>
          <Reveal delay={80}>
            <p className="manifesto-statement" style={{ marginTop: 28 }}>
              {bi('No tips. No noise. ', 'Pas de pronostics miracles. Pas de bruit. ')}
              <em>{bi('No promises.', 'Aucune promesse.')}</em>{' '}
              <span className="dimword">{bi(
                'Just evidence, probabilities, and a public record of every miss. The closing market is the benchmark — and we publish when we fall short of it.',
                'Seulement des preuves, des probabilités et un registre public de chaque erreur. Le marché de clôture est la référence — et nous publions quand nous faisons moins bien.'
              )}</span>
            </p>
          </Reveal>
          <Reveal delay={160}>
            <div className="manifesto-meta">
              <span><b>01</b> {bi('Every modelled league plus the global daily feed', 'Chaque ligue modélisée plus le flux quotidien mondial')}</span>
              <span><b>02</b> {bi('Every model probability shown', 'Chaque probabilité de modèle affichée')}</span>
              <span><b>03</b> {bi('Every error counted', 'Chaque erreur comptée')}</span>
              <span><b>04</b> {bi('Zero bookmaker links', 'Zéro lien bookmaker')}</span>
            </div>
          </Reveal>
        </div>
      </section>

      {/* ---------------- SIGNAL ---------------- */}
      <section className="section">
        <div className="wrap">
          <div className="section-head">
            <div>
              <Reveal><span className="label">{bi('Next signal', 'Prochain signal')} · 01</span></Reveal>
              <Reveal delay={70}><h2>{bi('The next fixtures,', 'Les prochains matchs,')}<br /><em className="italic gold">{bi('read closely.', 'lus de près.')}</em></h2></Reveal>
            </div>
            <Reveal delay={140}>
              <p>{bi(
                'Ensemble expected goals and calibrated 1X2 probabilities for the next high-profile fixtures. Open any match for all markets: goals, halves, corners, cards and the full model breakdown.',
                'Buts attendus de l’ensemble et probabilités 1X2 calibrées pour les prochains grands matchs. Ouvrez un match pour tous les marchés : buts, mi-temps, corners, cartons et le détail des modèles.'
              )}</p>
            </Reveal>
          </div>
          <div className="signal-grid">
            {featured.map((f: any, i: number) => {
              const lg = leagueByCode(data, f.lg)
              return (
                <Reveal key={f.id} delay={i * 90}>
                  <Link to={`/fixtures?m=${f.id}`} className="signal-card" onPointerMove={hot}>
                    <div className="sc-top">
                      <span className="chip gold">{leagueName(lg, lang)}</span>
                      <span className="sc-date">{fmtDate(f.d, lang)} · {f.t} {f.tz === 'UTC' ? 'UTC' : ''}</span>
                    </div>
                    <div className="sc-teams">{f.h}<span className="vs">{bi('versus', 'contre')}</span>{f.a}</div>
                    <div className="sc-prob">
                      <TriBar p={f.p} />
                      <div className="sc-probs">
                        <span><b>{fmtPct(f.p[0])}</b>{f.h}</span>
                        <span className="mid"><b>{fmtPct(f.p[1])}</b>{bi('Draw', 'Nul')}</span>
                        <span className="end"><b>{fmtPct(f.p[2])}</b>{f.a}</span>
                      </div>
                      <div className="sc-foot">
                        <span className="mini">{bi('xG model', 'xG modèle')} {fmtNum(f.lam[0], 2)} – {fmtNum(f.lam[1], 2)}</span>
                        <span className="mini" style={{ color: 'var(--gold)' }}>{bi('Open dossier', 'Ouvrir le dossier')} →</span>
                      </div>
                    </div>
                  </Link>
                </Reveal>
              )
            })}
          </div>
        </div>
      </section>

      {/* ---------------- LIVE & LEDGER ---------------- */}
      <section className="section" style={{ paddingTop: 0 }}>
        <div className="wrap">
          <div className="section-head">
            <div>
              <Reveal><span className="label">{bi('Live board & daily ledger', 'Tableau live et registre quotidien')} · 01b</span></Reveal>
              <Reveal delay={70}><h2>{bi('Today live.', 'Aujourd’hui en direct.')}<br /><em className="italic gold">{bi('Yesterday graded.', 'Hier noté.')}</em></h2></Reveal>
            </div>
            <Reveal delay={140}>
              <p>{bi(
                `All ${data.meta.live_count} matches in today’s global feed — live minutes and scores — with model probabilities where we have team history. Yesterday’s safest picks are graded hit or miss in public: ${data.daily.hit} hit, ${data.daily.miss} missed over the last two days.`,
                `Tous les ${data.meta.live_count} matchs du flux mondial du jour — minutes et scores en direct — avec les probabilités du modèle quand nous avons l’historique des équipes. Les paris les plus sûrs d’hier sont notés réussite ou échec en public : ${data.daily.hit} réussis, ${data.daily.miss} manqués sur les deux derniers jours.`
              )}</p>
            </Reveal>
          </div>
          <div className="home-live-grid">
            <Reveal>
              <div className="home-live-col">
                <h3>● {bi('Live & today', 'En direct et aujourd’hui')} <span>· {data.live.counts.live} {bi('in play', 'en cours')}</span></h3>
                {liveNow.map((m: any) => (
                  <Link key={m.id} to="/fixtures?live=1" className="hl-row">
                    <span className={`hl-st ${m.st === 'LIVE' || m.st === 'HT' ? 'on' : ''}`}>
                      {m.st === 'LIVE' ? (m.min != null ? `${m.min}'` : 'LIVE') : m.st === 'HT' ? 'HT' : m.st === 'FT' ? 'FT' : m.t}
                    </span>
                    <span className="hl-teams"><small>{m.comp}</small>{m.h} <em>vs</em> {m.a}</span>
                    <span className="hl-score">{m.hs != null && m.as != null ? `${m.hs}–${m.as}` : '–'}</span>
                  </Link>
                ))}
                {!liveNow.length && <div className="empty-state">{bi('No matches in today’s feed.', 'Aucun match dans le flux du jour.')}</div>}
                <Link to="/fixtures?live=1" className="btn" style={{ marginTop: 14 }}><span>{bi('Open the live board', 'Ouvrir le tableau live')}</span><span className="arr">→</span></Link>
              </div>
            </Reveal>
            <Reveal delay={110}>
              <div className="home-live-col">
                <h3>✓ {bi('Yesterday’s ledger', 'Registre d’hier')} <span>· {yesterday ? yesterday.hit : 0} {bi('hit', 'réussis')} · {yesterday ? yesterday.miss : 0} {bi('missed', 'manqués')}</span></h3>
                {hitList.map((m: any) => (
                  <Link key={m.id} to="/fixtures?live=1" className="hl-row hl-graded">
                    <span className={`hl-mark ${m.pk.hit ? 'ok' : 'no'}`}>{m.pk.hit ? '✓' : '✗'}</span>
                    <span className="hl-teams"><small>{fmtDate(yesterday.d, lang)} · {m.comp}</small>{m.h} {m.hs}–{m.as} {m.a}</span>
                    <span className="hl-pick">{m.pk.p ? fmtPct(m.pk.p) : ''}</span>
                  </Link>
                ))}
                {!hitList.length && <div className="empty-state">{bi('No graded picks for yesterday.', 'Aucun pari noté pour hier.')}</div>}
                <Link to="/fixtures?live=1" className="btn" style={{ marginTop: 14 }}><span>{bi('See every hit and miss', 'Voir chaque réussite et échec')}</span><span className="arr">→</span></Link>
              </div>
            </Reveal>
          </div>
        </div>
      </section>

      {/* ---------------- METHOD ---------------- */}
      <section className="section" style={{ paddingTop: 0 }}>
        <div className="wrap">
          <div className="section-head">
            <div>
              <Reveal><span className="label">{bi('How it works', 'Comment ça marche')} · 02</span></Reveal>
              <Reveal delay={70}><h2>{bi('Gather. Model.', 'Collecter. Modéliser.')}<br /><em className="italic gold">{bi('Account.', 'Rendre des comptes.')}</em></h2></Reveal>
            </div>
            <Reveal delay={140}>
              <p>{bi(
                'Three movements, repeated automatically every 30 minutes. Nothing hidden, nothing simulated: the same pipeline that builds this page also runs the backtest and the public accounting.',
                'Trois mouvements, répétés automatiquement toutes les 30 minutes. Rien de caché, rien de simulé : le même pipeline qui construit cette page exécute le backtest et la reddition de comptes.'
              )}</p>
            </Reveal>
          </div>
          <div className="method-grid">
            <Reveal className="method-card">
              <div className="num">01 / {bi('Gather', 'Collecter')}</div>
              <h3>{bi('Real data, real dates', 'De vraies données, de vraies dates')}</h3>
              <p>{bi(
                `Four seasons of results, half-time scores, corners, cards, xG and closing odds for ${data.meta.leagues.length} competitions in ${data.meta.countries} countries from football-data.co.uk. The 2026/27 calendar from openfootball. Every day’s worldwide fixtures, live minutes and scores from the LiveScore feed. Fresh headlines from four public RSS feeds.`,
                `Quatre saisons de résultats, scores à la mi-temps, corners, cartons, xG et cotes de clôture pour ${data.meta.leagues.length} compétitions dans ${data.meta.countries} pays via football-data.co.uk. Le calendrier 2026/27 via openfootball. Les matchs mondiaux du jour, minutes et scores en direct via le flux LiveScore. Des titres frais via quatre flux RSS publics.`
              )}</p>
              <div className="method-visual">
                <div className="mv-bars">
                  {[38, 64, 52, 86, 70, 94, 58, 78, 46, 88, 62, 74].map((h, i) => <i key={i} style={{ ['--i' as any]: i, ['--h' as any]: `${h}%` }} />)}
                </div>
              </div>
            </Reveal>
            <Reveal className="method-card" delay={110}>
              <div className="num">02 / {bi('Model', 'Modéliser')}</div>
              <h3>{bi('Twenty models, one ensemble', 'Vingt modèles, un ensemble')}</h3>
              <p>{bi(
                'Nine Dixon-Coles Poisson fits at different memory lengths and regularisation, venue splits, two Elo ratings, momentum, three xG models, two negative-binomial tails, league baseline and Bradley-Terry-Davidson. Each member earns its weight from walk-forward log-loss — online, match by match.',
                'Neuf ajustements Poisson Dixon-Coles (mémoires et régularisation différentes), splits domicile/extérieur, deux Elo, dynamique, trois modèles xG, deux queues binomiales négatives, moyenne de ligue et Bradley-Terry-Davidson. Chaque membre gagne son poids via la perte logarithmique glissante — en ligne, match par match.'
              )}</p>
              <div className="method-visual">
                <div className="mv-rows">
                  {data.models.map((m: any, i: number) => (
                    <div className="mv-row" key={m.id} style={{ ['--i' as any]: i }}>
                      <span>{m.id}</span>
                      <span className="track"><i style={{ ['--w' as any]: `${Math.round(bt.models[i].weight * 720)}%` }} /></span>
                      <b>{fmtPct(bt.models[i].weight, 0)}</b>
                    </div>
                  ))}
                </div>
              </div>
            </Reveal>
            <Reveal className="method-card" delay={220}>
              <div className="num">03 / {bi('Account', 'Rendre des comptes')}</div>
              <h3>{bi('The record stays open', 'Le registre reste ouvert')}</h3>
              <p>{bi(
                'Walk-forward evaluation over two full seasons. Reliability diagrams, model weights, backtest snapshots and the settled predictions are all public. The hash of the dataset is printed on every build.',
                'Évaluation glissante sur deux saisons complètes. Diagrammes de fiabilité, poids des modèles, instantanés du backtest et prédictions réglées sont publics. L’empreinte du jeu de données est imprimée à chaque build.'
              )}</p>
              <div className="method-visual">
                <div className="mv-seal">
                  <svg viewBox="0 0 150 150">
                    <circle cx="75" cy="75" r="72" fill="none" stroke="rgba(226,178,92,0.25)" strokeWidth="1" strokeDasharray="3 5" />
                    <circle cx="75" cy="75" r="60" fill="none" stroke="rgba(226,178,92,0.4)" strokeWidth="1" />
                  </svg>
                  <div className="tick"><b>{s.matches}</b>{bi('matches', 'matchs')}<br />{bi('public', 'publics')}</div>
                </div>
              </div>
            </Reveal>
          </div>
        </div>
      </section>

      {/* ---------------- PERFORMANCE ---------------- */}
      <section className="section" style={{ paddingTop: 0 }}>
        <div className="wrap perf">
          <div className="perf-copy">
            <Reveal><span className="label">{bi('The record', 'Le registre')} · 03</span></Reveal>
            <Reveal delay={70}><h2>{bi('Close to the market.', 'Proche du marché.')}<br /><em className="italic gold">{bi('Honest about it.', 'Honnête à ce sujet.')}</em></h2></Reveal>
            <Reveal delay={130}>
              <p>{bi(
                `Across ${s.matches.toLocaleString('en-US')} walk-forward matches in ${s.leagues} competitions, the calibrated ensemble lands close to the closing market on log-loss and slightly behind it on 1X2 accuracy. On the ${s.candidates.toLocaleString('en-US')} candidate selections we evaluated, probabilities are well calibrated: when the model says 70%, it happens about 70% of the time.`,
                `Sur ${s.matches.toLocaleString('fr-FR')} matchs évalués en glissant dans ${s.leagues} compétitions, l’ensemble calibré reste proche du marché de clôture en perte logarithmique et légèrement derrière en précision 1X2. Sur les ${s.candidates.toLocaleString('fr-FR')} sélections candidates évaluées, les probabilités sont bien calibrées : quand le modèle dit 70 %, cela arrive environ 70 % du temps.`
              )}</p>
              <p>{bi(
                'We do not claim to beat the market, and we do not sell picks. We show the scoreboard either way.',
                'Nous ne prétendons pas battre le marché et nous ne vendons pas de pronostics. Nous montrons le tableau d’affichage dans tous les cas.'
              )}</p>
            </Reveal>
            <Reveal delay={180}><Link to="/intelligence" className="btn"><span>{bi('See the full performance ledger', 'Voir le registre complet')}</span><span className="arr">→</span></Link></Reveal>
          </div>
          <div>
            <Reveal>
              <div className="kpi-grid">
                <div className="kpi in"><div className="v"><Counter value={s.acc * 100} decimals={1} /><small>%</small></div><div className="k">1X2 {bi('accuracy', 'précision')}</div><div className="s">{bi('market favourite', 'favori du marché')}: {fmtPct(s.market_acc || 0, 1)}</div></div>
                <div className="kpi in"><div className="v"><Counter value={s.log_loss} decimals={3} /></div><div className="k">1X2 {bi('log-loss', 'perte log')}</div><div className="s">{bi('closing market', 'marché de clôture')}: {fmtNum(s.market_log_loss || 0, 3)}</div></div>
                <div className="kpi in"><div className="v"><Counter value={s.ece * 100} decimals={1} /><small>%</small></div><div className="k">ECE · {bi('calibration error', 'erreur de calibration')}</div><div className="s">{s.candidates.toLocaleString('en-US')} {bi('candidate selections', 'sélections candidates')}</div></div>
                <div className="kpi in"><div className="v"><Counter value={bt.rules.safe.hit_rate * 100} decimals={1} /><small>%</small></div><div className="k">“{bi('Safest pick', 'Plus sûr')}” {bi('hit rate', 'taux de réussite')}</div><div className="s">{bi('avg. stated probability', 'probabilité annoncée moy.')}: {fmtPct(bt.rules.safe.avg_p, 1)}</div></div>
              </div>
            </Reveal>
            <Reveal delay={120}>
              <div className="perf-chart">
                <div className="chart-head">
                  <span className="mono">{bi('Reliability · all candidate selections', 'Fiabilité · toutes sélections candidates')}</span>
                  <span className="legend"><span><i style={{ background: 'var(--gold)' }} />{bi('observed vs predicted', 'observé vs prédit')}</span></span>
                </div>
                <ReliabilityChart bins={bt.reliability} />
              </div>
            </Reveal>
          </div>
        </div>
      </section>

      {/* ---------------- PICKS PREVIEW ---------------- */}
      <section className="section" style={{ paddingTop: 0 }}>
        <div className="wrap">
          <div className="section-head">
            <div>
              <Reveal><span className="label">{bi('The board', 'Le tableau')} · 04</span></Reveal>
              <Reveal delay={70}><h2>{bi('Safest and strongest,', 'Les plus sûrs et les plus forts,')}<br /><em className="italic gold">{bi('at a glance.', 'en un regard.')}</em></h2></Reveal>
            </div>
            <Reveal delay={140}>
              <p>{bi(
                'Safest picks clear a 68% calibrated-probability floor. Strongest picks have the largest edge over the league baseline with at least 55% probability. Every pick shows its reason and its risk.',
                'Les paris les plus sûrs dépassent un seuil de 68 % de probabilité calibrée. Les plus forts ont le plus grand écart sur la moyenne de ligue avec au moins 55 % de probabilité. Chaque pari affiche sa raison et son risque.'
              )}</p>
            </Reveal>
          </div>
          <details className="omega-disclosure">
            <summary>{bi('Today’s safest picks · show / hide', 'Paris les plus sûrs du jour · afficher / masquer')} <span>＋</span></summary>
            <div className="picks-split">
            <Reveal>
              <div className="picks-col">
                <h3>◆ {bi('Safest picks', 'Paris les plus sûrs')} <span>· {bi('next 14 days', '14 prochains jours')}</span></h3>
                {top.safe.map((p: any) => <PickCard key={p.fx.id + p.c.key} fx={p.fx} c={p.c} data={data} onOpen={openFixture} />)}
                {!top.safe.length && <div className="empty-state">{bi('No fixture in the window yet.', 'Aucun match dans la fenêtre.')}</div>}
              </div>
            </Reveal>
            <Reveal delay={120}>
              <div className="picks-col">
                <h3>◇ {bi('Most approved · strongest edge', 'Les plus approuvés · meilleur écart')} <span>· {bi('next 14 days', '14 prochains jours')}</span></h3>
                {top.strong.map((p: any) => <PickCard key={p.fx.id + p.c.key} fx={p.fx} c={p.c} data={data} onOpen={openFixture} />)}
                {!top.strong.length && <div className="empty-state">{bi('No fixture in the window yet.', 'Aucun match dans la fenêtre.')}</div>}
              </div>
            </Reveal>
            </div>
          </details>
          <Reveal>
            <div style={{ display: 'flex', justifyContent: 'center', marginTop: 40 }}>
              <Magnetic><Link to="/fixtures" className="btn"><span>{bi('All fixtures & markets', 'Tous les matchs et marchés')}</span><span className="arr">→</span></Link></Magnetic>
            </div>
          </Reveal>
        </div>
      </section>

      {/* ---------------- NEWS PREVIEW ---------------- */}
      <section className="section" style={{ paddingTop: 0 }}>
        <div className="wrap">
          <div className="section-head">
            <div>
              <Reveal><span className="label">{bi('Daily news wire', 'Fil d’actualité quotidien')} · 04b</span></Reveal>
              <Reveal delay={70}><h2>{bi('The game,', 'Le jeu,')}<br /><em className="italic gold">{bi('in headlines.', 'en titres.')}</em></h2></Reveal>
            </div>
            <Reveal delay={140}>
              <p>{bi(
                `Fresh football headlines from ${data.meta.news_count} public RSS items — BBC Sport, Sky Sports, The Guardian and 90min — refreshed on every automated build. Headlines link to the original publisher.`,
                `${data.meta.news_count} titres football frais issus de flux RSS publics — BBC Sport, Sky Sports, The Guardian et 90min — rafraîchis à chaque build automatique. Les titres renvoient à l’éditeur d’origine.`
              )}</p>
            </Reveal>
          </div>
          <details className="omega-disclosure">
            <summary>{bi('Today’s football news · show / hide', 'Actualités football du jour · afficher / masquer')} <span>＋</span></summary>
            <div className="home-news-grid">
            {data.news.slice(0, 3).map((n: any, i: number) => (
              <Reveal key={n.id} delay={i * 80}>
                <a className="news-card" href={n.link} target="_blank" rel="noreferrer">
                  {n.img && <div className="news-img"><img src={n.img} alt="" loading="lazy" onError={(e) => { (e.currentTarget.parentElement as HTMLElement).style.display = 'none' }} /></div>}
                  <div className="news-body">
                    <div className="news-meta"><span className="chip gold">{n.source}</span></div>
                    <h3>{n.title}</h3>
                    {n.summary && <p>{n.summary}</p>}
                    <span className="news-go">{bi('Read at source', 'Lire à la source')} ↗</span>
                  </div>
                </a>
              </Reveal>
            ))}
            </div>
          </details>
          <Reveal>
            <div style={{ display: 'flex', justifyContent: 'center', marginTop: 34 }}>
              <Magnetic><Link to="/fixtures?news=1" className="btn"><span>{bi('All football headlines', 'Tous les titres football')}</span><span className="arr">→</span></Link></Magnetic>
            </div>
          </Reveal>
        </div>
      </section>

      {/* ---------------- COVERAGE ---------------- */}
      <section className="section" style={{ paddingTop: 0 }}>
        <div className="wrap">
          <div className="section-head">
            <div>
              <Reveal><span className="label">{bi('Coverage', 'Couverture')} · 05</span></Reveal>
              <Reveal delay={70}><h2>{`${data.meta.leagues.length} ${bi('competitions.', 'compétitions.')}`}<br /><em className="italic gold">{bi('One standard.', 'Un seul standard.')}</em></h2></Reveal>
            </div>
            <Reveal delay={140}>
              <p>{bi(
                `Every league we can model from free historical data is here: ${data.meta.leagues.length} competitions in ${data.meta.countries} countries, plus every other match in the global daily feed. ${data.meta.predicted_count.toLocaleString('en-US')} listed matches carry full model predictions; matches outside our team history stay visible with live scores and are marked “No model coverage”.`,
                `Chaque ligue que nous pouvons modéliser avec des données historiques gratuites est ici : ${data.meta.leagues.length} compétitions dans ${data.meta.countries} pays, plus tous les autres matchs du flux quotidien mondial. ${data.meta.predicted_count.toLocaleString('fr-FR')} matchs listés portent des prédictions complètes ; les matchs hors de notre historique d’équipes restent visibles avec les scores en direct et sont marqués « Hors couverture du modèle ».`
              )}</p>
            </Reveal>
          </div>
          <div className="coverage-list">
            {data.leagues.map((l: any, i: number) => (
              <Reveal key={l.code} delay={i * 45}>
                <Link to={`/fixtures?lg=${l.code}`} className="cov-row">
                  <span className="cov-code">{l.code}</span>
                  <span className="cov-name">{leagueName(l, lang)}<small className="cov-country">{lang === 'fr' ? l.country_fr : l.country_en} · {l.teams} {bi('clubs', 'clubs')}</small></span>
                  <span className="cov-bar"><i style={{ ['--w' as any]: `${Math.round((l.upcoming / maxUpcoming) * 100)}%` }} /></span>
                  <span className="cov-n" style={{ textAlign: 'right' }}>{l.upcoming}<small>{bi('fixtures', 'matchs')}</small></span>
                </Link>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* ---------------- CLOSING ---------------- */}
      <section className="closing">
        <div className="wrap closing-in">
          <Reveal>
            <span className="label" style={{ justifyContent: 'center' }}>{bi('The record is public', 'Le registre est public')}</span>
            <h2 style={{ marginTop: 22 }}>{bi('Judged by results.', 'Jugé sur les résultats.')}<br /><em>{bi('Not by promises.', 'Pas sur les promesses.')}</em></h2>
            <p>{bi(
              'Open a fixture, inspect the probability, read the reason, then check back after full time. That is the whole product.',
              'Ouvrez un match, inspectez la probabilité, lisez la raison, puis revenez après le coup de sifflet final. Tout le produit est là.'
            )}</p>
            <div className="ctas">
              <Magnetic><Link to="/fixtures" className="btn btn-solid"><span>{bi('Open the fixture room', 'Ouvrir la salle des matchs')}</span><span className="arr">→</span></Link></Magnetic>
              <Magnetic><Link to="/intelligence" className="btn"><span>{bi('Inspect the performance', 'Inspecter la performance')}</span></Link></Magnetic>
            </div>
          </Reveal>
        </div>
      </section>
    </div>
  )
}
