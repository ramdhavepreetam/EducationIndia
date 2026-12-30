import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'

const mocks = vi.hoisted(() => {
    const authState = {
        token: null,
        user: null,
        logout: vi.fn(),
    }

    const useAuthStore = {
        getState: () => authState,
        setState: vi.fn((partial) => {
            const next = typeof partial === 'function' ? partial(authState) : partial
            Object.assign(authState, next)
        }),
    }

    const refreshSession = vi.fn()
    const resolveTenantSlug = vi.fn(() => null)

    return {
        authState,
        useAuthStore,
        refreshSession,
        resolveTenantSlug,
    }
})

vi.mock('@/modules/auth/store/authStore', () => ({
    useAuthStore: mocks.useAuthStore,
}))

vi.mock('@/config/supabaseClient', () => ({
    supabase: {
        auth: {
            refreshSession: mocks.refreshSession,
        },
    },
}))

vi.mock('@/config/tenant', () => ({
    resolveTenantSlug: mocks.resolveTenantSlug,
}))

describe('apiClient interceptors', () => {
    let apiClient
    let mockAdapter

    beforeEach(async () => {
        vi.resetModules()
        vi.clearAllMocks()

        mocks.authState.token = 'initial-jwt-token'
        mocks.authState.user = { preferred_language: 'mr' }
        mocks.authState.logout = vi.fn().mockResolvedValue(undefined)
        mocks.resolveTenantSlug.mockReturnValue(null)
        localStorage.clear()

        vi.stubGlobal('location', {
            href: 'http://localhost:5173/dashboard',
            search: '',
            hostname: 'localhost',
        })

        const mod = await import('./apiClient')
        apiClient = mod.default
        mockAdapter = vi.fn()
        apiClient.defaults.adapter = mockAdapter
    })

    afterEach(() => {
        vi.unstubAllGlobals()
    })

    it('attaches Authorization Bearer token, X-Language, and X-Tenant-Slug headers', async () => {
        mocks.resolveTenantSlug.mockReturnValue('vidya-mandir')
        mockAdapter.mockResolvedValue({
            data: { ok: true },
            status: 200,
            statusText: 'OK',
            headers: {},
            config: {},
        })

        const res = await apiClient.get('/api/exams')

        expect(res.data).toEqual({ ok: true })
        expect(mockAdapter).toHaveBeenCalledTimes(1)
        const sentConfig = mockAdapter.mock.calls[0][0]
        expect(sentConfig.headers.Authorization).toBe('Bearer initial-jwt-token')
        expect(sentConfig.headers['X-Language']).toBe('mr')
        expect(sentConfig.headers['X-Tenant-Slug']).toBe('vidya-mandir')
    })

    it('falls back to localStorage sp_language or "en" and omits optional headers when absent', async () => {
        mocks.authState.token = null
        mocks.authState.user = null
        mocks.resolveTenantSlug.mockReturnValue(null)
        localStorage.setItem('sp_language', 'hi')

        mockAdapter.mockResolvedValue({
            data: { ok: true },
            status: 200,
            statusText: 'OK',
            headers: {},
            config: {},
        })

        await apiClient.get('/api/public')
        const firstHeaders = mockAdapter.mock.calls[0][0].headers
        expect(firstHeaders.Authorization).toBeUndefined()
        expect(firstHeaders['X-Language']).toBe('hi')
        expect(firstHeaders['X-Tenant-Slug']).toBeUndefined()

        localStorage.clear()
        await apiClient.get('/api/public')
        const secondHeaders = mockAdapter.mock.calls[1][0].headers
        expect(secondHeaders['X-Language']).toBe('en')
    })

    it('on 401 attempts silent refreshSession() and retries the request once with fresh token', async () => {
        mocks.refreshSession.mockResolvedValue({
            data: { session: { access_token: 'fresh-jwt-token' } },
            error: null,
        })

        const sentAuthHeaders = []
        mockAdapter
            .mockImplementationOnce((config) => {
                sentAuthHeaders.push(config.headers.Authorization)
                return Promise.reject({
                    response: { status: 401, data: { detail: 'Token expired' } },
                    config,
                    isAxiosError: true,
                })
            })
            .mockImplementationOnce((config) => {
                sentAuthHeaders.push(config.headers.Authorization)
                return Promise.resolve({
                    data: { recovered: true },
                    status: 200,
                    statusText: 'OK',
                    headers: {},
                    config,
                })
            })

        const res = await apiClient.get('/api/attempts/1')

        expect(res.data).toEqual({ recovered: true })
        expect(mocks.refreshSession).toHaveBeenCalledTimes(1)
        expect(mocks.useAuthStore.setState).toHaveBeenCalledWith({ token: 'fresh-jwt-token' })
        expect(mockAdapter).toHaveBeenCalledTimes(2)
        expect(sentAuthHeaders).toEqual([
            'Bearer initial-jwt-token',
            'Bearer fresh-jwt-token',
        ])
        expect(mocks.authState.logout).not.toHaveBeenCalled()
        expect(window.location.href).toBe('http://localhost:5173/dashboard')
    })

    it('on 401 with skipAuthRedirect: true does NOT refresh, logout, or redirect', async () => {
        mockAdapter.mockImplementationOnce((config) =>
            Promise.reject({
                response: { status: 401, data: { detail: 'Invalid PIN' } },
                config,
                isAxiosError: true,
            })
        )

        await expect(
            apiClient.post('/api/school/pin-login', { pin: '0000' }, { skipAuthRedirect: true })
        ).rejects.toMatchObject({
            response: { status: 401, data: { detail: 'Invalid PIN' } },
        })

        expect(mocks.refreshSession).not.toHaveBeenCalled()
        expect(mocks.authState.logout).not.toHaveBeenCalled()
        expect(window.location.href).toBe('http://localhost:5173/dashboard')
    })

    it('when refreshSession() fails on 401, awaits logout() before redirecting to /login', async () => {
        mocks.refreshSession.mockResolvedValue({
            data: { session: null },
            error: { message: 'Refresh token invalid' },
        })

        let resolveLogout
        const logoutPromise = new Promise((resolve) => {
            resolveLogout = resolve
        })
        mocks.authState.logout = vi.fn(() => logoutPromise)

        mockAdapter.mockImplementationOnce((config) =>
            Promise.reject({
                response: { status: 401, data: { detail: 'Unauthorized' } },
                config,
                isAxiosError: true,
            })
        )

        const reqPromise = apiClient.get('/api/users/me').catch((err) => err)

        // Wait for refreshSession to fail and logout() to be invoked
        await vi.waitFor(() => {
            expect(mocks.authState.logout).toHaveBeenCalledTimes(1)
        })

        // Redirect must NOT happen until logout() resolves
        expect(window.location.href).toBe('http://localhost:5173/dashboard')

        resolveLogout()
        const err = await reqPromise

        expect(err).toMatchObject({ response: { status: 401 } })
        expect(mocks.refreshSession).toHaveBeenCalledTimes(1)
        expect(window.location.href).toBe('/login')
    })

    it('if retried request still returns 401, does not refresh again and logs out + redirects', async () => {
        mocks.refreshSession.mockResolvedValue({
            data: { session: { access_token: 'fresh-jwt-token' } },
            error: null,
        })

        mockAdapter.mockImplementation((config) =>
            Promise.reject({
                response: { status: 401, data: { detail: 'Still unauthorized' } },
                config,
                isAxiosError: true,
            })
        )

        await expect(apiClient.get('/api/users/me')).rejects.toMatchObject({
            response: { status: 401 },
        })

        expect(mocks.refreshSession).toHaveBeenCalledTimes(1)
        expect(mockAdapter).toHaveBeenCalledTimes(2)
        expect(mocks.authState.logout).toHaveBeenCalledTimes(1)
        expect(window.location.href).toBe('/login')
    })
})
