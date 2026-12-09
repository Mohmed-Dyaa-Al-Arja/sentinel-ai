import React, { useEffect, useMemo, useState } from 'react'
import { api, ApiError, type AdminUser, type AdminUsersOut, type AuditEvent } from '../lib/api'
import { useLang } from '../lib/i18n'
import { fmtDate, timeAgo } from '../lib/format'
import { Button, Card, cx, Empty, ErrorNote, Icon, PageHead, Pill, Spinner } from '../components/ui'

const ACTION_GROUPS = ['', 'auth.', 'project.', 'scan.', 'report.', 'member.', 'admin.'] as const

function actionTone(action: string): 'muted' | 'acc' | 'warn' | 'ok' {
  if (action.startsWith('admin.suspend')) return 'warn'
  if (action.startsWith('scan.cancel')) return 'warn'
  if (action.startsWith('admin.')) return 'acc'
  if (action.startsWith('auth.')) return 'muted'
  return 'ok'
}

function detailText(d: Record<string, unknown>): string {
  const parts = Object.entries(d).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(',') : String(v)}`)
  return parts.join(' · ')
}

export default function Admin() {
  const { t, lang } = useLang()
  const [data, setData] = useState<AdminUsersOut | null>(null)
  const [events, setEvents] = useState<AuditEvent[]>([])
  const [byAction, setByAction] = useState<Array<{ action: string; count: number }>>([])
  const [tab, setTab] = useState<'users' | 'audit'>('users')
  const [action, setAction] = useState<string>('')
  const [selected, setSelected] = useState<{ user: AdminUser; timeline: AuditEvent[]; recent_scans: Array<{ id: string; status: string; created_at: string; findings_count: number }> } | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState<string | null>(null)

  async function load() {
    setLoading(true)
    setError('')
    try {
      const [u, a] = await Promise.all([api.admin.users(), api.admin.audit({ action: action || undefined, days: 30, limit: 200 })])
      setData(u)
      setEvents(a.events)
      setByAction(a.by_action)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t('common.error'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [action])

  async function act(id: string, what: 'promote' | 'demote' | 'suspend' | 'unsuspend') {
    setBusy(id + what)
    setNote('')
    try {
      if (what === 'promote') await api.admin.setRole(id, 'admin')
      else if (what === 'demote') await api.admin.setRole(id, 'member')
      else if (what === 'suspend') await api.admin.suspend(id)
      else await api.admin.unsuspend(id)
      setNote(t('admin.done'))
      await load()
      if (selected?.user.id === id) await openUser(id)
    } catch (e) {
      setNote(e instanceof ApiError ? e.message : t('common.error'))
    } finally {
      setBusy(null)
    }
  }

  async function openUser(id: string) {
    try {
      setSelected(await api.admin.user(id))
    } catch {
      setSelected(null)
    }
  }

  const totals = useMemo(() => data?.counts, [data])

  return (
    <div className="fade-in">
      <PageHead
        title={t('admin.title')}
        subtitle={data ? `${totals?.users} ${t('admin.accounts')} · ${totals?.admins} ${t('admin.admins')} · ${totals?.suspended} ${t('admin.suspendedCount')}` : t('admin.subtitle')}
        actions={
          <div className="flex gap-1 rounded-lg border border-line p-0.5">
            {(['users', 'audit'] as const).map((k) => (
              <button
                key={k}
                data-tour={k === 'audit' ? 'audit' : undefined}
                onClick={() => setTab(k)}
                className={cx('rounded-md px-3 py-1.5 text-[11.5px] font-medium', tab === k ? 'bg-acc/15 text-acc' : 'text-mute hover:text-slate-200')}
              >
                {t(`admin.tab.${k}`)}
              </button>
            ))}
          </div>
        }
      />

      {error && <div className="mb-4"><ErrorNote text={error} onRetry={load} retryLabel={t('common.retry')} /></div>}
      {note && <div className="mb-4 rounded-xl border border-acc/25 bg-acc/[0.06] px-4 py-2.5 text-[12.5px] text-acc">{note}</div>}

      {loading ? (
        <div className="grid h-40 place-items-center"><Spinner /></div>
      ) : tab === 'users' ? (
        <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
          <Card>
            <div className="overflow-x-auto">
              <table className="w-full text-[12.5px]">
                <thead>
                  <tr className="text-[10.5px] uppercase tracking-wider text-mute-dim">
                    <th className="px-5 py-3 text-start font-medium">{t('admin.user')}</th>
                    <th className="px-3 py-3 text-start font-medium">{t('admin.role')}</th>
                    <th className="hidden px-3 py-3 text-start font-medium md:table-cell">{t('admin.state')}</th>
                    <th className="hidden px-3 py-3 text-start font-medium lg:table-cell">{t('admin.activity')}</th>
                    <th className="px-5 py-3 text-end font-medium">{t('admin.actions')}</th>
                  </tr>
                </thead>
                <tbody>
                  {data?.users.map((u) => (
                    <tr key={u.id} className={cx('border-t border-line-soft', selected?.user.id === u.id && 'bg-white/[0.03]')}>
                      <td className="px-5 py-3">
                        <button onClick={() => openUser(u.id)} className="text-start">
                          <p className="font-medium text-slate-200 hover:text-acc">
                            {u.name}{u.is_self && <span className="ms-1.5 text-[11px] text-mute-dim">({t('admin.you')})</span>}
                          </p>
                          <p className="text-[11.5px] text-mute">{u.email}</p>
                        </button>
                      </td>
                      <td className="px-3 py-3">
                        <Pill tone={u.role === 'owner' ? 'acc' : u.role === 'admin' ? 'ok' : 'muted'}>{t(`admin.role.${u.role}`)}</Pill>
                      </td>
                      <td className="hidden px-3 py-3 md:table-cell">
                        {u.suspended ? <Pill tone="warn">{t('admin.suspended')}</Pill> : <span className="text-ok text-[11.5px]">{t('admin.active')}</span>}
                      </td>
                      <td className="hidden px-3 py-3 text-mute lg:table-cell">
                        <p>{u.last_action ? t(`admin.action.${u.last_action}`) : t('admin.noActivity')}</p>
                        <p className="text-[11px] text-mute-dim">
                          {u.last_active_at ? timeAgo(u.last_active_at, lang) : t('admin.never')} · {u.counts.scans} {t('admin.scans')} · {u.counts.findings} {t('admin.findings')}
                        </p>
                      </td>
                      <td className="px-5 py-3 text-end">
                        <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                          {u.role === 'member' && (
                            <Button size="sm" variant="outline" loading={busy === u.id + 'promote'} onClick={() => act(u.id, 'promote')}>
                              {t('admin.promote')}
                            </Button>
                          )}
                          {u.role === 'admin' && (
                            <Button size="sm" variant="ghost" loading={busy === u.id + 'demote'} onClick={() => act(u.id, 'demote')}>
                              {t('admin.demote')}
                            </Button>
                          )}
                          {u.role !== 'owner' && !u.is_self && (u.suspended ? (
                            <Button size="sm" variant="outline" loading={busy === u.id + 'unsuspend'} onClick={() => act(u.id, 'unsuspend')}>
                              {t('admin.unsuspend')}
                            </Button>
                          ) : (
                            <Button size="sm" variant="danger" loading={busy === u.id + 'suspend'} onClick={() => act(u.id, 'suspend')}>
                              {t('admin.suspend')}
                            </Button>
                          ))}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="border-t border-line-soft px-5 py-3 text-[11.5px] text-mute-dim">{t('admin.ruleNote')}</p>
          </Card>

          <Card>
            {selected ? (
              <div className="p-5">
                <div className="flex items-start justify-between">
                  <div>
                    <p className="text-[13px] font-semibold text-white">{selected.user.name}</p>
                    <p className="text-[11.5px] text-mute">{selected.user.email}</p>
                  </div>
                  <button onClick={() => setSelected(null)} className="text-mute-dim hover:text-slate-200">
                    <Icon.x size={15} />
                  </button>
                </div>
                <div className="mt-3 grid grid-cols-3 gap-2 text-center">
                  {(['projects', 'scans', 'findings'] as const).map((k) => (
                    <div key={k} className="rounded-lg border border-line bg-white/[0.02] py-2">
                      <p className="text-[15px] font-bold text-white">{selected.user.counts[k]}</p>
                      <p className="text-[10px] uppercase tracking-wider text-mute-dim">{t(`admin.${k}`)}</p>
                    </div>
                  ))}
                </div>
                <p className="mt-4 text-[10.5px] font-semibold uppercase tracking-wider text-mute-dim">{t('admin.timeline')}</p>
                <div className="mt-2 max-h-[320px] space-y-2 overflow-y-auto">
                  {selected.timeline.length === 0 && <p className="text-[12px] text-mute">{t('admin.noActivity')}</p>}
                  {selected.timeline.map((e) => (
                    <div key={e.id} className="rounded-lg border border-line-soft px-3 py-2">
                      <div className="flex items-center justify-between gap-2">
                        <Pill tone={actionTone(e.action)}>{t(`admin.action.${e.action}`)}</Pill>
                        <span className="text-[10.5px] text-mute-dim">{timeAgo(e.at, lang)}</span>
                      </div>
                      {e.detail && Object.keys(e.detail).length > 0 && (
                        <p className="mt-1 text-[11px] text-mute">{detailText(e.detail)}</p>
                      )}
                      {e.ip && <p className="text-[10.5px] text-mute-dim">{e.ip}</p>}
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <div className="grid h-full min-h-[220px] place-items-center p-5 text-center text-[12px] text-mute">
                {t('admin.pickUser')}
              </div>
            )}
          </Card>
        </div>
      ) : (
        <div className="space-y-4">
          <Card className="px-4 py-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] uppercase tracking-wider text-mute-dim">{t('admin.filter')}</span>
              {ACTION_GROUPS.map((g) => (
                <button
                  key={g || 'all'}
                  onClick={() => setAction(g)}
                  className={cx('rounded-md border px-2.5 py-1 text-[11.5px]', action === g ? 'border-acc/40 bg-acc/10 text-acc' : 'border-line text-mute hover:text-slate-200')}
                >
                  {g ? t(`admin.group.${g.replace('.', '')}`) : t('admin.all')}
                </button>
              ))}
              <span className="ms-auto text-[11px] text-mute-dim">
                {byAction.slice(0, 3).map((b) => `${t(`admin.action.${b.action}`)}: ${b.count}`).join(' · ')}
              </span>
            </div>
          </Card>
          <Card>
            {events.length === 0 ? (
              <Empty text={t('admin.noActivity')} />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-[12.5px]">
                  <thead>
                    <tr className="text-[10.5px] uppercase tracking-wider text-mute-dim">
                      <th className="px-5 py-3 text-start font-medium">{t('admin.when')}</th>
                      <th className="px-3 py-3 text-start font-medium">{t('admin.what')}</th>
                      <th className="px-3 py-3 text-start font-medium">{t('admin.who')}</th>
                      <th className="hidden px-3 py-3 text-start font-medium md:table-cell">{t('admin.detail')}</th>
                      <th className="px-5 py-3 text-end font-medium">{t('admin.from')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {events.map((e) => (
                      <tr key={e.id} className="border-t border-line-soft">
                        <td className="whitespace-nowrap px-5 py-2.5 text-mute">{fmtDate(e.at, lang)}</td>
                        <td className="px-3 py-2.5"><Pill tone={actionTone(e.action)}>{t(`admin.action.${e.action}`)}</Pill></td>
                        <td className="px-3 py-2.5 text-slate-200">{e.actor_email ?? '—'}</td>
                        <td className="hidden px-3 py-2.5 text-mute md:table-cell">{e.detail ? detailText(e.detail) : '—'}</td>
                        <td className="px-5 py-2.5 text-end text-mute-dim">{e.ip ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  )
}
