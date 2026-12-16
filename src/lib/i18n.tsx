import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'

export type Lang = 'en' | 'fr'

interface Ctx {
  lang: Lang
  setLang: (l: Lang) => void
  bi: (en: string, fr: string) => string
}

const LangContext = createContext<Ctx>({ lang: 'en', setLang: () => {}, bi: (en) => en })

function initialLang(): Lang {
  try {
    const saved = localStorage.getItem('omega.lang')
    if (saved === 'en' || saved === 'fr') return saved
    if (typeof navigator !== 'undefined' && navigator.language.toLowerCase().startsWith('fr')) return 'fr'
  } catch { /* ignore */ }
  return 'en'
}

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(initialLang)
  useEffect(() => {
    document.documentElement.lang = lang
    try { localStorage.setItem('omega.lang', lang) } catch { /* ignore */ }
  }, [lang])
  const value = useMemo<Ctx>(() => ({
    lang,
    setLang: setLangState,
    bi: (en, fr) => (lang === 'en' ? en : fr),
  }), [lang])
  return <LangContext.Provider value={value}>{children}</LangContext.Provider>
}

export function useT() {
  return useContext(LangContext)
}

export function fmtPct(p: number, digits = 0) {
  return `${(p * 100).toFixed(digits)}%`
}

export function fmtNum(n: number, digits = 2) {
  return Number(n).toFixed(digits)
}

export function fmtDate(iso: string, lang: Lang, opts: Intl.DateTimeFormatOptions = { weekday: 'short', day: 'numeric', month: 'short' }) {
  const d = new Date(iso + 'T12:00:00Z')
  return new Intl.DateTimeFormat(lang === 'fr' ? 'fr-FR' : 'en-GB', { ...opts, timeZone: 'UTC' }).format(d)
}

export function fmtDateTime(iso: string, lang: Lang) {
  const d = new Date(iso)
  return new Intl.DateTimeFormat(lang === 'fr' ? 'fr-FR' : 'en-GB', {
    day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'UTC',
  }).format(d) + ' UTC'
}
