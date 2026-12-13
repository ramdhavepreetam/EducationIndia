/** Two-step inline confirm for destructive actions (no browser dialog). */
import { useState } from 'react'

export function ConfirmButton({ label, question, confirmLabel, onConfirm, className = '', danger = true }) {
    const [asking, setAsking] = useState(false)
    const [busy, setBusy] = useState(false)
    if (!asking) {
        return (
            <button type="button" className={className} onClick={() => setAsking(true)}>{label}</button>
        )
    }
    return (
        <span className="inline-flex flex-wrap items-center gap-2 text-left whitespace-normal">
            <span className="text-xs text-surface-700 max-w-xs">{question}</span>
            <button
                type="button"
                disabled={busy}
                className={`text-xs font-semibold px-2 py-1 rounded ${danger ? 'bg-red-600 text-white' : 'bg-brand-600 text-white'}`}
                onClick={async () => { setBusy(true); try { await onConfirm() } finally { setBusy(false); setAsking(false) } }}
            >
                {confirmLabel}
            </button>
            <button type="button" className="text-xs text-surface-500 underline" onClick={() => setAsking(false)}>✕</button>
        </span>
    )
}
