/**
 * SchoolGate — wraps the whole app (ADR-015).
 *
 *  - Unknown school subdomain            → "School portal not found"
 *  - On a portal, signed in, wrong school → "This account isn't part of …"
 *  - On the root site, signed in as a school user → send them to their portal
 *  - Otherwise renders children unchanged (B2C path is untouched).
 */
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useAuthStore } from '@/modules/auth'
import { portalUrl } from '@/config/tenant'
import { useTenantStore } from '../store/tenantStore'
import { useSchoolStore } from '../store/schoolStore'
import { schoolApi } from '../api/schoolApi'

function Screen({ title, body, children }) {
    return (
        <div className="min-h-screen flex items-center justify-center bg-surface-50 px-4">
            <div className="max-w-md w-full bg-white rounded-2xl shadow-glass p-8 text-center">
                <h1 className="text-xl font-bold text-surface-900 mb-3">{title}</h1>
                {body && <p className="text-surface-600 mb-6">{body}</p>}
                {children}
            </div>
        </div>
    )
}

function rootSiteUrl() {
    const root = import.meta.env.VITE_TENANT_ROOT_DOMAIN
    return root ? `${window.location.protocol}//${root}/?school=` : '/?school='
}

export function SchoolGate({ children }) {
    const { t } = useTranslation()
    const tenantStatus = useTenantStore((s) => s.status)
    const tenantSlug = useTenantStore((s) => s.slug)
    const branding = useTenantStore((s) => s.branding)
    const isAuthenticated = useAuthStore((s) => s.isAuthenticated)
    const userId = useAuthStore((s) => s.user?.id)
    const logout = useAuthStore((s) => s.logout)
    const membershipStatus = useSchoolStore((s) => s.membershipStatus)
    const loadMembership = useSchoolStore((s) => s.loadMembership)
    const resetSchool = useSchoolStore((s) => s.reset)
    const [redirecting, setRedirecting] = useState(false)

    // On a portal: load the caller's membership whenever the signed-in user changes.
    useEffect(() => {
        if (!tenantSlug) return
        if (isAuthenticated) loadMembership()
        else resetSchool()
    }, [tenantSlug, isAuthenticated, userId, loadMembership, resetSchool])

    // On the root site: a school user belongs on their own portal.
    useEffect(() => {
        if (tenantSlug || !isAuthenticated || !import.meta.env.VITE_TENANT_ROOT_DOMAIN) return
        let cancelled = false
        schoolApi.getMyPortal().then(async ({ slug }) => {
            const url = slug && portalUrl(slug)
            if (cancelled || !url) return
            setRedirecting(true)
            await logout()   // sessions are per-origin; they sign in on the portal
            window.location.replace(`${url}/login`)
        }).catch(() => {})
        return () => { cancelled = true }
    }, [tenantSlug, isAuthenticated, userId, logout])

    if (tenantStatus === 'not_found') {
        return (
            <Screen title={t('school.notFoundTitle')} body={t('school.notFoundBody')}>
                <a href={rootSiteUrl()} className="btn-primary">{t('school.goToMainSite')}</a>
            </Screen>
        )
    }
    if (redirecting) return <Screen title={t('school.redirecting')} />
    if (tenantSlug && isAuthenticated && membershipStatus === 'mismatch') {
        return (
            <Screen
                title={t('school.mismatchTitle', { school: branding?.name || tenantSlug })}
                body={t('school.mismatchBody')}
            >
                <button
                    className="btn-primary"
                    onClick={async () => { await logout(); window.location.assign('/login') }}
                >
                    {t('school.signOut')}
                </button>
            </Screen>
        )
    }
    return children
}
