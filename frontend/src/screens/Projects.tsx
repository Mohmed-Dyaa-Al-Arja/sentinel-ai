import React, { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, ApiError, type Finding, type Project, type Scan } from '../lib/api'
import { useLang } from '../lib/i18n'
import { timeAgo } from '../lib/format'
import { Button, Card, cx, Empty, ErrorNote, Field, Icon, inputCls, PageHead, Spinner } from '../components/ui'
import DeleteButton from '../components/DeleteButton'

export default function Projects() {
  const { t, lang } = useLang()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [projects, setProjects] = useState<Project[]>([])
  const [scans, setScans] = useState<Scan[]>([])
  const [findings, setFindings] = useState<Finding[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [creating, setCreating] = useState(params.get('new') === '1')

  async function load() {
    setLoading(true)
    setError('')
    try {
      const [p, s, f] = await Promise.all([api.projects.list(), api.scans.list({ limit: 100 }), api.findings.list({ page_size: 100 })])
      setProjects(p)
      setScans(s)
      setFindings(f.items)
    } catch {
      setError(t('common.error'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const stats = useMemo(() => {
    const m = new Map<string, { scans: number; findings: number }>()
    for (const p of projects) m.set(p.id, { scans: 0, findings: 0 })
    for (const s of scans) {
      const cur = m.get(s.project_id)
      if (cur) cur.scans += 1
    }
    for (const f of findings) {
      const cur = m.get(f.project_id)
      if (cur && f.status !== 'fixed') cur.findings += 1
    }
    return m
  }, [projects, scans, findings])

  return (
    <div className="fade-in">
      <PageHead
        title={t('project.allProjects')}
        subtitle={`${projects.length} ${t('nav.projects').toLowerCase()}`}
        actions={
          <Button
            data-tour="upload"
            variant="primary"
            icon={<Icon.plus size={16} />}
            onClick={() => {
              setCreating(true)
              setParams({ new: '1' })
            }}
          >
            {t('project.create')}
          </Button>
        }
      />

      {error && <div className="mb-4"><ErrorNote text={error} onRetry={load} retryLabel={t('common.retry')} /></div>}

      {creating && (
        <NewProject
          onCancel={() => {
            setCreating(false)
            setParams({})
          }}
          onCreated={(id) => navigate(`/projects/${id}`)}
        />
      )}

      {loading ? (
        <div className="grid h-40 place-items-center">
          <Spinner />
        </div>
      ) : projects.length === 0 ? (
        <Card>
          <Empty
            text={t('project.noProjects')}
            action={
              <Button variant="primary" size="sm" onClick={() => setCreating(true)}>
                {t('project.create')}
              </Button>
            }
          />
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {projects.map((p) => {
            const st = stats.get(p.id) || { scans: 0, findings: 0 }
            return (
              <Card key={p.id} className="p-5 transition-colors hover:border-acc/30">
                <div className="flex items-start justify-between gap-3">
                  <Link to={`/projects/${p.id}`} className="min-w-0">
                    <p className="truncate text-[15px] font-semibold text-slate-100 hover:text-acc">{p.name}</p>
                    <p className="mt-0.5 truncate text-[11.5px] text-mute">
                      {p.sources[0]?.source_ref || p.description || '—'}
                    </p>
                  </Link>
                  <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg border border-line bg-ink-850 text-acc">
                    <Icon.folder size={17} />
                  </span>
                </div>
                <div className="mt-4 grid grid-cols-2 gap-2 text-[12px]">
                  <div className="rounded-lg border border-line-soft bg-ink-950/40 px-3 py-2">
                    <p className="text-[10.5px] text-mute-dim">{t('nav.scans')}</p>
                    <p className="text-[15px] font-semibold text-slate-100">{st.scans}</p>
                  </div>
                  <div className="rounded-lg border border-line-soft bg-ink-950/40 px-3 py-2">
                    <p className="text-[10.5px] text-mute-dim">{t('dash.openFindings')}</p>
                    <p className="text-[15px] font-semibold text-slate-100">{st.findings}</p>
                  </div>
                </div>
                <div className="mt-4 flex items-center justify-between">
                  <span className="text-[11px] text-mute-dim">
                    {t('project.created')} {timeAgo(p.created_at, lang)}
                  </span>
                  <div className="flex gap-2">
                    <DeleteButton onDelete={() => api.projects.delete(p.id).then(load)} />
                    <Button size="sm" variant="outline" onClick={() => navigate(`/projects/${p.id}`)}>
                      {t('project.scanNow')}
                    </Button>
                  </div>
                </div>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}

function NewProject({ onCancel, onCreated }: { onCancel: () => void; onCreated: (id: string) => void }) {
  const { t } = useLang()
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [dragging, setDragging] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const input = useRef<HTMLInputElement>(null)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!name.trim()) return setError(t('project.nameRequired'))
    if (!file) return setError(t('project.chooseFile'))
    setBusy(true)
    setError('')
    try {
      const form = new FormData()
      form.set('name', name.trim())
      if (description.trim()) form.set('description', description.trim())
      form.set('file', file)
      const r = await api.projects.upload(form)
      onCreated(r.project_id)
    } catch (err) {
      // show what the server actually said instead of a generic failure
      if (err instanceof ApiError) setError(err.status === 413 ? `${t('project.tooLarge')} ${err.message}` : err.message)
      else setError(t('project.uploadFailed'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="mb-4 p-5">
      <div className="mb-4 flex items-start justify-between">
        <div>
          <h2 className="text-[15px] font-semibold text-slate-100">{t('project.createTitle')}</h2>
          <p className="text-[12px] text-mute">{t('project.createSubtitle')}</p>
        </div>
        <Button size="sm" variant="ghost" onClick={onCancel} icon={<Icon.x size={14} />} />
      </div>
      <form onSubmit={submit} className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-3">
          <Field label={t('project.name')}>
            <input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} placeholder="Sentinel Backend" />
          </Field>
          <Field label={t('project.description')}>
            <input
              className={inputCls}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Node API for the dashboard"
            />
          </Field>
        </div>
        <div>
          <p className="mb-1.5 text-xs font-medium text-mute">{t('project.chooseZip')}</p>
          <div
            onDragOver={(e) => {
              e.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault()
              setDragging(false)
              const f = e.dataTransfer.files?.[0]
              if (f) setFile(f)
            }}
            onClick={() => input.current?.click()}
            className={cx(
              'flex h-[124px] cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed text-center transition-colors',
              dragging ? 'border-acc bg-acc/[0.06]' : 'border-line bg-ink-950/40 hover:border-acc/40',
            )}
          >
            <span className="grid h-9 w-9 place-items-center rounded-full border border-line bg-ink-850 text-acc">
              <Icon.upload size={16} />
            </span>
            <p className="mt-2 text-[12.5px] text-slate-200">{file ? file.name : t('project.dropHere')}</p>
            <p className="text-[10.5px] text-mute-dim">{t('project.zipHint')}</p>
          </div>
          <input
            ref={input}
            type="file"
            accept=".zip"
            className="hidden"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </div>
        <div className="lg:col-span-2 flex items-center justify-between">
          {error ? <p className="text-[12px] text-crit">{error}</p> : <span />}
          <div className="flex gap-2">
            <Button variant="ghost" onClick={onCancel} type="button">
              {t('common.cancel')}
            </Button>
            <Button variant="primary" type="submit" loading={busy} icon={<Icon.check size={15} />}>
              {busy ? t('project.uploading') : t('project.createBtn')}
            </Button>
          </div>
        </div>
      </form>
    </Card>
  )
}
