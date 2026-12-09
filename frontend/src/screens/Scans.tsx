import React, { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, type Project, type Scan } from '../lib/api'
import { useLang } from '../lib/i18n'
import { timeAgo } from '../lib/format'
import { Card, cx, Empty, ErrorNote, Icon, PageHead, ScanPill, Spinner } from '../components/ui'

const FILTERS = ['all', 'completed', 'running', 'failed', 'cancelled'] as const

export default function Scans() {
  const { t, lang } = useLang()
  const navigate = useNavigate()
  const [scans, setScans] = useState<Scan[]>([])
  const [projects, setProjects] = useState<Project[]>([])
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [deleting, setDeleting] = useState<string | null>(null)

  async function load() {
    setLoading(true)
    setError('')
    try {
      const [s, p] = await Promise.all([api.scans.list({ limit: 100 }), api.projects.list()])
      setScans(s)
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

  async function removeScan(scan: Scan) {
    const confirmed = window.confirm(lang === 'ar'
      ? 'هل أنت متأكد من حذف سجل الفحص ونتائجه والتقرير المرتبط به؟ لا يمكن التراجع عن هذا الإجراء.'
      : 'Delete this scan, its findings, and its generated report? This cannot be undone.')
    if (!confirmed) return
    setDeleting(scan.id)
    setError('')
    try {
      await api.scans.delete(scan.id)
      setScans((current) => current.filter((item) => item.id !== scan.id))
    } catch (err) {
      setError(err instanceof Error ? err.message : t('common.error'))
    } finally {
      setDeleting(null)
    }
  }
  const rows = filter === 'all' ? scans : scans.filter((s) => s.status === filter)

  return (
    <div className="fade-in">
      <PageHead
        title={t('nav.scans')}
        subtitle={`${scans.length} ${t('nav.scans').toLowerCase()}`}
        actions={
          <div className="flex gap-1 rounded-lg border border-line p-0.5">
            {FILTERS.map((f) => (
              <button
                key={f}
                onClick={() => setFilter(f)}
                className={cx(
                  'rounded-md px-3 py-1.5 text-[11.5px] font-medium',
                  filter === f ? 'bg-acc/15 text-acc' : 'text-mute hover:text-slate-200',
                )}
              >
                {f === 'all' ? t('findings.all') : t(`scan.${f}`)}
              </button>
            ))}
          </div>
        }
      />

      {error && <div className="mb-4"><ErrorNote text={error} onRetry={load} retryLabel={t('common.retry')} /></div>}

      {loading ? (
        <div className="grid h-40 place-items-center">
          <Spinner />
        </div>
      ) : (
        <Card>
          {rows.length ? (
            <div className="overflow-x-auto">
              <table className="w-full text-[12.5px]">
                <thead>
                  <tr className="text-[10.5px] uppercase tracking-wider text-mute-dim">
                    <th className="px-5 py-3 text-start font-medium">{t('findings.run')}</th>
                    <th className="px-3 py-3 text-start font-medium">{t('nav.projects')}</th>
                    <th className="hidden px-3 py-3 text-start font-medium md:table-cell">{t('report.tools')}</th>
                    <th className="px-3 py-3 text-start font-medium">{t('findings.title')}</th>
                    <th className="px-3 py-3 text-start font-medium">{t('findings.status')}</th>
                    <th className="px-5 py-3 text-end font-medium">{t('report.started')}</th>
                    <th className="w-12 px-3 py-3 text-end font-medium">{lang === 'ar' ? 'حذف' : 'Delete'}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((s) => (
                    <tr
                      key={s.id}
                      onClick={() => navigate(s.status === 'completed' ? `/scans/${s.id}/findings` : `/scans/${s.id}`)}
                      className="cursor-pointer border-t border-line-soft hover:bg-white/[0.03]"
                    >
                      <td className="px-5 py-3 font-mono text-[11.5px] text-mute">#{s.id.slice(0, 8)}</td>
                      <td className="px-3 py-3 text-slate-200">{names.get(s.project_id) || '—'}</td>
                      <td className="hidden px-3 py-3 text-mute md:table-cell">
                        {s.selected_tools.length || s.tool_executions.length} tools
                      </td>
                      <td className="px-3 py-3 font-semibold text-slate-200">{s.findings_count || '—'}</td>
                      <td className="px-3 py-3">
                        {s.status === 'running' ? (
                          <span className="inline-flex items-center gap-1.5 text-[11px] text-acc">
                            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-acc" />
                            {s.progress}%
                          </span>
                        ) : (
                          <ScanPill status={s.status} label={t(`scan.${s.status}`)} />
                        )}
                      </td>
                      <td className="px-5 py-3 text-end text-mute">{timeAgo(s.created_at, lang)}</td>
                      <td className="px-3 py-2 text-end" onClick={(event) => event.stopPropagation()}>
                        <button
                          type="button"
                          disabled={deleting === s.id || ['queued', 'running', 'cancelling'].includes(s.status)}
                          onClick={() => void removeScan(s)}
                          title={lang === 'ar' ? 'حذف سجل الفحص' : 'Delete scan history'}
                          aria-label={lang === 'ar' ? 'حذف سجل الفحص' : 'Delete scan history'}
                          className="rounded-md p-2 text-mute-dim transition hover:bg-red-500/10 hover:text-red-400 disabled:cursor-not-allowed disabled:opacity-30"
                        >
                          {deleting === s.id ? <Spinner /> : <Icon.trash size={15} />}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty text={t('project.noScans')} />
          )}
        </Card>
      )}
    </div>
  )
}
