import React, { useEffect, useMemo, useState } from 'react'
import { api, type AssistantConversation, type AssistantMessage, type Scan } from '../lib/api'
import { useLang } from '../lib/i18n'

type Conversation = AssistantConversation
type Message = AssistantMessage

export default function SystemAssistant({ assistantType = 'system' }: { assistantType?: 'system' | 'security_analyst' }) {
  const { lang } = useLang()
  const ar = lang === 'ar'
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [active, setActive] = useState<string | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [scans, setScans] = useState<Scan[]>([])
  const [scanId, setScanId] = useState('')

  const activeConversation = useMemo(() => conversations.find((c) => c.id === active) ?? null, [conversations, active])

  async function refreshConversations(selectFirst = true) {
    const rows = await api.assistant.listConversations(assistantType)
    setConversations(rows)
    if (selectFirst && !active && rows.length) setActive(rows[0].id)
    return rows
  }

  useEffect(() => {
    let alive = true
    api.assistant.listConversations(assistantType)
      .then((rows) => { if (alive) { setConversations(rows); if (rows.length) setActive(rows[0].id) } })
      .catch(() => { if (alive) setError(ar ? 'تعذر تحميل المحادثات.' : 'Could not load conversations.') })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [assistantType, ar])

  useEffect(() => {
    if (assistantType !== 'security_analyst') return
    let alive = true
    api.scans.list({ limit: 100 }).then((rows) => { if (alive) setScans(rows) }).catch(() => undefined)
    return () => { alive = false }
  }, [assistantType])

  useEffect(() => {
    if (!active) { setMessages([]); return }
    let alive = true
    api.assistant.getMessages(active)
      .then((r) => { if (alive) setMessages(r.messages) })
      .catch(() => { if (alive) setError(ar ? 'تعذر تحميل الرسائل.' : 'Could not load messages.') })
    return () => { alive = false }
  }, [active])

  async function newConversation() {
    setError('')
    try {
      const row = await api.assistant.createConversation(assistantType)
      setConversations((old) => [row, ...old])
      setActive(row.id)
      setMessages([])
    } catch {
      setError(ar ? 'تعذر إنشاء محادثة جديدة.' : 'Could not create a conversation.')
    }
  }

  async function send(e: React.FormEvent) {
    e.preventDefault()
    const content = input.trim()
    if (!content || busy) return
    setBusy(true); setError(''); setInput('')
    let conversationId = active
    try {
      if (!conversationId) {
        const created = await api.assistant.createConversation(assistantType)
        conversationId = created.id
        setActive(created.id)
        setConversations((old) => [created, ...old])
      }
      const optimistic: Message = { id: `local-${Date.now()}`, role: 'user', content }
      setMessages((old) => [...old, optimistic])
      const placeholderId = `stream-${Date.now()}`
      setMessages((old) => [...old, { id: placeholderId, role: 'assistant', content: '', provider: null, model: null, created_at: new Date().toISOString() }])
      const reply = await api.assistant.sendMessage(conversationId, {
        content, lang, scan_id: assistantType === 'security_analyst' ? (scanId || null) : null,
      }, (delta) => setMessages((old) => old.map((m) => m.id === placeholderId ? { ...m, content: m.content + delta } : m)))
      setMessages((old) => [...old.filter((m) => m.id !== placeholderId && m.id !== optimistic.id), optimistic, reply])
      await refreshConversations(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : (ar ? 'فشل إرسال الرسالة.' : 'Message failed.'))
    } finally { setBusy(false) }
  }

  async function removeConversation(id: string) {
    try {
      await api.assistant.deleteConversation(id)
      const rows = conversations.filter((c) => c.id !== id)
      setConversations(rows)
      if (active === id) { setActive(rows[0]?.id ?? null); setMessages([]) }
    } catch { setError(ar ? 'تعذر حذف المحادثة.' : 'Could not delete conversation.') }
  }

  return (
    <div dir={ar ? 'rtl' : 'ltr'} className="mx-auto flex h-[calc(100vh-8rem)] max-w-7xl flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[.18em] text-acc">SENTINEL AI / PHASE 4</p>
          <h1 className="mt-1 text-2xl font-bold text-white">{assistantType === 'system' ? (ar ? 'مساعد النظام' : 'System Assistant') : (ar ? 'محلل الأمان' : 'Security Analyst')}</h1>
          <p className="mt-1 text-sm text-mute">{assistantType === 'system' ? (ar ? 'مساعد لشرح Sentinel AI وطرق استخدامه.' : 'Your guide to Sentinel AI and how to use it.') : (ar ? 'حلّل نتائج الفحص وافهم المخاطر وخطوات الإصلاح.' : 'Review scan findings, understand risk, and plan remediation.')}</p>
        </div>
        <button onClick={newConversation} className="rounded-lg bg-acc px-4 py-2 text-sm font-semibold text-[#04252a] hover:brightness-110">{ar ? '+ محادثة جديدة' : '+ New conversation'}</button>
      </div>

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 lg:grid-cols-[280px_minmax(0,1fr)]">
        <aside className="flex min-h-0 flex-col overflow-hidden rounded-xl border border-line bg-ink-900">
          <div className="border-b border-line-soft px-4 py-3 text-sm font-semibold text-slate-200">{ar ? 'المحادثات' : 'Conversations'}</div>
          <div className="flex-1 space-y-1 overflow-y-auto p-2">
            {loading && <p className="p-3 text-xs text-mute">{ar ? 'جارٍ التحميل…' : 'Loading…'}</p>}
            {!loading && conversations.length === 0 && <p className="p-3 text-xs text-mute">{ar ? 'لا توجد محادثات بعد.' : 'No conversations yet.'}</p>}
            {conversations.map((c) => (
              <div key={c.id} className={`group flex items-center gap-2 rounded-lg ${active === c.id ? 'bg-acc/10 ring-1 ring-acc/25' : 'hover:bg-white/[.04]'}`}>
                <button onClick={() => setActive(c.id)} className="min-w-0 flex-1 px-3 py-2.5 text-start">
                  <span className="block truncate text-sm text-slate-200">{c.title || (ar ? 'محادثة جديدة' : 'New conversation')}</span>
                  <span className="mt-1 block text-[10px] text-mute-dim">{new Date(c.updated_at).toLocaleString(ar ? 'ar-EG' : 'en-US')}</span>
                </button>
                <button title={ar ? 'حذف المحادثة' : 'Delete conversation'} onClick={() => removeConversation(c.id)} className="px-3 py-2 text-xs text-mute-dim hover:text-red-400">×</button>
              </div>
            ))}
          </div>
        </aside>

        <section className="flex min-h-0 flex-col overflow-hidden rounded-xl border border-line bg-ink-900">
          <div className="flex items-center justify-between border-b border-line-soft px-4 py-3">
            <div><p className="text-sm font-semibold text-white">{activeConversation?.title || (ar ? 'محادثة جديدة' : 'New conversation')}</p><p className="text-[11px] text-mute-dim">{assistantType === 'system' ? 'System Assistant · Product guidance' : 'Security Analyst · Scan analysis'}</p></div>
            <span className="rounded-full border border-acc/30 bg-acc/10 px-2.5 py-1 text-[10px] font-semibold text-acc">{assistantType === 'system' ? (ar ? 'مساعد النظام' : 'SYSTEM') : (ar ? 'محلل الأمان' : 'SECURITY')}</span>
          </div>
          <div className="flex-1 space-y-4 overflow-y-auto p-4">
            {messages.length === 0 && <div className="mx-auto mt-10 max-w-lg text-center"><div className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-acc/10 text-xl text-acc">✦</div><h2 className="mt-4 text-lg font-semibold text-white">{assistantType === 'system' ? (ar ? 'أهلاً بك في مساعد Sentinel AI' : 'Welcome to Sentinel AI Assistant') : (ar ? 'أهلاً بك في محلل الأمان' : 'Welcome to Security Analyst')}</h2><p className="mt-2 text-sm leading-6 text-mute">{assistantType === 'system' ? (ar ? 'اسأل عن المشاريع، الفحوص، النتائج، التقارير، الإعدادات أو طريقة استخدام النظام.' : 'Ask about projects, scans, findings, reports, settings, or how to use the platform.') : (ar ? 'اختر فحصًا أولًا، ثم اسأل عن النتائج والأدلة ومستويات الخطورة والإصلاح.' : 'Select a scan, then ask about findings, evidence, severity, and remediation.')}</p><div className="mt-5 flex flex-wrap justify-center gap-2">{(ar ? ['كيف أبدأ فحصًا؟','كيف أرفع مشروعًا؟','كيف أصدّر تقريرًا؟'] : ['How do I start a scan?','How do I upload a project?','How do I export a report?']).map((q) => <button key={q} onClick={() => setInput(q)} className="rounded-full border border-line px-3 py-2 text-xs text-slate-300 hover:border-acc/50">{q}</button>)}</div></div>}
            {messages.map((m) => <div key={m.id} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}><div className={`max-w-[85%] whitespace-pre-wrap rounded-xl px-4 py-3 text-sm leading-6 ${m.role === 'user' ? 'bg-acc/15 text-slate-100' : 'border border-line bg-white/[.03] text-slate-200'}`}>{m.content}{m.role === 'assistant' && m.provider && <div className="mt-2 text-[10px] text-mute-dim">{m.provider}{m.model ? ` · ${m.model}` : ''}</div>}</div></div>)}
            {busy && <p className="text-xs text-mute">{ar ? 'المساعد يفكر…' : 'Assistant is thinking…'}</p>}
          </div>
          {error && <p className="border-t border-red-500/20 bg-red-500/5 px-4 py-2 text-xs text-red-300">{error}</p>}
          {assistantType === 'security_analyst' && <div className="border-b border-line-soft px-3 py-2"><label className="mb-1 block text-[11px] text-mute">{ar ? 'الفحص المراد تحليله' : 'Scan to analyze'}</label><select value={scanId} onChange={(e) => setScanId(e.target.value)} className="w-full rounded-lg border border-line bg-ink-950 px-3 py-2 text-sm text-slate-200"><option value="">{ar ? 'اختر فحصًا' : 'Select a scan'}</option>{scans.map((scan) => <option key={scan.id} value={scan.id}>{scan.id.slice(0, 8)} · {scan.status} · {scan.findings_count} findings</option>)}</select></div>}
          <form onSubmit={send} className="flex items-end gap-2 border-t border-line-soft p-3"><textarea value={input} onChange={(e) => setInput(e.target.value)} rows={2} placeholder={ar ? 'اكتب سؤالك عن Sentinel AI…' : 'Ask about Sentinel AI…'} className="min-h-11 flex-1 resize-y rounded-lg border border-line bg-white/[.03] px-3 py-2 text-sm text-slate-100 outline-none focus:border-acc/50"/><button disabled={busy || !input.trim()} className="rounded-lg bg-acc px-5 py-3 text-sm font-semibold text-[#04252a] disabled:opacity-40">{ar ? 'إرسال' : 'Send'}</button></form>
        </section>
      </div>
    </div>
  )
}
