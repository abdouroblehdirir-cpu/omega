import { useCallback, useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { useT } from '../lib/i18n'
import { useOmega } from '../lib/data'

/* ---------------- reveal ---------------- */
export function Reveal({ children, className = '', delay = 0 }: { children: ReactNode; className?: string; delay?: number }) {
  const ref = useRef<HTMLDivElement>(null)
  const [seen, setSeen] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const io = new IntersectionObserver((entries) => {
      if (entries[0].isIntersecting) { setSeen(true); io.disconnect() }
    }, { threshold: 0.1, rootMargin: '0px 0px -6% 0px' })
    io.observe(el)
    return () => io.disconnect()
  }, [])
  return (
    <div ref={ref} className={`reveal ${seen ? 'in' : ''} ${className}`} style={{ '--d': `${delay}ms` } as CSSProperties}>
      {children}
    </div>
  )
}

export function RevealMask({ children, delay = 0, className = '' }: { children: ReactNode; delay?: number; className?: string }) {
  const ref = useRef<HTMLDivElement>(null)
  const [seen, setSeen] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const io = new IntersectionObserver((entries) => {
      if (entries[0].isIntersecting) { setSeen(true); io.disconnect() }
    }, { threshold: 0.1 })
    io.observe(el)
    return () => io.disconnect()
  }, [])
  return (
    <span ref={ref} className={`reveal-mask ${seen ? 'in' : ''} ${className}`} style={{ '--d': `${delay}ms` } as CSSProperties}>
      <span>{children}</span>
    </span>
  )
}

/* ---------------- counter ---------------- */
export function Counter({ value, decimals = 0, prefix = '', suffix = '', duration = 1700, className = '' }: {
  value: number; decimals?: number; prefix?: string; suffix?: string; duration?: number; className?: string
}) {
  const ref = useRef<HTMLSpanElement>(null)
  const [shown, setShown] = useState(0)
  const started = useRef(false)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const run = () => {
      if (started.current) return
      started.current = true
      if (reduce) { setShown(value); return }
      const t0 = performance.now()
      const tick = (now: number) => {
        const p = Math.min(1, (now - t0) / duration)
        const e = 1 - Math.pow(1 - p, 4)
        setShown(value * e)
        if (p < 1) requestAnimationFrame(tick)
      }
      requestAnimationFrame(tick)
    }
    const io = new IntersectionObserver((entries) => { if (entries[0].isIntersecting) { run(); io.disconnect() } }, { threshold: 0.3 })
    io.observe(el)
    return () => io.disconnect()
  }, [value, duration])
  return <span ref={ref} className={className}>{prefix}{shown.toFixed(decimals)}{suffix}</span>
}

/* ---------------- magnetic ---------------- */
export function Magnetic({ children, className = '', strength = 14 }: { children: ReactNode; className?: string; strength?: number }) {
  const ref = useRef<HTMLDivElement>(null)
  const onMove = (e: React.PointerEvent) => {
    const el = ref.current
    if (!el) return
    const r = el.getBoundingClientRect()
    const x = (e.clientX - (r.left + r.width / 2)) / r.width
    const y = (e.clientY - (r.top + r.height / 2)) / r.height
    el.style.transform = `translate(${x * strength}px, ${y * strength}px)`
  }
  const onLeave = () => { const el = ref.current; if (el) el.style.transform = '' }
  return (
    <div ref={ref} className={className} onPointerMove={onMove} onPointerLeave={onLeave} style={{ transition: 'transform 0.35s cubic-bezier(0.22,1,0.36,1), display 0.3s', display: 'inline-block' }}>
      {children}
    </div>
  )
}

/* ---------------- gold canvas ---------------- */
export function GoldCanvas({ className = '' }: { className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const cv = ref.current
    if (!cv) return
    const ctx = cv.getContext('2d')
    if (!ctx) return
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    let w = 0, h = 0, raf = 0, t = 0
    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    const mouse = { x: -9999, y: -9999 }
    type Pt = { x: number; y: number; vx: number; vy: number; r: number; a: number; tw: number }
    let pts: Pt[] = []
    const make = (): Pt => ({
      x: Math.random() * w, y: Math.random() * h,
      vx: (Math.random() - 0.5) * 0.22, vy: (Math.random() - 0.5) * 0.22,
      r: Math.random() * 1.7 + 0.4, a: Math.random() * 0.55 + 0.15, tw: Math.random() * Math.PI * 2,
    })
    const resize = () => {
      const r = cv.getBoundingClientRect()
      w = r.width; h = r.height
      cv.width = Math.max(1, Math.floor(w * dpr)); cv.height = Math.max(1, Math.floor(h * dpr))
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      const n = Math.min(96, Math.max(34, Math.floor((w * h) / 25000)))
      pts = Array.from({ length: n }, make)
    }
    const draw = () => {
      ctx.clearRect(0, 0, w, h)
      t += 1
      for (const p of pts) {
        const ang = Math.sin(p.x * 0.0016 + t * 0.0025) * 1.4 + Math.cos(p.y * 0.0021 - t * 0.0018) * 1.4
        p.vx += Math.cos(ang) * 0.012
        p.vy += Math.sin(ang) * 0.012
        const dx = p.x - mouse.x, dy = p.y - mouse.y
        const d2 = dx * dx + dy * dy
        if (d2 < 18000 && d2 > 1) {
          const f = (1 - d2 / 18000) * 0.6
          const d = Math.sqrt(d2)
          p.vx += (dx / d) * f; p.vy += (dy / d) * f
        }
        p.vx *= 0.975; p.vy *= 0.975
        p.x += p.vx; p.y += p.vy
        if (p.x < -20) p.x = w + 20; if (p.x > w + 20) p.x = -20
        if (p.y < -20) p.y = h + 20; if (p.y > h + 20) p.y = -20
        const alpha = p.a * (0.65 + 0.35 * Math.sin(p.tw + t * 0.03))
        ctx.beginPath()
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2)
        ctx.fillStyle = `rgba(232, 190, 112, ${alpha})`
        ctx.fill()
      }
      for (let i = 0; i < pts.length; i++) {
        for (let j = i + 1; j < pts.length; j++) {
          const a = pts[i], b = pts[j]
          const dx = a.x - b.x, dy = a.y - b.y
          const d2 = dx * dx + dy * dy
          if (d2 < 15000) {
            const al = (1 - d2 / 15000) * 0.16
            ctx.beginPath()
            ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y)
            ctx.strokeStyle = `rgba(226, 178, 92, ${al})`
            ctx.lineWidth = 0.6
            ctx.stroke()
          }
        }
      }
      raf = requestAnimationFrame(draw)
    }
    const onMove = (e: PointerEvent) => {
      const r = cv.getBoundingClientRect()
      mouse.x = e.clientX - r.left; mouse.y = e.clientY - r.top
    }
    const onLeave = () => { mouse.x = -9999; mouse.y = -9999 }
    resize()
    if (reduce) {
      // draw one static frame
      t = 60
      draw()
      cancelAnimationFrame(raf)
    } else {
      raf = requestAnimationFrame(draw)
    }
    window.addEventListener('resize', resize)
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerleave', onLeave)
    return () => {
      cancelAnimationFrame(raf)
      window.removeEventListener('resize', resize)
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerleave', onLeave)
    }
  }, [])
  return <canvas ref={ref} className={className} aria-hidden="true" />
}

/* ---------------- loader ---------------- */
export function Loader() {
  const [phase, setPhase] = useState<'show' | 'out' | 'gone'>('show')
  useEffect(() => {
    let seen = false
    try { seen = sessionStorage.getItem('omega.seen') === '1' } catch { /* ignore */ }
    if (seen) { setPhase('gone'); return }
    const t1 = window.setTimeout(() => setPhase('out'), 1750)
    const t2 = window.setTimeout(() => {
      setPhase('gone')
      try { sessionStorage.setItem('omega.seen', '1') } catch { /* ignore */ }
    }, 2850)
    return () => { window.clearTimeout(t1); window.clearTimeout(t2) }
  }, [])
  if (phase === 'gone') return null
  return (
    <div className={`loader ${phase === 'out' ? 'done' : ''}`} aria-hidden="true">
      <div className="loader-mark">
        <svg viewBox="0 0 120 120">
          <circle className="ring" cx="60" cy="60" r="56" />
          <circle className="arc" cx="60" cy="60" r="56" />
        </svg>
        <span className="omega">Ω</span>
      </div>
      <div className="loader-word">OMEGA</div>
      <div className="loader-bar"><i /></div>
      <div className="loader-pct">FOOTBALL INTELLIGENCE · 2026</div>
    </div>
  )
}

/* ---------------- scroll progress + cursor ---------------- */
export function ScrollProgress() {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    let raf = 0
    const onScroll = () => {
      cancelAnimationFrame(raf)
      raf = requestAnimationFrame(() => {
        const el = document.documentElement
        const max = el.scrollHeight - el.clientHeight
        const p = max > 0 ? el.scrollTop / max : 0
        if (ref.current) ref.current.style.transform = `scaleX(${p})`
      })
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    onScroll()
    return () => { window.removeEventListener('scroll', onScroll); cancelAnimationFrame(raf) }
  }, [])
  return <div ref={ref} className="progress" aria-hidden="true" />
}

export function Cursor() {
  const dot = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const fine = window.matchMedia('(hover: hover) and (pointer: fine)').matches
    if (!fine) return
    const el = dot.current
    if (!el) return
    let x = -100, y = -100, tx = -100, ty = -100, raf = 0
    const move = (e: PointerEvent) => {
      tx = e.clientX; ty = e.clientY
      const target = e.target as HTMLElement | null
      const hot = !!target?.closest('a, button, [role="button"], .fx-row, .pick, .signal-card, .faq-q')
      el.classList.toggle('hot', hot)
    }
    const loop = () => {
      x += (tx - x) * 0.2; y += (ty - y) * 0.2
      el.style.transform = `translate(${x}px, ${y}px) translate(-50%, -50%)`
      raf = requestAnimationFrame(loop)
    }
    window.addEventListener('pointermove', move)
    raf = requestAnimationFrame(loop)
    return () => { window.removeEventListener('pointermove', move); cancelAnimationFrame(raf) }
  }, [])
  return <div ref={dot} className="cursor" aria-hidden="true" />
}

/* ---------------- header ---------------- */
const NAV = [
  { to: '/', key: 'home', en: 'Home', fr: 'Accueil' },
  { to: '/fixtures', key: 'fixtures', en: 'Prediction Center', fr: 'Centre des pronostics' },
  { to: '/intelligence', key: 'intel', en: 'Performance', fr: 'Performance' },
  { to: '/methodology', key: 'method', en: 'Methodology', fr: 'Méthode' },
  { to: '/about', key: 'about', en: 'About', fr: 'À propos' },
  { to: '/faq', key: 'faq', en: 'FAQ', fr: 'FAQ' },
]

export function Header() {
  const { lang, setLang, bi } = useT()
  const { data } = useOmega()
  const [scrolled, setScrolled] = useState(false)
  const [open, setOpen] = useState(false)
  const loc = useLocation()
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24)
    window.addEventListener('scroll', onScroll, { passive: true })
    onScroll()
    return () => window.removeEventListener('scroll', onScroll)
  }, [])
  useEffect(() => { setOpen(false) }, [loc.pathname])
  useEffect(() => {
    const onResize = () => { if (window.innerWidth > 980) setOpen(false) }
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])
  useEffect(() => {
    document.body.style.overflow = open ? 'hidden' : ''
    return () => { document.body.style.overflow = '' }
  }, [open])
  return (
    <>
      <header className={`site-header ${scrolled ? 'scrolled' : ''}`}>
        <div className="wrap header-in">
          <Link to="/" className="brand" aria-label="OMEGA — home">
            <span className="brand-mark">Ω</span>
            <span className="brand-txt">
              <b>OMEGA</b>
              <span>{bi('Football intelligence', 'Intelligence football')}</span>
            </span>
          </Link>
          <nav className="nav" aria-label="Primary">
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to} end={n.to === '/'} className={({ isActive }) => (isActive ? 'active' : '')}>
                {bi(n.en, n.fr)}
              </NavLink>
            ))}
          </nav>
          <div className="header-right">
            {data && (
              <span className="snap-pill" title={bi('Data snapshot (UTC) — refreshed automatically', 'Instantané des données (UTC) — rafraîchi automatiquement')}>
                <i className="dot" /> {data.meta.snapshot_date} · {data.meta.generated_at.slice(11, 16)} UTC
              </span>
            )}
            <div className="lang" role="group" aria-label={bi('Language', 'Langue')}>
              <button className={lang === 'en' ? 'on' : ''} onClick={() => setLang('en')} aria-pressed={lang === 'en'}>EN</button>
              <button className={lang === 'fr' ? 'on' : ''} onClick={() => setLang('fr')} aria-pressed={lang === 'fr'}>FR</button>
            </div>
            <button className={`burger ${open ? 'open' : ''}`} onClick={() => setOpen((v) => !v)} aria-label={bi('Menu', 'Menu')} aria-expanded={open}>
              <i />
            </button>
          </div>
        </div>
      </header>
      <div className={`mobile-menu ${open ? 'open' : ''}`}>
        {NAV.map((n, i) => (
          <NavLink key={n.to} to={n.to} end={n.to === '/'} className={({ isActive }) => (isActive ? 'active' : '')} style={{ '--d': `${80 + i * 55}ms` } as CSSProperties}>
            {bi(n.en, n.fr)} <span>0{i + 1}</span>
          </NavLink>
        ))}
        <div className="mm-foot">
          <span className="chip gold">Ω {bi('Free · No bookmaker links', 'Gratuit · Sans liens bookmakers')}</span>
          {data && <span className="chip">{bi('Snapshot', 'Instantané')} {data.meta.snapshot_date}</span>}
        </div>
      </div>
    </>
  )
}

/* ---------------- footer ---------------- */
export function Footer() {
  const { lang, bi } = useT()
  const { data } = useOmega()
  const year = new Date().getFullYear()
  return (
    <footer className="site-footer">
      <div className="wrap">
        <div className="footer-top">
          <div className="footer-brand">
            <Link to="/" className="brand">
              <span className="brand-mark">Ω</span>
              <span className="brand-txt"><b>OMEGA</b><span>{bi('Football intelligence', 'Intelligence football')}</span></span>
            </Link>
            <p>{bi(
              'An independent, free football intelligence project. Real data, transparent models, and a public record of every prediction — including the misses.',
              'Un projet indépendant et gratuit d’intelligence football. Données réelles, modèles transparents et registre public de chaque prédiction — y compris les erreurs.'
            )}</p>
          </div>
          <div className="footer-col">
            <h4>{bi('Explore', 'Explorer')}</h4>
            {NAV.map((n) => <Link key={n.to} to={n.to}>{bi(n.en, n.fr)}</Link>)}
          </div>
          <div className="footer-col">
            <h4>{bi('Evidence', 'Preuves')}</h4>
            <Link to="/methodology">{bi('Sources & data flow', 'Sources et flux de données')}</Link>
            <Link to="/methodology">{bi('Model documentation', 'Documentation des modèles')}</Link>
            <Link to="/intelligence">{bi('Walk-forward backtest', 'Backtest glissant')}</Link>
            <Link to="/methodology">{bi('Limits & honesty', 'Limites et honnêteté')}</Link>
          </div>
          <div className="footer-col">
            <h4>{bi('Project', 'Projet')}</h4>
            <a href="https://github.com/abdouroblehdirir-cpu/omega" target="_blank" rel="noreferrer">GitHub · abdouroblehdirir-cpu/omega ↗</a>
            {data && <a href={`https://github.com/abdouroblehdirir-cpu/omega/actions`} target="_blank" rel="noreferrer">{bi('Continuous refresh workflow (every 30 min)', 'Workflow de mise à jour continu (toutes les 30 min)')} ↗</a>}
            <p className="footer-note">{bi(
              '18+. No betting links, no ads, no accounts. Probabilities are estimates, not certainties. If gambling stops being a game, seek help.',
              '18+. Aucun lien de paris, aucune publicité, aucun compte. Les probabilités sont des estimations, pas des certitudes. Si le jeu cesse d’être un jeu, demandez de l’aide.'
            )}</p>
          </div>
        </div>
      </div>
      <div className="footer-mega" aria-hidden="true">OMEGA</div>
      <div className="wrap footer-bottom">
        <span>© {year} OMEGA · {bi('Football Intelligence', 'Intelligence football')}</span>
        <span>{data ? <>Ω {bi('Updated', 'Mis à jour')} {data.meta.generated_at.slice(11, 16)} UTC · {(data.meta.data_sha256 || '').slice(0, 12)}</> : 'Ω'}</span>
        <span>{bi('Built in the open · Free forever', 'Construit ouvertement · Gratuit pour toujours')}</span>
      </div>
    </footer>
  )
}

/* ---------------- page scroll reset ---------------- */
export function ScrollToTop() {
  const loc = useLocation()
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'instant' as ScrollBehavior })
  }, [loc.pathname])
  return null
}

/* ---------------- hooks ---------------- */
export function useHotSpot() {
  return useCallback((e: React.PointerEvent<HTMLElement>) => {
    const el = e.currentTarget
    const r = el.getBoundingClientRect()
    el.style.setProperty('--tx', `${((e.clientX - r.left) / r.width) * 100}%`)
    el.style.setProperty('--ty', `${((e.clientY - r.top) / r.height) * 100}%`)
  }, [])
}
