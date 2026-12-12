/**
 * SchoolStaffRoute — school portal pages for staff (ADR-015).
 * UX guard only; the backend enforces the same rule on every request.
 */
import { Navigate } from 'react-router-dom'
import { useTenantStore } from '../store/tenantStore'
import { useSchoolStore } from '../store/schoolStore'

export function SchoolStaffRoute({ children, adminOnly = false }) {
    const slug = useTenantStore((s) => s.slug)
    const membership = useSchoolStore((s) => s.membership)
    const status = useSchoolStore((s) => s.membershipStatus)

    if (!slug) return <Navigate to="/" replace />
    if (status === 'idle' || status === 'loading') {
        return (
            <div className="min-h-[40vh] flex items-center justify-center">
                <div className="w-10 h-10 border-4 border-brand-200 border-t-brand-500 rounded-full animate-spin" />
            </div>
        )
    }
    const role = membership?.member_role
    const allowed = adminOnly ? role === 'school_admin' : ['school_admin', 'teacher'].includes(role)
    if (!allowed) return <Navigate to="/dashboard" replace />
    return children
}
