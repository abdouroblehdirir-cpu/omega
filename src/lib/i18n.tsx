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
    day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'Africa/Nairobi',
  }).format(d) + ' EAT'
}

const EAT_SOURCE_ZONES: Record<string, string> = {
  England: 'Europe/London', Scotland: 'Europe/London', Wales: 'Europe/London',
  'United Kingdom': 'Europe/London', Ireland: 'Europe/Dublin',
  Spain: 'Europe/Madrid', France: 'Europe/Paris', Germany: 'Europe/Berlin',
  Italy: 'Europe/Rome', Netherlands: 'Europe/Amsterdam', Belgium: 'Europe/Brussels',
  Portugal: 'Europe/Lisbon', Austria: 'Europe/Vienna', Denmark: 'Europe/Copenhagen',
  Norway: 'Europe/Oslo', Sweden: 'Europe/Stockholm', Switzerland: 'Europe/Zurich',
  Greece: 'Europe/Athens', Turkey: 'Europe/Istanbul', Poland: 'Europe/Warsaw',
  'Czech Republic': 'Europe/Prague', Czechia: 'Europe/Prague', Croatia: 'Europe/Zagreb',
  Serbia: 'Europe/Belgrade', Romania: 'Europe/Bucharest', Japan: 'Asia/Tokyo',
  'South Korea': 'Asia/Seoul', 'South Africa': 'Africa/Johannesburg',
  India: 'Asia/Kolkata', 'Saudi Arabia': 'Asia/Riyadh', Qatar: 'Asia/Qatar',
  'United Arab Emirates': 'Asia/Dubai'
}

export function fmtKickoffEAT(date: string, time: string, sourceTz: string, country: string, lang: Lang = 'en') {
  const match = /^(\d{1,2}):(\d{2})/.exec(time || '')
  if (!match) return 'TBC · EAT'
  const hour = Number(match[1]), minute = Number(match[2])
  const [year, month, day] = date.split('-').map(Number)
  if (![year, month, day, hour, minute].every(Number.isFinite) || hour > 23 || minute > 59) return 'TBC · EAT'
  let instant: Date
  if (sourceTz === 'UTC') {
    instant = new Date(Date.UTC(year, month - 1, day, hour, minute))
  } else {
    const zone = EAT_SOURCE_ZONES[country]
    if (!zone) return `${time} · ${lang === 'fr' ? 'fuseau local non vérifié' : 'source timezone unverified'}`
    const wanted = Date.UTC(year, month - 1, day, hour, minute)
    let guess = wanted
    for (let i = 0; i < 3; i++) {
      const parts = new Intl.DateTimeFormat('en-GB', {
        timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit',
        hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
      }).formatToParts(new Date(guess))
      const part = (type: string) => Number(parts.find((p) => p.type === type)?.value || 0)
      const represented = Date.UTC(part('year'), part('month') - 1, part('day'), part('hour'), part('minute'))
      guess += wanted - represented
    }
    instant = new Date(guess)
  }
  const rendered = new Intl.DateTimeFormat(lang === 'fr' ? 'fr-FR' : 'en-GB', {
    timeZone: 'Africa/Nairobi', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
  }).format(instant)
  return `${rendered} EAT`
}
