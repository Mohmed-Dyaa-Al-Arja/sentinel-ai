import React, { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, type Finding } from '../lib/api'
import { useLang } from '../lib/i18n'
import { cvssScore, SEV_COLOR } from '../lib/format'
import { Button, Card, CardHead, cx, ErrorNote, Icon, PageHead, SeverityPill, Spinner } from '../components/ui'
import { Gauge } from '../components/charts'

export default function FindingDetail() {
  const { id = '' } = useParams()
  const { t } = useLang()
  const navigate = useNavigate()
  const [f, setF] = useState<Finding | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.findings
      .get(id)
      .then(setF)
      .catch(() => setError(t('detail.notFound')))
  }, [id])

  async function setStatus(status: string) {
    if (!f) return
    setBusy(true)
    try {
      setF(await api.findings.setStatus(f.id, status))
    } finally {
      setBusy(false)
    }
  }

  if (error) {
    return <ErrorNote text={error} onRetry={() => navigate('/findings')} retryLabel={t('detail.back')} />
  }
  if (!f) {
    return (
      <div className="grid h-[50vh] place-items-center">
        <Spinner />
      </div>
    )
  }

  const cvss = Number(cvssScore(f.cvss) || 0)
  const gaugeValue = cvss ? cvss * 10 : f.severity === 'CRITICAL' ? 92 : f.severity === 'HIGH' ? 72 : f.severity === 'MEDIUM' ? 45 : 20
  const gaugeColor = SEV_COLOR[f.severity]

  return (
    <div className="fade-in">
      <PageHead
        crumbs={
          <>
            <Link to="/findings" className="hover:text-slate-300">
              {t('findings.title')}
            </Link>
            <Icon.chevronR size={12} />
            <span className="font-mono text-mute">{f.id.slice(0, 8)}</span>
          </>
        }
        title={<span className="text-[24px]">{f.title}</span>}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <SeverityPill severity={f.severity} label={t(`sev.${f.severity.toLowerCase()}`)} />
            {cvssScore(f.cvss) && (
              <span
                className="rounded-md border px-2 py-0.5 text-[11px] font-semibold"
                style={{ borderColor: `${gaugeColor}55`, color: gaugeColor }}
              >
                CVSS {cvssScore(f.cvss)}
              </span>
            )}
            <span className="font-mono text-[11.5px] text-mute-dim">
              {[f.cwe, f.cve, f.source_tool].filter(Boolean).join(' · ')}
            </span>
          </span>
        }
        actions={
          <>
            <Button
              variant="primary"
              icon={<Icon.check size={15} />}
              loading={busy}
              onClick={() => setStatus(f.status === 'fixed' ? 'open' : 'fixed')}
            >
              {t('detail.markFixed')}
            </Button>
            <Button variant="outline" onClick={() => setStatus(f.status === 'triaged' ? 'open' : 'triaged')} loading={busy}>
              {t('detail.triage')}
            </Button>
          </>
        }
      />

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Card>
            <CardHead title={t('detail.description')} right={<span className="text-[11px] text-mute">{f.category}</span>} />
            <div className="px-5 pb-5">
              <p className="text-[13px] leading-relaxed text-slate-300">
                {f.description || t('detail.noRecommendation')}
              </p>
              {f.references?.length ? (
                <div className="mt-3 space-y-1">
                  {f.references.slice(0, 3).map((r) => (
                    <a
                      key={r}
                      href={r}
                      target="_blank"
                      rel="noreferrer"
                      className="block truncate text-[11.5px] text-acc hover:underline"
                    >
                      {r}
                    </a>
                  ))}
                </div>
              ) : null}
            </div>
          </Card>

          <Card>
            <CardHead title={t('detail.evidence')} right={<span className="font-mono text-[11px] text-mute">{f.file_path}</span>} />
            <div className="px-5 pb-5">
              {f.evidence ? (
                <pre className="overflow-x-auto rounded-lg border border-line bg-ink-950/70 p-3 font-mono text-[11.5px] leading-relaxed text-slate-300">
                  <span className="me-3 inline-block select-none text-mute-dim">{f.line_start ?? ''}</span>
                  {f.evidence}
                </pre>
              ) : (
                <p className="text-[12px] text-mute">{t('detail.noEvidence')}</p>
              )}
            </div>
          </Card>

          <Card>
            <CardHead title={t('detail.remediation')} right={<Icon.shield size={15} className="text-mute-dim" />} />
            <div className="px-5 pb-5">
              <p className="text-[13px] leading-relaxed text-slate-300">
                {f.recommendation || t('detail.noRecommendation')}
              </p>
            </div>
          </Card>
        </div>

        <div className="space-y-4">
          <Card>
            <CardHead title={t('detail.risk')} right={<span className="text-[10.5px] text-mute-dim">CVSS</span>} />
            <div className="flex flex-col items-center pb-5">
              <Gauge
                value={gaugeValue}
                label={cvss ? `${cvss} / 10` : t(`sev.${f.severity.toLowerCase()}`)}
                color={gaugeColor}
              />
            </div>
          </Card>

          <Card>
            <CardHead title={t('detail.details')} />
            <dl className="space-y-2.5 px-5 pb-5 text-[12px]">
              <Row label={t('detail.category')} value={f.category} />
              <Row label={t('detail.tool')} value={f.source_tool} mono />
              <Row label={t('detail.file')} value={`${f.file_path ?? '—'}${f.line_start ? `:${f.line_start}` : ''}`} mono />
              {f.cwe && <Row label="CWE" value={f.cwe} mono />}
              {f.cve && <Row label="CVE" value={f.cve} mono />}
            </dl>
            <div className="px-5 pb-5">
              <p className="mb-1.5 text-[11px] text-mute-dim">{t('detail.statusLabel')}</p>
              <select
                value={f.status}
                onChange={(e) => setStatus(e.target.value)}
                disabled={busy}
                className="h-10 w-full rounded-lg border border-line bg-ink-950/60 px-2.5 text-[12.5px] text-slate-200"
              >
                {['open', 'triaged', 'fixed', 'accepted'].map((s) => (
                  <option key={s} value={s}>
                    {t(`status.${s}`)}
                  </option>
                ))}
              </select>
            </div>
          </Card>
        </div>
      </div>
    </div>
  )
}

function Row({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-start justify-between gap-3 border-b border-line-soft pb-2 last:border-0">
      <dt className="text-mute">{label}</dt>
      <dd className={cx('max-w-[62%] break-words text-end text-slate-200', mono && 'font-mono text-[11px]')}>{value}</dd>
    </div>
  )
}
