/** Logo + name for the current school portal, or the ScholarPath mark on the root site. */
import { useTranslation } from 'react-i18next'
import { useTenantStore } from '../store/tenantStore'

export function SchoolBrandMark({ variant = 'sidebar' }) {
    const { t } = useTranslation()
    const branding = useTenantStore((s) => s.branding)
    const light = variant === 'auth'

    if (!branding) {
        return (
            <>
                <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-brand-500 to-accent-500 flex items-center justify-center">
                    <span className="text-sm font-extrabold text-white">S</span>
                </div>
                <span className="text-lg font-bold text-gradient">{t('app.name')}</span>
            </>
        )
    }
    return (
        <>
            {branding.logo_url ? (
                <img src={branding.logo_url} alt="" className="w-9 h-9 rounded-xl object-contain bg-white" />
            ) : (
                <div className="w-9 h-9 rounded-xl bg-brand-600 flex items-center justify-center">
                    <span className="text-sm font-extrabold text-white">{branding.name.slice(0, 1)}</span>
                </div>
            )}
            <span className={`text-base font-bold leading-tight line-clamp-2 ${light ? 'text-white' : 'text-brand-700'}`}>
                {branding.name}
            </span>
        </>
    )
}
