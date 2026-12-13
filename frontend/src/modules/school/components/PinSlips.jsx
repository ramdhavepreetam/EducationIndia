/**
 * PinSlips — cut-out login slips for students (school pilot readiness).
 *
 * PINs are never stored, so slips can only be printed right after an import,
 * a single "add student", or a PIN reset. Printing uses the shared print CSS
 * (index.css): only the .print-area is printed.
 */
import { useTranslation } from 'react-i18next'
import { useTenantStore } from '../store/tenantStore'
import { portalUrl } from '@/config/tenant'

export function PinSlips({ credentials }) {
    const { t } = useTranslation()
    const slug = useTenantStore((s) => s.slug)
    const branding = useTenantStore((s) => s.branding)
    if (!credentials?.length) return null

    const site = (portalUrl(slug) || `${window.location.origin}/?school=${slug}`).replace(/^https?:\/\//, '')

    return (
        <section className="space-y-3">
            <div className="no-print flex flex-wrap items-center justify-between gap-3">
                <div>
                    <h2 className="font-semibold text-surface-900">{t('school.slips.title')}</h2>
                    <p className="text-sm text-surface-600">{t('school.slips.hint')}</p>
                </div>
                <button type="button" className="btn-primary !px-4 !py-2" onClick={() => window.print()}>
                    {t('school.slips.print')}
                </button>
            </div>

            <div className="print-area grid grid-cols-1 sm:grid-cols-2 gap-0 bg-white">
                {credentials.map((c) => (
                    <div
                        key={c.roll_number}
                        className="border border-dashed border-surface-400 p-4 break-inside-avoid"
                        style={{ pageBreakInside: 'avoid' }}
                    >
                        <div className="flex items-center gap-2 pb-2 mb-3 border-b-2 border-brand-600">
                            {branding?.logo_url && <img src={branding.logo_url} alt="" className="w-8 h-8 object-contain" />}
                            <span className="font-bold text-brand-700 text-sm leading-tight">{branding?.name}</span>
                        </div>
                        <p className="text-lg font-bold text-surface-900 leading-tight">{c.name}</p>
                        {c.batch && <p className="text-xs text-surface-500">{c.batch}</p>}
                        <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
                            <dt className="text-surface-500">{t('school.slips.portal')}</dt>
                            <dd className="font-mono text-surface-900 break-all">{site}</dd>
                            <dt className="text-surface-500">{t('school.slips.roll')}</dt>
                            <dd className="font-mono text-lg font-bold text-surface-900">{c.roll_number}</dd>
                            <dt className="text-surface-500">{t('school.slips.pin')}</dt>
                            <dd className="font-mono text-lg font-bold tracking-[0.3em] text-surface-900">{c.pin}</dd>
                        </dl>
                        <p className="mt-3 text-[11px] text-surface-500">{t('school.slips.keepSafe')}</p>
                    </div>
                ))}
            </div>
        </section>
    )
}
