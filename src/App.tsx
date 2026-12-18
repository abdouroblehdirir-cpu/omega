import { Navigate, Route, Routes } from 'react-router-dom'
import { Cursor, Footer, Header, Loader, ScrollProgress, ScrollToTop } from './components/Chrome'
import AsciiField from './components/AsciiField'
import { LangProvider, useT } from './lib/i18n'
import { useOmega } from './lib/data'
import Home from './pages/Home'
import Fixtures from './pages/Fixtures'
import Intelligence from './pages/Intelligence'
import Methodology from './pages/Methodology'
import About from './pages/About'
import FAQ from './pages/FAQ'

function Shell() {
  const { data, error, loading } = useOmega()
  const { bi } = useT()
  return (
    <>
      <AsciiField />
      <Loader />
      <ScrollProgress />
      <Cursor />
      <ScrollToTop />
      <Header />
      <main>
        {loading && (
          <div style={{ minHeight: '100svh', display: 'grid', placeItems: 'center', textAlign: 'center' }}>
            <div>
              <div style={{ fontFamily: 'var(--serif)', fontSize: 72, color: 'var(--gold)', animation: 'blink 1.6s ease-in-out infinite' }}>Ω</div>
              <div className="mono" style={{ color: 'var(--muted)', marginTop: 12 }}>{bi('Loading the edition…', 'Chargement de l’édition…')}</div>
            </div>
          </div>
        )}
        {error && (
          <div style={{ minHeight: '100svh', display: 'grid', placeItems: 'center', textAlign: 'center', padding: 24 }}>
            <div>
              <div style={{ fontFamily: 'var(--serif)', fontSize: 52, color: 'var(--gold)' }}>Ω</div>
              <h1 style={{ fontFamily: 'var(--serif)', fontWeight: 360, fontSize: 34, margin: '14px 0' }}>{bi('The dataset could not be loaded.', 'Le jeu de données n’a pas pu être chargé.')}</h1>
              <p style={{ color: 'var(--muted)', maxWidth: 460, margin: '0 auto 20px' }}>{bi('The static data file is missing or blocked. Reload the page, or rebuild it with the data pipeline.', 'Le fichier de données statique est absent ou bloqué. Rechargez la page ou reconstruisez-le avec le pipeline.')}</p>
              <button className="btn btn-solid" onClick={() => window.location.reload()}><span>{bi('Reload', 'Recharger')}</span></button>
            </div>
          </div>
        )}
        {data && (
          <Routes>
            <Route path="/" element={<Home data={data} />} />
            <Route path="/fixtures" element={<Fixtures data={data} />} />
            <Route path="/live" element={<Navigate to="/fixtures?live=1" replace />} />
            <Route path="/news" element={<Navigate to="/fixtures?news=1" replace />} />
            <Route path="/intelligence" element={<Intelligence data={data} />} />
            <Route path="/methodology" element={<Methodology data={data} />} />
            <Route path="/about" element={<About data={data} />} />
            <Route path="/faq" element={<FAQ data={data} />} />
            <Route path="*" element={<Home data={data} />} />
          </Routes>
        )}
      </main>
      {data && <Footer />}
    </>
  )
}

export default function App() {
  return (
    <LangProvider>
      <Shell />
    </LangProvider>
  )
}
