/**
 * Axios API client — shared singleton for all FastAPI calls.
 *
 * ADR-010 rules implemented here:
 *   - Request interceptor: attach JWT from authStore (getState() — not a hook)
 *   - Request interceptor: attach X-Language header for bilingual responses (ADR-003)
 *   - Response interceptor: 401 → attempt one silent Supabase token refresh + retry;
 *     if still unauthorized, await clean logout + redirect to /login.
 */
import axios from 'axios'
import { resolveTenantSlug } from '@/config/tenant'
import { supabase } from '@/config/supabaseClient'

// Lazily imported inside interceptors to avoid circular init issues
let _authStore = null
const getAuthStore = async () => {
  if (!_authStore) {
    const mod = await import('@/modules/auth/store/authStore')
    _authStore = mod.useAuthStore
  }
  return _authStore
}

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_URL,
  headers: { 'Content-Type': 'application/json' },
  timeout: 15_000,
})

// ── Request interceptor ────────────────────────────────────────────────────
apiClient.interceptors.request.use(async (config) => {
  const store = await getAuthStore()
  const { token, user } = store.getState()

  // Attach JWT for FastAPI validation
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }

  // ADR-003: tell the backend which language to resolve for bilingual content
  const lang =
    user?.preferred_language ||
    localStorage.getItem('sp_language') ||
    'en'
  config.headers['X-Language'] = lang

  // ADR-015: tell the backend which school portal this request comes from.
  // The backend verifies the caller actually belongs to it.
  const tenant = resolveTenantSlug()
  if (tenant) config.headers['X-Tenant-Slug'] = tenant

  return config
})

// ── Response interceptor ───────────────────────────────────────────────────
let _loggingOut = false
let _refreshPromise = null

async function tryRefreshSession() {
  if (_refreshPromise) return _refreshPromise
  _refreshPromise = (async () => {
    try {
      const { data, error } = await supabase.auth.refreshSession()
      if (error || !data?.session?.access_token) return null
      const store = await getAuthStore()
      store.setState({ token: data.session.access_token })
      return data.session.access_token
    } catch {
      return null
    } finally {
      _refreshPromise = null
    }
  })()
  return _refreshPromise
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalConfig = error.config

    // 401 → try silent token refresh once before forcing logout
    // (protects 90-minute exams when 60-minute JWTs expire on sleeping mobile tabs).
    // skipAuthRedirect: credential checks (school PIN login) where 401 means
    // "wrong PIN", not "session expired".
    if (error.response?.status === 401 && !originalConfig?.skipAuthRedirect) {
      if (originalConfig && !originalConfig._retried) {
        originalConfig._retried = true
        const freshToken = await tryRefreshSession()
        if (freshToken) {
          originalConfig.headers = {
            ...(originalConfig.headers || {}),
            Authorization: `Bearer ${freshToken}`,
          }
          return apiClient(originalConfig)
        }
      }

      if (!_loggingOut) {
        _loggingOut = true
        try {
          const store = await getAuthStore()
          await store.getState().logout() // await signOut so localStorage clears before reload
        } finally {
          window.location.href = '/login'
        }
      }
    }
    return Promise.reject(error)
  }
)

export default apiClient
