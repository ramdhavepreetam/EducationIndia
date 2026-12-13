/** /school/batches/:batchId — students + weak topics for one batch (ADR-015). */
import { Fragment, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useSchoolStore } from '../store/schoolStore'
import { schoolApi } from '../api/schoolApi'
import { TopicAccuracyList } from '../components/TopicAccuracyList'
import { AssignedTestsPanel } from '../components/AssignedTestsPanel'

function fmtDate(iso, lang) {
    if (!iso) return null
    return new Date(iso).toLocaleDateString(lang === 'mr' ? 'mr-IN' : 'en-IN', { day: 'numeric', month: 'short' })
}

export function BatchPage() {
    const { batchId } = useParams()
    const { t, i18n } = useTranslation()
    const {
        batches, loadBatches, batchStudents, loadBatchStudents, batchWeakTopics, loadBatchWeakTopics,
        studentWeakTopics, loadStudentWeakTopics, membership, error,
    } = useSchoolStore()
    const [tab, setTab] = useState('students')
    const [openStudent, setOpenStudent] = useState(null)
    const [pinNotice, setPinNotice] = useState(null)

    const id = Number(batchId)
    const batch = batches.find((b) => b.id === id)
    const students = batchStudents[id]
    const weak = batchWeakTopics[id]
    const isAdmin = membership?.member_role === 'school_admin'

    useEffect(() => {
        if (!batches.length) loadBatches()
        loadBatchStudents(id)
        loadBatchWeakTopics(id)
    }, [id]) // eslint-disable-line react-hooks/exhaustive-deps

    const toggleStudent = (uid) => {
        setOpenStudent(openStudent === uid ? null : uid)
        if (!studentWeakTopics[uid]) loadStudentWeakTopics(uid)
    }

    const resetPin = async (s) => {
        try {
            const res = await schoolApi.resetPin(s.user_id)
            setPinNotice(t('school.batch.newPin', { name: s.full_name, pin: res.pin }))
        } catch {
            setPinNotice(null)
        }
    }

    const tabBtn = (key, label) => (
        <button
            role="tab" aria-selected={tab === key} onClick={() => setTab(key)}
            className={`px-4 py-2 rounded-lg text-sm font-semibold ${tab === key ? 'bg-brand-600 text-white' : 'text-surface-600 hover:bg-surface-100'}`}
        >
            {label}
        </button>
    )

    return (
        <div className="max-w-5xl mx-auto space-y-6">
            <header className="flex flex-wrap items-end justify-between gap-4">
                <div>
                    <Link to="/school" className="text-sm text-brand-600 hover:underline">← {t('school.batches.title')}</Link>
                    <h1 className="text-2xl font-bold text-surface-900 mt-1">
                        {batch?.name ?? '…'}
                        {batch && <span className="ml-3 text-base font-medium text-surface-500">{t('school.batches.std', { std: batch.std_class })}</span>}
                    </h1>
                </div>
                <Link to={`/school/batches/${id}/weekly`} className="btn-primary">{t('school.batch.weeklyTab')}</Link>
            </header>

            {error && <p role="alert" className="text-red-700">{error}</p>}
            {pinNotice && (
                <div role="status" className="rounded-xl bg-amber-50 border border-amber-200 px-4 py-3 text-amber-900 font-medium">
                    {pinNotice}
                </div>
            )}

            <div role="tablist" className="flex gap-1 p-1 rounded-xl bg-white border border-surface-100 w-fit">
                {tabBtn('students', t('school.batch.studentsTab'))}
                {tabBtn('weak', t('school.batch.weakTopicsTab'))}
                {tabBtn('assigned', t('school.assign.tab'))}
            </div>

            {tab === 'students' && (
                <section className="bg-white rounded-2xl border border-surface-100 overflow-x-auto">
                    {!students ? <p className="p-6 text-surface-500">…</p> : !students.length ? (
                        <p className="p-6 text-surface-500">{t('school.batch.noStudents')}</p>
                    ) : (
                        <table className="w-full text-sm">
                            <thead className="text-left text-surface-500 border-b border-surface-100">
                                <tr>
                                    <th className="px-4 py-3 font-medium">{t('school.batch.roll')}</th>
                                    <th className="px-4 py-3 font-medium">{t('school.batch.name')}</th>
                                    <th className="px-4 py-3 font-medium text-right">{t('school.batch.testsTaken')}</th>
                                    <th className="px-4 py-3 font-medium text-right">{t('school.batch.avgScore')}</th>
                                    <th className="px-4 py-3 font-medium">{t('school.batch.lastActive')}</th>
                                    <th className="px-4 py-3" />
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-surface-100">
                                {students.map((s) => (
                                    <Fragment key={s.user_id}>
                                        <tr>
                                            <td className="px-4 py-3 font-mono text-surface-600">{s.roll_number}</td>
                                            <td className="px-4 py-3 font-medium text-surface-900">{s.full_name}</td>
                                            <td className="px-4 py-3 text-right tabular-nums">{s.tests_taken}</td>
                                            <td className="px-4 py-3 text-right tabular-nums font-semibold">
                                                {s.avg_percentage == null ? t('school.batch.never') : `${Math.round(s.avg_percentage)}%`}
                                            </td>
                                            <td className="px-4 py-3 text-surface-600">
                                                {fmtDate(s.last_attempt_at, i18n.language) ?? t('school.batch.never')}
                                            </td>
                                            <td className="px-4 py-3 text-right whitespace-nowrap space-x-3">
                                                <button className="text-brand-600 hover:underline" onClick={() => toggleStudent(s.user_id)}>
                                                    {t('school.batch.viewTopics')} {openStudent === s.user_id ? '▲' : '▼'}
                                                </button>
                                                {isAdmin && (
                                                    <button className="text-surface-500 hover:underline" onClick={() => resetPin(s)}>
                                                        {t('school.batch.resetPin')}
                                                    </button>
                                                )}
                                            </td>
                                        </tr>
                                        {openStudent === s.user_id && (
                                            <tr className="bg-surface-50">
                                                <td colSpan={6} className="px-6 py-4">
                                                    {studentWeakTopics[s.user_id] ? (
                                                        <>
                                                            <p className="text-xs text-surface-500 mb-2">
                                                                {t('school.weak.basedOn', { count: studentWeakTopics[s.user_id].attempts_considered })}
                                                            </p>
                                                            <TopicAccuracyList topics={studentWeakTopics[s.user_id].topics} />
                                                        </>
                                                    ) : '…'}
                                                </td>
                                            </tr>
                                        )}
                                    </Fragment>
                                ))}
                            </tbody>
                        </table>
                    )}
                </section>
            )}

            {tab === 'assigned' && <AssignedTestsPanel batchId={id} />}

            {tab === 'weak' && (
                <section className="bg-white rounded-2xl border border-surface-100 p-6">
                    <h2 className="font-semibold text-surface-900">{t('school.weak.title')}</h2>
                    {weak && (
                        <p className="text-xs text-surface-500 mb-4">{t('school.weak.basedOn', { count: weak.attempts_considered })}</p>
                    )}
                    {weak ? <TopicAccuracyList topics={weak.topics} /> : '…'}
                </section>
            )}
        </div>
    )
}
