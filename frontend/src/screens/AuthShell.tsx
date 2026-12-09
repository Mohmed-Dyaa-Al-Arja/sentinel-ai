import React from 'react'
import { useLang } from '../lib/i18n'
import { Icon } from '../components/ui'

/** Split auth layout: brand panel on one side, the form card on the other. Mirrors under RTL. */
export default function AuthShell({ children }: { children: React.ReactNode }) {
  const { t, lang } = useLang()
  const bullets = [
    { icon: <Icon.code size={17} />, text: t('auth.bullet1') },
    { icon: <Icon.eye size={17} />, text: t('auth.bullet2') },
    { icon: <Icon.alert size={17} />, text: t('auth.bullet3') },
  ]
  return (
    <div className="flex min-h-[100dvh] flex-col lg:h-[100dvh] lg:min-h-0 lg:flex-row lg:overflow-hidden">
      <section className="relative hidden min-h-0 flex-1 flex-col justify-between overflow-y-auto border-e border-line/60 px-8 py-8 lg:flex lg:px-14 lg:py-10">
        <div className="grid-lines pointer-events-none absolute inset-0 opacity-40" />
        <div className="pointer-events-none absolute -start-24 top-1/3 h-72 w-72 rounded-full bg-acc/10 blur-3xl" />
        <div className="relative">
          <div className="flex items-center gap-2.5">
            <span className="grid h-10 w-10 place-items-center rounded-xl bg-acc/12 text-acc ring-1 ring-acc/25">
              <Icon.shield size={21} />
            </span>
            <div>
              <p className="text-[17px] font-bold leading-none text-white">Sentinel AI</p>
              <p className="mt-1 text-[9.5px] font-semibold tracking-[0.18em] text-mute-dim">{t('brand.tagline')}</p>
            </div>
          </div>
        </div>

        <div className="relative mt-14 max-w-[520px] lg:mt-0">
          <h1 className="text-[38px] font-extrabold leading-[1.12] tracking-tight text-white lg:text-[44px]">
            {t('auth.heroTitle1')}
            <br />
            {t('auth.heroTitle2')}
            <br />
            <span className="text-acc">{t('auth.heroAccent')}</span>
          </h1>
          <p className="mt-5 max-w-[430px] text-[13.5px] leading-relaxed text-mute">{t('auth.heroBody')}</p>
          <ul className="mt-8 space-y-3">
            {bullets.map((b) => (
              <li key={b.text} className="flex items-center gap-3">
                <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg border border-line bg-ink-850/80 text-acc">
                  {b.icon}
                </span>
                <span className="text-[13px] text-slate-300">{b.text}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="relative mt-12 flex items-center justify-between border-t border-line/60 pt-4 text-[11px] text-mute-dim">
          <span>© 2026 Sentinel AI</span>
          <span>{t('auth.soc2')}</span>
        </div>
      </section>

      <section className="flex min-h-0 flex-1 items-center justify-center overflow-y-auto px-5 py-5 sm:px-6 sm:py-8 lg:py-12">
        <div className="w-full max-w-[420px]">
          <div className="mb-5 flex items-center gap-2.5 lg:hidden">
            <span className="grid h-9 w-9 place-items-center rounded-xl bg-acc/12 text-acc ring-1 ring-acc/25">
              <Icon.shield size={19} />
            </span>
            <div>
              <p className="text-[15px] font-bold leading-none text-white">Sentinel AI</p>
              <p className="mt-1 text-[9px] font-semibold tracking-[0.18em] text-mute-dim">{t('brand.tagline')}</p>
            </div>
          </div>
          <div className="h-[2px] w-full rounded-full bg-gradient-to-r from-acc/80 via-acc/40 to-transparent" />
          <div className="card mt-0 rounded-t-none px-6 py-6 sm:px-7 sm:py-7">{children}</div>
          <p className="mt-4 text-center text-[10.5px] text-mute-dim">
            {lang === 'ar' ? 'بيانات الدخول تُحفظ في متصفحك فقط.' : 'Your session token is kept in this browser only.'}
          </p>
        </div>
      </section>
    </div>
  )
}
