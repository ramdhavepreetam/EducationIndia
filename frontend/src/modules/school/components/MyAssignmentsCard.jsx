/** Student dashboard (school portal): tests assigned by the student's teachers. */
import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useSchoolStore } from '../store/schoolStore'

export function MyAssignmentsCard() {
    const { t, i18n } = useTranslation()
    const mr = i18n.language === 'mr'
    const rows = useSchoolStore((s) => s.myAssignments)
    const load = useSchoolStore((s) => s.loadMyAssignments)
    useEffect(() => { load() }, [load])

    const fmt = (iso) => new Date(iso).toLocaleDateString(mr ? 'mr-IN' : 'en-IN', { day: 'numeric', month: 'short' })

    return (
        <section>
            <h2 className="text-xl font-bold text-surface-800 mb-4">{t('school.myTests.title')}</h2>
            <div className="bg-white rounded-xl border border-surface-200 shadow-sm overflow-hidden">
                {rows === null ? <p className="p-5 text-surface-500">…</p> : !rows.length ? (
                    <p className="p-5 text-sm text-surface-500">{t('school.myTests.none')}</p>
                ) : (
                    <ul className="divide-y divide-surface-100">
                        {rows.map((r) => (
                            <li key={r.exam_id} className="px-5 py-4 flex items-center justify-between gap-3">
                                <div className="min-w-0">
                                    <p className="font-medium text-surface-900 truncate">
                                        {r.paper_code ? `${r.paper_code} · ` : ''}{(mr && r.title_mr) || r.title_en}
                                    </p>
                                    <p className="text-xs mt-0.5">
                                        {r.completed ? (
                                            <span className="font-semibold text-emerald-700">✓ {t('school.myTests.done')}</span>
                                        ) : r.overdue ? (
                                            <span className="font-semibold text-red-700">{t('school.myTests.overdue')} · {fmt(r.due_at)}</span>
                                        ) : r.due_at ? (
                                            <span className="text-amber-700">{t('school.myTests.due', { date: fmt(r.due_at) })}</span>
                                        ) : null}
                                    </p>
                                </div>
                                <Link
                                    to={`/exam/${r.exam_id}/start`}
                                    className={r.completed ? 'btn-secondary !px-3 !py-1.5 !text-xs shrink-0' : 'btn-primary !px-3 !py-1.5 !text-xs shrink-0'}
                                >
                                    {r.completed ? t('school.myTests.again') : t('school.myTests.start')}
                                </Link>
                            </li>
                        ))}
                    </ul>
                )}
                <p className="px-5 py-3 text-xs text-surface-500 bg-surface-50 border-t border-surface-100">{t('school.myTests.fullAccess')}</p>
            </div>
        </section>
    )
}
