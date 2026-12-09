import React, { useEffect, useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { useLang } from '../lib/i18n'
import { API_BASE, ApiError, api } from '../lib/api'
import { Button, cx, Field, Icon, inputCls } from '../components/ui'
import AuthShell from './AuthShell'

export default function Login() {
  const { t } = useLang()
  const { login, user } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [google, setGoogle] = useState<{ enabled: boolean; reason: string | null } | null>(null)

  useEffect(() => {
    let alive = true
    api
      .googleStatus()
      .then((s) => alive && setGoogle({ enabled: s.enabled, reason: s.reason }))
      .catch(() => alive && setGoogle({ enabled: false, reason: t('auth.googleUnreachable') }))
    return () => {
      alive = false
    }
  }, [])

  if (user) return <Navigate to="/dashboard" replace />

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await login(email.trim(), password)
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.error'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthShell>
      <h2 className="text-[24px] font-bold text-white">{t('auth.welcomeBack')}</h2>
      <p className="mt-1 text-[12.5px] text-mute">{t('auth.signInSubtitle')}</p>

      <form onSubmit={submit} className="mt-6 space-y-4">
        <Field label={t('auth.email')}>
          <div className="relative">
            <span className="pointer-events-none absolute inset-y-0 start-3 grid place-items-center text-mute-dim">
              <Icon.search size={15} />
            </span>
            <input
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@company.com"
              className={cx(inputCls, 'ps-9')}
            />
          </div>
        </Field>

        <Field label={t('auth.password')}>
          <div className="relative">
            <span className="pointer-events-none absolute inset-y-0 start-3 grid place-items-center text-mute-dim">
              <Icon.lock size={15} />
            </span>
            <input
              type={show ? 'text' : 'password'}
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••••"
              className={cx(inputCls, 'ps-9 pe-10')}
            />
            <button
              type="button"
              onClick={() => setShow((v) => !v)}
              className="absolute inset-y-0 end-2 grid w-8 place-items-center text-mute-dim hover:text-slate-200"
              aria-label="toggle password"
            >
              <Icon.eye size={15} />
            </button>
          </div>
        </Field>

        <div className="flex items-center justify-between text-[12px]">
          <label className="flex items-center gap-2 text-mute">
            <input type="checkbox" defaultChecked className="h-3.5 w-3.5 accent-[#2fe3e0]" />
            {t('auth.remember')}
          </label>
          <span className="cursor-pointer text-acc/90 hover:text-acc">{t('auth.forgot')}</span>
        </div>

        {error && (
          <p className="rounded-lg border border-crit/30 bg-crit/[0.08] px-3 py-2 text-[12px] text-crit">{error}</p>
        )}

        <Button type="submit" variant="primary" size="lg" className="w-full" loading={busy}>
          {busy ? t('auth.signingIn') : t('auth.signIn')}
        </Button>
      </form>

      <div className="my-5 flex items-center gap-3 text-[10.5px] text-mute-dim">
        <span className="h-px flex-1 bg-line" />
        {t('auth.orContinue')}
        <span className="h-px flex-1 bg-line" />
      </div>

      <div className="grid grid-cols-2 gap-3">
        <button
          type="button"
          disabled
          title={t('auth.githubUnavailable')}
          className="h-10 cursor-not-allowed rounded-lg border border-line text-[13px] font-medium text-slate-300 opacity-50"
        >
          GitHub
        </button>
        <button
          type="button"
          disabled={!google?.enabled}
          title={google?.enabled ? t('auth.googleReady') : (google?.reason ?? t('auth.googleChecking'))}
          onClick={() => {
            window.location.href = `${API_BASE}/auth/google/login`
          }}
          className={cx(
            'h-10 rounded-lg border text-[13px] font-medium',
            google?.enabled
              ? 'border-line text-slate-200 hover:border-acc/40 hover:text-white'
              : 'cursor-not-allowed border-line text-slate-300 opacity-50',
          )}
        >
          Google
        </button>
      </div>

      {google && !google.enabled && (
        <p className="mt-2 rounded-lg border border-line bg-white/[0.02] px-3 py-2 text-[11.5px] leading-relaxed text-mute">
          {google.reason ?? t('auth.googleChecking')}
        </p>
      )}

      <p className="mt-6 text-center text-[12.5px] text-mute">
        {t('auth.newTo')}{' '}
        <Link to="/register" className="font-semibold text-acc hover:underline">
          {t('auth.createAccount')}
        </Link>
      </p>
    </AuthShell>
  )
}
