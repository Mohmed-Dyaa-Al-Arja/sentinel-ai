import React, { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import { useLang } from '../lib/i18n'
import { cx, Icon, Spinner } from './ui'

type Msg = { role: 'user' | 'bot'; text: string; note?: string | null; source?: string }

export default function Assistant() {
  const { lang, t } = useLang()
  const [open, setOpen] = useState(false)
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(false)
  const [suggestions, setSuggestions] = useState<string[]>([])
  const bodyRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (!open || suggestions.length) return
    api.assistant
      .suggestions(lang)
      .then((r) => setSuggestions(r.questions))
      .catch(() => setSuggestions([]))
  }, [open, lang, suggestions.length])

  useEffect(() => {
    bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight })
  }, [msgs, busy])

  async function ask(question: string) {
    const text = question.trim()
    if (!text || busy) return
    setMsgs((m) => [...m, { role: 'user', text }])
    setQ('')
    setBusy(true)
    try {
      const r = await api.assistant.ask(text, lang)
      setMsgs((m) => [...m, { role: 'bot', text: r.answer, note: r.note, source: r.source }])
    } catch {
      setMsgs((m) => [...m, { role: 'bot', text: t('assistant.failed') }])
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <button
        data-tour="assistant"
        onClick={() => setOpen((v) => !v)}
        className="fixed bottom-5 end-5 z-[60] flex h-12 items-center gap-2 rounded-full bg-acc px-4 text-[13px] font-semibold text-[#04252a] shadow-[0_10px_30px_-8px_rgba(47,227,224,.7)] hover:bg-[#57ecea]"
        aria-label={t('assistant.open')}
      >
        <Icon.bug size={17} />
        <span className="hidden sm:inline">{t('assistant.open')}</span>
      </button>

      {open && (
        <div
          dir={lang === 'ar' ? 'rtl' : 'ltr'}
          className="fixed bottom-20 end-5 z-[60] flex h-[440px] w-[360px] flex-col overflow-hidden rounded-2xl border border-line bg-ink-900 shadow-2xl"
        >
          <div className="flex items-center justify-between border-b border-line-soft px-4 py-3">
            <div>
              <p className="text-[13px] font-semibold text-white">{t('assistant.title')}</p>
              <p className="text-[11px] text-mute-dim">{t('assistant.subtitle')}</p>
            </div>
            <button onClick={() => setOpen(false)} className="text-mute-dim hover:text-slate-200" aria-label={t('common.close')}>
              <Icon.x size={15} />
            </button>
          </div>

          <div ref={bodyRef} className="flex-1 space-y-3 overflow-y-auto px-4 py-3">
            {msgs.length === 0 && (
              <div className="space-y-2">
                <p className="text-[12px] text-mute">{t('assistant.intro')}</p>
                <div className="flex flex-wrap gap-1.5">
                  {suggestions.map((s) => (
                    <button
                      key={s}
                      onClick={() => ask(s)}
                      className="rounded-full border border-line px-2.5 py-1 text-[11.5px] text-slate-300 hover:border-acc/40 hover:text-white"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {msgs.map((m, i) => (
              <div key={i} className={cx('flex', m.role === 'user' ? 'justify-end' : 'justify-start')}>
                <div
                  className={cx(
                    'max-w-[85%] rounded-xl px-3 py-2 text-[12.5px] leading-relaxed',
                    m.role === 'user' ? 'bg-acc/15 text-slate-100' : 'border border-line bg-white/[0.03] text-slate-200',
                  )}
                >
                  {m.text}
                  {m.role === 'bot' && m.note && <p className="mt-1 text-[10.5px] text-mute-dim">{m.note}</p>}
                  {m.role === 'bot' && m.source && (
                    <p className="mt-1 text-[10px] uppercase tracking-wider text-mute-dim">
                      {m.source === 'llm' ? t('assistant.fromModel') : t('assistant.builtIn')}
                    </p>
                  )}
                </div>
              </div>
            ))}
            {busy && (
              <div className="flex items-center gap-2 text-[11.5px] text-mute-dim">
                <Spinner className="h-3 w-3" /> {t('assistant.thinking')}
              </div>
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault()
              ask(q)
            }}
            className="flex items-center gap-2 border-t border-line-soft px-3 py-2.5"
          >
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder={t('assistant.placeholder')}
              className="h-9 flex-1 rounded-lg border border-line bg-white/[0.03] px-3 text-[12.5px] text-slate-200 outline-none focus:border-acc/50"
            />
            <button
              type="submit"
              disabled={busy || !q.trim()}
              className="grid h-9 w-9 place-items-center rounded-lg bg-acc text-[#04252a] disabled:opacity-40"
              aria-label={t('assistant.send')}
            >
              <Icon.chevronR size={16} />
            </button>
          </form>
        </div>
      )}
    </>
  )
}
