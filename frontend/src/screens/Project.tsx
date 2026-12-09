import React, { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, type Finding, type Project as ProjectT, type Scan } from '../lib/api'
import { useLang } from '../lib/i18n'
import { fmtDate, timeAgo } from '../lib/format'
import {
  Button,
  Card,
  CardHead,
  cx,
  Empty,
  ErrorNote,
  Icon,
  PageHead,
  Pill,
  ScanPill,
  Spinner,
  Toggle,
  inputCls,
} from '../components/ui'

const TOOLS = [
  { key: 'code', label: 'project.codeAnalysis', detail: 'Semgrep · local rules' },
  { key: 'deps', label: 'project.dependencies', detail: 'OSV.dev + NVD' },
  { key: 'secrets', label: 'project.secrets', detail: 'Gitleaks' },
  { key: 'web', label: 'project.webApp', detail: 'ZAP baseline (localhost)' },
] as const

type Tab = 'overview' | 'scans' | 'findings' | 'reports'

export default function Project() {
  const { id = '' } = useParams()
  const { t, lang } = useLang()
  const navigate = useNavigate()
  const [project, setProject] = useState<ProjectT | null>(null)
  const [scans, setScans] = useState<Scan[]>([])
  const [findings, setFindings] = useState<Finding[]>([])
  const [findingSummary, setFindingSummary] = useState<{ total: number; by_severity: Record<string, number> }>({ total: 0, by_severity: {} })
  const [tab, setTab] = useState<Tab>('overview')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let alive = true
    setLoading(true)
    Promise.all([
      api.projects.get(id),
      api.scans.list({ project_id: id, limit: 20 }),
      api.findings.list({ project_id: id, page_size: 100 }),
      api.findings.summary(id),
    ])
      .then(([p, s, f, summary]) => {
        if (!alive) return
        setProject(p)
        setScans(s)
        setFindings(f.items)
        setFindingSummary({ total: summary.total, by_severity: summary.by_severity })
      })
      .catch(() => alive && setError(t('common.error')))
      .finally(() => alive && setLoading(false))
    return () => {
      alive = false
    }
  }, [id])

  if (loading) {
    return (
      <div className="grid h-[50vh] place-items-center">
        <Spinner />
      </div>
    )
  }
  if (!project) {
    return <ErrorNote text={error || t('common.error')} onRetry={() => navigate('/projects')} retryLabel={t('common.back')} />
  }

  const openCount = findingSummary.total
  const openBySeverity = findingSummary.by_severity
  const lastScan = scans[0]
  const source = project.sources[0]

  return (
    <div className="fade-in">
      <PageHead
        crumbs={
          <>
            <Link to="/projects" className="hover:text-slate-300">
              {t('project.breadcrumb')}
            </Link>
            <Icon.chevronR size={12} />
            <span className="text-mute">{project.name}</span>
          </>
        }
        title={
          <span className="flex items-center gap-3">
            {project.name}
            <Pill tone="ok">
              <span className="h-1.5 w-1.5 rounded-full bg-ok" />
              {t('project.ready')}
            </Pill>
          </span>
        }
        subtitle={
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="font-mono text-[11.5px] text-mute-dim">{source?.source_ref || '—'}</span>
            <span>·</span>
            <span>
              {openCount} {t('dash.openFindings').toLowerCase()}
            </span>
            <span>·</span>
            <span>
              {scans.length} {t('nav.scans').toLowerCase()}
            </span>
            <span>·</span>
            <span>
              {t('project.created')} {timeAgo(project.created_at, lang)}
            </span>
          </span>
        }
        actions={
          <>
            <Button variant="outline" icon={<Icon.settings size={15} />} onClick={() => navigate('/settings')}>
              {t('nav.settings')}
            </Button>
            <Button variant="primary" icon={<Icon.plus size={16} />} onClick={() => setTab('overview')}>
              {t('dash.newScan')}
            </Button>
          </>
        }
      />

      <div className="mb-4 flex gap-1 border-b border-line">
        {(
          [
            ['overview', 'project.overview'],
            ['scans', 'project.scans'],
            ['findings', 'project.findings'],
            ['reports', 'project.reports'],
          ] as Array<[Tab, string]>
        ).map(([key, label]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={cx(
              'relative px-3 pb-2.5 pt-1 text-[13px] font-medium transition-colors',
              tab === key ? 'text-acc' : 'text-mute hover:text-slate-200',
            )}
          >
            {t(label)}
            {tab === key && <span className="absolute inset-x-2 -bottom-px h-[2px] rounded-full bg-acc" />}
          </button>
        ))}
      </div>

      {error && <div className="mb-4"><ErrorNote text={error} /></div>}

      {tab === 'overview' && (
        <>
        {project.skipped_secret_files?.length ? (
          <div className="mb-4 rounded-xl border border-high/40 bg-high/[0.07] p-4">
            <p className="text-[13px] font-semibold text-high">{t('project.secretsSkippedTitle')}</p>
            <p className="mt-1 text-[11.5px] text-mute">{t('project.secretsSkippedBody')}</p>
            <ul className="mt-2 space-y-1">
              {project.skipped_secret_files.map((f) => (
                <li key={f} className="font-mono text-[11.5px] text-slate-200">
                  {f}
                </li>
              ))}
            </ul>
            <p className="mt-2 text-[11px] text-mute-dim">{t('project.secretsSkippedAction')}</p>
          </div>
        ) : null}
        <div className="grid gap-4 xl:grid-cols-3">
          <div className="space-y-4 xl:col-span-2">
            <StartScanCard project={project} onStarted={(scanId) => navigate(`/scans/${scanId}`)} />
            <Card>
              <CardHead
                title={t('project.recentScans')}
                right={
                  <button className="text-[12px] font-medium text-acc" onClick={() => setTab('scans')}>
                    {t('dash.viewAll')}
                  </button>
                }
              />
              <ScanTable scans={scans.slice(0, 5)} onOpen={(s) => navigate(`/scans/${s.id}`)} lang={lang} />
            </Card>
          </div>
          <div className="space-y-4">
            <Card className="p-5">
              <div className="flex items-start justify-between">
                <h2 className="text-[15px] font-semibold text-slate-100">{t('project.estimatedRun')}</h2>
                <span className="text-[11px] text-mute">{lastScan?.selected_tools.length ?? 4} tools</span>
              </div>
              <p className="mt-2 text-[12px] text-mute">
                {t('project.about')} {lastScan?.findings_count ?? 0}
              </p>
              {lastScan && (
                <p className="mt-3 text-[11px] text-mute-dim">
                  {t('dash.lastScan')}: {timeAgo(lastScan.created_at, lang)} · {t(`scan.${lastScan.status}`)}
                </p>
              )}
            </Card>
            <Card className="p-5">
              <h2 className="text-[15px] font-semibold text-slate-100">{t('dash.topProjects')}</h2>
              <p className="mt-1 text-[11.5px] text-mute">
                {openCount} open · {openBySeverity.CRITICAL || 0} critical
              </p>
              <div className="mt-3 space-y-2">
                {(['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'] as const).map((sev) => (
                  <div key={sev} className="flex items-center justify-between text-[12px]">
                    <span className="text-mute">{t(`sev.${sev.toLowerCase()}`)}</span>
                    <span className="font-semibold text-slate-200">{openBySeverity[sev] || 0}</span>
                  </div>
                ))}
              </div>
              <Button
                variant="outline"
                size="sm"
                className="mt-4 w-full"
                onClick={() => navigate(`/findings?project_id=${project.id}`)}
              >
                {t('progress.openFindings')}
              </Button>
            </Card>
          </div>
        </div>
        </>
      )}

      {tab === 'scans' && (
        <Card>
          <CardHead title={t('project.recentScans')} />
          <ScanTable scans={scans} onOpen={(s) => navigate(`/scans/${s.id}`)} lang={lang} />
        </Card>
      )}

      {tab === 'findings' && (
        <Card>
          <CardHead
            title={t('findings.title')}
            right={
              <Button size="sm" variant="outline" onClick={() => navigate(`/findings?project_id=${project.id}`)}>
                {t('dash.viewAll')}
              </Button>
            }
          />
          {findings.length ? (
            <div className="divide-y divide-line-soft">
              {findings.slice(0, 8).map((f) => (
                <button
                  key={f.id}
                  onClick={() => navigate(`/findings/${f.id}`)}
                  className="flex w-full items-center gap-3 px-5 py-3 text-start hover:bg-white/[0.03]"
                >
                  <span className="w-16 shrink-0 text-[11px] font-semibold" style={{ color: undefined }}>
                    {t(`sev.${f.severity.toLowerCase()}`)}
                  </span>
                  <span className="min-w-0 flex-1 truncate text-[12.5px] text-slate-200">{f.title}</span>
                  <span className="hidden shrink-0 font-mono text-[11px] text-mute-dim sm:block">
                    {f.file_path}:{f.line_start}
                  </span>
                </button>
              ))}
            </div>
          ) : (
            <Empty text={t('findings.noFindings')} />
          )}
        </Card>
      )}

      {tab === 'reports' && (
        <Card>
          <CardHead title={t('nav.reports')} />
          {scans.filter((s) => s.report_id).length ? (
            <div className="divide-y divide-line-soft">
              {scans
                .filter((s) => s.report_id)
                .map((s) => (
                  <div key={s.id} className="flex items-center justify-between px-5 py-3">
                    <div>
                      <p className="text-[12.5px] text-slate-200">
                        {t('findings.run')} #{s.id.slice(0, 8)} · {s.findings_count} {t('findings.title').toLowerCase()}
                      </p>
                      <p className="text-[11px] text-mute-dim">{fmtDate(s.completed_at || s.created_at, lang)}</p>
                    </div>
                    <Button size="sm" variant="outline" onClick={() => navigate(`/scans/${s.id}/report`)}>
                      {t('progress.viewReport')}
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

function StartScanCard({ project, onStarted }: { project: ProjectT; onStarted: (id: string) => void }) {
  const { t } = useLang()
  const [target, setTarget] = useState('')
  const [enabled, setEnabled] = useState<Record<string, boolean>>({ code: true, deps: true, secrets: true, web: false })
  const [depth, setDepth] = useState<'quick' | 'full'>('full')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const scanType = useMemo(() => {
    if (depth === 'full' && !enabled.web) return 'full'
    if (enabled.web) return 'full'
    if (enabled.code && enabled.deps && enabled.secrets) return 'quick'
    if (enabled.code && enabled.secrets) return 'code_only'
    if (enabled.code) return 'code_only'
    return 'quick'
  }, [enabled, depth])

  const activeCount = Object.values(enabled).filter(Boolean).length

  async function start() {
    setBusy(true)
    setError('')
    try {
      const r = await api.scans.start({ project_id: project.id, scan_type: scanType })
      onStarted(r.scan_id)
    } catch (e: any) {
      setError(e?.message || t('common.error'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card className="lg:col-span-2">
        <CardHead title={t('project.startNewScan')} right={<span className="text-[11px] text-mute">{t('project.step')}</span>} />
        <div className="px-5 pb-5">
          <div className="rounded-xl border border-dashed border-line bg-ink-950/40 p-5 text-center">
            <span className="mx-auto grid h-10 w-10 place-items-center rounded-full border border-line bg-ink-850 text-acc">
              <Icon.upload size={17} />
            </span>
            <p className="mt-2 text-[13px] text-slate-200">
              {project.sources[0]?.source_ref || t('project.dropHere')}
            </p>
            <p className="text-[11px] text-mute-dim">{t('project.zipHint')}</p>
            <Link to="/projects?new=1" className="mt-3 inline-block">
              <span className="inline-flex h-9 items-center rounded-lg border border-line px-4 text-[12.5px] text-slate-200 hover:bg-white/[0.04]">
                {t('project.browse')}
              </span>
            </Link>
          </div>
          <div className="mt-4">
            <p className="mb-1.5 text-[12px] text-mute">{t('project.targetUrl')}</p>
            <input
              className={inputCls}
              value={target}
              onChange={(e) => setTarget(e.target.value)}
              placeholder="http://localhost:8000"
            />
            <p className="mt-1.5 text-[10.5px] text-mute-dim">{t('project.targetHint')}</p>
          </div>
        </div>
      </Card>

      <div className="space-y-4">
        <Card className="p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-[15px] font-semibold text-slate-100">{t('project.scanTools')}</h2>
            <span className="text-[11px] text-mute">
              {activeCount} of {TOOLS.length}
            </span>
          </div>
          <div className="mt-3 space-y-2.5">
            {TOOLS.map((tool) => (
              <div key={tool.key} className="flex items-center gap-3 rounded-lg border border-line-soft bg-ink-950/40 px-3 py-2">
                <span className="grid h-7 w-7 place-items-center rounded-md bg-white/[0.05] text-acc">
                  <Icon.code size={14} />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-[12.5px] font-medium text-slate-200">{t(tool.label)}</p>
                  <p className="truncate text-[10.5px] text-mute-dim">{tool.detail}</p>
                </div>
                <Toggle
                  on={!!enabled[tool.key]}
                  onChange={(v) => setEnabled((s) => ({ ...s, [tool.key]: v }))}
                />
              </div>
            ))}
          </div>
        </Card>
        <div>
          <p className="mb-1.5 text-[12px] text-mute">{t('project.depth')}</p>
          <div className="grid grid-cols-2 gap-2">
            {(['quick', 'full'] as const).map((d) => (
              <button
                key={d}
                type="button"
                onClick={() => setDepth(d)}
                className={`h-9 rounded-lg border text-[12.5px] font-medium ${
                  depth === d ? 'border-acc bg-acc/10 text-acc' : 'border-line text-mute hover:text-slate-200'
                }`}
              >
                {t(d === 'quick' ? 'project.quick' : 'project.full')}
              </button>
            ))}
          </div>
          <p className="mt-1.5 text-[10.5px] text-mute-dim">
            {depth === 'full' ? t('project.fullHint') : t('project.quickHint')}
          </p>
        </div>
        <Button variant="primary" size="lg" className="w-full" onClick={start} loading={busy} icon={<Icon.play size={15} />}>
          {t('project.startScan')}
        </Button>
        {error && <p className="text-center text-[11.5px] text-crit">{error}</p>}
      </div>
    </div>
  )
}

export function ScanTable({
  scans,
  onOpen,
  lang,
}: {
  scans: Scan[]
  onOpen: (s: Scan) => void
  lang: 'en' | 'ar'
}) {
  const { t } = useLang()
  if (!scans.length) return <Empty text={t('project.noScans')} />
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[12.5px]">
        <thead>
          <tr className="text-[10.5px] uppercase tracking-wider text-mute-dim">
            <th className="px-5 py-2 text-start font-medium">{t('findings.run')}</th>
            <th className="hidden px-3 py-2 text-start font-medium md:table-cell">{t('report.tools')}</th>
            <th className="px-3 py-2 text-start font-medium">{t('findings.title')}</th>
            <th className="px-3 py-2 text-start font-medium">{t('findings.status')}</th>
            <th className="px-5 py-2 text-end font-medium">{t('report.started')}</th>
          </tr>
        </thead>
        <tbody>
          {scans.map((s) => (
            <tr key={s.id} onClick={() => onOpen(s)} className="cursor-pointer border-t border-line-soft hover:bg-white/[0.03]">
              <td className="px-5 py-2.5 font-mono text-[11.5px] text-mute">#{s.id.slice(0, 8)}</td>
              <td className="hidden px-3 py-2.5 text-mute md:table-cell">
                {s.selected_tools.length || s.tool_executions.length} tools
              </td>
              <td className="px-3 py-2.5 font-semibold text-slate-200">{s.findings_count || '—'}</td>
              <td className="px-3 py-2.5">
                <ScanPill status={s.status} label={t(`scan.${s.status}`)} />
              </td>
              <td className="px-5 py-2.5 text-end text-mute">{timeAgo(s.created_at, lang)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
