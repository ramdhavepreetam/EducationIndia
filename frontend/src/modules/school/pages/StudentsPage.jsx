/**
 * /school/students — every student in the school (pilot readiness).
 * Teachers: read-only list. School admins: add one student, edit name / Std /
 * batch / parent phone, deactivate or reactivate, reset PIN, print slips.
 */
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { errMsg, useSchoolStore } from '../store/schoolStore'
import { schoolApi } from '../api/schoolApi'
import { PinSlips } from '../components/PinSlips'
import { ConfirmButton } from '../components/ConfirmButton'

const input = 'w-full px-3 py-2 rounded-lg border border-surface-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-brand-500'
const blankForm = { full_name: '', std_class: '5', roll_number: '', batch: '', parent_phone: '' }

function StudentForm({ initial, isNew, onSubmit, onCancel, busy, error }) {
    const { t } = useTranslation()
    const [f, setF] = useState(initial)
    const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
    return (
        <form
            className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5 items-end"
            onSubmit={(e) => { e.preventDefault(); onSubmit(f) }}
        >
            <label className="grid gap-1 text-sm lg:col-span-2">
                <span className="text-surface-600">{t('school.students.name')}</span>
                <input id={`sf-name-${isNew ? 'new' : 'edit'}`} className={input} value={f.full_name} onChange={set('full_name')} required maxLength={100} />
            </label>
            <label className="grid gap-1 text-sm">
                <span className="text-surface-600">{t('school.students.std')}</span>
                <select id={`sf-std-${isNew ? 'new' : 'edit'}`} className={input} value={f.std_class} onChange={set('std_class')}>
                    <option value="5">5</option>
                    <option value="8">8</option>
                </select>
            </label>
            <label className="grid gap-1 text-sm">
                <span className="text-surface-600">{t('school.students.roll')}</span>
                <input id={`sf-roll-${isNew ? 'new' : 'edit'}`} className={`${input} font-mono ${!isNew ? 'bg-surface-100 text-surface-500' : ''}`}
                    value={f.roll_number} onChange={set('roll_number')} required={isNew} disabled={!isNew} maxLength={30}
                    title={!isNew ? t('school.students.rollFixed') : undefined} />
            </label>
            <label className="grid gap-1 text-sm">
                <span className="text-surface-600">{t('school.students.batch')}</span>
                <input id={`sf-batch-${isNew ? 'new' : 'edit'}`} className={input} value={f.batch} onChange={set('batch')} maxLength={60}
                    placeholder={isNew ? t('school.students.batchHint') : ''} />
            </label>
            <label className="grid gap-1 text-sm lg:col-span-2">
                <span className="text-surface-600">{t('school.students.phone')}</span>
                <input id={`sf-phone-${isNew ? 'new' : 'edit'}`} className={input} value={f.parent_phone} onChange={set('parent_phone')} inputMode="tel" />
            </label>
            <div className="flex gap-2 lg:col-span-3">
                <button type="submit" className="btn-primary !px-4 !py-2" disabled={busy}>
                    {isNew ? t('school.students.create') : t('school.students.save')}
                </button>
                <button type="button" className="btn-secondary !px-4 !py-2" onClick={onCancel}>{t('school.students.cancel')}</button>
            </div>
            {error && <p role="alert" className="text-sm text-red-700 sm:col-span-2 lg:col-span-5">{error}</p>}
        </form>
    )
}

export function StudentsPage() {
    const { t } = useTranslation()
    const { students, loadStudents, batches, loadBatches, membership, isLoading, error } = useSchoolStore()
    const isAdmin = membership?.member_role === 'school_admin'
    const [search, setSearch] = useState('')
    const [batchId, setBatchId] = useState('')
    const [showInactive, setShowInactive] = useState(false)
    const [adding, setAdding] = useState(false)
    const [editing, setEditing] = useState(null)
    const [busy, setBusy] = useState(false)
    const [formError, setFormError] = useState('')
    const [notice, setNotice] = useState('')
    const [slips, setSlips] = useState([])

    const params = useMemo(() => ({
        ...(batchId ? { batch_id: batchId } : {}),
        ...(search.trim() ? { search: search.trim() } : {}),
        ...(showInactive ? { include_inactive: true } : {}),
    }), [batchId, search, showInactive])

    useEffect(() => { loadBatches() }, [loadBatches])
    useEffect(() => {
        const h = setTimeout(() => loadStudents(params), 250)
        return () => clearTimeout(h)
    }, [params, loadStudents])

    const refresh = () => { loadStudents(params); loadBatches() }

    const add = async (f) => {
        setBusy(true); setFormError('')
        try {
            const cred = await schoolApi.addStudent({
                full_name: f.full_name, std_class: Number(f.std_class), roll_number: f.roll_number,
                batch: f.batch || null, parent_phone: f.parent_phone || null,
            })
            setSlips([cred]); setNotice(t('school.students.created', { name: cred.name }))
            setAdding(false); refresh()
        } catch (e) {
            setFormError(errMsg(e, 'Could not create the student'))
        } finally { setBusy(false) }
    }

    const save = async (s, f) => {
        setBusy(true); setFormError('')
        const payload = {}
        if (f.full_name !== s.full_name) payload.full_name = f.full_name
        if (Number(f.std_class) !== s.std_class) payload.std_class = Number(f.std_class)
        if (f.batch && f.batch !== s.batch_name) payload.batch = f.batch
        if ((f.parent_phone || '') !== (s.parent_phone || '')) payload.parent_phone = f.parent_phone || null
        try {
            if (Object.keys(payload).length) await schoolApi.updateStudent(s.user_id, payload)
            setEditing(null); refresh()
        } catch (e) {
            setFormError(errMsg(e, 'Could not save'))
        } finally { setBusy(false) }
    }

    const resetPin = async (s) => {
        try {
            const r = await schoolApi.resetPin(s.user_id)
            setSlips([{ name: s.full_name, roll_number: r.roll_number, batch: s.batch_name, pin: r.pin }])
            setNotice(t('school.students.pinReset', { name: s.full_name }))
            refresh()
        } catch (e) { setNotice(errMsg(e, 'Could not reset PIN')) }
    }

    const setActive = async (s, active) => {
        try {
            await (active ? schoolApi.reactivateStudent(s.user_id) : schoolApi.deactivateStudent(s.user_id))
            refresh()
        } catch (e) { setNotice(errMsg(e, 'Could not update')) }
    }

    return (
        <div className="max-w-6xl mx-auto space-y-5">
            <header className="flex flex-wrap items-end justify-between gap-4">
                <div>
                    <h1 className="text-2xl font-bold text-surface-900">{t('school.students.title')}</h1>
                    <p className="text-surface-600 mt-1">{t('school.students.subtitle')}</p>
                </div>
                {isAdmin && (
                    <div className="flex flex-wrap gap-2">
                        <button type="button" className="btn-primary !px-4 !py-2" onClick={() => { setAdding(true); setFormError('') }}>
                            {t('school.students.add')}
                        </button>
                        <Link to="/school/students/import" className="btn-secondary !px-4 !py-2">{t('school.students.bulk')}</Link>
                    </div>
                )}
            </header>

            {notice && (
                <div role="status" className="no-print rounded-xl bg-amber-50 border border-amber-200 px-4 py-3 text-amber-900 text-sm font-medium flex justify-between gap-3">
                    <span>{notice}</span>
                    <button type="button" className="underline" onClick={() => { setNotice(''); setSlips([]) }}>✕</button>
                </div>
            )}
            <PinSlips credentials={slips} />

            {adding && (
                <section className="no-print bg-white rounded-2xl border border-surface-100 p-5 space-y-3">
                    <h2 className="font-semibold text-surface-900">{t('school.students.addTitle')}</h2>
                    <StudentForm initial={blankForm} isNew busy={busy} error={formError} onSubmit={add} onCancel={() => setAdding(false)} />
                </section>
            )}

            <div className="no-print flex flex-wrap gap-2 items-center">
                <input id="students-search" type="search" className={`${input} flex-1 min-w-[180px] max-w-sm`} placeholder={t('school.students.search')}
                    value={search} onChange={(e) => setSearch(e.target.value)} />
                <select id="students-batch" className={`${input} w-auto`} value={batchId} onChange={(e) => setBatchId(e.target.value)}>
                    <option value="">{t('school.students.allBatches')}</option>
                    {batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                </select>
                <label className="inline-flex items-center gap-2 text-sm text-surface-600">
                    <input id="students-inactive" type="checkbox" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} />
                    {t('school.students.showInactive')}
                </label>
                <span className="ml-auto text-sm text-surface-500">{t('school.students.count', { count: students.length })}</span>
            </div>
            {error && <p role="alert" className="text-red-700">{error}</p>}

            <div className="no-print bg-white rounded-2xl border border-surface-100 overflow-x-auto">
                <table className="w-full text-sm">
                    <thead className="text-left text-surface-500 border-b border-surface-100">
                        <tr>
                            <th className="px-4 py-3 font-medium">{t('school.students.roll')}</th>
                            <th className="px-4 py-3 font-medium">{t('school.students.name')}</th>
                            <th className="px-4 py-3 font-medium">{t('school.students.batch')}</th>
                            <th className="px-4 py-3 font-medium text-right">{t('school.students.tests')}</th>
                            <th className="px-4 py-3 font-medium text-right">{t('school.students.avg')}</th>
                            {isAdmin && <th className="px-4 py-3 font-medium text-right">{t('school.students.actions')}</th>}
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-surface-100">
                        {students.map((s) => editing === s.user_id ? (
                            <tr key={s.user_id} className="bg-surface-50">
                                <td colSpan={isAdmin ? 6 : 5} className="px-4 py-4">
                                    <StudentForm
                                        initial={{ full_name: s.full_name, std_class: String(s.std_class ?? 5), roll_number: s.roll_number,
                                                   batch: s.batch_name || '', parent_phone: s.parent_phone || '' }}
                                        busy={busy} error={formError}
                                        onSubmit={(f) => save(s, f)} onCancel={() => setEditing(null)}
                                    />
                                    <p className="mt-2 text-xs text-surface-500">{t('school.students.rollFixed')}</p>
                                </td>
                            </tr>
                        ) : (
                            <tr key={s.user_id} className={s.is_active ? '' : 'opacity-60'}>
                                <td className="px-4 py-3 font-mono text-surface-600">{s.roll_number}</td>
                                <td className="px-4 py-3">
                                    <span className="font-medium text-surface-900">{s.full_name}</span>
                                    {!s.is_active && <span className="ml-2 text-xs px-2 py-0.5 rounded-full bg-surface-100 text-surface-600">{t('school.students.deactivated')}</span>}
                                    {s.is_locked && <span className="ml-2 text-xs px-2 py-0.5 rounded-full bg-red-50 text-red-700">{t('school.students.locked')}</span>}
                                </td>
                                <td className="px-4 py-3 text-surface-600 whitespace-nowrap">
                                    {s.batch_id ? <Link className="hover:underline" to={`/school/batches/${s.batch_id}`}>{s.batch_name}</Link> : '—'}
                                </td>
                                <td className="px-4 py-3 text-right tabular-nums">{s.tests_taken}</td>
                                <td className="px-4 py-3 text-right tabular-nums font-semibold">{s.avg_percentage == null ? '—' : `${Math.round(s.avg_percentage)}%`}</td>
                                {isAdmin && (
                                    <td className="px-4 py-3 text-right whitespace-nowrap space-x-3">
                                        {s.is_active ? (
                                            <>
                                                <button type="button" className="text-brand-600 hover:underline" onClick={() => { setEditing(s.user_id); setFormError('') }}>{t('school.students.edit')}</button>
                                                <button type="button" className="text-brand-600 hover:underline" onClick={() => resetPin(s)}>{t('school.students.resetPin')}</button>
                                                <ConfirmButton
                                                    label={t('school.students.deactivate')} className="text-red-600 hover:underline"
                                                    question={t('school.students.confirmDeactivate', { name: s.full_name })}
                                                    confirmLabel={t('school.students.confirmYes')} onConfirm={() => setActive(s, false)}
                                                />
                                            </>
                                        ) : (
                                            <button type="button" className="text-brand-600 hover:underline" onClick={() => setActive(s, true)}>{t('school.students.reactivate')}</button>
                                        )}
                                    </td>
                                )}
                            </tr>
                        ))}
                        {!students.length && !isLoading && (
                            <tr><td colSpan={isAdmin ? 6 : 5} className="px-4 py-8 text-center text-surface-500">{t('school.students.none')}</td></tr>
                        )}
                    </tbody>
                </table>
            </div>
        </div>
    )
}
