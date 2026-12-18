import { useEffect, useRef } from 'react'

const GLYPHS = '01  Ω  ∑  ∆  π  λ  Σ  0 1 2 3 4 5 6 7 8 9  /  +  −  ×  ÷  =  #  %  &  @  A  B  C  D  E  F  G  H  I  J  K  L  M  N  O  P  Q  R  S  T  U  V  W  X  Y  Z'
const rand = (n: number) => Math.floor(Math.random() * n)

export default function AsciiField() {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const canvas = ref.current
    const ctx = canvas?.getContext('2d', { alpha: false })
    if (!canvas || !ctx) return
    let raf = 0
    let width = 0
    let height = 0
    let cols = 0
    let rows = 0
    let frame = 0
    let cells: { glyph: string; phase: number; speed: number; bright: number }[] = []
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5)
      width = window.innerWidth
      height = window.innerHeight
      canvas.width = Math.floor(width * dpr)
      canvas.height = Math.floor(height * dpr)
      canvas.style.width = width + 'px'
      canvas.style.height = height + 'px'
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      cols = Math.ceil(width / 13)
      rows = Math.ceil(height / 18)
      cells = Array.from({ length: cols * rows }, () => ({
        glyph: GLYPHS[rand(GLYPHS.length)], phase: Math.random() * Math.PI * 2,
        speed: 0.004 + Math.random() * 0.018, bright: 0.08 + Math.random() * 0.44
      }))
    }
    const draw = () => {
      frame++
      ctx.fillStyle = '#030303'
      ctx.fillRect(0, 0, width, height)
      ctx.font = '10px ui-monospace, SFMono-Regular, Menlo, monospace'
      ctx.textBaseline = 'top'
      for (let y = 0; y < rows; y++) {
        for (let x = 0; x < cols; x++) {
          const c = cells[y * cols + x]
          if (!c) continue
          const wave = (Math.sin(frame * c.speed + c.phase + x * 0.055 - y * 0.09) + 1) / 2
          if (!reduced && frame % (7 + (x % 5)) === 0 && Math.random() < 0.018) c.glyph = GLYPHS[rand(GLYPHS.length)]
          const alpha = Math.min(0.34, c.bright * (0.28 + wave * 0.9))
          ctx.fillStyle = `rgba(238,238,238,${alpha})`
          ctx.fillText(c.glyph, x * 13, y * 18)
        }
      }
      if (!reduced) raf = requestAnimationFrame(draw)
    }
    resize()
    draw()
    window.addEventListener('resize', resize, { passive: true })
    return () => { cancelAnimationFrame(raf); window.removeEventListener('resize', resize) }
  }, [])
  return <canvas ref={ref} className="ascii-field" aria-hidden="true" />
}
