/**
 * ImportStudentsPage — school admin bulk-adds students from CSV (ADR-015).
 * Flow: choose file → server-side preview (row errors) → create → download PINs.
 */
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useTenantStore } from '../store/tenantStore'
import { schoolApi } from '../api/schoolApi'
import { downloadCsv, STUDENT_TEMPLATE_HEADER, STUDENT_TEMPLATE_ROWS } from '../utils/csv'
import { PinSlips } from '../components/PinSlips'

// ScholarPath errors arrive as {error}, FastAPI HTTPExceptions as {detail}.
const errBody = (e) => e?.response?.data?.error ?? e?.response?.data?.detail
const apiError = (e) => {
    const body = errBody(e)
    return body?.message || (typeof body === 'string' ? body : null) || e?.message || 'Error'
}

export function ImportStudentsPage() {
    const { t } = useTranslation()
    const slug = useTenantStore((s) => s.slug)
    const fileRef = useRef(null)
    const [file, setFile] = useState(null)
    const [preview, setPreview] = useState(null)
    const [result, setResult] = useState(null)
    const [busy, setBusy] = useState(null)   // 'preview' | 'commit' | null
    const [error, setError] = useState('')

    const pick = (f) => {
        setFile(f || null)
        setPreview(null)
        setResult(null)
        setError('')
    }

    const runPreview = async () => {
        if (!file) return
        setBusy('preview'); setError('')
        try {
            setPreview(await schoolApi.previewImport(file))
        } catch (e) {
            setError(String(apiError(e)))
        } finally {
            setBusy(null)
        }
    }

    const runCommit = async () => {
        setBusy('commit'); setError('')
        try {
            const res = await schoolApi.commitImport(file)
            setResult(res)
            setPreview(null)
        } catch (e) {
            const detail = errBody(e)
            if (detail?.errors) setPreview({ valid: false, rows: [], errors: detail.errors, total_rows: 0 })
            else setError(String(apiError(e)))
        } finally {
            setBusy(null)
        }
    }

    const downloadCredentials = () => {
        downloadCsv(
            `${slug}-student-logins.csv`,
            ['name', 'roll_number', 'batch', 'pin'],
            result.credentials.map((c) => [c.name, c.roll_number, c.batch, c.pin]),
        )
    }

    return (
        <div className="max-w-3xl mx-auto space-y-6">
            <header>
                <h1 className="text-2xl font-bold text-surface-900">{t('school.import.title')}</h1>
                <p className="text-surface-600 mt-1">{t('school.import.subtitle')}</p>
            </header>

            <section className="bg-white rounded-2xl border border-surface-100 p-6 space-y-4">
                <p className="text-sm text-surface-600">{t('school.import.columns')}</p>
                <div className="flex flex-wrap gap-3">
                    <button type="button" className="btn-secondary"
                        onClick={() => downloadCsv('students-template.csv', STUDENT_TEMPLATE_HEADER, STUDENT_TEMPLATE_ROWS)}>
                        {t('school.import.template')}
                    </button>
                    <input ref={fileRef} type="file" accept=".csv,text/csv" className="hidden"
                        onChange={(e) => pick(e.target.files?.[0])} />
                    <button type="button" className="btn-secondary" onClick={() => fileRef.current?.click()}>
                        {t('school.import.choose')}
                    </button>
                    {file && <span className="self-center text-sm text-surface-700">{file.name}</span>}
                </div>
                <button type="button" className="btn-primary" disabled={!file || busy} onClick={runPreview}>
                    {t('school.import.preview')}
                </button>
                {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
            </section>

            {preview && (
                <section className="bg-white rounded-2xl border border-surface-100 p-6 space-y-4">
                    {preview.errors.length > 0 ? (
                        <>
                            <h2 className="font-semibold text-red-700">{t('school.import.errors')}</h2>
                            <ul className="divide-y divide-surface-100 text-sm">
                                {preview.errors.map((e, i) => (
                                    <li key={i} className="py-2 flex gap-3">
                                        <span className="font-mono text-surface-500 w-16 shrink-0">
                                            {e.row > 0 ? t('school.import.row', { row: e.row }) : '—'}
                                        </span>
                                        <span className="text-surface-800">{e.message}</span>
                                    </li>
                                ))}
                            </ul>
                        </>
                    ) : (
                        <>
                            <h2 className="font-semibold text-surface-900">
                                {t('school.import.ready', { count: preview.rows.length })}
                            </h2>
                            <div className="overflow-x-auto max-h-80 overflow-y-auto">
                                <table className="w-full text-sm">
                                    <thead className="text-left text-surface-500 sticky top-0 bg-white">
                                        <tr>
                                            <th className="py-2 pr-4">{t('school.batch.roll')}</th>
                                            <th className="py-2 pr-4">{t('school.batch.name')}</th>
                                            <th className="py-2 pr-4">Std</th>
                                            <th className="py-2">{t('school.nav.batches')}</th>
                                        </tr>
                                    </thead>
                                    <tbody className="divide-y divide-surface-100">
                                        {preview.rows.map((r) => (
                                            <tr key={r.row}>
                                                <td className="py-2 pr-4 font-mono">{r.roll_number}</td>
                                                <td className="py-2 pr-4">{r.name}</td>
                                                <td className="py-2 pr-4">{r.std_class}</td>
                                                <td className="py-2">{r.batch}</td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                            <button type="button" className="btn-primary" disabled={busy} onClick={runCommit}>
                                {busy === 'commit' ? t('school.import.creating') : t('school.import.commit', { count: preview.rows.length })}
                            </button>
                        </>
                    )}
                </section>
            )}

            {result && (
                <section className="bg-white rounded-2xl border border-surface-100 p-6 space-y-4">
                    <h2 className="font-semibold text-emerald-700">{t('school.import.done', { count: result.created })}</h2>
                    {result.created > 0 && (
                        <div className="rounded-xl bg-amber-50 border border-amber-200 p-4 space-y-3">
                            <p className="text-sm font-medium text-amber-900">{t('school.import.credentialsWarning')}</p>
                            <button type="button" className="btn-primary" onClick={downloadCredentials}>
                                {t('school.import.downloadCredentials')}
                            </button>
                        </div>
                    )}
                    <PinSlips credentials={result.credentials} />
                    {result.failed.length > 0 && (
                        <div>
                            <h3 className="text-sm font-semibold text-red-700 mb-2">{t('school.import.failedRows')}</h3>
                            <ul className="text-sm space-y-1">
                                {result.failed.map((f) => (
                                    <li key={f.row}>{t('school.import.row', { row: f.row })}: {f.message}</li>
                                ))}
                            </ul>
                        </div>
                    )}
                </section>
            )}
        </div>
    )
}
