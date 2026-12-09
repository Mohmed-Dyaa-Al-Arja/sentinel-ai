import React from 'react'
import { useAuth } from '../lib/auth'
import { useLang } from '../lib/i18n'
import { Card, CardHead, Icon, PageHead } from '../components/ui'
import LlmKeyCard from '../components/LlmKeyCard'

export default function Settings() {
  const { t } = useLang()
  const { user } = useAuth()

  return (
    <div className="fade-in">
      <PageHead title={t('nav.settings')} subtitle={t('nav.account')} />

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="xl:col-span-2" id="llm">
          <LlmKeyCard compact />
        </div>

        <div className="space-y-4">
          <Card>
            <CardHead title={t('nav.account')} />
            <div className="space-y-3 px-5 pb-5 text-[12.5px]">
              <div className="flex items-center gap-3">
                <span className="grid h-10 w-10 place-items-center rounded-full border border-acc/40 bg-acc/10 text-[13px] font-bold text-acc">
                  {(user?.name || 'U')
                    .split(' ')
                    .map((p) => p[0])
                    .slice(0, 2)
                    .join('')
                    .toUpperCase()}
                </span>
                <div className="min-w-0">
                  <p className="truncate font-semibold text-slate-100">{user?.name}</p>
                  <p className="truncate text-[11px] text-mute">{user?.email}</p>
                </div>
              </div>
              <div className="rounded-lg border border-line-soft bg-ink-950/40 px-3 py-2">
                <p className="text-[10.5px] text-mute-dim">User ID</p>
                <p className="break-all font-mono text-[11px] text-slate-300">{user?.id}</p>
              </div>
            </div>
          </Card>

          <Card className="p-5">
            <p className="flex items-center gap-2 text-[12.5px] font-medium text-slate-200">
              <Icon.shield size={15} className="text-acc" />
              {t('llm.title')}
            </p>
            <p className="mt-2 text-[11.5px] leading-relaxed text-mute">{t('llm.securityNote')}</p>
          </Card>
        </div>
      </div>
    </div>
  )
}
