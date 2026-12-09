import React, { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api, type Finding, type Scan } from '../lib/api'
import { useLang } from '../lib/i18n'
import { countsBySeverity, fmtDuration, timeAgo } from '../lib/format'
import {
  Button,
  Card,
  CardHead,
  cx,
  ErrorNote,
  Icon,
  PageHead,
  Progress,
  ScanPill,
  SeverityPill,
  Spinner,
} from '../components/ui'

const TOOL_LABEL: Record<string, string> = {
  scan_code: 'semgrep · code analysis',
  scan_dependencies: 'osv + nvd · dependencies',
  scan_secrets: 'gitleaks · secrets',
  scan_web_app: 'zap · web app (localhost)',
}

const STEPS = [
  { key: 'profiler', label: 'progress.profiler', hint: 'progress.readFiles' },
  { key: 'planner', label: 'progress.planner', hint: 'progress.pickedTools' },
  { key: 'executor', label: 'progress.executor', hint: 'progress.toolExecutions' },
  { key: 'normalizer', label: 'progress.normalizer', hint: 'progress.dedupeCvs' },
  { key: 'risk', label: 'progress.riskAnalysis', hint: 'progress.severity' },
  { key: 'recommender', label: 'progress.recommendations', hint: 'progress.fixNotes' },
] as const

function stepIndex(scan: Scan): number {
  if (scan.status === 'completed') return STEPS.length
  const s = (scan.current_step || '').toLowerCase()
  if (s.startsWith('running')) return 2
  if (s.includes('profil') || s === 'starting' || s === 'running' || s === 'queued') return s === 'queued' ? -1 : 0
  if (s.includes('plan')) return 1
  if (s.includes('execut')) return 2
  if (s.includes('normal')) return 3
  if (s.includes('risk') || s.includes('analy')) return 4
  if (s.includes('recommend')) return 5
  if (s === 'done') return STEPS.length
  return Math.min(STEPS.length - 1, Math.max(0, Math.round((scan.progress / 100) * STEPS.length) - 1))
}

export default function ScanProgress() {
  const { id = '' } = useParams()
  const { t, lang } = useLang()
  const navigate = useNavigate()
  const [fullCounts, setFullCounts] = useState<Record<string, number> | null>(null)
  const [scan, setScan] = useState<Scan | null>(null)
  const [findings, setFindings] = useState<Finding[]>([])
  const [error, setError] = useState('')
  const [cancelBusy, setCancelBusy] = useState(false)
  const [cancelNote, setCancelNote] = useState('')
  const [log, setLog] = useState<Array<{ at: string; text: string; kind: 'info' | 'ok' | 'warn' }>>([])
  const seen = useRef<Set<string>>(new Set())

  function push(text: string, kind: 'info' | 'ok' | 'warn' = 'info') {
    if (seen.current.has(text)) return
    seen.current.add(text)
    setLog((l) => [...l, { at: new Date().toISOString(), text, kind }])
  }

  useEffect(() => {
    let alive = true
    let timer: number | undefined

    async function tick() {
      try {
        const s = await api.scans.get(id)
        if (!alive) return
        setScan(s)
        if (s.status === 'queued') push('queued · waiting for a worker')
        else if (s.current_step) push(`${s.current_step}${s.progress ? ` · ${s.progress}%` : ''}`)
        for (const te of s.tool_executions) {
          push(
            `${te.tool_name} · ${te.status} · ${te.findings_count} finding(s)`,
            te.status === 'success' ? 'ok' : 'warn',
          )
        }
        if (s.status === 'cancelled') {
          push(t('progress.cancelSent'), 'warn')
        }
        if (s.status === 'completed' || s.status === 'failed' || s.status === 'cancelled') {
          if (s.status === 'completed') push('scan completed', 'ok')
          else if (s.status === 'cancelled') push('scan cancelled · findings collected so far kept', 'warn')
          else push(`scan failed${s.error_message ? `: ${s.error_message}` : ''}`, 'warn')
          const f = await api.scans.findings(id, { page_size: 100 })
          const full = await api.scans.severityCounts(id)
          if (alive) {
            setFindings(f.items)
            setFullCounts(full)
          }
          return
        }
        timer = window.setTimeout(tick, 1500)
      } catch (e) {
        if (alive) setError(t('common.error'))
      }
    }
    tick()
    return () => {
      alive = false
      if (timer) window.clearTimeout(timer)
    }
  }, [id])

  const pageCounts = useMemo(() => countsBySeverity(findings), [findings])
  const counts = (fullCounts ? { CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0, INFO: 0, ...fullCounts } : pageCounts) as typeof pageCounts
  const running = scan && (scan.status === 'running' || scan.status === 'queued')
  const idx = scan ? stepIndex(scan) : 0

  if (!scan) {
    return (
      <div className="grid h-[50vh] place-items-center">
        {error ? <ErrorNote text={error} /> : <Spinner />}
      </div>
    )
  }

  return (
    <div className="fade-in">
      <PageHead
        title={
          scan.status === 'completed'
            ? t('progress.doneTitle')
            : scan.status === 'cancelled'
              ? t('progress.cancelledTitle')
              : scan.status === 'failed'
                ? t('progress.failedTitle')
                : t('progress.title')
        }
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-[11.5px] text-mute-dim">#{scan.id.slice(0, 8)}</span>
            <span>·</span>
            <span>
              {t('progress.startedAgo')} {timeAgo(scan.started_at || scan.created_at, lang)}
            </span>
            <ScanPill status={scan.status} label={t(`scan.${scan.status}`)} />
          </span>
        }
        actions={
          running ? (
            <Button
              data-tour="cancel"
              variant="outline"
              icon={<Icon.x size={15} />}
              loading={cancelBusy}
              onClick={async () => {
                setCancelBusy(true)
                setCancelNote('')
                try {
                  await api.scans.cancel(scan.id)
                  setCancelNote(t('progress.cancelSent'))
                  push(t('progress.cancelSent'), 'warn')
                } catch (e) {
                  setCancelNote(e instanceof Error ? e.message : t('common.error'))
                } finally {
                  setCancelBusy(false)
                }
              }}
            >
              {cancelBusy ? t('progress.cancelling') : t('progress.cancel')}
            </Button>
          ) : (
            <>
              <Button variant="outline" onClick={() => navigate(`/scans/${scan.id}/findings`)}>
                {t('progress.openFindings')}
              </Button>
              {scan.report_id && (
                <Button variant="primary" onClick={() => navigate(`/scans/${scan.id}/report`)}>
                  {t('progress.viewReport')}
                </Button>
              )}
            </>
          )
        }
      />

      {(cancelNote || scan.status === 'cancelled') && (
        <div className="mb-4 rounded-xl border border-high/30 bg-high/[0.07] px-4 py-3 text-[12.5px] text-high">
          {scan.status === 'cancelled'
            ? t(scan.report_id ? 'progress.cancelledNote' : 'progress.cancelledNoteNoReport')
            : cancelNote}
        </div>
      )}

      <Card className="mb-4 px-5 py-4">
        <div className="flex items-start justify-between gap-1 overflow-x-auto pb-1">
          {STEPS.map((s, i) => {
            const done = idx > i || scan.status === 'completed'
            const active = idx === i && running
            return (
              <div key={s.key} className="flex min-w-[110px] flex-1 items-start gap-2">
                <div className="flex flex-col items-center">
                  <span
                    className={cx(
                      'grid h-8 w-8 place-items-center rounded-full border text-[11px] font-semibold',
                      done
                        ? 'border-acc bg-acc/15 text-acc'
                        : active
                          ? 'border-acc bg-acc/10 text-acc ring-4 ring-acc/10'
                          : 'border-line text-mute-dim',
                    )}
                  >
                    {done ? <Icon.check size={14} /> : i + 1}
                  </span>
                </div>
                <div className="min-w-0 pt-1">
                  <p className={cx('truncate text-[12px] font-medium', done || active ? 'text-slate-100' : 'text-mute')}>
                    {t(s.label)}
                  </p>
                  <p className="truncate text-[10.5px] text-mute-dim">{t(s.hint)}</p>
                </div>
                {i < STEPS.length - 1 && (
                  <span className={cx('mt-4 hidden h-px flex-1 sm:block', done ? 'bg-acc/50' : 'bg-line')} />
                )}
              </div>
            )
          })}
        </div>
        <div className="mt-3 flex items-center gap-3">
          <Progress value={scan.status === 'completed' ? 100 : scan.progress} />
          <span className="w-10 shrink-0 text-end text-[11.5px] font-semibold text-acc">
            {scan.status === 'completed' ? 100 : scan.progress}%
          </span>
        </div>
        <div className="mt-1.5 flex justify-between text-[10.5px] text-mute-dim">
          <span>
            {t('progress.elapsed')} {fmtDuration(scan.started_at, scan.completed_at)}
          </span>
          <span>{running ? t('progress.waiting') : t(`scan.${scan.status}`)}</span>
        </div>
      </Card>

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Card>
            <CardHead title={t('progress.liveActivity')} />
            <div className="max-h-[300px] overflow-y-auto px-5 pb-4">
              {log.length ? (
                <ul className="space-y-1.5 font-mono text-[11.5px]">
                  {log.map((l, i) => (
                    <li key={i} className="flex gap-2">
                      <span className="w-14 shrink-0 text-mute-dim">
                        {new Date(l.at).toLocaleTimeString(lang === 'ar' ? 'ar-EG' : 'en-GB', { hour12: false })}
                      </span>
                      <span
                        className={cx(
                          'mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full',
                          l.kind === 'ok' ? 'bg-ok' : l.kind === 'warn' ? 'bg-high' : 'bg-acc',
                        )}
                      />
                      <span className="text-slate-300">{l.text}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[12px] text-mute">{t('progress.noLogs')}</p>
              )}
            </div>
          </Card>

          <Card>
            <CardHead title={t('progress.toolExecutions')} />
            {scan.tool_executions.length ? (
              <div className="mb-3 flex flex-wrap items-center gap-2 px-3 text-[11.5px]">
                <span className="rounded-md border border-ok/30 bg-ok/10 px-2 py-0.5 text-ok">
                  {scan.tool_executions.filter((t) => t.status === 'success' && (t.findings_count || 0) > 0).length}{' '}
                  {t('progress.coverageRan')}
                </span>
                <span className="rounded-md border border-line bg-white/[0.04] px-2 py-0.5 text-mute">
                  {scan.tool_executions.filter((t) => t.status === 'success' && !t.findings_count).length}{' '}
                  {t('progress.coverageEmpty')}
                </span>
                {scan.tool_executions.filter((t) => t.status !== 'success').length > 0 && (
                  <span className="rounded-md border border-crit/30 bg-crit/10 px-2 py-0.5 text-crit">
                    {scan.tool_executions.filter((t) => t.status !== 'success').length} {t('progress.coverageFailed')}:{' '}
                    {scan.tool_executions
                      .filter((t) => t.status !== 'success')
                      .map((t) => t.tool_name)
                      .join(', ')}
                  </span>
                )}
              </div>
            ) : null}
            {scan.tool_executions.length ? (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[520px] text-[12.5px]">
                  <thead>
                    <tr className="text-[10.5px] uppercase tracking-wider text-mute-dim">
                      <th className="px-5 py-2 text-start font-medium">{t('findings.tool')}</th>
                      <th className="px-3 py-2 text-start font-medium">{t('findings.status')}</th>
                      <th className="px-3 py-2 text-start font-medium">{t('findings.title')}</th>
                      <th className="px-5 py-2 text-end font-medium">{t('progress.duration')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {scan.tool_executions.map((te, i) => (
                      <tr key={i} className="border-t border-line-soft">
                        <td className="px-5 py-2.5 font-mono text-[12px] text-slate-200">{te.tool_name}</td>
                        <td className="px-3 py-2.5">
                          <span className={cx('text-[11.5px]', te.status === 'success' ? 'text-ok' : 'text-high')}>
                            {t(`tool.${te.status}`)}
                          </span>
                        </td>
                        <td className="px-3 py-2.5 font-semibold text-slate-200">{te.findings_count}</td>
                        <td className="px-5 py-2.5 text-end text-mute">
                          {fmtDuration(te.started_at, te.finished_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="px-5 pb-4 text-[12px] text-mute">{t('progress.waiting')}</p>
            )}
          </Card>
        </div>

        <div className="space-y-4">
          <Card className="p-5">
            <h2 className="text-[15px] font-semibold text-slate-100">{t('progress.findingsSoFar')}</h2>
            <p className="mt-1 text-[30px] font-bold leading-none text-white">{findings.length || scan.findings_count}</p>
            <div className="mt-3 grid grid-cols-4 gap-2 text-center">
              {(['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'] as const).map((s) => (
                <div key={s} className="rounded-lg border border-line-soft bg-ink-950/40 py-2">
                  <p className="text-[15px] font-semibold" style={{ color: s === 'CRITICAL' ? '#f43f5e' : s === 'HIGH' ? '#f59e0b' : s === 'MEDIUM' ? '#facc15' : '#38bdf8' }}>
                    {counts[s]}
                  </p>
                  <p className="text-[9.5px] text-mute-dim">{t(`sev.${s.toLowerCase()}`)}</p>
                </div>
              ))}
            </div>
            <p className="mt-3 text-[11.5px] text-mute">
              {scan.status === 'completed' ? t('progress.reportReady') : t('progress.waiting')}
            </p>
            {scan.status === 'completed' && (
              <Button variant="outline" size="sm" className="mt-3 w-full" onClick={() => navigate(`/scans/${scan.id}/report`)}>
                {t('progress.viewReport')}
              </Button>
            )}
          </Card>

          <Card className="p-5">
            <h2 className="text-[15px] font-semibold text-slate-100">{t('progress.agentDecisions')}</h2>
            <ul className="mt-3 space-y-2 text-[11.5px]">
              {scan.selected_tools.length ? (
                scan.selected_tools.map((tool) => (
                  <li key={tool} className="flex items-start gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-acc" />
                    <span className="text-slate-300">{TOOL_LABEL[tool] || tool}</span>
                  </li>
                ))
              ) : (
                <li className="text-mute">{t('progress.waiting')}</li>
              )}
            </ul>
            <p className="mt-3 border-t border-line-soft pt-3 text-[10.5px] text-mute-dim">
              {scan.scan_type} · {t('progress.decisionLog')}
            </p>
          </Card>
        </div>
      </div>
    </div>
  )
}
