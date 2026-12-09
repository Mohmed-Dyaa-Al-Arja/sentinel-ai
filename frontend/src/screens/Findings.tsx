import React, { useEffect, useMemo, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, downloadBlob, type Finding } from '../lib/api'
import { useLang } from '../lib/i18n'
import { countsBySeverity, cvssScore, exportFindingsCsv, SEV_COLOR } from '../lib/format'
import {
  Button,
  Card,
  cx,
  Empty,
  ErrorNote,
  Icon,
  PageHead,
  SeverityPill,
  Spinner,
  inputCls,
} from '../components/ui'

const SEVS = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'] as const
const STATUSES = ['open', 'triaged', 'fixed', 'accepted'] as const

export default function Findings() {
  const { t } = useLang()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const { id: routeScanId } = useParams()
  const [items, setItems] = useState<Finding[]>([])
  const [total, setTotal] = useState(0)
  const [full, setFull] = useState<Record<string, number> | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [sev, setSev] = useState<string>('')
  const [status, setStatus] = useState<string>('')
  const [tool, setTool] = useState<string>('')
  const [q, setQ] = useState(params.get('q') || '')

  const scanId = routeScanId || params.get('scan_id') || ''
  const projectId = params.get('project_id') || ''

  async function load() {
    setLoading(true)
    setError('')
    try {
      const r = await api.findings.list({
        scan_id: scanId || undefined,
        project_id: projectId || undefined,
        severity: sev || undefined,
        page_size: 100,
      })
      setFull(scanId ? await api.scans.severityCounts(scanId) : null)
      setItems(r.items)
      setTotal(r.total)
    } catch {
      setError(t('common.error'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [scanId, projectId, sev])

  const pageCounts = useMemo(() => countsBySeverity(items), [items])
  const counts = (full ? { CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0, INFO: 0, ...full } : pageCounts) as typeof pageCounts
  const allCount = full ? Object.values(full).reduce((a, b) => a + b, 0) : items.length
  const tools = useMemo(() => Array.from(new Set(items.map((f) => f.source_tool))).sort(), [items])

  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase()
    return items.filter((f) => {
      if (sev && f.severity !== sev) return false
      if (status && f.status !== status) return false
      if (tool && f.source_tool !== tool) return false
      if (needle) {
        const hay = `${f.title} ${f.file_path || ''} ${f.cwe || ''} ${f.cve || ''} ${f.source_tool}`.toLowerCase()
        if (!hay.includes(needle)) return false
      }
      return true
    })
  }, [items, sev, status, tool, q])

  const openCount = items.filter((f) => f.status !== 'fixed').length

  return (
    <div className="fade-in">
      <PageHead
        title={
          <span className="flex items-center gap-3">
            {t('findings.title')}
            <span className="rounded-md bg-white/[0.07] px-2 py-1 text-[11px] font-semibold text-slate-300">
              {full ? allCount : openCount} {t('findings.openBadge')}
            </span>
          </span>
        }
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            {scanId && <span className="font-mono text-[11.5px] text-mute-dim">{t('findings.run')} #{scanId.slice(0, 8)}</span>}
            {scanId && <span>·</span>}
            <span>
              {total} {t('findings.title').toLowerCase()}
            </span>
            {(scanId || projectId) && (
              <button
                className="text-acc hover:underline"
                onClick={() => {
                  setParams({})
                  setSev('')
                  setStatus('')
                  setTool('')
                }}
              >
                {t('findings.allProjects')}
              </button>
            )}
          </span>
        }
        actions={
          <div className="flex items-center gap-2">
            <div className="relative">
              <span className="pointer-events-none absolute inset-y-0 start-3 grid place-items-center text-mute-dim">
                <Icon.search size={15} />
              </span>
              <input
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder={t('findings.search')}
                className={cx(inputCls, 'h-10 w-56 ps-9 py-0')}
              />
            </div>
            <Button
              variant="outline"
              icon={<Icon.download size={15} />}
              onClick={() => downloadBlob(new Blob([exportFindingsCsv(rows)], { type: 'text/csv' }), 'findings.csv')}
            >
              {t('findings.exportCsv')}
            </Button>
          </div>
        }
      />

      {error && <div className="mb-4"><ErrorNote text={error} onRetry={load} retryLabel={t('common.retry')} /></div>}

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <button
          onClick={() => setSev('')}
          className={cx(
            'rounded-lg border px-3 py-1.5 text-[12px] font-medium',
            !sev ? 'border-acc/40 bg-acc/10 text-acc' : 'border-line text-mute hover:text-slate-200',
          )}
        >
          {t('findings.all')} <span className="ms-1 text-[11px] opacity-70">{allCount}</span>
        </button>
        {SEVS.map((s) => (
          <button
            key={s}
            onClick={() => setSev(sev === s ? '' : s)}
            className={cx(
              'rounded-lg border px-3 py-1.5 text-[12px] font-medium',
              sev === s ? 'border-acc/40 bg-acc/10 text-acc' : 'border-line text-mute hover:text-slate-200',
            )}
          >
            <span style={{ color: sev === s ? undefined : SEV_COLOR[s] }}>{t(`sev.${s.toLowerCase()}`)}</span>
            <span className="ms-1 text-[11px] opacity-70">{counts[s]}</span>
          </button>
        ))}
        <div className="ms-auto flex gap-2">
          <select
            value={tool}
            onChange={(e) => setTool(e.target.value)}
            className="h-9 rounded-lg border border-line bg-ink-900 px-2 text-[12px] text-slate-200"
          >
            <option value="">{t('findings.allTools')}</option>
            {tools.map((x) => (
              <option key={x} value={x}>
                {x}
              </option>
            ))}
          </select>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="h-9 rounded-lg border border-line bg-ink-900 px-2 text-[12px] text-slate-200"
          >
            <option value="">{t('findings.allStatus')}</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {t(`status.${s}`)}
              </option>
            ))}
          </select>
        </div>
      </div>

      {loading ? (
        <div className="grid h-40 place-items-center">
          <Spinner />
        </div>
      ) : (
        <Card>
          {rows.length ? (
            <div className="overflow-x-auto">
              <table className="w-full table-fixed text-[12.5px]">
              <colgroup>
                <col className="w-[76px]" />
                <col />
                <col className="hidden w-[104px] md:table-column" />
                <col className="hidden w-[150px] md:table-column" />
                <col className="hidden w-[56px] sm:table-column" />
                <col className="w-[68px]" />
                <col className="w-[26px]" />
              </colgroup>
                <thead>
                  <tr className="text-[10.5px] uppercase tracking-wider text-mute-dim">
                    <th className="px-5 py-3 text-start font-medium">{t('findings.severity')}</th>
                    <th className="px-3 py-3 text-start font-medium">{t('findings.finding')}</th>
                    <th className="hidden px-3 py-3 text-start font-medium md:table-cell">{t('findings.tool')}</th>
                    <th className="hidden px-3 py-3 text-start font-medium md:table-cell">{t('findings.location')}</th>
                    <th className="hidden px-3 py-3 text-start font-medium sm:table-cell">CVSS</th>
                    <th className="px-3 py-3 text-start font-medium">{t('findings.status')}</th>
                    <th className="w-8" />
                  </tr>
                </thead>
                <tbody>
                  {rows.map((f) => (
                    <tr
                      key={f.id}
                      onClick={() => navigate(`/findings/${f.id}`)}
                      className="cursor-pointer border-t border-line-soft hover:bg-white/[0.03]"
                    >
                      <td className="px-5 py-3">
                        <SeverityPill severity={f.severity} label={t(`sev.${f.severity.toLowerCase()}`)} />
                      </td>
                      <td className="min-w-0 px-3 py-3">
                        <p className="line-clamp-2 font-medium text-slate-100 sm:truncate">{f.title}</p>
                        <p className="truncate text-[10.5px] text-mute-dim">
                          {f.cwe || f.cve || f.category}
                          {f.cve ? ` · ${f.cve}` : ''}
                        </p>
                      </td>
                      <td className="hidden px-3 py-3 md:table-cell">
                        <span className="rounded-md border border-line px-2 py-0.5 font-mono text-[10.5px] text-mute">
                          {f.source_tool}
                        </span>
                      </td>
                      <td className="hidden px-3 py-3 font-mono text-[11px] text-mute md:table-cell">
                        {f.file_path}
                        {f.line_start ? `:${f.line_start}` : ''}
                      </td>
                      <td className="hidden max-w-[64px] px-3 py-3 sm:table-cell">
                        <span
                          className="text-[12px] font-semibold"
                          style={{ color: cvssScore(f.cvss) ? SEV_COLOR[f.severity] : '#5d6d85' }}
                        >
                          {cvssScore(f.cvss) || '—'}
                        </span>
                      </td>
                      <td className="px-3 py-3">
                        <span
                          className={cx(
                            'text-[11.5px]',
                            f.status === 'fixed' ? 'text-ok' : f.status === 'triaged' ? 'text-acc' : 'text-slate-300',
                          )}
                        >
                          {t(`status.${f.status}`)}
                        </span>
                      </td>
                      <td className="pe-4 text-mute-dim">
                        <Icon.chevronR size={14} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty text={t('findings.noFindings')} />
          )}
          <div className="flex items-center justify-between border-t border-line-soft px-5 py-3 text-[11.5px] text-mute">
            <span>
              {t('findings.showing')} {rows.length} {t('findings.of')} {total}
            </span>
            {total > items.length && <span>{t('findings.loadMore')} →</span>}
          </div>
        </Card>
      )}
    </div>
  )
}
