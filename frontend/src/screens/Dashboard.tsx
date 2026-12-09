import React, { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, type Project, type Scan } from '../lib/api'
import { useLang } from '../lib/i18n'
import { findingsPerDay, riskBand, riskScoreFromCounts, SEV_COLOR, timeAgo } from '../lib/format'
import { AreaChart, Donut } from '../components/charts'
import { Button, Card, CardHead, cx, ErrorNote, Icon, PageHead, Progress, ScanPill, Spinner } from '../components/ui'
import LlmKeyCard from '../components/LlmKeyCard'

export default function Dashboard() {
  const { t, lang } = useLang()
  const navigate = useNavigate()
  const [projects, setProjects] = useState<Project[]>([])
  const [scans, setScans] = useState<Scan[]>([])
  const [selectedProjectId, setSelectedProjectId] = useState('all')
  const [summary, setSummary] = useState<{ total: number; by_severity: Record<string, number>; by_project: Record<string, Record<string, number>> }>({
    total: 0,
    by_severity: {},
    by_project: {},
  })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  async function load() {
    setLoading(true)
    setError('')
    try {
      const [p, allScans, sum] = await Promise.all([
        api.projects.list(),
        api.scans.list({ limit: 100, ...(selectedProjectId === 'all' ? {} : { project_id: selectedProjectId }) }),
        api.findings.summary(selectedProjectId === 'all' ? undefined : selectedProjectId),
      ])
      setProjects(p)
      setScans(allScans)
      setSummary(sum)
    } catch (e) {
      setError(t('common.error'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [selectedProjectId])

  const projectName = useMemo(() => {
    const m = new Map(projects.map((p) => [p.id, p.name]))
    return (id: string) => m.get(id) || '—'
  }, [projects])

  const selectedCounts = selectedProjectId === 'all'
    ? summary.by_severity
    : (summary.by_project[selectedProjectId] || {})
  const counts: Record<string, number> = { CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0, INFO: 0, ...selectedCounts }
  const openCount = Object.values(counts).reduce((total, value) => total + value, 0)
  const risk = riskScoreFromCounts(counts)
  const band = riskBand(risk)
  // API ordering is not guaranteed; keep the dashboard's latest/recent views chronological.
  const orderedScans = useMemo(
    () => [...scans].sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()),
    [scans],
  )
  const scans30 = orderedScans.filter((s) => Date.now() - new Date(s.created_at).getTime() < 30 * 86400000)
  const series = findingsPerDay(orderedScans, 14)
  const lastScan = orderedScans[0]


  const topProjects = useMemo(() => {
    const scopedProjects = selectedProjectId === 'all' ? projects : projects.filter((p) => p.id === selectedProjectId)
    return scopedProjects
      .map((p) => {
        const own = summary.by_project[p.id] || {}
        const total = Object.values(own).reduce((a, b) => a + b, 0)
        return { project: p, total, critical: own.CRITICAL || 0, score: riskScoreFromCounts(own) }
      })
      .sort((a, b) => b.score - a.score)
      .slice(0, 4)
  }, [projects, summary, selectedProjectId])

  if (loading) {
    return (
      <div className="grid h-[60vh] place-items-center">
        <Spinner />
      </div>
    )
  }

  return (
    <div className="fade-in">
      <PageHead
        title={t('dash.title')}
        subtitle={
          <>
            {lastScan ? (
              <>
                {projectName(lastScan.project_id)} · {t('dash.lastScan')} {timeAgo(lastScan.created_at, lang)} ·{' '}
                <span className="font-mono text-[11.5px] text-mute-dim">#{lastScan.id.slice(0, 8)}</span>
              </>
            ) : (
              t('dash.noData')
            )}
          </>
        }
        actions={
          <Button variant="primary" icon={<Icon.plus size={16} />} onClick={() => navigate('/projects')}>
            {t('dash.newScan')}
          </Button>
        }
      />

      {error && <div className="mb-4"><ErrorNote text={error} onRetry={load} retryLabel={t('common.retry')} /></div>}

      <Card className="mb-4 flex flex-wrap items-center gap-3 p-4">
        <label htmlFor="dashboard-project" className="text-[12px] font-medium text-mute">{lang === 'ar' ? 'المشروع' : 'Project'}</label>
        <select
          id="dashboard-project"
          value={selectedProjectId}
          onChange={(event) => setSelectedProjectId(event.target.value)}
          className="min-w-[220px] rounded-lg border border-line bg-ink-850 px-3 py-2 text-[12px] text-slate-100 outline-none focus:border-acc"
        >
          <option value="all">{lang === 'ar' ? 'كل المشاريع' : 'All projects'}</option>
          {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
        </select>
        {selectedProjectId !== 'all' && <Link to={`/projects/${selectedProjectId}`} className="text-[12px] text-acc hover:underline">{lang === 'ar' ? 'فتح المشروع' : 'Open project'}</Link>}
      </Card>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat
          label={t('dash.activeProjects')}
          value={String(selectedProjectId === 'all' ? projects.length : 1)}
          foot={
            <span className="text-acc">
              {selectedProjectId === 'all' ? projects.length : 1} {t('common.total')}
            </span>
          }
          icon={<Icon.folder size={17} />}
        />
        <Stat
          label={t('dash.scans30')}
          value={String(scans30.length)}
          foot={
            <span className="text-acc">
              {scans.length} {t('common.total')}
            </span>
          }
          icon={<Icon.radar size={17} />}
        />
        <Stat
          label={t('dash.openFindings')}
          value={String(openCount)}
          foot={
            <span className="text-crit">
              {counts.CRITICAL} {t('sev.critical').toLowerCase()}
            </span>
          }
          icon={<Icon.bug size={17} />}
        />
        <Stat
          label={t('dash.riskScore')}
          value={String(risk)}
          foot={<span className={cx(band === 'high' ? 'text-high' : band === 'medium' ? 'text-med' : 'text-ok')}>{band === 'high' ? t('dash.high') : band === 'medium' ? t('dash.medium') : t('dash.low')}</span>}
          icon={<Icon.activity size={17} />}
        />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHead
            title={t('dash.findingsOverTime')}
            sub={t('dash.last14')}
            right={
              <span className="rounded-md border border-line px-2.5 py-1 text-[11px] text-mute">14d</span>
            }
          />
          <div className="px-4 pb-4">
            <AreaChart
              data={series}
              formatLabel={(iso) =>
                new Date(iso).toLocaleDateString(lang === 'ar' ? 'ar-EG' : 'en-GB', { day: '2-digit', month: 'short' })
              }
            />
          </div>
        </Card>

        <Card>
          <CardHead title={t('dash.severityBreakdown')} sub={t('dash.allOpen')} />
          <div className="flex flex-col items-center px-5 pb-5">
            <Donut
              segments={(['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'] as const).map((s) => ({
                value: counts[s],
                color: SEV_COLOR[s],
              }))}
              center={String(openCount)}
              sub={t('findings.title').toLowerCase()}
            />
            <div className="mt-4 w-full space-y-2">
              {(['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'] as const).map((s) => (
                <div key={s} className="flex items-center gap-2 text-[12px]">
                  <span className="h-2 w-2 rounded-full" style={{ background: SEV_COLOR[s] }} />
                  <span className="text-mute">{t(`sev.${s.toLowerCase()}`)}</span>
                  <span className="ms-auto font-semibold text-slate-200">{counts[s]}</span>
                </div>
              ))}
            </div>
            <p className="mt-3 w-full border-t border-line-soft pt-3 text-[11px] text-mute-dim">
              {counts.CRITICAL + counts.HIGH} {t('dash.reviewToday')}
            </p>
          </div>
        </Card>
      </div>

      <Card className="mt-4">
        <CardHead title={lang === 'ar' ? 'تنفيذ أدوات آخر فحص' : 'Latest scan tool executions'} sub={lastScan ? `${projectName(lastScan.project_id)} · ${lastScan.scan_type} scan` : (lang === 'ar' ? 'لا يوجد فحص' : 'No scan selected')} />
        {lastScan?.tool_executions?.length ? (
          <div className="divide-y divide-line-soft">
            {lastScan.tool_executions.map((tool, index) => (
              <div key={`${tool.tool_name}-${index}`} className="flex flex-wrap items-center gap-3 px-4 py-3 text-[12px]">
                <span className="min-w-[150px] font-semibold text-slate-100">{tool.tool_name}</span>
                <span className={cx('rounded-md px-2 py-1 text-[10px] font-semibold uppercase', tool.status === 'success' ? 'bg-ok/10 text-ok' : tool.status === 'findings' ? 'bg-high/10 text-high' : tool.status === 'skipped' ? 'bg-white/5 text-mute' : 'bg-crit/10 text-crit')}>{tool.status}</span>
                <span className="text-mute">{tool.findings_count} findings</span>
                {tool.reason && <span className="min-w-0 flex-1 text-mute-dim">{tool.reason}</span>}
                {tool.error_message && <span className="w-full text-crit">{tool.error_message}</span>}
              </div>
            ))}
          </div>
        ) : <p className="px-4 py-8 text-center text-[12px] text-mute">{lang === 'ar' ? 'لا توجد تفاصيل تنفيذ أدوات لآخر فحص.' : 'No tool execution details are available for the latest scan.'}</p>}
        <p className="border-t border-line-soft px-4 py-3 text-[11px] text-mute-dim">{lang === 'ar' ? 'نجاح تشغيل الأداة لا يعني دقة اكتشافها. قياس الدقة يحتاج مجموعة اختبار بنتائج صحيحة معروفة.' : 'Tool execution status is not the same as detection accuracy. Accuracy requires a labelled benchmark with known true positives and false negatives.'}</p>
      </Card>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHead
            title={t('dash.recentScans')}
            right={
              <Link to="/scans" className="text-[12px] font-medium text-acc hover:underline">
                {t('dash.viewAll')}
              </Link>
            }
          />
          <div className="overflow-x-auto">
            <table className="w-full text-start text-[12.5px]">
              <thead>
                <tr className="text-[10.5px] uppercase tracking-wider text-mute-dim">
                  <th className="px-5 py-2 text-start font-medium">{t('findings.scanFilter')}</th>
                  <th className="hidden px-3 py-2 text-start font-medium md:table-cell">{t('report.tools')}</th>
                  <th className="px-3 py-2 text-start font-medium">{t('findings.title')}</th>
                  <th className="px-3 py-2 text-start font-medium">{t('findings.status')}</th>
                  <th className="px-5 py-2 text-end font-medium">{t('report.started')}</th>
                </tr>
              </thead>
              <tbody>
                {orderedScans.slice(0, 6).map((s) => (
                  <tr
                    key={s.id}
                    onClick={() => navigate(s.status === 'completed' ? `/scans/${s.id}/findings` : `/scans/${s.id}`)}
                    className="cursor-pointer border-t border-line-soft hover:bg-white/[0.03]"
                  >
                    <td className="px-5 py-2.5">
                      <span className="flex items-center gap-2">
                        <span className="h-1.5 w-1.5 rounded-full bg-mute-dim" />
                        <span className="font-medium text-slate-200">{projectName(s.project_id)}</span>
                      </span>
                    </td>
                    <td className="hidden px-3 py-2.5 text-mute md:table-cell">
                      {s.selected_tools.length || s.tool_executions.length} tools
                    </td>
                    <td className="px-3 py-2.5 font-semibold text-slate-200">{s.findings_count || '—'}</td>
                    <td className="px-3 py-2.5">
                      {s.status === 'running' ? (
                        <span className="inline-flex items-center gap-1.5 text-[11px] text-acc">
                          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-acc" />
                          {t('dash.scanningNow')} {s.progress}%
                        </span>
                      ) : (
                        <ScanPill status={s.status} label={t(`scan.${s.status}`)} />
                      )}
                    </td>
                    <td className="px-5 py-2.5 text-end text-mute">{timeAgo(s.created_at, lang)}</td>
                  </tr>
                ))}
                {!scans.length && (
                  <tr>
                    <td colSpan={5} className="px-5 py-10 text-center text-mute">
                      {t('dash.noData')}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Card>

        <LlmKeyCard />
      </div>

      {selectedProjectId === 'all' && <div className="mt-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {topProjects.map(({ project, total, critical, score }) => (
          <Card key={project.id} className="p-4">
            <div className="flex items-start justify-between">
              <Link to={`/projects/${project.id}`} className="truncate text-[13px] font-semibold text-slate-100 hover:text-acc">
                {project.name}
              </Link>
              <span className="text-[12px] font-bold" style={{ color: SEV_COLOR[riskBand(score) === 'high' ? 'CRITICAL' : riskBand(score) === 'medium' ? 'HIGH' : 'LOW'] }}>
                {score}%
              </span>
            </div>
            <p className="mt-1 text-[11px] text-mute">
              {total} open · {critical} critical
            </p>
            <div className="mt-3">
              <Progress
                value={score}
                tone={riskBand(score) === 'high' ? 'crit' : riskBand(score) === 'medium' ? 'high' : 'acc'}
              />
            </div>
          </Card>
        ))}
        {!topProjects.length && (
          <Card className="col-span-full p-6 text-center text-sm text-mute">{t('dash.noData')}</Card>
        )}
      </div>}
    </div>
  )
}

function Stat({ label, value, foot, icon }: { label: string; value: string; foot: React.ReactNode; icon: React.ReactNode }) {
  return (
    <Card className="p-4">
      <div className="flex items-start justify-between">
        <p className="text-[12px] text-mute">{label}</p>
        <span className="grid h-8 w-8 place-items-center rounded-lg border border-line bg-ink-850 text-acc">{icon}</span>
      </div>
      <p className="mt-2 text-[30px] font-bold leading-none text-white">{value}</p>
      <p className="mt-2 text-[11px]">{foot}</p>
    </Card>
  )
}

