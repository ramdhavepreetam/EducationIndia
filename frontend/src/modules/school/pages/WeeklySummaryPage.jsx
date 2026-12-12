/**
 * /school/batches/:batchId/weekly — printable weekly summary (ADR-015).
 *
 * The report is plain HTML sized for A4. "Print" uses the browser (print CSS
 * in index.css shows only .print-area). "Download PDF" rasterises it with
 * html2canvas + jsPDF (as the student report card does), which renders
 * Marathi correctly without embedding Devanagari fonts in the PDF.
 */
import { useEffect, useRef, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useSchoolStore } from '../store/schoolStore'
import { useTenantStore } from '../store/tenantStore'
import { TopicAccuracyList } from '../components/TopicAccuracyList'

const toIso = (d) => {
    const z = new Date(d.getTime() - d.getTimezoneOffset() * 60000)
    return z.toISOString().slice(0, 10)
}
const shiftWeek = (iso, days) => {
    const d = new Date(`${iso}T00:00:00`)
    d.setDate(d.getDate() + days)
    return toIso(d)
}

function Stat({ label, value, sub, tone = 'neutral' }) {
    const toneCls = { up: 'text-emerald-700', down: 'text-red-700', neutral: 'text-surface-500' }[tone]
    return (
        <div className="rounded-xl border border-surface-200 p-4">
            <p className="text-xs font-medium uppercase tracking-wide text-surface-500">{label}</p>
            <p className="mt-1 text-3xl font-bold tabular-nums text-surface-900">{value}</p>
            {sub && <p className={`mt-1 text-xs font-medium ${toneCls}`}>{sub}</p>}
        </div>
    )
}

export function WeeklySummaryPage() {
    const { batchId } = useParams()
    const [params, setParams] = useSearchParams()
    const { t, i18n } = useTranslation()
    const { weeklySummary: s, loadWeeklySummary, isLoading, error } = useSchoolStore()
    const branding = useTenantStore((st) => st.branding)
    const reportRef = useRef(null)
    const [pdfBusy, setPdfBusy] = useState(false)

    const week = params.get('week') || null
    useEffect(() => { loadWeeklySummary(Number(batchId), week) }, [batchId, week, loadWeeklySummary])

    const locale = i18n.language === 'mr' ? 'mr-IN' : 'en-IN'
    const fmt = (iso, opts = { day: 'numeric', month: 'short', year: 'numeric' }) =>
        new Date(`${iso}T00:00:00`).toLocaleDateString(locale, opts)
    const pct = (v) => (v == null ? '—' : `${Math.round(v)}%`)
    const isCurrentWeek = s && toIso(new Date()) <= s.week_end

    const goWeek = (days) => s && setParams({ week: shiftWeek(s.week_start, days) })

    const downloadPdf = async () => {
        if (!reportRef.current || !s) return
        setPdfBusy(true)
        try {
            const [{ default: html2canvas }, { jsPDF }] = await Promise.all([import('html2canvas'), import('jspdf')])
            const canvas = await html2canvas(reportRef.current, { scale: 2, useCORS: true, backgroundColor: '#ffffff' })
            const pdf = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' })
            const pageW = pdf.internal.pageSize.getWidth()
            const pageH = pdf.internal.pageSize.getHeight()
            const imgH = (canvas.height * pageW) / canvas.width
            const img = canvas.toDataURL('image/png')
            // Tall reports flow onto extra A4 pages.
            for (let y = 0; y < imgH; y += pageH) {
                if (y > 0) pdf.addPage()
                pdf.addImage(img, 'PNG', 0, -y, pageW, imgH)
            }
            const safe = (x) => String(x).replace(/[^\w\-]+/g, '_')
            pdf.save(`${safe(s.school_name)}_${safe(s.batch_name)}_${s.week_start}.pdf`)
        } finally {
            setPdfBusy(false)
        }
    }

    let trend = null
    if (s) {
        if (s.avg_percentage == null || s.prev_avg_percentage == null) {
            trend = { text: t('school.weekly.noChange'), tone: 'neutral' }
        } else {
            const d = Math.round(s.avg_percentage - s.prev_avg_percentage)
            trend = {
                text: `${d > 0 ? '▲' : d < 0 ? '▼' : '•'} ${Math.abs(d)} ${t('school.weekly.vsLastWeek')}`,
                tone: d > 0 ? 'up' : d < 0 ? 'down' : 'neutral',
            }
        }
    }

    return (
        <div className="max-w-4xl mx-auto space-y-4">
            {/* Toolbar — never printed */}
            <div className="no-print flex flex-wrap items-center justify-between gap-3">
                <Link to={`/school/batches/${batchId}`} className="text-sm text-brand-600 hover:underline">
                    ← {s?.batch_name ?? t('school.batches.title')}
                </Link>
                <div className="flex flex-wrap gap-2">
                    <button className="btn-secondary !px-4 !py-2" onClick={() => goWeek(-7)} disabled={!s}>
                        ← {t('school.weekly.prevWeek')}
                    </button>
                    <button className="btn-secondary !px-4 !py-2" onClick={() => goWeek(7)} disabled={!s || isCurrentWeek}>
                        {t('school.weekly.nextWeek')} →
                    </button>
                    <button className="btn-secondary !px-4 !py-2" onClick={() => window.print()} disabled={!s}>
                        {t('school.weekly.print')}
                    </button>
                    <button className="btn-primary !px-4 !py-2" onClick={downloadPdf} disabled={!s || pdfBusy}>
                        {pdfBusy ? t('school.weekly.generating') : t('school.weekly.downloadPdf')}
                    </button>
                </div>
            </div>

            {error && <p role="alert" className="no-print text-red-700">{error}</p>}
            {isLoading && !s && <p className="no-print text-surface-500">…</p>}

            {s && (
                <article ref={reportRef} className="print-area bg-white rounded-2xl border border-surface-100 shadow-sm mx-auto w-full max-w-[794px] p-8 sm:p-10 text-surface-900">
                    {/* Header */}
                    <header className="flex items-center gap-4 pb-5 border-b-4 border-brand-600">
                        {branding?.logo_url && (
                            <img src={branding.logo_url} alt="" crossOrigin="anonymous" className="w-16 h-16 object-contain" />
                        )}
                        <div className="flex-1 min-w-0">
                            <p className="text-sm font-semibold text-brand-700">{s.school_name}</p>
                            <h1 className="text-2xl font-bold leading-tight">{t('school.weekly.title')}</h1>
                            <p className="text-sm text-surface-600">
                                {s.batch_name} · {t('school.batches.std', { std: s.std_class })} ·{' '}
                                {t('school.weekly.weekOf', {
                                    start: fmt(s.week_start, { day: 'numeric', month: 'short' }),
                                    end: fmt(s.week_end),
                                })}
                            </p>
                        </div>
                    </header>

                    {/* Headline numbers */}
                    <section className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-6">
                        <Stat label={t('school.weekly.active')} value={`${s.active_students}/${s.student_count}`} sub={t('school.weekly.students')} />
                        <Stat label={t('school.weekly.testsTaken')} value={s.tests_taken} />
                        <Stat label={t('school.weekly.avgScore')} value={pct(s.avg_percentage)} sub={trend?.text} tone={trend?.tone} />
                        <Stat label={t('school.weekly.prevWeek')} value={pct(s.prev_avg_percentage)} sub={t('school.weekly.avgScore')} />
                    </section>

                    {/* Weak topics */}
                    <section className="mt-8 break-inside-avoid">
                        <h2 className="text-lg font-bold mb-2">{t('school.weekly.weakTopics')}</h2>
                        <TopicAccuracyList topics={s.weak_topics} />
                    </section>

                    {/* Students */}
                    <section className="mt-8 grid md:grid-cols-2 gap-6">
                        <div className="break-inside-avoid">
                            <h2 className="text-lg font-bold mb-2">{t('school.weekly.needsAttention')}</h2>
                            {s.needs_attention.length === 0 ? (
                                <p className="text-sm text-surface-600">{t('school.weekly.noneNeedAttention')}</p>
                            ) : (
                                <ul className="divide-y divide-surface-100 text-sm">
                                    {s.needs_attention.map((a) => (
                                        <li key={a.user_id} className="py-2 flex items-center justify-between gap-3">
                                            <span>
                                                <span className="font-medium">{a.full_name}</span>
                                                <span className="ml-2 font-mono text-xs text-surface-500">#{a.roll_number}</span>
                                            </span>
                                            <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${
                                                a.reason === 'low_score' ? 'bg-red-50 text-red-700' : 'bg-surface-100 text-surface-600'
                                            }`}>
                                                {a.reason === 'low_score'
                                                    ? `${t('school.weekly.lowScore')} · ${pct(a.avg_percentage)}`
                                                    : t('school.weekly.inactive')}
                                            </span>
                                        </li>
                                    ))}
                                </ul>
                            )}
                        </div>
                        <div className="break-inside-avoid">
                            <h2 className="text-lg font-bold mb-2">{t('school.weekly.mostImproved')}</h2>
                            {s.most_improved.length === 0 ? (
                                <p className="text-sm text-surface-600">{t('school.weekly.noImproved')}</p>
                            ) : (
                                <ul className="divide-y divide-surface-100 text-sm">
                                    {s.most_improved.map((m) => (
                                        <li key={m.user_id} className="py-2 flex items-center justify-between gap-3">
                                            <span>
                                                <span className="font-medium">{m.full_name}</span>
                                                <span className="ml-2 font-mono text-xs text-surface-500">#{m.roll_number}</span>
                                            </span>
                                            <span className="tabular-nums text-xs text-surface-600">
                                                {pct(m.avg_last_week)} → <span className="font-semibold text-surface-900">{pct(m.avg_this_week)}</span>
                                                <span className="ml-2 font-semibold text-emerald-700">▲ {Math.round(m.delta)}</span>
                                            </span>
                                        </li>
                                    ))}
                                </ul>
                            )}
                        </div>
                    </section>

                    <footer className="mt-10 pt-4 border-t border-surface-200 text-xs text-surface-500">
                        {t('school.weekly.footer', {
                            school: s.school_name,
                            date: new Date().toLocaleDateString(locale, { day: 'numeric', month: 'short', year: 'numeric' }),
                        })}
                    </footer>
                </article>
            )}
        </div>
    )
}
