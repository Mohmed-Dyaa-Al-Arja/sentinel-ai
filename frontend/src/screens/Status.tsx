import React, { useEffect, useState } from 'react'
import { api, type SystemStatus } from '../lib/api'
import { useLang } from '../lib/i18n'
import { timeAgo } from '../lib/format'
import { Button, Card, CardHead, cx, ErrorNote, Icon, PageHead, Spinner } from '../components/ui'

const STATUS_TONE: Record<string, string> = {
  operational: 'text-ok border-ok/30 bg-ok/10',
  degraded: 'text-high border-high/30 bg-high/10',
  down: 'text-crit border-crit/30 bg-crit/10',
  unavailable: 'text-mute border-line bg-white/[0.04]',
  optional: 'text-mute border-line bg-white/[0.04]',
}

export default function Status() {
  const { t, lang } = useLang()
  const [data, setData] = useState<SystemStatus | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function load() {
    setBusy(true)
    setError('')
    try {
      setData(await api.system.status())
    } catch {
      setError(t('common.error'))
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    load()
    const timer = window.setInterval(load, 20000)
    return () => window.clearInterval(timer)
  }, [])

  if (!data) {
    return (
      <div className="grid h-[50vh] place-items-center">
        {error ? <ErrorNote text={error} onRetry={load} retryLabel={t('common.retry')} /> : <Spinner />}
      </div>
    )
  }

  const ok = data.status === 'operational'
  const counted = data.components.filter((c) => !c.optional)
  const optional = data.components.filter((c) => c.optional)
  const percent = data.health?.percent ?? (counted.length
    ? Math.round((counted.filter((c) => c.status === 'operational').length / counted.length) * 100)
    : 100)

  return (
    <div className="fade-in">
      <PageHead
        title={t('status.title')}
        subtitle={
          <span className="flex items-center gap-2">
            <span className={cx('h-2 w-2 rounded-full', ok ? 'bg-ok' : 'bg-high')} />
            {ok ? t('status.allOk') : t('status.degraded')} · {t('status.checkedAt')} {timeAgo(data.checked_at, lang)}
          </span>
        }
        actions={
          <Button variant="outline" icon={<Icon.refresh size={15} />} onClick={load} loading={busy}>
            {t('status.refresh')}
          </Button>
        }
      />

      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHead
            title={t('status.serviceHealth')}
            right={
              <span className="text-[11px] text-mute">
                {counted.length} {t('status.components')}
                {optional.length > 0 ? ` · ${optional.length} ${t('status.optionalLower')}` : ''}
              </span>
            }
          />
          <div className="divide-y divide-line-soft">
            {data.components.map((c) => (
              <div key={c.key} className="flex flex-wrap items-center gap-3 px-5 py-3">
                <span className={cx('h-2 w-2 shrink-0 rounded-full', c.status === 'operational' ? 'bg-ok' : c.status === 'unavailable' ? 'bg-mute-dim' : 'bg-high')} />
                <div className="min-w-0 flex-1">
                  <p className="text-[13px] font-medium text-slate-100">{c.label}</p>
                  <p className="truncate text-[11px] text-mute-dim">{c.detail}</p>
                </div>
                {c.latency_ms !== null && (
                  <span className="font-mono text-[11px] text-mute">{c.latency_ms} ms</span>
                )}
                <span className={cx('rounded-md border px-2 py-0.5 text-[10.5px] font-medium', STATUS_TONE[c.status] ?? STATUS_TONE.unavailable)}>
                  {c.status === 'operational'
                    ? t('status.operational')
                    : c.status === 'optional'
                      ? t('status.optional')
                      : c.status === 'unavailable'
                        ? t('status.unavailable')
                        : c.status === 'down'
                          ? t('status.down')
                          : t('status.degradedLabel')}
                </span>
              </div>
            ))}
          </div>
        </Card>

        <div className="space-y-4">
          <Card className="p-5">
            <p className="text-[11px] text-mute">{t('status.overall')}</p>
            <p className="mt-1 text-[32px] font-bold leading-none text-white">{percent}%</p>
            <span className={cx('mt-2 inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[10.5px]', ok ? STATUS_TONE.operational : STATUS_TONE.degraded)}>
              {ok ? t('status.operational') : t('status.degradedLabel')}
            </span>
            <p className="mt-3 text-[11px] text-mute-dim">
              {counted.filter((c) => c.status === 'operational').length} / {counted.length} {t('status.componentsRequired')}
              {optional.length > 0 ? ` · ${t('status.optionalNotCounted')}` : ''}
            </p>
          </Card>

          <Card className="p-5">
            <p className="text-[11px] text-mute">{t('status.llmProviders')}</p>
            <div className="mt-2 flex items-center justify-between">
              <span className="text-[13px] font-medium text-slate-100">{data.llm.provider || t('status.notConfigured')}</span>
              {data.llm.configured ? (
                <code className="rounded bg-white/[0.06] px-2 py-0.5 font-mono text-[11px] text-acc">{data.llm.masked}</code>
              ) : (
                <span className="text-[11px] text-mute-dim">{t('status.notConfigured')}</span>
              )}
            </div>
            <p className="mt-2 text-[10.5px] text-mute-dim">{t('llm.securityNote')}</p>
          </Card>

          <Card className="p-5">
            <p className="text-[11px] text-mute">{t('status.stats')}</p>
            <dl className="mt-2 space-y-1.5 text-[12px]">
              <Line label={t('status.projectsTotal')} value={String(data.stats.projects)} />
              <Line label={t('status.scansTotal')} value={String(data.stats.scans_total)} />
              <Line label={t('dash.scans30')} value={String(data.stats.scans_30d)} />
              <Line label={t('status.openFindings')} value={String(data.stats.findings_open)} />
              <Line label={t('status.lastScan')} value={timeAgo(data.stats.last_scan_at, lang)} />
            </dl>
          </Card>

          <Card className="p-5">
            <p className="text-[11px] text-mute">{t('status.agentUrl')}</p>
            <p className="mt-1 break-all font-mono text-[11px] text-slate-300">{data.agent.url || '—'}</p>
            <p className="mt-1 text-[11px] text-mute-dim">{data.agent.detail}</p>
          </Card>
        </div>
      </div>
    </div>
  )
}

function Line({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between border-b border-line-soft pb-1.5 last:border-0">
      <dt className="text-mute">{label}</dt>
      <dd className="font-semibold text-slate-200">{value}</dd>
    </div>
  )
}
