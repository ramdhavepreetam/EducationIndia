/**
 * SchoolLoginPage — /login on a school portal (ADR-015).
 *
 * Students: roll number + PIN (school code = the portal itself).
 * Staff:    email + password via Supabase, same as the main site.
 */
import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useAuthStore } from '@/modules/auth'
import { getRoleHome } from '@/App'
import { useTenantStore } from '../store/tenantStore'
import { schoolApi } from '../api/schoolApi'

const inputCls =
    'w-full px-4 py-3 rounded-xl bg-white/80 border border-surface-200 text-surface-900 ' +
    'placeholder:text-surface-400 focus:outline-none focus:ring-2 focus:ring-brand-500'

export function SchoolLoginPage() {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const slug = useTenantStore((s) => s.slug)
    const isAuthenticated = useAuthStore((s) => s.isAuthenticated)
    const user = useAuthStore((s) => s.user)
    const login = useAuthStore((s) => s.login)
    const loginWithSession = useAuthStore((s) => s.loginWithSession)

    const [mode, setMode] = useState('student')
    const [roll, setRoll] = useState('')
    const [pin, setPin] = useState('')
    const [email, setEmail] = useState('')
    const [password, setPassword] = useState('')
    const [error, setError] = useState('')
    const [loading, setLoading] = useState(false)

    if (isAuthenticated) return <Navigate to={getRoleHome(user)} replace />

    const submitStudent = async (e) => {
        e.preventDefault()
        setError('')
        if (!roll.trim() || !/^\d{4,6}$/.test(pin)) {
            setError(t('school.loginFailed'))
            return
        }
        setLoading(true)
        try {
            const session = await schoolApi.studentLogin(slug, { roll_number: roll.trim(), pin })
            const profile = await loginWithSession(session.access_token, session.refresh_token)
            navigate(getRoleHome(profile), { replace: true })
        } catch (err) {
            setError(err?.response?.status === 429 ? t('school.loginLocked') : t('school.loginFailed'))
        } finally {
            setLoading(false)
        }
    }

    const submitStaff = async (e) => {
        e.preventDefault()
        setError('')
        if (!email || !password) {
            setError(t('errors.required'))
            return
        }
        setLoading(true)
        try {
            const profile = await login(email, password)
            navigate(getRoleHome(profile), { replace: true })
        } catch (err) {
            setError(err?.message || t('errors.invalidCredentials'))
        } finally {
            setLoading(false)
        }
    }

    const tab = (key, label) => (
        <button
            type="button"
            role="tab"
            aria-selected={mode === key}
            onClick={() => { setMode(key); setError('') }}
            className={`flex-1 py-2 rounded-lg text-sm font-semibold transition-colors ${
                mode === key ? 'bg-brand-600 text-white' : 'text-surface-600 hover:bg-surface-100'
            }`}
        >
            {label}
        </button>
    )

    return (
        <div>
            <div role="tablist" className="flex gap-1 p-1 mb-6 rounded-xl bg-surface-100/80">
                {tab('student', t('school.studentLogin'))}
                {tab('staff', t('school.staffLogin'))}
            </div>

            {error && (
                <div role="alert" className="mb-4 px-4 py-3 rounded-xl bg-red-50 border border-red-200 text-sm text-red-700">
                    {error}
                </div>
            )}

            {mode === 'student' ? (
                <form onSubmit={submitStudent} className="space-y-4" noValidate>
                    <div>
                        <label htmlFor="roll" className="block text-sm font-medium text-surface-700 mb-1">
                            {t('school.rollNumber')}
                        </label>
                        <input
                            id="roll" className={inputCls} value={roll} autoComplete="username"
                            autoCapitalize="characters" onChange={(e) => setRoll(e.target.value)}
                        />
                    </div>
                    <div>
                        <label htmlFor="pin" className="block text-sm font-medium text-surface-700 mb-1">
                            {t('school.pin')}
                        </label>
                        <input
                            id="pin" className={`${inputCls} tracking-[0.5em] text-lg`} value={pin}
                            type="password" inputMode="numeric" autoComplete="current-password" maxLength={6}
                            onChange={(e) => setPin(e.target.value.replace(/\D/g, ''))}
                        />
                        <p className="mt-1 text-xs text-surface-500">{t('school.pinHint')}</p>
                    </div>
                    <button type="submit" className="btn-primary w-full" disabled={loading}>
                        {loading ? t('login.signingIn') : t('school.loginButton')}
                    </button>
                </form>
            ) : (
                <form onSubmit={submitStaff} className="space-y-4" noValidate>
                    <div>
                        <label htmlFor="email" className="block text-sm font-medium text-surface-700 mb-1">
                            {t('login.email')}
                        </label>
                        <input id="email" type="email" className={inputCls} value={email}
                            autoComplete="email" onChange={(e) => setEmail(e.target.value)} />
                    </div>
                    <div>
                        <label htmlFor="password" className="block text-sm font-medium text-surface-700 mb-1">
                            {t('login.password')}
                        </label>
                        <input id="password" type="password" className={inputCls} value={password}
                            autoComplete="current-password" onChange={(e) => setPassword(e.target.value)} />
                    </div>
                    <button type="submit" className="btn-primary w-full" disabled={loading}>
                        {loading ? t('login.signingIn') : t('login.submit')}
                    </button>
                </form>
            )}
        </div>
    )
}
