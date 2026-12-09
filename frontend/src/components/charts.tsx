import React from 'react'
import { SEV_COLOR } from '../lib/format'

/** Smooth area chart, no chart library. Mirrors nicely under RTL because it uses the full box. */
export function AreaChart({
  data,
  height = 210,
  color = '#2fe3e0',
  formatLabel,
}: {
  data: Array<{ day: string; count: number }>
  height?: number
  color?: string
  formatLabel: (iso: string) => string
}) {
  const w = 760
  const h = height
  const padX = 8
  const padY = 18
  const max = Math.max(4, ...data.map((d) => d.count))
  const stepX = data.length > 1 ? (w - padX * 2) / (data.length - 1) : 0
  const y = (v: number) => h - padY - (v / max) * (h - padY * 2)
  const pts = data.map((d, i) => [padX + i * stepX, y(d.count)] as const)

  const line = pts
    .map(([x, yy], i) => {
      if (i === 0) return `M ${x} ${yy}`
      const [px, py] = pts[i - 1]
      const cx = (px + x) / 2
      return `C ${cx} ${py} ${cx} ${yy} ${x} ${yy}`
    })
    .join(' ')
  const area = `${line} L ${pts[pts.length - 1][0]} ${h - padY} L ${pts[0][0]} ${h - padY} Z`

  const ticks = [0, 0.5, 1].map((f) => Math.round(max * f))
  const labelIdx = [0, Math.floor(data.length / 3), Math.floor((2 * data.length) / 3), data.length - 1]

  return (
    <div className="w-full">
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full" style={{ height }} preserveAspectRatio="none">
        <defs>
          <linearGradient id="areaFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity="0.32" />
            <stop offset="100%" stopColor={color} stopOpacity="0.02" />
          </linearGradient>
        </defs>
        {ticks.map((t) => (
          <line key={t} x1={0} x2={w} y1={y(t)} y2={y(t)} stroke="rgba(255,255,255,0.05)" strokeWidth="1" />
        ))}
        <path d={area} fill="url(#areaFill)" />
        <path d={line} fill="none" stroke={color} strokeWidth="2" vectorEffect="non-scaling-stroke" />
        {pts.map(([x, yy], i) => (
          <circle key={i} cx={x} cy={yy} r={data[i].count > 0 ? 3 : 2} fill={data[i].count > 0 ? color : '#2b3b52'} />
        ))}
      </svg>
      <div className="mt-1 flex justify-between text-[11px] text-mute-dim">
        {labelIdx.map((i) => (
          <span key={i}>{formatLabel(data[i].day)}</span>
        ))}
      </div>
    </div>
  )
}

export function Donut({
  segments,
  center,
  sub,
  size = 168,
}: {
  segments: Array<{ value: number; color: string }>
  center: string
  sub?: string
  size?: number
}) {
  const total = segments.reduce((a, s) => a + s.value, 0) || 1
  const r = 62
  const c = 2 * Math.PI * r
  let offset = 0
  return (
    <svg width={size} height={size} viewBox="0 0 160 160">
      <circle cx="80" cy="80" r={r} fill="none" stroke="rgba(255,255,255,0.06)" strokeWidth="14" />
      {segments.map((s, i) => {
        const len = (s.value / total) * c
        const el = (
          <circle
            key={i}
            cx="80"
            cy="80"
            r={r}
            fill="none"
            stroke={s.color}
            strokeWidth="14"
            strokeDasharray={`${len} ${c - len}`}
            strokeDashoffset={-offset}
            transform="rotate(-90 80 80)"
            strokeLinecap="butt"
          />
        )
        offset += len
        return el
      })}
      <text x="80" y="76" textAnchor="middle" fill="#e6edf7" fontSize="26" fontWeight="700">
        {center}
      </text>
      {sub && (
        <text x="80" y="96" textAnchor="middle" fill="#8394ad" fontSize="10">
          {sub}
        </text>
      )}
    </svg>
  )
}

export function Gauge({ value, label, color, size = 176 }: { value: number; label?: string; color: string; size?: number }) {
  const r = 62
  const circumference = Math.PI * r // half circle
  const clamped = Math.max(0, Math.min(100, value))
  const dash = (clamped / 100) * circumference
  return (
    <svg width={size} height={size * 0.66} viewBox="0 0 160 106">
      <path d="M18 88 A62 62 0 0 1 142 88" fill="none" stroke="rgba(255,255,255,0.07)" strokeWidth="12" strokeLinecap="round" />
      <path
        d="M18 88 A62 62 0 0 1 142 88"
        fill="none"
        stroke={color}
        strokeWidth="12"
        strokeLinecap="round"
        strokeDasharray={`${dash} ${circumference}`}
      />
      <text x="80" y="76" textAnchor="middle" fill="#e6edf7" fontSize="26" fontWeight="700">
        {Math.round(clamped)}
      </text>
      <text x="80" y="92" textAnchor="middle" fill="#8394ad" fontSize="10">
        {label}
      </text>
    </svg>
  )
}

export function SeverityBars({
  rows,
  max,
  unitLabel,
}: {
  rows: Array<{ severity: string; label: string; count: number }>
  max: number
  unitLabel: string
}) {
  const total = rows.reduce((a, r) => a + r.count, 0) || 1
  return (
    <div className="space-y-3">
      {rows.map((r) => (
        <div key={r.severity} className="flex items-center gap-3">
          <span className="w-16 text-[11px] font-medium" style={{ color: SEV_COLOR[r.severity] }}>
            {r.label}
          </span>
          <div className="h-2 flex-1 overflow-hidden rounded-full bg-white/[0.06]">
            <div
              className="h-full rounded-full"
              style={{ width: `${(r.count / Math.max(1, max)) * 100}%`, background: SEV_COLOR[r.severity] }}
            />
          </div>
          <span className="w-8 text-end text-xs font-semibold text-slate-200">{r.count}</span>
          <span className="w-10 text-end text-[11px] text-mute-dim">{Math.round((r.count / total) * 100)}%</span>
        </div>
      ))}
      <p className="pt-1 text-[11px] text-mute-dim">{unitLabel}</p>
    </div>
  )
}

export function MiniSpark({ values, color = '#2fe3e0' }: { values: number[]; color?: string }) {
  const w = 120
  const h = 32
  const max = Math.max(1, ...values)
  const step = values.length > 1 ? w / (values.length - 1) : w
  const d = values.map((v, i) => `${i === 0 ? 'M' : 'L'} ${i * step} ${h - (v / max) * (h - 4) - 2}`).join(' ')
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} className="opacity-80">
      <path d={d} fill="none" stroke={color} strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  )
}
