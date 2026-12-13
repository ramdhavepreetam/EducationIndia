/** /school/staff — school admin adds and removes teachers (pilot readiness). */
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { errMsg, useSchoolStore } from '../store/schoolStore'
import { schoolApi } from '../api/schoolApi'
import { ConfirmButton } from '../components/ConfirmButton'

const input = 'w-full px-3 py-2 rounded-lg border border-surface-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-brand-500'

export function StaffPage() {
    const { t, i18n } = useTranslation()
    const { staff, loadStaff, error } = useSchoolStore()
    const [email, setEmail] = useState('')
    const [name, setName] = useState('')
    const [busy, setBusy] = useState(false)
    const [formError, setFormError] = useState('')
    const [notice, setNotice] = useState('')

    useEffect(() => { loadStaff() }, [loadStaff])

    const add = async (e) => {
        e.preventDefault()
        setBusy(true); setFormError(''); setNotice('')
        try {
            const r = await schoolApi.addTeacher({ email: email.trim(), full_name: name.trim() })
            setNotice(r.temp_password
                ? t('school.staff.created', { name: r.full_name, password: r.temp_password })
                : t('school.staff.addedExisting', { name: r.full_name }))
            setEmail(''); setName(''); loadStaff()
        } catch (err) {
            setFormError(errMsg(err, 'Could not add teacher'))
        } finally { setBusy(false) }
    }

    const remove = async (s) => {
        try { await schoolApi.removeTeacher(s.user_id); loadStaff() } catch (err) { setNotice(errMsg(err, 'Could not remove')) }
    }

    const fmt = (iso) => iso ? new Date(iso).toLocaleDateString(i18n.language === 'mr' ? 'mr-IN' : 'en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : '—'

    return (
        <div className="max-w-4xl mx-auto space-y-5">
            <header>
                <h1 className="text-2xl font-bold text-surface-900">{t('school.staff.title')}</h1>
                <p className="text-surface-600 mt-1">{t('school.staff.subtitle')}</p>
            </header>

            {notice && (
                <div role="status" className="rounded-xl bg-amber-50 border border-amber-200 px-4 py-3 text-amber-900 text-sm font-medium flex justify-between gap-3">
                    <span className="break-words">{notice}</span>
                    <button type="button" className="underline" onClick={() => setNotice('')}>✕</button>
                </div>
            )}

            <form onSubmit={add} className="bg-white rounded-2xl border border-surface-100 p-5 grid gap-3 sm:grid-cols-[1fr_1fr_auto] items-end">
                <label className="grid gap-1 text-sm">
                    <span className="text-surface-600">{t('school.staff.name')}</span>
                    <input id="staff-name" className={input} value={name} onChange={(e) => setName(e.target.value)} required maxLength={100} />
                </label>
                <label className="grid gap-1 text-sm">
                    <span className="text-surface-600">{t('school.staff.email')}</span>
                    <input id="staff-email" type="email" className={input} value={email} onChange={(e) => setEmail(e.target.value)} required />
                </label>
                <button type="submit" className="btn-primary !px-4 !py-2" disabled={busy}>{t('school.staff.add')}</button>
                {formError && <p role="alert" className="text-sm text-red-700 sm:col-span-3">{formError}</p>}
            </form>
            {error && <p role="alert" className="text-red-700">{error}</p>}

            <div className="bg-white rounded-2xl border border-surface-100 overflow-x-auto">
                <table className="w-full text-sm">
                    <thead className="text-left text-surface-500 border-b border-surface-100">
                        <tr>
                            <th className="px-4 py-3 font-medium">{t('school.staff.name')}</th>
                            <th className="px-4 py-3 font-medium">{t('school.staff.email')}</th>
                            <th className="px-4 py-3 font-medium">{t('school.staff.role')}</th>
                            <th className="px-4 py-3 font-medium">{t('school.staff.since')}</th>
                            <th className="px-4 py-3" />
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-surface-100">
                        {staff.map((s) => (
                            <tr key={s.user_id}>
                                <td className="px-4 py-3 font-medium text-surface-900">{s.full_name}</td>
                                <td className="px-4 py-3 text-surface-600 break-all">{s.email || '—'}</td>
                                <td className="px-4 py-3">
                                    <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${s.role === 'school_admin' ? 'bg-brand-500/10 text-brand-700' : 'bg-surface-100 text-surface-700'}`}>
                                        {s.role === 'school_admin' ? t('school.staff.admin') : t('school.staff.teacher')}
                                    </span>
                                </td>
                                <td className="px-4 py-3 text-surface-600 whitespace-nowrap">{fmt(s.created_at)}</td>
                                <td className="px-4 py-3 text-right whitespace-nowrap">
                                    {s.role === 'teacher' && (
                                        <ConfirmButton
                                            label={t('school.staff.remove')} className="text-red-600 hover:underline"
                                            question={t('school.staff.confirmRemove', { name: s.full_name })}
                                            confirmLabel={t('school.staff.confirmYes')} onConfirm={() => remove(s)}
                                        />
                                    )}
                                </td>
                            </tr>
                        ))}
                        {!staff.length && <tr><td colSpan={5} className="px-4 py-8 text-center text-surface-500">{t('school.staff.none')}</td></tr>}
                    </tbody>
                </table>
            </div>
        </div>
    )
}
