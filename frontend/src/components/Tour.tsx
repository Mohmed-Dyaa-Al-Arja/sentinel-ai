import React, { useEffect, useLayoutEffect, useState } from 'react'
import { TOURS } from '../lib/tour'
import { useLang } from '../lib/i18n'
import { Button, Icon, cx } from './ui'

const SEEN_KEY = 'sentinel.tour.seen'

export function tourKeyFor(pathname: string): string {
  if (/^\/scans\/[^/]+$/.test(pathname)) return 'scan'
  return pathname.split('/')[1] || 'dashboard'
}

export function hasSeenTour(route: string): boolean {
  try {
    return (JSON.parse(localStorage.getItem(SEEN_KEY) || '[]') as string[]).includes(route)
  } catch {
    return false
  }
}

export function markTourSeen(route: string) {
  try {
    const seen = new Set<string>(JSON.parse(localStorage.getItem(SEEN_KEY) || '[]') as string[])
    seen.add(route)
    localStorage.setItem(SEEN_KEY, JSON.stringify([...seen]))
  } catch {
    /* storage disabled */
  }
}

type Rect = { top: number; left: number; width: number; height: number }

function measure(selector: string): Rect | null {
  const el = document.querySelector(selector) as HTMLElement | null
  if (!el) return null
  el.scrollIntoView({ block: 'center', behavior: 'instant' as ScrollBehavior })
  const r = el.getBoundingClientRect()
  return { top: r.top, left: r.left, width: r.width, height: r.height }
}

export default function Tour({ route, onClose }: { route: string; onClose: () => void }) {
  const { lang, t } = useLang()
  const steps = TOURS[route] ?? []
  const [i, setI] = useState(0)
  const [rect, setRect] = useState<Rect | null>(null)

  useLayoutEffect(() => {
    if (!steps.length) return
    const selector = steps[Math.min(i, steps.length - 1)].selector
    setRect(measure(selector) ?? measure('main'))
  }, [i, route, steps.length])

  useEffect(() => {
    const onResize = () => setRect(measure(steps[Math.min(i, steps.length - 1)]?.selector ?? 'main'))
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [i, steps])

  if (!steps.length) return null
  const step = steps[Math.min(i, steps.length - 1)]
  const last = i >= steps.length - 1
  const finish = () => {
    markTourSeen(route)
    onClose()
  }
  const box = rect ?? { top: 120, left: 80, width: 600, height: 200 }
  const below = box.top + box.height + 210 < window.innerHeight
  const top = below ? box.top + box.height + 14 : Math.max(16, box.top - 210)
  const left = Math.min(Math.max(16, box.left), Math.max(16, window.innerWidth - 420))

  return (
    <div className="pointer-events-none fixed inset-0 z-[70]">
      <div
        className="pointer-events-none fixed rounded-xl ring-2 ring-acc transition-all duration-200"
        style={{ top: box.top - 4, left: box.left - 4, width: box.width + 8, height: box.height + 8,
                 boxShadow: '0 0 0 9999px rgba(4,8,12,.74)' }}
      />
      <div className="pointer-events-auto fixed w-[400px] rounded-xl border border-acc/30 bg-ink-900 p-4 shadow-2xl"
           style={{ top, left }} dir={lang === 'ar' ? 'rtl' : 'ltr'}>
        <div className="flex items-center justify-between">
          <span className="text-[10.5px] font-semibold uppercase tracking-wider text-acc">
            {t('tour.step')} {i + 1}/{steps.length}
          </span>
          <button onClick={finish} className="text-mute-dim hover:text-slate-200" aria-label={t('tour.skip')}>
            <Icon.x size={15} />
          </button>
        </div>
        <p className="mt-2 text-[14px] font-semibold text-white">{step.title[lang]}</p>
        <p className="mt-1 text-[12.5px] leading-relaxed text-mute">{step.body[lang]}</p>
        <div className="mt-4 flex items-center justify-between">
          <button onClick={finish} className="text-[11.5px] text-mute-dim hover:text-slate-200">
            {t('tour.skip')}
          </button>
          <div className="flex gap-2">
            {i > 0 && (
              <Button size="sm" variant="ghost" onClick={() => setI(i - 1)}>
                {t('tour.back')}
              </Button>
            )}
            <Button size="sm" variant="primary" onClick={() => (last ? finish() : setI(i + 1))}>
              {last ? t('tour.done') : t('tour.next')}
            </Button>
          </div>
        </div>
      </div>
    </div>
  )
}
