/**
 * tenantStore — which school portal (if any) this tab is on, and its branding.
 * status: 'none' (root B2C site) | 'loading' | 'ready' | 'not_found'
 */
import { create } from 'zustand'
import { applyBranding, resolveTenantSlug } from '@/config/tenant'
import { schoolApi } from '../api/schoolApi'

export const useTenantStore = create((set, get) => ({
    slug: null,
    branding: null,
    status: 'none',
    isLoading: false,
    error: null,

    init: async () => {
        const slug = resolveTenantSlug()
        if (!slug) {
            set({ slug: null, branding: null, status: 'none' })
            return
        }
        set({ slug, status: 'loading', isLoading: true, error: null })
        try {
            const branding = await schoolApi.getBranding(slug)
            applyBranding(branding)
            set({ branding, status: 'ready' })
        } catch (e) {
            const notFound = e.response?.status === 404 || e.response?.status === 400
            set({ status: notFound ? 'not_found' : 'ready', error: notFound ? null : 'branding_unavailable' })
        } finally {
            set({ isLoading: false })
        }
    },

    isSchoolPortal: () => get().slug !== null,

    reset: () => set({ slug: null, branding: null, status: 'none', isLoading: false, error: null }),
}))
