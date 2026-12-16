import { Reveal } from '../components/Chrome'
import type { NewsItem, OmegaData } from '../lib/data'
import { fmtDateTime, useT } from '../lib/i18n'

function ago(iso: string, lang: 'en' | 'fr') {
  if (!iso) return ''
  const t = new Date(iso).getTime()
  if (!t) return ''
  const mins = Math.max(1, Math.round((Date.now() - t) / 60000))
  if (lang === 'fr') {
    if (mins < 60) return `il y a ${mins} min`
    const h = Math.round(mins / 60)
    if (h < 24) return `il y a ${h} h`
    return `il y a ${Math.round(h / 24)} j`
  }
  if (mins < 60) return `${mins} min ago`
  const h = Math.round(mins / 60)
  if (h < 24) return `${h} h ago`
  return `${Math.round(h / 24)} d ago`
}

function NewsCard({ n, lang, bi }: { n: NewsItem; lang: 'en' | 'fr'; bi: (en: string, fr: string) => string }) {
  return (
    <a className="news-card" href={n.link} target="_blank" rel="noreferrer">
      {n.img && <div className="news-img"><img src={n.img} alt="" loading="lazy" onError={(e) => { (e.currentTarget.parentElement as HTMLElement).style.display = 'none' }} /></div>}
      <div className="news-body">
        <div className="news-meta">
          <span className="chip gold">{n.source}</span>
          <span className="mono">{n.published ? ago(n.published, lang) : fmtDateTime(n.published, lang)}</span>
        </div>
        <h3>{n.title}</h3>
        {n.summary && <p>{n.summary}</p>}
        <span className="news-go">{bi('Read at source', 'Lire à la source')} ↗</span>
      </div>
    </a>
  )
}

export default function News({ data }: { data: OmegaData }) {
  const { lang, bi } = useT()
  const items = data.news || []
  return (
    <div className="page">
      <section className="page-hero">
        <div className="wrap">
          <div className="kicker mono"><span className="label">{bi('Daily football news wire', 'Fil d’actualité football quotidien')}</span></div>
          <h1>{bi('The game,', 'Le jeu,')}<br /><em className="gold">{bi('in headlines.', 'en titres.')}</em></h1>
          <p className="lede">{bi(
            'A rolling feed of football headlines gathered from public RSS feeds — BBC Sport, Sky Sports, The Guardian and 90min — on every automated build. Headlines open the original publisher; we do not rewrite them.',
            'Un fil continu de titres football collectés depuis des flux RSS publics — BBC Sport, Sky Sports, The Guardian et 90min — à chaque build automatique. Les titres ouvrent l’éditeur d’origine ; nous ne les réécrivons pas.'
          )}</p>
          <div className="hero-meta">
            <span className="chip gold"><i className="dot" /> {items.length} {bi('headlines', 'titres')}</span>
            <span className="chip">{bi('Updated', 'Mis à jour')} {fmtDateTime(data.meta.generated_at, lang)}</span>
            <span className="chip">{bi('Original language of each publisher', 'Langue d’origine de chaque éditeur')}</span>
          </div>
        </div>
      </section>
      <div className="wrap" style={{ paddingBottom: 70 }}>
        {!items.length && (
          <div className="empty-state"><b>{bi('No headlines were fetched in this edition.', 'Aucun titre collecté dans cette édition.')}</b></div>
        )}
        <div className="news-grid">
          {items.map((n, i) => (
            <Reveal key={n.id} delay={(i % 3) * 70}>
              <NewsCard n={n} lang={lang} bi={bi} />
            </Reveal>
          ))}
        </div>
        <div className="callout" style={{ marginTop: 30 }}>
          <span className="ic">Ω</span>
          <p>{bi(
            'Headlines and summaries belong to their publishers and are shown with a direct link. OMEGA adds no commentary and no betting links.',
            'Les titres et résumés appartiennent à leurs éditeurs et sont affichés avec un lien direct. OMEGA n’ajoute aucun commentaire et aucun lien de paris.'
          )}</p>
        </div>
      </div>
    </div>
  )
}
