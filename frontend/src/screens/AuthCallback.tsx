import React, { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { setToken } from '../lib/api'
import { useLang } from '../lib/i18n'
import { Icon, Spinner } from '../components/ui'
import AuthShell from './AuthShell'

// Google sends the browser back here with ?token=<jwt>. The token is stored exactly
// like a password login, then the app reloads so /auth/me loads the session.
export default function AuthCallback() {
  const [params] = useSearchParams()
  const { t } = useLang()
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    const token = params.get('token')
    if (!token) {
      setFailed(true)
      return
    }
    setToken(token)
    const id = window.setTimeout(() => window.location.replace('/dashboard'), 900)
    return () => window.clearTimeout(id)
  }, [params])

  return (
    <AuthShell>
      {failed ? (
        <div className="text-center">
          <span className="mx-auto grid h-11 w-11 place-items-center rounded-xl bg-crit/12 text-crit ring-1 ring-crit/25">
            <Icon.x size={20} />
          </span>
          <h2 className="mt-4 text-[20px] font-bold text-white">{t('sso.failedTitle')}</h2>
          <p className="mt-1 text-[12.5px] text-mute">{t('sso.failedBody')}</p>
          <Link to="/login" className="mt-5 inline-block text-[12.5px] font-semibold text-acc hover:underline">
            {t('sso.backToLogin')}
          </Link>
        </div>
      ) : (
        <div className="flex flex-col items-center gap-3 py-6 text-center">
          <Spinner />
          <p className="text-[13px] text-slate-200">{t('sso.signingIn')}</p>
          <p className="text-[11.5px] text-mute-dim">{t('sso.signingInHint')}</p>
        </div>
      )}
    </AuthShell>
  )
}
