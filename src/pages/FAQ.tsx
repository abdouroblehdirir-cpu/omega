import { useState } from 'react'
import { Reveal } from '../components/Chrome'
import { useT } from '../lib/i18n'

interface QA { q_en: string; q_fr: string; a_en: string; a_fr: string }

const QA_RAW: QA[] = [
  {
    q_en: 'Is OMEGA really free?', q_fr: 'OMEGA est-il vraiment gratuit ?',
    a_en: 'Yes. No subscription, no account, no ads, no bookmaker affiliate links. The site is static, the data sources are public and the code is open on GitHub. There is no hidden product to sell.',
    a_fr: 'Oui. Aucun abonnement, aucun compte, aucune publicité, aucun lien d’affiliation bookmaker. Le site est statique, les sources de données sont publiques et le code est ouvert sur GitHub. Il n’y a aucun produit caché à vendre.',
  },
  {
    q_en: 'Should I bet on these picks?', q_fr: 'Dois-je parier sur ces paris ?',
    a_en: 'We do not give betting advice and we do not show odds. Probabilities are estimates of what the data and the models imply — not certainties. If you choose to bet, do it legally, responsibly and only with money you can afford to lose. 18+.',
    a_fr: 'Nous ne donnons pas de conseils de paris et nous n’affichons pas de cotes. Les probabilités estiment ce que les données et les modèles impliquent — pas des certitudes. Si vous pariez, faites-le légalement, de façon responsable et uniquement avec de l’argent que vous pouvez perdre. 18+.',
  },
  {
    q_en: 'How do I read a probability such as 68%?', q_fr: 'Comment lire une probabilité comme 68 % ?',
    a_en: 'It means: across many similar situations, the model expects the event to happen about 68 times out of 100. On real backtest selections, the observed frequency matches the stated probability closely (calibration error {{ece}} points across {{candidates}} candidate selections). It never means “this will happen”.',
    a_fr: 'Cela signifie : sur beaucoup de situations similaires, le modèle attend que l’événement se produise environ 68 fois sur 100. Sur de vraies sélections de backtest, la fréquence observée correspond de près à la probabilité annoncée (erreur de calibration de {{ece}} point sur {{candidates}} sélections candidates). Cela ne veut jamais dire « cela va arriver ».',
  },
  {
    q_en: 'What is the difference between “Safest” and “Most approved”?', q_fr: 'Quelle différence entre « Plus sûr » et « Plus approuvé » ?',
    a_en: '“Safest” picks the highest calibrated probability per match, with a floor of 68%. “Most approved” picks the biggest edge over the league-average baseline, with probability between 55% and 93%. The second is model conviction; it is not a promise of betting value, because no price is attached to upcoming fixtures here.',
    a_fr: '« Plus sûr » choisit la probabilité calibrée la plus élevée par match, avec un seuil de 68 %. « Plus approuvé » choisit le plus grand écart sur la moyenne de ligue, avec une probabilité entre 55 % et 93 %. Le second est la conviction du modèle ; ce n’est pas une promesse de value, car aucune cote n’est associée aux matchs à venir ici.',
  },
  {
    q_en: 'Do you really use 20 frontier AI models and 100 football models?', q_fr: 'Utilisez-vous vraiment 20 modèles d’IA de pointe et 100 modèles de football ?',
    a_en: 'No — and we will not pretend to. OMEGA runs zero LLM API calls. It uses {{models}} genuinely distinct quantitative models (five Dixon-Coles Poisson fits with different memory and regularisation, venue splits, two Elo ratings, momentum, three xG models, two negative-binomial tails, league baseline and Bradley-Terry-Davidson), each scored individually in the backtest. Exaggerating the count would be marketing, not intelligence.',
    a_fr: 'Non — et nous ne ferons pas semblant. OMEGA n’effectue aucun appel à une API de LLM. Il utilise {{models}} modèles quantitatifs réellement distincts (cinq ajustements de Poisson Dixon-Coles avec mémoires et régularisation différentes, splits domicile/extérieur, deux Elo, dynamique, trois modèles xG, deux queues binomiales négatives, moyenne de ligue et Bradley-Terry-Davidson), chacun noté individuellement dans le backtest. Gonfler le nombre serait du marketing, pas de l’intelligence.',
  },
  {
    q_en: 'Does the model beat the bookmakers?', q_fr: 'Le modèle bat-il les bookmakers ?',
    a_en: 'Not on average. In our walk-forward backtest, the ensemble’s 1X2 log-loss is {{lldelta}} worse than the closing market average, and a naive value rule against closing odds returned {{roi}} over {{valuen}} bets. We publish this because knowing the limit of a model is part of the product.',
    a_fr: 'Pas en moyenne. Dans notre backtest glissant, la perte logarithmique 1X2 de l’ensemble est supérieure de {{lldelta}} à la moyenne du marché de clôture, et une règle value naïve face aux cotes de clôture a rapporté {{roi}} sur {{valuen}} paris. Nous le publions car connaître la limite d’un modèle fait partie du produit.',
  },
  {
    q_en: 'How often does the data change?', q_fr: 'À quelle fréquence les données changent-elles ?',
    a_en: 'The GitHub Actions workflow runs every 30 minutes (and on every push): it fetches the sources, rebuilds the backtest, regenerates predictions for the next days and the live board, pulls fresh RSS headlines and redeploys. The page also checks the dataset hash every minute and reloads itself when a new edition is out. The rebuild takes a few minutes, so live scores can lag behind the source. The UTC timestamp is shown in the header and footer, with the dataset SHA-256 hash.',
    a_fr: 'Le workflow GitHub Actions s’exécute toutes les 30 minutes (et à chaque push) : il collecte les sources, relance le backtest, régénère les prédictions des prochains jours et le tableau live, récupère de nouveaux titres RSS et redéploie. La page vérifie aussi l’empreinte toutes les minutes et se recharge dès qu’une nouvelle édition est publiée. La reconstruction prend quelques minutes ; les scores en direct peuvent donc avoir du retard sur la source. L’horodatage UTC est affiché en en-tête et en pied de page, avec l’empreinte SHA-256.',
  },
  {
    q_en: 'Which leagues and markets are covered?', q_fr: 'Quelles ligues et quels marchés sont couverts ?',
    a_en: '{{leagues}} competitions in {{countries}} countries — every league with reliable free historical data from football-data.co.uk, from the Premier League to Argentina, Brazil, Japan, Mexico and MLS. Every modelled match has: regular-time 1X2 and double chance, total goals and team goals over/under, both teams to score, first-half and second-half 1X2 and totals, full-time corners and yellow cards over/under (where the source has them), plus top correct scores and the full {{models}}-model breakdown.',
    a_fr: '{{leagues}} compétitions dans {{countries}} pays — chaque ligue disposant de données historiques gratuites fiables via football-data.co.uk, de la Premier League à l’Argentine, au Brésil, au Japon, au Mexique et à la MLS. Chaque match modélisé dispose de : 1X2 et double chance temps réglementaire, plus/moins buts totaux et par équipe, les deux équipes marquent, 1X2 et totaux première et deuxième mi-temps, plus/moins corners et cartons jaunes fin de match (quand la source les fournit), les meilleurs scores exacts et le détail des {{models}} modèles.',
  },
  {
    q_en: 'Why are there no first-half corner or card markets?', q_fr: 'Pourquoi n’y a-t-il pas de marchés corners ou cartons en mi-temps ?',
    a_en: 'The free data sources provide full-time corner and yellow-card totals but not half-time splits. Rather than inventing a split, those markets are omitted and the gap is documented in the methodology.',
    a_fr: 'Les sources gratuites fournissent les totaux de corners et de cartons jaunes en fin de match, mais pas les répartitions à la mi-temps. Plutôt que d’inventer une répartition, ces marchés sont omis et le manque est documenté dans la méthodologie.',
  },
  {
    q_en: 'How is the model self-calibrating?', q_fr: 'Comment le modèle s’auto-calibre-t-il ?',
    a_en: 'After every settled match, the pipeline scores each model’s composite log-loss (1X2, over/under 2.5, BTTS), updates an exponential moving average and recomputes ensemble weights. A temperature parameter also adjusts the 1X2 distribution by gradient descent on realised log-loss. The frozen end state of the backtest produces all fixture probabilities shown today.',
    a_fr: 'Après chaque match réglé, le pipeline note la perte logarithmique composite de chaque modèle (1X2, plus/moins 2,5, BTTS), met à jour une moyenne mobile exponentielle et recalcule les poids de l’ensemble. Un paramètre de température ajuste aussi la distribution 1X2 par descente de gradient sur la perte réalisée. L’état final figé du backtest produit toutes les probabilités de matchs affichées aujourd’hui.',
  },
  {
    q_en: 'Can I verify the numbers myself?', q_fr: 'Puis-je vérifier les chiffres moi-même ?',
    a_en: 'Yes. The methodology page lists the exact sources and counts. The repository contains the full pipeline: run python3 scripts/build_data.py and compare the dataset hash with the one printed in the footer. If the numbers do not match, open an issue.',
    a_fr: 'Oui. La page méthodologie liste les sources et compteurs exacts. Le dépôt contient tout le pipeline : lancez python3 scripts/build_data.py et comparez l’empreinte du jeu de données avec celle du pied de page. Si les chiffres ne correspondent pas, ouvrez un ticket.',
  },
  {
    q_en: 'Are all matches in the world predicted?', q_fr: 'Tous les matchs du monde sont-ils prédits ?',
    a_en: 'Not all. The global daily feed lists {{listed}} matches over the coming days, and {{predicted}} of them have a full model prediction because both teams are in our historical database. The remaining matches are between clubs outside our 38 modelled competitions; they stay visible with live scores and results, marked “No model coverage”, rather than receiving an invented probability. On some days (for example cup days) the share with a prediction is lower.',
    a_fr: 'Pas tous. Le flux quotidien mondial liste {{listed}} matchs sur les prochains jours, et {{predicted}} d’entre eux ont une prédiction complète car les deux équipes figurent dans notre base historique. Les autres matchs opposent des clubs hors de nos 38 compétitions modélisées ; ils restent visibles avec scores et résultats en direct, marqués « Hors couverture du modèle », plutôt que d’inventer une probabilité. Certains jours (par exemple les jours de coupe), la part prédite est plus faible.',
  },
  {
    q_en: 'Where do live scores, results and news come from?', q_fr: 'D’où viennent les scores en direct, les résultats et les actualités ?',
    a_en: 'Scores, live minutes, half-time scores and match status come from the public LiveScore feed, which covers all soccer matches worldwide. Yesterday’s hit/miss ledger is computed by rebuilding the model with only the data available before each matchday, then grading the safest pick against the final score. Headlines and summaries come from public RSS feeds (BBC Sport, Sky Sports, The Guardian, 90min) and link to the original publisher. OMEGA does not translate or rewrite headlines.',
    a_fr: 'Les scores, minutes en direct, scores à la mi-temps et statuts viennent du flux public LiveScore, qui couvre tous les matchs de football dans le monde. Le registre réussite/échec d’hier est calculé en reconstruisant le modèle avec uniquement les données disponibles avant chaque journée, puis en notant le pari le plus sûr face au score final. Les titres et résumés viennent de flux RSS publics (BBC Sport, Sky Sports, The Guardian, 90min) et renvoient à l’éditeur d’origine. OMEGA ne traduit ni ne réécrit les titres.',
  },
]

export default function FAQ({ data }: { data: any }) {
  const { bi } = useT()
  const [open, setOpen] = useState<number | null>(0)
  const m = data.meta
  const b = data.backtest.summary
  const vars: Record<string, string> = {
    ece: (Math.abs(b.ece) * 100).toFixed(2),
    candidates: b.candidates.toLocaleString('en-US'),
    models: String(m.models),
    lldelta: Math.abs(b.log_loss - (b.market_log_loss ?? 0)).toFixed(3),
    roi: `${(data.backtest.rules.value.roi * 100).toFixed(1)}%`,
    valuen: String(data.backtest.rules.value.n),
    leagues: String(m.leagues.length),
    countries: String(m.countries),
    listed: m.fixture_count.toLocaleString('en-US'),
    predicted: m.predicted_count.toLocaleString('en-US'),
  }
  const fill = (t: string) => t.replace(/\{\{(\w+)\}\}/g, (_, k) => vars[k] ?? '')
  const QA: QA[] = QA_RAW.map((q) => ({ ...q, a_en: fill(q.a_en), a_fr: fill(q.a_fr) }))
  return (
    <div className="page">
      <section className="page-hero">
        <div className="wrap">
          <div className="kicker mono"><span className="label">{bi('Questions & straight answers', 'Questions et réponses claires')}</span></div>
          <h1>{bi('Asked often.', 'Souvent demandé.')}<br /><em className="gold">{bi('Answered honestly.', 'Répondu honnêtement.')}</em></h1>
          <p className="lede">{bi(
            'No small print. These are the questions we would ask if we had just landed on this site.',
            'Pas de petits caractères. Voici les questions que nous poserions en arrivant sur ce site.'
          )}</p>
        </div>
      </section>
      <div className="wrap" style={{ paddingBottom: 70, maxWidth: 1180 }}>
        <Reveal>
          <div className="faq-list">
            {QA.map((item, i) => (
              <div className={`faq-item ${open === i ? 'open' : ''}`} key={i}>
                <button className="faq-q" onClick={() => setOpen(open === i ? null : i)} aria-expanded={open === i}>
                  <span><span className="idx" style={{ marginRight: 16, color: 'var(--gold)' }}>{String(i + 1).padStart(2, '0')}</span>{bi(item.q_en, item.q_fr)}</span>
                  <span className="ic" aria-hidden="true" />
                </button>
                <div className="faq-a"><div><p>{bi(item.a_en, item.a_fr)}</p></div></div>
              </div>
            ))}
          </div>
        </Reveal>
        <Reveal>
          <div className="callout" style={{ marginTop: 34 }}>
            <span className="ic">Ω</span>
            <p>{bi(
              'Still unsure about something? The methodology page is the long-form answer; the GitHub repository is the ground truth.',
              'Encore un doute ? La page méthodologie est la réponse longue ; le dépôt GitHub est la vérité terrain.'
            )}</p>
          </div>
        </Reveal>
      </div>
    </div>
  )
}
