import type { Finding, Scan } from './api'

export const SEVERITIES = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW', 'INFO'] as const
export type Severity = (typeof SEVERITIES)[number]

export const SEV_COLOR: Record<string, string> = {
  CRITICAL: '#f43f5e',
  HIGH: '#f59e0b',
  MEDIUM: '#facc15',
  LOW: '#38bdf8',
  INFO: '#7c8ba1',
}

export const SEV_WEIGHT: Record<string, number> = { CRITICAL: 10, HIGH: 7, MEDIUM: 4, LOW: 1.5, INFO: 0.5 }

/** The backend stores either a score ("9.8") or a vector ("CVSS:3.1/AV:N/..."); only scores display. */
export function cvssScore(v: string | null | undefined): string {
  if (!v) return ''
  const m = /^\s*(\d+(?:\.\d+)?)\s*$/.exec(v)
  return m ? m[1] : ''
}

export function sevLabelKey(sev: string) {
  return `sev.${sev.toLowerCase()}`
}

/** 0-100 risk score from the open findings, weighted by severity. */
export function riskScore(findings: Finding[]): number {
  if (!findings.length) return 0
  const total = findings.reduce((a, f) => a + (SEV_WEIGHT[f.severity] ?? 0.5), 0)
  const avg = total / findings.length
  return Math.min(99, Math.round(avg * 6 + Math.min(45, findings.length * 1.1)))
}

/** Same weighting, but from aggregated counts (no per-finding list needed). */
export function riskScoreFromCounts(counts: Record<string, number>): number {
  const total = Object.values(counts).reduce((a, b) => a + b, 0)
  if (!total) return 0
  const weighted = Object.entries(counts).reduce((a, [sev, n]) => a + (SEV_WEIGHT[sev] ?? 0.5) * n, 0)
  return Math.min(99, Math.round((weighted / total) * 6 + Math.min(45, total * 1.1)))
}

export function riskBand(score: number): 'high' | 'medium' | 'low' | 'none' {
  if (score >= 65) return 'high'
  if (score >= 35) return 'medium'
  if (score > 0) return 'low'
  return 'none'
}

export function countsBySeverity(findings: Finding[]): Record<string, number> {
  const out: Record<string, number> = { CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0, INFO: 0 }
  for (const f of findings) out[f.severity] = (out[f.severity] ?? 0) + 1
  return out
}

export function timeAgo(iso: string | null | undefined, lang: 'en' | 'ar'): string {
  if (!iso) return '—'
  const then = new Date(iso).getTime()
  const diff = Math.max(0, Date.now() - then)
  const m = Math.floor(diff / 60000)
  if (lang === 'ar') {
    if (m < 1) return 'الآن'
    if (m < 60) return `قبل ${m} دقيقة`
    const h = Math.floor(m / 60)
    if (h < 24) return `قبل ${h} ساعة`
    const d = Math.floor(h / 24)
    return `قبل ${d} يوم`
  }
  if (m < 1) return 'just now'
  if (m < 60) return `${m} min ago`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h} h ago`
  const d = Math.floor(h / 24)
  return `${d} d ago`
}

export function fmtDate(iso: string | null | undefined, lang: 'en' | 'ar'): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleString(lang === 'ar' ? 'ar-EG' : 'en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function fmtDuration(startIso: string | null, endIso: string | null): string {
  if (!startIso) return '—'
  const end = endIso ? new Date(endIso).getTime() : Date.now()
  const s = Math.max(0, Math.round((end - new Date(startIso).getTime()) / 1000))
  if (s < 60) return `${s}s`
  return `${Math.floor(s / 60)}m ${s % 60}s`
}

/** Findings per day over the last `days` days, from the scans we already loaded. */
export function findingsPerDay(scans: Scan[], days = 14): Array<{ day: string; count: number }> {
  const out: Array<{ day: string; count: number }> = []
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(today.getTime() - i * 86400000)
    const next = d.getTime() + 86400000
    const count = scans
      .filter((s) => {
        const t = new Date(s.created_at).getTime()
        return t >= d.getTime() && t < next
      })
      .reduce((a, s) => a + s.findings_count, 0)
    out.push({ day: d.toISOString(), count })
  }
  return out
}

export function exportFindingsCsv(findings: Finding[]) {
  const head = ['severity', 'title', 'tool', 'category', 'cwe', 'cve', 'cvss', 'file', 'line', 'status', 'recommendation']
  const esc = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`
  const rows = findings.map((f) =>
    [
      f.severity,
      f.title,
      f.source_tool,
      f.category,
      f.cwe,
      f.cve,
      f.cvss,
      f.file_path,
      f.line_start,
      f.status,
      f.recommendation,
    ]
      .map(esc)
      .join(','),
  )
  return [head.join(','), ...rows].join('\n')
}
