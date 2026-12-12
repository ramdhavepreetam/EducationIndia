/** /school — batch list for school staff (ADR-015). */
import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useSchoolStore } from '../store/schoolStore'

export function SchoolHomePage() {
    const { t } = useTranslation()
    const { batches, loadBatches, isLoading, error, membership } = useSchoolStore()

    useEffect(() => { loadBatches() }, [loadBatches])

    return (
        <div className="max-w-5xl mx-auto space-y-6">
            <header className="flex flex-wrap items-end justify-between gap-4">
                <div>
                    <h1 className="text-2xl font-bold text-surface-900">{t('school.batches.title')}</h1>
                    <p className="text-surface-600 mt-1">{t('school.batches.subtitle')}</p>
                </div>
                {membership?.member_role === 'school_admin' && (
                    <Link to="/school/students/import" className="btn-primary">{t('school.nav.importStudents')}</Link>
                )}
            </header>

            {error && <p role="alert" className="text-red-700">{error}</p>}
            {isLoading && !batches.length && <p className="text-surface-500">…</p>}
            {!isLoading && !batches.length && !error && (
                <div className="bg-white rounded-2xl border border-dashed border-surface-300 p-10 text-center text-surface-600">
                    {t('school.batches.empty')}
                </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {batches.map((b) => (
                    <Link
                        key={b.id}
                        to={`/school/batches/${b.id}`}
                        className="group bg-white rounded-2xl border border-surface-100 p-5 hover:border-brand-500 hover:shadow-md transition"
                    >
                        <div className="flex items-start justify-between">
                            <h2 className="text-lg font-semibold text-surface-900 group-hover:text-brand-600">{b.name}</h2>
                            <span className="text-xs font-semibold px-2 py-1 rounded-full bg-brand-500/10 text-brand-700">
                                {t('school.batches.std', { std: b.std_class })}
                            </span>
                        </div>
                        <p className="mt-3 text-3xl font-bold tabular-nums text-surface-900">{b.student_count}</p>
                        <p className="text-sm text-surface-500">{t('school.batches.students')}</p>
                    </Link>
                ))}
            </div>
        </div>
    )
}
