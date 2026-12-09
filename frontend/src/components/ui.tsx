import React from 'react'

export const cx = (...c: Array<string | false | null | undefined>) => c.filter(Boolean).join(' ')

/* ---------------------------------- icons --------------------------------- */

type IconProps = { className?: string; size?: number }
const S = ({ size = 18, className, children }: IconProps & { children: React.ReactNode }) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.7"
    strokeLinecap="round"
    strokeLinejoin="round"
    className={className}
    aria-hidden="true"
  >
    {children}
  </svg>
)

export const Icon = {
  shield: (p: IconProps) => (
    <S {...p}>
      <path d="M12 3l7 3.5v5.2c0 4.4-3 7.7-7 9.3-4-1.6-7-4.9-7-9.3V6.5L12 3z" />
    </S>
  ),
  grid: (p: IconProps) => (
    <S {...p}>
      <rect x="3" y="3" width="7" height="7" rx="1.5" />
      <rect x="14" y="3" width="7" height="7" rx="1.5" />
      <rect x="3" y="14" width="7" height="7" rx="1.5" />
      <rect x="14" y="14" width="7" height="7" rx="1.5" />
    </S>
  ),
  folder: (p: IconProps) => (
    <S {...p}>
      <path d="M3 7a2 2 0 0 1 2-2h4l2 2h6a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z" />
    </S>
  ),
  radar: (p: IconProps) => (
    <S {...p}>
      <circle cx="12" cy="12" r="9" />
      <circle cx="12" cy="12" r="4" />
      <path d="M12 12l5-3" />
    </S>
  ),
  bug: (p: IconProps) => (
    <S {...p}>
      <path d="M9 4l1.5 2M15 4l-1.5 2" />
      <rect x="7" y="7" width="10" height="11" rx="5" />
      <path d="M3 11h3M18 11h3M3 16h3M18 16h3M12 18v3" />
    </S>
  ),
  file: (p: IconProps) => (
    <S {...p}>
      <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5z" />
      <path d="M14 3v5h5M9 13h6M9 17h4" />
    </S>
  ),
  activity: (p: IconProps) => (
    <S {...p}>
      <path d="M3 12h4l2.5-6 4 12L16 12h5" />
    </S>
  ),
  settings: (p: IconProps) => (
    <S {...p}>
      <circle cx="12" cy="12" r="3" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </S>
  ),
  users: (p: IconProps) => (
    <S {...p}>
      <circle cx="9" cy="8" r="3.2" />
      <path d="M3.5 20c.6-3.4 2.9-5 5.5-5s4.9 1.6 5.5 5" />
      <path d="M16 5.5a3 3 0 0 1 0 5.6M17.5 20c-.2-1.6-.6-2.9-1.4-3.9" />
    </S>
  ),
  key: (p: IconProps) => (
    <S {...p}>
      <circle cx="8" cy="15" r="3.5" />
      <path d="M10.5 12.5L20 3M17 6l2 2M14.5 8.5l2 2" />
    </S>
  ),
  bell: (p: IconProps) => (
    <S {...p}>
      <path d="M18 15V10a6 6 0 1 0-12 0v5l-2 3h16l-2-3z" />
      <path d="M10 21h4" />
    </S>
  ),
  search: (p: IconProps) => (
    <S {...p}>
      <circle cx="11" cy="11" r="6.5" />
      <path d="M16 16l4 4" />
    </S>
  ),
  plus: (p: IconProps) => (
    <S {...p}>
      <path d="M12 5v14M5 12h14" />
    </S>
  ),
  upload: (p: IconProps) => (
    <S {...p}>
      <path d="M12 16V4M7 9l5-5 5 5" />
      <path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" />
    </S>
  ),
  check: (p: IconProps) => (
    <S {...p}>
      <path d="M4 12.5l5 5L20 6.5" />
    </S>
  ),
  x: (p: IconProps) => (
    <S {...p}>
      <path d="M6 6l12 12M18 6L6 18" />
    </S>
  ),
  chevronR: (p: IconProps) => (
    <S {...p}>
      <path d="M9 5l7 7-7 7" />
    </S>
  ),
  chevronL: (p: IconProps) => (
    <S {...p}>
      <path d="M15 5l-7 7 7 7" />
    </S>
  ),
  arrowLeft: (p: IconProps) => (
    <S {...p}>
      <path d="M19 12H5M11 6l-6 6 6 6" />
    </S>
  ),
  alert: (p: IconProps) => (
    <S {...p}>
      <path d="M12 3.5L21 20H3l9-16.5z" />
      <path d="M12 10v4M12 17.2v.1" />
    </S>
  ),
  code: (p: IconProps) => (
    <S {...p}>
      <path d="M9 7l-5 5 5 5M15 7l5 5-5 5" />
    </S>
  ),
  lock: (p: IconProps) => (
    <S {...p}>
      <rect x="4.5" y="10" width="15" height="10" rx="2" />
      <path d="M8 10V7a4 4 0 0 1 8 0v3" />
    </S>
  ),
  eye: (p: IconProps) => (
    <S {...p}>
      <path d="M2.5 12S6 6.5 12 6.5 21.5 12 21.5 12 18 17.5 12 17.5 2.5 12 2.5 12z" />
      <circle cx="12" cy="12" r="2.6" />
    </S>
  ),
  wifi: (p: IconProps) => (
    <S {...p}>
      <path d="M4 9a12 12 0 0 1 16 0M7 12.5a8 8 0 0 1 10 0M10 16a4 4 0 0 1 4 0" />
      <circle cx="12" cy="19" r="1" />
    </S>
  ),
  refresh: (p: IconProps) => (
    <S {...p}>
      <path d="M20 12a8 8 0 1 1-2.4-5.7M20 4v5h-5" />
    </S>
  ),
  trash: (p: IconProps) => (
    <S {...p}>
      <path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v5M14 11v5" />
    </S>
  ),
  download: (p: IconProps) => (
    <S {...p}>
      <path d="M12 4v11M7 10l5 5 5-5" />
      <path d="M4 19h16" />
    </S>
  ),
  play: (p: IconProps) => (
    <S {...p}>
      <path d="M7 4.5l12 7.5-12 7.5v-15z" />
    </S>
  ),
  sliders: (p: IconProps) => (
    <S {...p}>
      <path d="M4 7h10M18 7h2M4 17h4M12 17h8" />
      <circle cx="16" cy="7" r="2" />
      <circle cx="10" cy="17" r="2" />
    </S>
  ),
  clock: (p: IconProps) => (
    <S {...p}>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 7.5V12l3 2" />
    </S>
  ),
  spark: (p: IconProps) => (
    <S {...p}>
      <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3z" />
    </S>
  ),
}

/* --------------------------------- surfaces -------------------------------- */

export function Card({
  className,
  children,
  ...rest
}: React.HTMLAttributes<HTMLDivElement> & { children: React.ReactNode }) {
  return (
    <div className={cx('card', className)} {...rest}>
      {children}
    </div>
  )
}

export function CardHead({ title, right, sub }: { title: string; right?: React.ReactNode; sub?: string }) {
  return (
    <div className="flex items-start justify-between gap-3 px-5 pt-4 pb-3">
      <div>
        <h2 className="text-[15px] font-semibold text-slate-100">{title}</h2>
        {sub && <p className="mt-0.5 text-xs text-mute">{sub}</p>}
      </div>
      {right}
    </div>
  )
}

/* --------------------------------- controls -------------------------------- */

type BtnProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'ghost' | 'outline' | 'danger' | 'subtle'
  size?: 'sm' | 'md' | 'lg'
  icon?: React.ReactNode
  loading?: boolean
}

export function Button({ variant = 'outline', size = 'md', icon, loading, className, children, ...rest }: BtnProps) {
  const base =
    'inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap'
  const sizes = { sm: 'h-8 px-3 text-xs', md: 'h-10 px-4 text-sm', lg: 'h-12 px-5 text-[15px]' }[size]
  const variants = {
    primary: 'bg-acc text-[#04252a] hover:bg-[#57ecea] shadow-[0_0_24px_-8px_rgba(47,227,224,.8)]',
    outline: 'border border-line text-slate-200 hover:bg-white/[0.04]',
    ghost: 'text-mute hover:text-slate-100 hover:bg-white/[0.04]',
    subtle: 'bg-white/[0.06] text-slate-100 hover:bg-white/[0.1]',
    danger: 'border border-crit/40 text-crit hover:bg-crit/10',
  }[variant]
  return (
    <button className={cx(base, sizes, variants, className)} disabled={loading || rest.disabled} {...rest}>
      {loading ? <span className="spin h-4 w-4 rounded-full border-2 border-current border-t-transparent" /> : icon}
      {children}
    </button>
  )
}

export function Field({
  label,
  hint,
  error,
  children,
}: {
  label?: string
  hint?: string
  error?: string
  children: React.ReactNode
}) {
  return (
    <label className="block">
      {label && <span className="mb-1.5 block text-xs font-medium text-mute">{label}</span>}
      {children}
      {hint && !error && <span className="mt-1 block text-[11px] text-mute-dim">{hint}</span>}
      {error && <span className="mt-1 block text-[11px] text-crit">{error}</span>}
    </label>
  )
}

export const inputCls =
  'w-full rounded-lg border border-line bg-ink-950/60 px-3 py-2.5 text-sm text-slate-100 placeholder:text-mute-dim outline-none transition-colors focus:border-acc/60 focus:ring-2 focus:ring-acc/15'

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={cx(inputCls, props.className)} />
}

export function Select(props: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      {...props}
      className={cx(inputCls, 'appearance-none bg-[right_0.75rem_center] pr-9', props.className)}
    />
  )
}

export function Toggle({ on, onChange }: { on: boolean; onChange: (v: boolean) => void }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      onClick={() => onChange(!on)}
      className={cx(
        'relative h-6 w-11 shrink-0 rounded-full transition-colors',
        on ? 'bg-acc' : 'bg-white/15',
      )}
    >
      <span
        className={cx(
          'absolute top-0.5 h-5 w-5 rounded-full bg-white transition-all',
          on ? 'start-[22px]' : 'start-0.5',
        )}
      />
    </button>
  )
}

/* ---------------------------------- status -------------------------------- */

const SEV_STYLE: Record<string, string> = {
  CRITICAL: 'bg-crit/15 text-crit border-crit/30',
  HIGH: 'bg-high/15 text-high border-high/30',
  MEDIUM: 'bg-med/15 text-med border-med/30',
  LOW: 'bg-low/15 text-low border-low/30',
  INFO: 'bg-white/10 text-slate-300 border-white/15',
}

export function SeverityPill({ severity, label }: { severity: string; label: string }) {
  return (
    <span
      className={cx(
        'inline-flex h-6 min-w-[64px] items-center justify-center rounded-md border px-2 text-[11px] font-semibold',
        SEV_STYLE[severity] ?? SEV_STYLE.INFO,
      )}
    >
      {label}
    </span>
  )
}

const SCAN_STYLE: Record<string, string> = {
  completed: 'bg-ok/12 text-ok border-ok/25',
  running: 'bg-acc/12 text-acc border-acc/25',
  queued: 'bg-white/10 text-slate-300 border-white/15',
  failed: 'bg-crit/12 text-crit border-crit/25',
  cancelled: 'bg-high/12 text-high border-high/25',
}

export function ScanPill({ status, label }: { status: string; label: string }) {
  return (
    <span
      className={cx(
        'inline-flex h-6 items-center rounded-md border px-2 text-[11px] font-medium',
        SCAN_STYLE[status] ?? SCAN_STYLE.queued,
      )}
    >
      {label}
    </span>
  )
}

export function Pill({ children, tone = 'muted' }: { children: React.ReactNode; tone?: 'muted' | 'acc' | 'warn' | 'ok' }) {
  const tones = {
    muted: 'border-line text-mute',
    acc: 'border-acc/30 text-acc bg-acc/10',
    warn: 'border-high/30 text-high bg-high/10',
    ok: 'border-ok/30 text-ok bg-ok/10',
  }[tone]
  return (
    <span className={cx('inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium', tones)}>
      {children}
    </span>
  )
}

export function Progress({ value, tone = 'acc' }: { value: number; tone?: 'acc' | 'crit' | 'high' }) {
  const colors = { acc: 'bg-acc', crit: 'bg-crit', high: 'bg-high' }[tone]
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.07]">
      <div className={cx('h-full rounded-full transition-all duration-500', colors)} style={{ width: `${Math.max(2, Math.min(100, value))}%` }} />
    </div>
  )
}

export function Spinner({ className }: { className?: string }) {
  return (
    <span
      className={cx('spin inline-block h-5 w-5 rounded-full border-2 border-acc/30 border-t-acc', className)}
      aria-label="loading"
    />
  )
}

export function Empty({ text, action }: { text: string; action?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-14 text-center">
      <div className="grid h-11 w-11 place-items-center rounded-xl border border-line text-mute-dim">
        <Icon.file size={20} />
      </div>
      <p className="max-w-sm text-sm text-mute">{text}</p>
      {action}
    </div>
  )
}

export function ErrorNote({ text, onRetry, retryLabel }: { text: string; onRetry?: () => void; retryLabel?: string }) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-lg border border-crit/30 bg-crit/[0.07] px-4 py-3 text-sm text-crit">
      <span className="flex items-center gap-2">
        <Icon.alert size={16} />
        {text}
      </span>
      {onRetry && (
        <button className="text-xs font-semibold underline" onClick={onRetry}>
          {retryLabel}
        </button>
      )}
    </div>
  )
}

export function PageHead({
  title,
  subtitle,
  actions,
  crumbs,
}: {
  title: React.ReactNode
  subtitle?: React.ReactNode
  actions?: React.ReactNode
  crumbs?: React.ReactNode
}) {
  return (
    <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
      <div className="min-w-0">
        {crumbs && <div className="mb-2 flex items-center gap-1.5 text-xs text-mute-dim">{crumbs}</div>}
        <h1 className="text-[26px] font-bold leading-tight tracking-tight text-white">{title}</h1>
        {subtitle && <div className="mt-1 text-[13px] text-mute">{subtitle}</div>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  )
}
