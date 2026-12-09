import React, { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, downloadBlob, type Project, type Scan } from '../lib/api'
import { useLang } from '../lib/i18n'
import { fmtDate } from '../lib/format'
import { Button, Card, Empty, ErrorNote, Icon, PageHead, Spinner } from '../components/ui'

export default function Reports() {
  const { t, lang } = useLang()
  const navigate = useNavigate()
  const [scans, setScans] = useState<Scan[]>([])
  const [projects, setProjects] = useState<Project[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  async function load() {
    setLoading(true)
    setError('')
    try {
      const [s, p] = await Promise.all([api.scans.list({ limit: 100 }), api.projects.list()])
      setScans(s.filter((x) => x.report_id))
      setProjects(p)
    } catch {
      setError(t('common.error'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const names = useMemo(() => new Map(projects.map((p) => [p.id, p.name])), [projects])

  return (
    <div className="fade-in">
      <PageHead title={t('nav.reports')} subtitle={`${scans.length} ${t('nav.reports').toLowerCase()}`} />
      {error && <div className="mb-4"><ErrorNote text={error} onRetry={load} retryLabel={t('common.retry')} /></div>}
      {loading ? (
        <div className="grid h-40 place-items-center">
          <Spinner />
        </div>
      ) : (
        <Card>
          {scans.length ? (
            <div className="divide-y divide-line-soft">
              {scans.map((s) => (
                <div key={s.id} className="flex flex-wrap items-center gap-3 px-5 py-3.5">
                  <span className="grid h-9 w-9 place-items-center rounded-lg border border-line bg-ink-850 text-acc">
                    <Icon.file size={16} />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[13px] font-medium text-slate-100">
                      {names.get(s.project_id) || '—'} · {t('findings.run')} #{s.id.slice(0, 8)}
                    </p>
                    <p className="text-[11px] text-mute-dim">
                      {fmtDate(s.completed_at || s.created_at, lang)} · {s.findings_count} {t('findings.title').toLowerCase()}
                    </p>
                  </div>
                  <Button size="sm" variant="outline" onClick={() => navigate(`/scans/${s.id}/report`)}>
                    {t('progress.viewReport')}
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    icon={<Icon.download size={14} />}
                    onClick={async () => {
                      if (!s.report_id) return
                      const blob = await api.reports.download(s.report_id, 'pdf', lang)
                      downloadBlob(blob, `sentinel-report-${s.id.slice(0, 8)}.pdf`)
                    }}
                  >
                    PDF
                  </Button>
                </div>
              ))}
            </div>
          ) : (
            <Empty text={t('report.notReady')} />
          )}
        </Card>
      )}
    </div>
  )
}
