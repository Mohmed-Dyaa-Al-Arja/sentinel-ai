import React, { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, downloadBlob, type Project, type Report as ReportT, type Scan } from '../lib/api'
import { useLang } from '../lib/i18n'
import { fmtDate, fmtDuration, SEV_COLOR } from '../lib/format'
import { Button, Card, CardHead, cx, ErrorNote, Icon, PageHead, Select, Spinner } from '../components/ui'
import { Gauge, SeverityBars } from '../components/charts'

export default function Report() {
  const { id = '' } = useParams()
  const { t, lang } = useLang()
  const navigate = useNavigate()
  const [report, setReport] = useState<ReportT | null>(null)
  const [scan, setScan] = useState<Scan | null>(null)
  const [project, setProject] = useState<Project | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState<'pdf' | 'json' | 'docx' | 'csv' | 'html' | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const [exportLang, setExportLang] = useState<'ar' | 'en'>(lang)

  useEffect(() => {
    let alive = true
    Promise.all([api.reports.byScan(id), api.scans.get(id)])
      .then(async ([r, s]) => {
        if (!alive) return
        if (r.scan_id !== s.id || r.project_id !== s.project_id) {
          throw new Error('Report context does not match the selected project scan')
        }
        const selectedProject = await api.projects.get(s.project_id)
        if (!alive) return
        setReport(r)
        setScan(s)
        setProject(selectedProject)
      })
      .catch(() => alive && setError(t('report.notReady')))
    return () => {
      alive = false
    }
  }, [id])

  const summary = report?.summary || {}
  const total = Object.values(summary).reduce((a, b) => a + b, 0)
  const score = useMemo(() => {
    const w: Record<string, number> = { critical: 10, high: 7, medium: 4, low: 1.5, info: 0.5 }
    const sum = Object.entries(summary).reduce((a, [k, v]) => a + (w[k] ?? 0.5) * v, 0)
    return Math.min(99, Math.round((sum / Math.max(1, total)) * 6 + Math.min(45, total * 1.1)))
  }, [summary, total])
  const band = score >= 65 ? 'high' : score >= 35 ? 'medium' : 'low'
  const bandColor = band === 'high' ? SEV_COLOR.CRITICAL : band === 'medium' ? SEV_COLOR.HIGH : SEV_COLOR.LOW

  async function togglePreview() {
    if (!report) return
    if (preview) return setPreview(null)
    try {
      setPreview(await (await api.reports.download(report.id, 'html', exportLang)).text())
    } catch {
      setError(t('report.exportFailed'))
    }
  }

  useEffect(() => setPreview(null), [report?.id, exportLang])

  async function exportAs(format: 'pdf' | 'json' | 'docx' | 'csv' | 'html') {
    if (!report) return
    setBusy(format)
    try {
      const blob = await api.reports.download(report.id, format, exportLang)
      downloadBlob(blob, `sentinel-report-${report.id.slice(0, 8)}-${exportLang}.${format}`)
    } catch {
      setError(t('report.exportFailed'))
    } finally {
      setBusy(null)
    }
  }

  if (error) return <ErrorNote text={error} onRetry={() => navigate('/reports')} retryLabel={t('nav.reports')} />
  if (!report || !scan) {
    return (
      <div className="grid h-[50vh] place-items-center">
        <Spinner />
      </div>
    )
  }

  const tools = scan.tool_executions

  return (
    <div className="fade-in">
      <PageHead
        crumbs={
          <>
            <Link to="/reports" className="hover:text-slate-300">
              {t('nav.reports')}
            </Link>
            <Icon.chevronR size={12} />
            <span className="font-mono text-mute">#{scan.id.slice(0, 8)}</span>
          </>
        }
        title={t('report.title')}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <span>{project?.name}</span>
            <span>·</span>
            <span className="font-mono text-[11.5px] text-mute-dim">{t('findings.run')} #{scan.id.slice(0, 8)}</span>
            <span>·</span>
            <span>{fmtDate(report.generated_at, lang)}</span>
          </span>
        }
        actions={
          <>
            <label className="flex items-center gap-2 text-xs text-mute">
              <span>{t('report.exportLanguage')}</span>
              <Select
                value={exportLang}
                onChange={(event) => setExportLang(event.target.value as 'ar' | 'en')}
                className="h-9 min-w-[112px] py-1 text-xs"
                aria-label={t('report.exportLanguage')}
              >
                <option value="ar">العربية</option>
                <option value="en">English</option>
              </Select>
            </label>
            <Button variant="outline" onClick={togglePreview}>
              {preview ? (lang === 'ar' ? 'إغلاق المعاينة' : 'Close preview') : lang === 'ar' ? 'معاينة' : 'Preview'}
            </Button>
            <Button variant="outline" icon={<Icon.download size={15} />} onClick={() => exportAs('html')} loading={busy === 'html'}>
              HTML
            </Button>
            <Button variant="outline" icon={<Icon.download size={15} />} onClick={() => exportAs('csv')} loading={busy === 'csv'}>
              {t('report.exportCsv')}
            </Button>
            <Button variant="outline" icon={<Icon.download size={15} />} onClick={() => exportAs('json')} loading={busy === 'json'}>
              {t('report.exportJson')}
            </Button>
            <Button variant="outline" icon={<Icon.download size={15} />} onClick={() => exportAs('pdf')} loading={busy === 'pdf'}>
              {t('report.exportPdf')}
            </Button>
            <Button variant="primary" icon={<Icon.download size={15} />} onClick={() => exportAs('docx')} loading={busy === 'docx'}>
              {t('report.exportDocx')}
            </Button>
          </>
        }
      />

      {preview && <iframe title="report preview" sandbox="" srcDoc={preview} className="mb-4 h-[70vh] w-full rounded-lg bg-white" />}

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Card className="p-5">
            <p className="text-[10.5px] font-semibold uppercase tracking-[0.16em] text-mute-dim">{t('report.riskSummary')}</p>
            <div className="mt-3 flex flex-col gap-5 sm:flex-row sm:items-center">
              <div className="shrink-0">
                <Gauge value={score} label={`/ 100`} color={bandColor} />
                <p className="mt-1 text-center text-[11px] font-semibold" style={{ color: bandColor }}>
                  {band === 'high' ? t('report.highRisk') : band === 'medium' ? t('report.mediumRisk') : t('report.lowRisk')}
                </p>
              </div>
              <div className="min-w-0 flex-1">
                <h2 className="text-[17px] font-semibold text-white">
                  {total} {t('report.findingsAcross')} {tools.length} {t('report.scanners')}.
                </h2>
                <p className="mt-1.5 text-[12.5px] leading-relaxed text-slate-300">{report.executive_summary}</p>
                <div className="mt-4 grid grid-cols-4 gap-2">
                  <Mini label={t('findings.title')} value={String(total)} />
                  <Mini label={t('sev.critical')} value={String(summary.critical ?? 0)} color={SEV_COLOR.CRITICAL} />
                  <Mini label={t('report.scanners')} value={String(tools.length)} color="#2fe3e0" />
                  <Mini label={t('report.duration')} value={fmtDuration(scan.started_at, scan.completed_at)} />
                </div>
              </div>
            </div>
          </Card>

          <Card>
            <CardHead title={t('report.findingsBySeverity')} right={<Icon.activity size={15} className="text-mute-dim" />} />
            <div className="px-5 pb-5">
              <SeverityBars
                rows={(['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'] as const).map((s) => ({
                  severity: s,
                  label: t(`sev.${s.toLowerCase()}`),
                  count: summary[s.toLowerCase()] ?? 0,
                }))}
                max={Math.max(1, ...(['critical', 'high', 'medium', 'low'].map((k) => summary[k] ?? 0)))}
                unitLabel={`${total} ${t('findings.title').toLowerCase()}`}
              />
            </div>
          </Card>

          <Card>
            <CardHead title={t('report.topRisks')} right={<Icon.alert size={15} className="text-mute-dim" />} />
            <div className="divide-y divide-line-soft">
              {report.findings.slice(0, 5).map((f: any) => (
                <button
                  key={f.id}
                  onClick={() => navigate(`/findings/${f.id}`)}
                  className="flex w-full items-center gap-3 px-5 py-3 text-start hover:bg-white/[0.03]"
                >
                  <span
                    className="w-14 shrink-0 text-[10.5px] font-semibold uppercase"
                    style={{ color: SEV_COLOR[f.severity] ?? '#7c8ba1' }}
                  >
                    {t(`sev.${String(f.severity).toLowerCase()}`)}
                  </span>
                  <span className="min-w-0 flex-1 truncate text-[12.5px] text-slate-200">{f.title}</span>
                  <span className="hidden shrink-0 font-mono text-[10.5px] text-mute-dim sm:block">
                    {f.file_path}
                    {f.line_start ? `:${f.line_start}` : ''}
                  </span>
                  <Icon.chevronR size={13} className="text-mute-dim" />
                </button>
              ))}
            </div>
          </Card>
        </div>

        <div className="space-y-4">
          <Card>
            <CardHead title={t('report.scanDetails')} />
            <dl className="space-y-2 px-5 pb-5 text-[12px]">
              <Row label={t('nav.projects')} value={project?.name || '—'} />
              <Row label={t('report.target')} value={project?.sources[0]?.source_ref || '—'} />
              <Row label={t('report.started')} value={fmtDate(scan.started_at, lang)} />
              <Row label={t('report.duration')} value={fmtDuration(scan.started_at, scan.completed_at)} />
              <Row label={t('report.tools')} value={tools.map((x) => x.tool_name).join(', ') || '—'} />
            </dl>
          </Card>

          <Card>
            <CardHead title={t('report.scannerCoverage')} />
            <div className="space-y-2 px-5 pb-5">
              {tools.map((te) => (
                <div key={te.tool_name} className="flex items-center justify-between rounded-lg border border-line-soft px-3 py-2">
                  <div className="flex items-center gap-2">
                    <span className={cx('h-1.5 w-1.5 rounded-full', te.status === 'success' ? 'bg-ok' : 'bg-high')} />
                    <span className="text-[12px] text-slate-200">{te.tool_name}</span>
                  </div>
                  <span className="text-[11px] text-mute">
                    {te.findings_count} {t('findings.title').toLowerCase()}
                  </span>
                </div>
              ))}
            </div>
          </Card>

          <Card>
            <CardHead title={t('report.limitations')} />
            <p className="px-5 pb-5 text-[11.5px] leading-relaxed text-mute">{report.limitations}</p>
          </Card>

          <Card className="p-5">
            <p className="flex items-center gap-2 text-[12px] text-slate-300">
              <Icon.shield size={15} className="text-acc" />
              {t('report.generatedBy')}
            </p>
            <p className="mt-1 font-mono text-[10.5px] text-mute-dim">
              {t('findings.run')} #{scan.id.slice(0, 8)} · {fmtDate(report.generated_at, lang)}
            </p>
          </Card>
        </div>
      </div>
    </div>
  )
}

function Mini({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div className="rounded-lg border border-line-soft bg-ink-950/40 px-2 py-1.5">
      <p className="text-[9.5px] text-mute-dim">{label}</p>
      <p className="text-[14px] font-semibold" style={{ color: color || '#e6edf7' }}>
        {value}
      </p>
    </div>
  )
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-start justify-between gap-3 border-b border-line-soft pb-2 last:border-0">
      <dt className="shrink-0 text-mute">{label}</dt>
      <dd className="max-w-[62%] break-words text-end text-slate-200">{value}</dd>
    </div>
  )
}
