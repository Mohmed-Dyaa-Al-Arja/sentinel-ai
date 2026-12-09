import React, { useState } from 'react'
import { useLang } from '../lib/i18n'

/** Two clicks to delete: the first one only asks. */
export default function DeleteButton({ onDelete }: { onDelete: () => Promise<unknown> }) {
  const { lang } = useLang()
  const ar = lang === 'ar'
  const [armed, setArmed] = useState(false)
  const [error, setError] = useState('')

  async function click(e: React.MouseEvent) {
    e.preventDefault()
    e.stopPropagation()
    if (!armed) return setArmed(true)
    try {
      await onDelete()
    } catch (err) {
      setError(err instanceof Error ? err.message : ar ? 'تعذر الحذف' : 'Delete failed')
      setArmed(false)
    }
  }

  return (
    <button type="button" onClick={click} onBlur={() => setArmed(false)} title={error}
      className="whitespace-nowrap rounded-lg border border-crit/40 px-2.5 py-1 text-xs text-crit hover:bg-crit/10">
      {error ? error : armed ? (ar ? 'تأكيد الحذف؟' : 'Confirm?') : ar ? 'حذف' : 'Delete'}
    </button>
  )
}
