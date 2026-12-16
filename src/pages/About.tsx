import { Link } from 'react-router-dom'
import { Reveal } from '../components/Chrome'
import { useT } from '../lib/i18n'

export default function About({ data }: { data: any }) {
  const { bi } = useT()
  const s = data.backtest.summary
  const pillars = [
    { n: '01', en: 'Independence', fr: 'Indépendance', d_en: 'No bookmaker owns us, sponsors us or links to us. No affiliate revenue, no ads, no accounts. The only allegiance is to the data.', d_fr: 'Aucun bookmaker ne nous possède, ne nous sponsorise ni ne nous lie. Aucun revenu d’affiliation, aucune publicité, aucun compte. La seule allégeance va aux données.' },
    { n: '02', en: 'Evidence', fr: 'Preuve', d_en: 'Every probability comes from real matches, real dates and documented maths. Where the data is missing, we say so instead of filling the gap.', d_fr: 'Chaque probabilité vient de vrais matchs, de vraies dates et de maths documentées. Quand la donnée manque, nous le disons au lieu de combler le vide.' },
    { n: '03', en: 'Honesty', fr: 'Honnêteté', d_en: 'The backtest is published whether it flatters us or not. We show that the ensemble trails the closing market and that the naive value rule loses money.', d_fr: 'Le backtest est publié qu’il nous flatte ou non. Nous montrons que l’ensemble reste derrière le marché de clôture et que la règle value naïve perd de l’argent.' },
    { n: '04', en: 'Clarity', fr: 'Clarté', d_en: 'A probability without a reason is a horoscope. Every pick carries its numbers, its baseline, its risk level and a plain-language explanation.', d_fr: 'Une probabilité sans raison est un horoscope. Chaque pari porte ses chiffres, sa moyenne de référence, son niveau de risque et une explication claire.' },
    { n: '05', en: 'Craft', fr: 'Artisanat', d_en: 'Serious analysis deserves serious design. The interface is built to be read, not to distract: typography, motion and rhythm at the service of the evidence.', d_fr: 'Une analyse sérieuse mérite un design sérieux. L’interface est faite pour être lue, pas pour distraire : typographie, mouvement et rythme au service de la preuve.' },
    { n: '06', en: 'Free', fr: 'Gratuité', d_en: 'Free to read, free to verify, free to reproduce. Open source, open data pipeline, zero paywall. Built to be checked, not believed.', d_fr: 'Gratuit à lire, à vérifier, à reproduire. Open source, pipeline de données ouvert, aucun paywall. Conçu pour être vérifié, pas cru.' },
  ]
  return (
    <div className="page">
      <section className="page-hero">
        <div className="wrap">
          <div className="kicker mono"><span className="label">{bi('About OMEGA', 'À propos d’OMEGA')}</span></div>
          <h1>{bi('A quiet obsession', 'Une obsession discrète')}<br /><em className="gold">{bi('with the truth.', 'pour la vérité.')}</em></h1>
          <p className="lede">{bi(
            'OMEGA is an independent football intelligence project built around a simple idea: the beautiful game is complex enough without being lied to about it.',
            'OMEGA est un projet indépendant d’intelligence football construit autour d’une idée simple : le plus beau des jeux est déjà assez complexe sans qu’on nous raconte n’importe quoi.'
          )}</p>
        </div>
      </section>

      <div className="wrap" style={{ paddingBottom: 70 }}>
        <Reveal>
          <p className="about-statement">{bi(
            'Most prediction sites sell certainty. ', 'La plupart des sites de pronostics vendent de la certitude. '
          )}<em>{bi('We publish uncertainty, and then keep score.', 'Nous publions l’incertitude, puis tenons le score.')}</em></p>
        </Reveal>

        <Reveal delay={100}>
          <div className="about-facts">
            <div className="about-fact"><div className="v">{data.meta.predicted_count.toLocaleString('en-US')}</div><div className="k">{bi('Listed matches with model probabilities', 'Matchs listés avec probabilités du modèle')}</div></div>
            <div className="about-fact"><div className="v">{s.matches.toLocaleString('en-US')}</div><div className="k">{bi('Walk-forward matches in the public backtest', 'Matchs évalués en glissant dans le backtest public')}</div></div>
            <div className="about-fact"><div className="v">{data.meta.models}</div><div className="k">{bi('Quantitative models, each individually scored', 'Modèles quantitatifs, notés individuellement')}</div></div>
            <div className="about-fact"><div className="v">€0</div><div className="k">{bi('Price. No ads. No bookmaker links. Ever.', 'Prix. Aucune pub. Aucun lien bookmaker. Jamais.')}</div></div>
          </div>
        </Reveal>

        <Reveal>
          <div className="section-head" style={{ marginTop: 64 }}>
            <div>
              <span className="label">{bi('Principles', 'Principes')} · 01</span>
              <h2 style={{ marginTop: 14 }}>{bi('Six rules we', 'Six règles que nous')}<br /><em className="italic gold">{bi('refuse to break.', 'refusons de briser.')}</em></h2>
            </div>
            <p style={{ maxWidth: 440, color: 'var(--muted)', fontSize: 15 }}>{bi(
              'They are not slogans. Each one shows up in the product: in what is displayed, what is omitted, and what is admitted.',
              'Ce ne sont pas des slogans. Chacune se voit dans le produit : dans ce qui est affiché, omis et admis.'
            )}</p>
          </div>
          <div className="about-grid">
            {pillars.map((p) => (
              <div className="about-cell" key={p.n}>
                <span className="mono">{p.n} / {bi(p.en.toUpperCase(), p.fr.toUpperCase())}</span>
                <h3>{bi(p.en, p.fr)}</h3>
                <p>{bi(p.d_en, p.d_fr)}</p>
              </div>
            ))}
          </div>
        </Reveal>

        <Reveal>
          <div className="section-head" style={{ marginTop: 64 }}>
            <div>
              <span className="label">{bi('The build', 'La construction')} · 02</span>
              <h2 style={{ marginTop: 14 }}>{bi('Open by', 'Ouvert par')}<br /><em className="italic gold">{bi('construction.', 'construction.')}</em></h2>
            </div>
          </div>
          <div className="two-col" style={{ marginBottom: 0 }}>
            <div className="card">
              <h3 style={{ fontFamily: 'var(--serif)', fontWeight: 360, fontSize: '1.4rem', marginBottom: 12 }}>{bi('How it is made', 'Comment c’est fait')}</h3>
              <p style={{ color: 'var(--muted)', fontSize: 13.5, lineHeight: 1.8 }}>{bi(
                'A Python data pipeline fetches public football data, fits the models, runs the walk-forward backtest and freezes the result into a versioned JSON snapshot with a SHA-256 hash. A React + TypeScript interface reads that snapshot and derives every market in the browser from the same stored parameters. A GitHub Actions workflow rebuilds everything every 30 minutes and redeploys the site. The browser checks the dataset hash every minute and reloads itself when a new edition is published.',
                'Un pipeline Python collecte les données publiques de football, ajuste les modèles, exécute le backtest glissant et fige le résultat dans un instantané JSON versionné avec une empreinte SHA-256. Une interface React + TypeScript lit cet instantané et dérive chaque marché dans le navigateur à partir des mêmes paramètres stockés. Un workflow GitHub Actions reconstruit tout toutes les 30 minutes et redéploie le site. Le navigateur vérifie l’empreinte toutes les minutes et se recharge dès qu’une nouvelle édition est publiée.'
              )}</p>
              <p style={{ color: 'var(--muted)', fontSize: 13.5, lineHeight: 1.8, marginTop: 12 }}>{bi(
                'Typography: Fraunces, Manrope and JetBrains Mono, self-hosted. Colour: obsidian black, burnished gold, clay, umber, olive and sand. Motion: purposeful, reduced-motion aware.',
                'Typographie : Fraunces, Manrope et JetBrains Mono, auto-hébergées. Couleurs : noir obsidienne, or bruni, argile, terre d’ombre, olive et sable. Mouvement : intentionnel, respectueux de « réduire les animations ».'
              )}</p>
            </div>
            <div className="card">
              <h3 style={{ fontFamily: 'var(--serif)', fontWeight: 360, fontSize: '1.4rem', marginBottom: 12 }}>{bi('What we will never add', 'Ce que nous n’ajouterons jamais')}</h3>
              <div className="limits" style={{ gridTemplateColumns: '1fr' }}>
                <div className="limit"><span className="x">✗</span><span>{bi('“Banker” or “fixed” picks.', 'Des paris « bankers » ou « fixes ».')}</span></div>
                <div className="limit"><span className="x">✗</span><span>{bi('Fake AI logos or invented “consensus” counts.', 'De faux logos d’IA ou des consensus inventés.')}</span></div>
                <div className="limit"><span className="x">✗</span><span>{bi('Affiliate links to betting sites.', 'Des liens d’affiliation vers des sites de paris.')}</span></div>
                <div className="limit"><span className="x">✗</span><span>{bi('Deleted misses or edited history.', 'Des erreurs supprimées ou un historique retouché.')}</span></div>
                <div className="limit" style={{ borderBottom: 0 }}><span className="x">✗</span><span>{bi('A paywall in front of the evidence.', 'Un paywall devant les preuves.')}</span></div>
              </div>
            </div>
          </div>
        </Reveal>

        <Reveal>
          <div className="closing" style={{ paddingBottom: 20 }}>
            <div className="closing-in">
              <h2>{bi('Check the record.', 'Vérifiez le registre.')}<br /><em>{bi('Then come back.', 'Puis revenez.')}</em></h2>
              <p>{bi('The methodology explains every number. The performance ledger shows how it went. The fixture room shows what comes next.', 'La méthodologie explique chaque chiffre. Le registre de performance montre ce qu’il en est. La salle des matchs montre la suite.')}</p>
              <div className="ctas">
                <Link to="/methodology" className="btn btn-solid"><span>{bi('Read the methodology', 'Lire la méthodologie')}</span><span className="arr">→</span></Link>
                <Link to="/intelligence" className="btn"><span>{bi('See the performance', 'Voir la performance')}</span></Link>
                <a href="https://github.com/abdouroblehdirir-cpu/omega" target="_blank" rel="noreferrer" className="btn"><span>GitHub</span><span className="arr">↗</span></a>
              </div>
            </div>
          </div>
        </Reveal>
      </div>
    </div>
  )
}
