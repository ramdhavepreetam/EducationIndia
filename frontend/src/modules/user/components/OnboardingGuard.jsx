/**
 * OnboardingGuard — wraps protected routes that require onboarding.
 *
 * Redirects to /onboarding if user.is_onboarded is false.
 * Shows a loading spinner while profile is loading, or a retry UI on network failure
 * (never deadlocks in an infinite spinner).
 *
 * /onboarding route itself must NOT be wrapped by this guard
 * (otherwise → infinite redirect loop).
 */
import { useEffect } from 'react'
import { Navigate } from 'react-router-dom'
import { useAuthStore } from '@/modules/auth'
import { useUserStore } from '../store/userStore'

export default function OnboardingGuard({ children }) {
  const user        = useAuthStore((s) => s.user)
  const profile     = useUserStore((s) => s.profile)
  const isLoading   = useUserStore((s) => s.isLoading)
  const error       = useUserStore((s) => s.error)
  const loadProfile = useUserStore((s) => s.loadProfile)

  // Load full profile if logged in and not yet fetched (and not already failed)
  useEffect(() => {
    if (user && !profile && !isLoading && !error) {
      loadProfile()
    }
  }, [user, profile, isLoading, error, loadProfile])

  // Not authenticated — ProtectedRoute handles this, but just in case
  if (!user) return <Navigate to="/login" replace />

  // Profile load failed and authStore doesn't know onboarding state → show retry
  if (!profile && error && user.is_onboarded === undefined) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[50vh] p-4 text-center">
        <p className="text-sm text-red-600 mb-3">{error}</p>
        <button
          type="button"
          onClick={() => loadProfile()}
          className="px-4 py-2 rounded-lg bg-brand-600 text-white text-sm font-semibold hover:bg-brand-700"
        >
          Retry
        </button>
      </div>
    )
  }

  // Use loaded profile when available, falling back to authStore.user (which already
  // comes from /api/users/me) so transient failures don't trap onboarded users.
  const effective = profile || (user.is_onboarded !== undefined ? user : null)

  if (!effective) {
    return (
      <div className="flex items-center justify-center min-h-[50vh]">
        <div className="w-8 h-8 border-3 border-brand-500 border-t-transparent rounded-full animate-spin" />
      </div>
    )
  }

  if (!effective.is_onboarded) {
    return <Navigate to="/onboarding" replace />
  }

  return children
}
