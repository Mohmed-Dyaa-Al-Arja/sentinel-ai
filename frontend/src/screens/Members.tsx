import React, { useEffect, useState } from 'react'
import { api, ApiError, type MembersOut } from '../lib/api'
import { useLang } from '../lib/i18n'
import { fmtDate, timeAgo } from '../lib/format'
import { Button, Card, cx, ErrorNote, Icon, PageHead, Pill, Spinner } from '../components/ui'

export default function Members() {
  const { t, lang } = useLang()
  const [data, setData] = useState<MembersOut | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  const [confirming, setConfirming] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  async function load() {
    setLoading(true)
    setError('')
    try {
      setData(await api.members.list())
    } catch {
      setError(t('common.error'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  async function remove(id: string) {
    setBusy(id)
    setNote('')
    try {
      await api.members.remove(id)
      setNote(t('members.removed'))
      setConfirming(null)
      await load()
    } catch (e) {
      setNote(e instanceof ApiError ? e.message : t('common.error'))
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="fade-in">
      <PageHead
        title={t('members.title')}
        subtitle={data ? `${data.total} ${t('members.count')}` : t('members.subtitle')}
        actions={
          data && !data.can_manage ? <Pill tone="muted">{t('members.ownerOnly')}</Pill> : undefined
        }
      />

      {error && (
        <div className="mb-4">
          <ErrorNote text={error} onRetry={load} retryLabel={t('common.retry')} />
        </div>
      )}
      {note && (
        <div className="mb-4 rounded-xl border border-acc/25 bg-acc/[0.06] px-4 py-2.5 text-[12.5px] text-acc">{note}</div>
      )}

      {loading ? (
        <div className="grid h-40 place-items-center">
          <Spinner />
        </div>
      ) : (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-[12.5px]">
              <thead>
                <tr className="text-[10.5px] uppercase tracking-wider text-mute-dim">
                  <th className="px-5 py-3 text-start font-medium">{t('members.name')}</th>
                  <th className="px-3 py-3 text-start font-medium">{t('members.role')}</th>
                  <th className="hidden px-3 py-3 text-start font-medium sm:table-cell">{t('members.joined')}</th>
                  <th className="hidden px-3 py-3 text-start font-medium md:table-cell">{t('members.lastActive')}</th>
                  <th className="hidden px-3 py-3 text-start font-medium lg:table-cell">{t('members.projects')}</th>
                  <th className="hidden px-3 py-3 text-start font-medium lg:table-cell">{t('members.scans')}</th>
                  <th className="px-5 py-3 text-end font-medium">{t('members.actions')}</th>
                </tr>
              </thead>
              <tbody>
                {data?.members.map((m) => (
                  <tr key={m.id} className="border-t border-line-soft">
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-2.5">
                        <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-acc/12 text-[11px] font-bold text-acc">
                          {m.name.slice(0, 1).toUpperCase()}
                        </span>
                        <div className="min-w-0">
                          <p className="truncate font-medium text-slate-200">
                            {m.name}
                            {m.is_self && <span className="ms-1.5 text-[11px] text-mute-dim">({t('members.you')})</span>}
                          </p>
                          <p className="truncate text-[11.5px] text-mute">{m.email}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-3">
                      <Pill tone={m.role === 'owner' ? 'acc' : 'muted'}>
                        {m.role === 'owner' ? t('members.owner') : t('members.member')}
                      </Pill>
                    </td>
                    <td className="hidden px-3 py-3 text-mute sm:table-cell">{fmtDate(m.joined_at, lang)}</td>
                    <td className="hidden px-3 py-3 text-mute md:table-cell">
                      {m.last_active_at ? timeAgo(m.last_active_at, lang) : t('members.never')}
                    </td>
                    <td className="hidden px-3 py-3 text-mute lg:table-cell">{m.projects_count}</td>
                    <td className="hidden px-3 py-3 text-mute lg:table-cell">{m.scans_count}</td>
                    <td className="px-5 py-3 text-end">
                      {data.can_manage && m.role !== 'owner' && !m.is_self ? (
                        confirming === m.id ? (
                          <span className="inline-flex items-center gap-1.5">
                            <span className="text-[11.5px] text-mute">{t('members.confirm')}</span>
                            <Button size="sm" variant="outline" loading={busy === m.id} onClick={() => remove(m.id)}>
                              {t('members.yes')}
                            </Button>
                            <Button size="sm" variant="ghost" onClick={() => setConfirming(null)}>
                              {t('members.no')}
                            </Button>
                          </span>
                        ) : (
                          <button
                            onClick={() => setConfirming(m.id)}
                            className={cx(
                              'inline-flex items-center gap-1 rounded-md border border-line px-2 py-1 text-[11.5px] text-mute',
                              'hover:border-crit/40 hover:text-crit',
                            )}
                          >
                            <Icon.x size={13} />
                            {t('members.remove')}
                          </button>
                        )
                      ) : (
                        <span className="text-[11.5px] text-mute-dim">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="border-t border-line-soft px-5 py-3 text-[11.5px] text-mute-dim">{t('members.roleNote')}</p>
        </Card>
      )}
    </div>
  )
}
