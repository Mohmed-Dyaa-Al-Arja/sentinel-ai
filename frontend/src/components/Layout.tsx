import React, { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { useLang } from '../lib/i18n'
import { Button, cx, Icon, Pill } from './ui'
import Tour, { hasSeenTour, tourKeyFor } from './Tour'
import Assistant from './Assistant'
import { api } from '../lib/api'

const PRIMARY = [
  { to: '/dashboard', key: 'nav.overview' },
  { to: '/projects', key: 'nav.projects' },
  { to: '/scans', key: 'nav.scans' },
  { to: '/findings', key: 'nav.findings' },
  { to: '/reports', key: 'nav.reports' },
  { to: '/status', key: 'nav.status' },
  { to: '/assistant', key: 'nav.assistant' },
  { to: '/security-analyst', key: 'nav.securityAnalyst' },
]

const SIDE_WORKSPACE = [
  { to: '/dashboard', label: 'nav.dashboard', icon: Icon.grid },
  { to: '/projects', label: 'nav.projects', icon: Icon.folder },
  { to: '/scans', label: 'nav.scans', icon: Icon.radar },
  { to: '/findings', label: 'nav.findings', icon: Icon.bug },
  { to: '/reports', label: 'nav.reports', icon: Icon.file },
  { to: '/status', label: 'nav.status', icon: Icon.activity },
  { to: '/assistant', label: 'nav.assistant', icon: Icon.spark },
  { to: '/security-analyst', label: 'nav.securityAnalyst', icon: Icon.shield },
]

const SIDE_ACCOUNT = [
  { to: '/members', label: 'nav.members', icon: Icon.users },
  { to: '/settings', label: 'nav.settings', icon: Icon.settings },
  { to: '/settings#llm', label: 'nav.apiKeys', icon: Icon.key },
]

function useProjectCount(pathname: string): number | null {
  const [count, setCount] = useState<number | null>(null)
  useEffect(() => {
    let live = true
    api.projects
      .list()
      .then((rows) => live && setCount(rows.length))
      .catch(() => live && setCount(null))
    return () => {
      live = false
    }
  }, [pathname])
  return count
}

function Logo() {
  const { t } = useLang()
  return (
    <Link to="/dashboard" className="flex items-center gap-2.5">
      <span className="grid h-9 w-9 place-items-center rounded-[10px] bg-acc/12 text-acc ring-1 ring-acc/25">
        <Icon.shield size={19} />
      </span>
      <span className="flex items-baseline gap-1.5">
        <span className="hidden text-[17px] font-bold tracking-tight text-white sm:inline">Sentinel AI</span>
        <span className="hidden rounded bg-acc/15 px-1.5 py-0.5 text-[9px] font-bold tracking-wider text-acc sm:inline">
          {t('brand.beta')}
        </span>
      </span>
    </Link>
  )
}

function LangSwitch() {
  const { lang, setLang } = useLang()
  return (
    <div className="flex items-center rounded-lg border border-line p-0.5 text-[11px] font-semibold">
      <button
        onClick={() => setLang('en')}
        className={cx('rounded-md px-2 py-1', lang === 'en' ? 'bg-acc text-[#04252a]' : 'text-mute hover:text-slate-200')}
      >
        EN
      </button>
      <button
        onClick={() => setLang('ar')}
        className={cx('rounded-md px-2 py-1', lang === 'ar' ? 'bg-acc text-[#04252a]' : 'text-mute hover:text-slate-200')}
      >
        عربي
      </button>
    </div>
  )
}

function AvatarMenu() {
  const { user, logout } = useAuth()
  const { t } = useLang()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const onDoc = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onDoc)
    return () => document.removeEventListener('mousedown', onDoc)
  }, [])
  const initials = (user?.name || 'U')
    .split(' ')
    .map((p) => p[0])
    .slice(0, 2)
    .join('')
    .toUpperCase()
  return (
    <div className="relative" ref={ref}>
      <button
        onClick={() => setOpen((v) => !v)}
        className="grid h-9 w-9 place-items-center rounded-full border border-acc/40 bg-acc/10 text-[12px] font-bold text-acc"
      >
        {initials}
      </button>
      {open && (
        <div className="absolute end-0 top-11 z-50 w-56 rounded-xl border border-line bg-ink-850 p-2 shadow-2xl">
          <div className="border-b border-line-soft px-2 pb-2">
            <p className="truncate text-sm font-semibold text-slate-100">{user?.name}</p>
            <p className="truncate text-[11px] text-mute">{user?.email}</p>
          </div>
          <button
            onClick={() => {
              setOpen(false)
              logout()
            }}
            className="mt-1 w-full rounded-lg px-2 py-2 text-start text-sm text-mute hover:bg-white/5 hover:text-slate-100"
          >
            {t('nav.signOut')}
          </button>
        </div>
      )}
    </div>
  )
}

export default function Layout() {
  const { t, lang, setLang } = useLang()
  const { user } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const projectCount = useProjectCount(location.pathname)
  const [q, setQ] = useState('')
  const [tour, setTour] = useState<string | null>(null)
  const [pickLang, setPickLang] = useState(() => !localStorage.getItem('sentinel.lang.chosen'))
  const staff = user?.role === 'owner' || user?.role === 'admin'
  const route = tourKeyFor(location.pathname)

  // First visit to a screen walks the user through it once; the help button replays it.
  useEffect(() => {
    if (pickLang) return
    if (!hasSeenTour(route)) setTour(route)
  }, [route, pickLang])

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-40 border-b border-line/80 bg-ink-950/85 backdrop-blur">
        <div className="flex h-16 items-center gap-4 px-4 sm:px-6">
          <Logo />
          <nav className="hidden items-center gap-1 xl:flex">
            {PRIMARY.map((item) => {
              const active = location.pathname.startsWith(item.to)
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={cx(
                    'rounded-lg px-3 py-2 text-[13px] font-medium transition-colors',
                    active ? 'bg-acc/12 text-acc ring-1 ring-acc/25' : 'text-mute hover:text-slate-100',
                  )}
                >
                  {t(item.key)}
                </NavLink>
              )
            })}
          </nav>
          <div className="ms-auto flex items-center gap-2.5">
            <form
              onSubmit={(e) => {
                e.preventDefault()
                navigate(`/findings${q ? `?q=${encodeURIComponent(q)}` : ''}`)
              }}
              className="relative hidden md:block xl:hidden 2xl:block"
            >
              <span className="pointer-events-none absolute inset-y-0 start-3 grid place-items-center text-mute-dim">
                <Icon.search size={15} />
              </span>
              <input
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder={t('nav.search')}
                className="h-9 w-64 rounded-lg border border-line bg-ink-900/70 ps-9 pe-3 text-[12px] text-slate-200 placeholder:text-mute-dim outline-none focus:border-acc/50"
              />
            </form>
            <button
              data-tour="help"
              onClick={() => setTour(route)}
              title={t('nav.help')}
              className="grid h-9 w-9 place-items-center rounded-lg border border-line text-mute hover:border-acc/40 hover:text-acc"
              aria-label={t('nav.help')}
            >
              <Icon.spark size={17} />
            </button>
            <LangSwitch />
            <button className="relative grid h-9 w-9 place-items-center rounded-lg border border-line text-mute hover:text-slate-100">
              <Icon.bell size={17} />
              <span className="absolute end-2 top-2 h-1.5 w-1.5 rounded-full bg-crit" />
            </button>
            <AvatarMenu />
          </div>
        </div>
        <nav className="flex gap-1 overflow-x-auto border-t border-line-soft px-3 py-2 xl:hidden">
          {(staff ? [...PRIMARY, { to: '/admin', key: 'nav.admin' }] : PRIMARY).map((item) => {
            const active = location.pathname.startsWith(item.to)
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={cx(
                  'shrink-0 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-medium',
                  active ? 'bg-acc/12 text-acc' : 'text-mute',
                )}
              >
                {t(item.key)}
              </NavLink>
            )
          })}
        </nav>
      </header>

      <div className="flex flex-1">
        <aside className="hidden w-[228px] shrink-0 flex-col border-e border-line/70 px-3 py-5 lg:flex">
          <p className="px-2 pb-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-mute-dim">
            {t('nav.workspace')}
          </p>
          <div className="space-y-0.5">
            {SIDE_WORKSPACE.map((item) => (
              <SideLink key={item.to} {...item} />
            ))}
          </div>
          <p className="px-2 pt-5 pb-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-mute-dim">
            {t('nav.account')}
          </p>
          <div className="space-y-0.5">
            {staff && <SideLink to="/admin" label="nav.admin" icon={Icon.shield} />}
            {SIDE_ACCOUNT.map((item) => (
              <SideLink key={item.to} {...item} />
            ))}
          </div>
          <div className="mt-auto rounded-xl border border-line bg-ink-850/70 p-3">
            <div className="flex items-center justify-between text-[11px]">
              <span className="font-semibold text-slate-200">{t('nav.projects')}</span>
              <span className="text-mute">{projectCount ?? '—'}</span>
            </div>
            <p className="mt-2 text-[10px] text-mute-dim">{t('nav.noLimit')}</p>
          </div>
        </aside>

        <main className="min-w-0 flex-1 px-4 py-5 sm:px-6 lg:px-7">
          <Outlet />
        </main>
      </div>

      <Assistant />
      {tour && <Tour route={tour} onClose={() => setTour(null)} />}

      {pickLang && (
        <div className="fixed inset-0 z-[80] grid place-items-center bg-ink-950/80 px-4 backdrop-blur-sm">
          <div className="w-full max-w-[420px] rounded-2xl border border-line bg-ink-900 p-6 shadow-2xl">
            <p className="text-[17px] font-bold text-white">{t('lang.chooseTitle')}</p>
            <p className="mt-1 text-[12.5px] leading-relaxed text-mute">{t('lang.chooseBody')}</p>
            <div className="mt-5 grid grid-cols-2 gap-3">
              {(['en', 'ar'] as const).map((code) => (
                <button
                  key={code}
                  onClick={() => {
                    setLang(code)
                    localStorage.setItem('sentinel.lang.chosen', code)
                    setPickLang(false)
                    setTour('dashboard')
                  }}
                  className={cx(
                    'h-12 rounded-xl border text-[14px] font-semibold',
                    lang === code ? 'border-acc/50 bg-acc/10 text-acc' : 'border-line text-slate-200 hover:border-acc/40',
                  )}
                >
                  {code === 'en' ? 'English' : 'العربية'}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function SideLink({ to, label, icon: I }: { to: string; label: string; icon: (p: { size?: number }) => React.ReactElement }) {
  const { t } = useLang()
  const { pathname } = useLocation()
  const active = pathname === to.split('#')[0]
  return (
    <NavLink
      to={to}
      className={cx(
        'group relative flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] transition-colors',
        active ? 'bg-acc/10 font-medium text-acc' : 'text-mute hover:bg-white/[0.04] hover:text-slate-200',
      )}
    >
      {active && <span className="absolute inset-y-1.5 start-0 w-[3px] rounded-full bg-acc" />}
      <I size={17} />
      <span className="truncate">{t(label)}</span>
    </NavLink>
  )
}
