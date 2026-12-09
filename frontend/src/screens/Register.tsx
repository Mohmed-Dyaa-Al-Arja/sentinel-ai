import React, { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { useLang } from '../lib/i18n'
import { ApiError } from '../lib/api'
import { Button, cx, Field, inputCls } from '../components/ui'
import AuthShell from './AuthShell'

export default function Register() {
  const { t } = useLang()
  const { register, user } = useAuth()
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  if (user) return <Navigate to="/dashboard" replace />

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (password !== confirm) {
      setError(t('auth.passwordMismatch'))
      return
    }
    setBusy(true)
    setError('')
    try {
      await register(name.trim(), email.trim(), password)
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.error'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthShell>
      <h2 className="text-[24px] font-bold text-white">{t('auth.createTitle')}</h2>
      <p className="mt-1 text-[12.5px] text-mute">{t('auth.createSubtitle')}</p>

      <form onSubmit={submit} className="mt-6 space-y-4">
        <Field label={t('auth.name')}>
          <input
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Mohamed Al-Arja"
            className={inputCls}
            autoComplete="name"
          />
        </Field>
        <Field label={t('auth.email')}>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@company.com"
            className={inputCls}
            autoComplete="email"
          />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t('auth.password')} hint="8+ characters">
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={inputCls}
              autoComplete="new-password"
            />
          </Field>
          <Field label={t('auth.confirmPassword')}>
            <input
              type="password"
              required
              minLength={8}
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              className={cx(inputCls)}
              autoComplete="new-password"
            />
          </Field>
        </div>

        {error && (
          <p className="rounded-lg border border-crit/30 bg-crit/[0.08] px-3 py-2 text-[12px] text-crit">{error}</p>
        )}

        <Button type="submit" variant="primary" size="lg" className="w-full" loading={busy}>
          {busy ? t('auth.creating') : t('auth.createBtn')}
        </Button>
      </form>

      <p className="mt-6 text-center text-[12.5px] text-mute">
        {t('auth.haveAccount')}{' '}
        <Link to="/login" className="font-semibold text-acc hover:underline">
          {t('auth.signInLink')}
        </Link>
      </p>
    </AuthShell>
  )
}
