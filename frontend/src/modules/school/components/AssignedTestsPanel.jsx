/** Batch page → "Assigned tests": assign a test to the whole batch, track who finished it. */
import { Fragment, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { errMsg, useSchoolStore } from '../store/schoolStore'
import { schoolApi } from '../api/schoolApi'
import { ConfirmButton } from './ConfirmButton'

const input = 'px-3 py-2 rounded-lg border border-surface-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-brand-500'
const todayIso = () => {
    const d = new Date()
    return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}

export function AssignedTestsPanel({ batchId }) {
    const { t, i18n } = useTranslation()
    const mr = i18n.language === 'mr'
    const {
        batchAssignments, loadBatchAssignments, examOptions, loadExamOptions,
        assignmentProgress, loadAssignmentProgress,
    } = useSchoolStore()
    const [examId, setExamId] = useState('')
    const [due, setDue] = useState('')
    const [busy, setBusy] = useState(false)
    const [msg, setMsg] = useState('')
    const [err, setErr] = useState('')
    const [open, setOpen] = useState(null)

    useEffect(() => { loadBatchAssignments(batchId); loadExamOptions(batchId) }, [batchId, loadBatchAssignments, loadExamOptions])

    const rows = batchAssignments[batchId]
    const exams = examOptions[batchId] || []
    const fmt = (iso) => iso ? new Date(iso).toLocaleDateString(mr ? 'mr-IN' : 'en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : null
    const title = (r) => `${r.paper_code ?? ''} · ${(mr && r.title_mr) || r.title_en || `#${r.exam_id}`}`

    const assign = async (e) => {
        e.preventDefault()
        if (!examId) return
        setBusy(true); setErr(''); setMsg('')
        try {
            const r = await schoolApi.assignExam(batchId, { exam_id: Number(examId), due_date: due || null })
            setMsg(t('school.assign.assigned', { count: r.assigned }))
            setExamId(''); setDue('')
            loadBatchAssignments(batchId)
        } catch (ex) { setErr(errMsg(ex, 'Could not assign')) } finally { setBusy(false) }
    }

    const toggle = (exam) => {
        if (open === exam) { setOpen(null); return }
        setOpen(exam)
        loadAssignmentProgress(batchId, exam)
    }

    const unassign = async (exam) => {
        try { await schoolApi.unassignExam(batchId, exam); setOpen(null); loadBatchAssignments(batchId) }
        catch (ex) { setErr(errMsg(ex, 'Could not unassign')) }
    }

    return (
        <div className="space-y-4">
            <form onSubmit={assign} className="bg-white rounded-2xl border border-surface-100 p-5 space-y-3">
                <h2 className="font-semibold text-surface-900">{t('school.assign.title')}</h2>
                <div className="flex flex-wrap gap-3 items-end">
                    <label className="grid gap-1 text-sm flex-1 min-w-[220px]">
                        <span className="text-surface-600">{t('school.assign.exam')}</span>
                        <select id="assign-exam" className={input} value={examId} onChange={(e) => setExamId(e.target.value)} required>
                            <option value="">{t('school.assign.chooseExam')}</option>
                            {exams.map((x) => (
                                <option key={x.id} value={x.id}>{x.paper_code} · {(mr && x.title_mr) || x.title_en}{x.year ? ` (${x.year})` : ''}</option>
                            ))}
                        </select>
                    </label>
                    <label className="grid gap-1 text-sm">
                        <span className="text-surface-600">{t('school.assign.due')}</span>
                        <input id="assign-due" type="date" className={input} value={due} min={todayIso()} onChange={(e) => setDue(e.target.value)} />
                    </label>
                    <button type="submit" className="btn-primary !px-4 !py-2" disabled={busy || !examId}>{t('school.assign.assign')}</button>
                </div>
                {msg && <p role="status" className="text-sm text-emerald-700">{msg}</p>}
                {err && <p role="alert" className="text-sm text-red-700">{err}</p>}
                <p className="text-xs text-surface-500">{t('school.assign.newStudentsNote')}</p>
            </form>

            <div className="bg-white rounded-2xl border border-surface-100 overflow-x-auto">
                {!rows ? <p className="p-6 text-surface-500">…</p> : !rows.length ? (
                    <p className="p-6 text-surface-500">{t('school.assign.none')}</p>
                ) : (
                    <table className="w-full text-sm">
                        <tbody className="divide-y divide-surface-100">
                            {rows.map((r) => {
                                const pct = r.assigned ? Math.round(100 * r.completed / r.assigned) : 0
                                const progress = assignmentProgress[`${batchId}:${r.exam_id}`]
                                return (
                                    <Fragment key={r.exam_id}>
                                        <tr className="cursor-pointer hover:bg-surface-50" onClick={() => toggle(r.exam_id)}>
                                            <td className="px-4 py-3">
                                                <p className="font-medium text-surface-900">{title(r)}</p>
                                                <p className="text-xs text-surface-500">
                                                    {r.due_at ? t('school.assign.dueOn', { date: fmt(r.due_at) }) : t('school.assign.noDue')}
                                                </p>
                                            </td>
                                            <td className="px-4 py-3 w-1/3 min-w-[160px]">
                                                <div className="flex items-center gap-3">
                                                    <div className="flex-1 h-2.5 rounded-full bg-surface-100 overflow-hidden">
                                                        <div className="h-full bg-emerald-500" style={{ width: `${pct}%` }} />
                                                    </div>
                                                    <span className="text-xs tabular-nums text-surface-700 whitespace-nowrap">
                                                        {t('school.assign.progress', { done: r.completed, total: r.assigned })}
                                                    </span>
                                                </div>
                                            </td>
                                            <td className="px-4 py-3 text-right text-surface-400">{open === r.exam_id ? '▲' : '▼'}</td>
                                        </tr>
                                        {open === r.exam_id && (
                                            <tr className="bg-surface-50">
                                                <td colSpan={3} className="px-4 py-4">
                                                    {!progress ? '…' : (
                                                        <table className="w-full text-sm">
                                                            <thead className="text-left text-surface-500">
                                                                <tr>
                                                                    <th className="py-1 pr-4 font-medium">{t('school.batch.roll')}</th>
                                                                    <th className="py-1 pr-4 font-medium">{t('school.batch.name')}</th>
                                                                    <th className="py-1 pr-4 font-medium">{t('school.assign.done')}</th>
                                                                    <th className="py-1 font-medium text-right">{t('school.assign.best')}</th>
                                                                </tr>
                                                            </thead>
                                                            <tbody>
                                                                {progress.map((p) => (
                                                                    <tr key={p.user_id}>
                                                                        <td className="py-1 pr-4 font-mono text-surface-600">{p.roll_number}</td>
                                                                        <td className="py-1 pr-4">{p.full_name}</td>
                                                                        <td className="py-1 pr-4">
                                                                            <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${p.completed ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700'}`}>
                                                                                {p.completed ? t('school.assign.done') : t('school.assign.notDone')}
                                                                            </span>
                                                                        </td>
                                                                        <td className="py-1 text-right tabular-nums">{p.best_percentage == null ? '—' : `${Math.round(p.best_percentage)}%`}</td>
                                                                    </tr>
                                                                ))}
                                                            </tbody>
                                                        </table>
                                                    )}
                                                    <div className="mt-3 text-right">
                                                        <ConfirmButton
                                                            label={t('school.assign.remove')} className="text-xs text-red-600 hover:underline"
                                                            question={t('school.assign.confirmRemove')} confirmLabel={t('school.assign.confirmYes')}
                                                            onConfirm={() => unassign(r.exam_id)}
                                                        />
                                                    </div>
                                                </td>
                                            </tr>
                                        )}
                                    </Fragment>
                                )
                            })}
                        </tbody>
                    </table>
                )}
            </div>
        </div>
    )
}
