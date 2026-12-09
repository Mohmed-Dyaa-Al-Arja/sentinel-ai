import React, { useEffect, useRef, useState } from 'react'
import { api, ApiError, type LlmKey, type LlmModel } from '../lib/api'
import { useLang } from '../lib/i18n'
import { Button, Card, CardHead, cx, Field, Icon, Input, Select } from './ui'

const PROVIDER_LABEL: Record<string, string> = {
  openai: 'OpenAI',
  anthropic: 'Anthropic',
  deepseek: 'DeepSeek',
  gemini: 'Google Gemini',
}

const CUSTOM = '__custom__'

/** Which provider a key belongs to, judging by its shape (sk- keys look alike across OpenAI and DeepSeek). */
function detectProvider(k: string): string | null {
  const v = k.trim()
  if (v.startsWith('sk-ant-')) return 'anthropic'
  if (v.startsWith('AIza') || v.startsWith('AQ.')) return 'gemini'
  return null
}

/**
 * The user's own LLM provider key. The backend stores it encrypted and only ever
 * returns a masked hint, so this card can never show the key back to the user.
 */
export default function LlmKeyCard({ compact = false }: { compact?: boolean }) {
  const { t } = useLang()
  const [state, setState] = useState<LlmKey | null>(null)
  const [editing, setEditing] = useState(false)
  const [provider, setProvider] = useState('openai')
  const [key, setKey] = useState('')
  const [model, setModel] = useState('') // '' = the recommended model
  const [custom, setCustom] = useState(false)
  const [catalog, setCatalog] = useState<Record<string, LlmModel[]>>({})
  const [live, setLive] = useState<LlmModel[] | null>(null)
  const [modelsBusy, setModelsBusy] = useState(false)
  const [modelsMsg, setModelsMsg] = useState<string | null>(null)
  const fetchSeq = useRef(0)
  const [busy, setBusy] = useState<'save' | 'test' | 'remove' | null>(null)
  const [note, setNote] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null)

  useEffect(() => {
    api.settings
      .getKey()
      .then((k) => {
        setState(k)
        if (k.provider) setProvider(k.provider)
        if (k.model && !k.model.includes('@')) setModel(k.model)
        setEditing(!k.configured)
      })
      .catch(() => setNote({ kind: 'err', text: t('common.error') }))
  }, [])

  useEffect(() => {
    api.settings
      .defaults()
      .then((d) => setCatalog(d.models || {}))
      .catch(() => undefined)
  }, [])

  // ask the provider which models this key can use, once the key looks complete
  useEffect(() => {
    const k = key.trim()
    if (k.length < 20) return
    const timer = setTimeout(async () => {
      const seq = ++fetchSeq.current
      setModelsBusy(true)
      try {
        const r = await api.settings.models({ provider, api_key: k })
        if (seq !== fetchSeq.current) return
        setLive(r.live ? r.models : null)
        setModelsMsg(r.live ? null : r.message)
        if (r.live && model && !custom && !r.models.some((m) => m.id === model)) setModel('')
      } catch {
        if (seq === fetchSeq.current) setModelsMsg(null)
      } finally {
        if (seq === fetchSeq.current) setModelsBusy(false)
      }
    }, 700)
    return () => clearTimeout(timer)
  }, [provider, key])

  function changeProvider(p: string) {
    fetchSeq.current++
    setProvider(p)
    setModel('')
    setCustom(false)
    setLive(null)
    setModelsMsg(null)
    setModelsBusy(false)
  }

  function onKeyChange(v: string) {
    setKey(v)
    const d = detectProvider(v)
    if (d && d !== provider && (state?.available_providers || [d]).includes(d)) {
      changeProvider(d)
      setNote({ kind: 'ok', text: t('llm.providerSwitched', { p: PROVIDER_LABEL[d] || d }) })
    }
  }

  const options: LlmModel[] = live ?? catalog[provider] ?? []
  const recommended = options.find((m) => m.tier === 'recommended') ?? options[0]
  const listed = options.some((m) => m.id === model)
  const selectValue = custom ? CUSTOM : model === '' || model === recommended?.id ? '' : listed ? model : CUSTOM
  const picked = options.find((m) => m.id === model) ?? (model === '' ? recommended : undefined)
  const tierText = (m: LlmModel) =>
    m.tier === 'fast' ? t('llm.modelFast') : m.tier === 'best' ? t('llm.modelBest') : ''

  // browsers sometimes drop the login email into this box; it is never a model name
  const cleanModel = () => (model.includes('@') ? '' : model.trim())

  async function save() {
    if (provider !== 'gemini' && !key.trim().startsWith('sk-')) {
      setNote({ kind: 'err', text: 'API key / model غير صحيح — Not a valid API key or model name' })
      return
    }
    if (key.trim().length < 8) {
      setNote({ kind: 'err', text: t('llm.needKey') })
      return
    }
    setBusy('save')
    setNote(null)
    try {
      const k = await api.settings.setKey({ provider, api_key: key.trim(), model: cleanModel() || null })
      setState(k)
      setKey('')
      setEditing(false)
      setNote({ kind: 'ok', text: t('llm.agentUses') })
    } catch (e) {
      setNote({ kind: 'err', text: e instanceof ApiError ? e.message : t('llm.saveFailed') })
    } finally {
      setBusy(null)
    }
  }

  async function test() {
    if (key.trim().length < 8) {
      setNote({ kind: 'err', text: t('llm.needKey') })
      return
    }
    setBusy('test')
    setNote(null)
    try {
      const r = await api.settings.testKey({ provider, api_key: key.trim(), model: cleanModel() || null })
      setNote({ kind: r.ok ? 'ok' : 'err', text: r.ok ? t('llm.testOk') : r.message || t('llm.testFail') })
    } catch (e) {
      setNote({ kind: 'err', text: e instanceof ApiError ? e.message : t('llm.testFail') })
    } finally {
      setBusy(null)
    }
  }

  async function remove() {
    setBusy('remove')
    setNote(null)
    try {
      const k = await api.settings.deleteKey()
      setState(k)
      setEditing(true)
      setKey('')
      setNote({ kind: 'ok', text: t('llm.removed') })
    } finally {
      setBusy(null)
    }
  }

  const configured = !!state?.configured

  return (
    <Card className={compact ? '' : 'h-full'}>
      <CardHead
        title={t('llm.title')}
        right={
          configured ? (
            <span className="inline-flex items-center gap-1.5 rounded-md border border-ok/30 bg-ok/10 px-2 py-1 text-[11px] font-medium text-ok">
              <span className="h-1.5 w-1.5 rounded-full bg-ok" />
              {t('llm.configuredAs')}
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 rounded-md border border-line px-2 py-1 text-[11px] text-mute">
              {t('status.notConfigured')}
            </span>
          )
        }
      />
      <div className="px-5 pb-5">
        <p className="mb-4 text-xs leading-relaxed text-mute">{t('llm.subtitle')}</p>

        {configured && !editing ? (
          <div className="space-y-3">
            <div className="flex items-center justify-between rounded-lg border border-line bg-ink-950/50 px-3 py-2.5">
              <div className="min-w-0">
                <p className="text-[11px] text-mute-dim">{t('llm.provider')}</p>
                <p className="truncate text-sm font-semibold text-slate-100">
                  {PROVIDER_LABEL[state?.provider || ''] || state?.provider}
                  {state?.model ? <span className="ms-2 text-[11px] font-normal text-mute">{state.model}</span> : null}
                </p>
              </div>
              <code className="rounded-md bg-white/[0.06] px-2 py-1 font-mono text-[12px] text-acc">{state?.masked}</code>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button size="sm" variant="outline" onClick={() => setEditing(true)} icon={<Icon.key size={14} />}>
                {t('common.save') === 'Save' ? 'Replace key' : 'استبدال المفتاح'}
              </Button>
              <Button size="sm" variant="danger" onClick={remove} loading={busy === 'remove'}>
                {t('llm.remove')}
              </Button>
              {state?.updated_at && (
                <span className="text-[11px] text-mute-dim">
                  {t('llm.updated')} · {new Date(state.updated_at).toLocaleDateString()}
                </span>
              )}
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label={t('llm.provider')}>
                <Select value={provider} onChange={(e) => changeProvider(e.target.value)}>
                  {(state?.available_providers || ['openai', 'anthropic', 'deepseek', 'gemini']).map((p) => (
                    <option key={p} value={p} className="bg-ink-850">
                      {PROVIDER_LABEL[p] || p}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label={t('llm.model')}>
                <Select
                  value={selectValue}
                  onChange={(e) => {
                    const v = e.target.value
                    if (v === CUSTOM) {
                      setCustom(true)
                      setModel('')
                    } else {
                      setCustom(false)
                      setModel(v)
                    }
                  }}
                >
                  <option value="" className="bg-ink-850">
                    {t('llm.modelRecommended')}
                    {recommended ? ` · ${recommended.label}` : ''}
                  </option>
                  {options
                    .filter((m) => m.id !== recommended?.id)
                    .map((m) => (
                      <option key={m.id} value={m.id} className="bg-ink-850">
                        {m.label}
                        {tierText(m) ? ` · ${tierText(m)}` : ''}
                      </option>
                    ))}
                  <option value={CUSTOM} className="bg-ink-850">
                    {t('llm.modelCustom')}
                  </option>
                </Select>
              </Field>
            </div>
            {selectValue === CUSTOM && (
              <Input
                value={model}
                onChange={(e) => {
                  setCustom(true)
                  setModel(e.target.value)
                }}
                placeholder={t('llm.modelCustomHint')}
                name="llm-model-id"
                autoComplete="off"
                spellCheck={false}
                readOnly
                onFocus={(e) => e.currentTarget.removeAttribute('readonly')}
                className="font-mono text-[13px]"
              />
            )}
            <p className="text-[11px] leading-relaxed text-mute-dim">
              {modelsBusy
                ? t('llm.modelsLoading')
                : modelsMsg || (live ? t('llm.modelsLive') : t('llm.modelsBuiltin'))}
              {picked?.note ? ` · ${picked.note}` : ''}
              {' · '}
              {t('llm.modelAuto')}
            </p>
            <Field label={t('llm.apiKey')}>
              <div className="relative">
                <span className="pointer-events-none absolute inset-y-0 start-3 grid place-items-center text-mute-dim">
                  <Icon.lock size={15} />
                </span>
                <Input
                  type="text"
                  style={{ WebkitTextSecurity: 'disc' } as React.CSSProperties}
                  value={key}
                  onChange={(e) => onKeyChange(e.target.value)}
                  placeholder={t('llm.placeholder')}
                  autoComplete="off"
                  data-lpignore="true"
                  name="llm-api-key"
                  spellCheck={false}
                  className="ps-9 font-mono text-[13px]"
                />
              </div>
            </Field>
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="primary" size="sm" onClick={save} loading={busy === 'save'} icon={<Icon.check size={15} />}>
                {busy === 'save' ? t('llm.saving') : t('llm.save')}
              </Button>
              <Button variant="outline" size="sm" onClick={test} loading={busy === 'test'}>
                {busy === 'test' ? t('llm.testing') : t('llm.test')}
              </Button>
              {configured && (
                <Button variant="ghost" size="sm" onClick={() => setEditing(false)}>
                  {t('common.cancel')}
                </Button>
              )}
            </div>
            {!configured && <p className="text-[11px] text-mute-dim">{t('llm.notConfiguredBody')}</p>}
          </div>
        )}

        {note && (
          <p className={cx('mt-3 text-[11px]', note.kind === 'ok' ? 'text-ok' : 'text-crit')}>{note.text}</p>
        )}
        <p className="mt-3 flex items-start gap-1.5 border-t border-line-soft pt-3 text-[10.5px] leading-relaxed text-mute-dim">
          <Icon.lock size={12} className="mt-0.5 shrink-0" />
          {t('llm.securityNote')}
        </p>
      </div>
    </Card>
  )
}
