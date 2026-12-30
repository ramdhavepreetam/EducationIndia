import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Routes, Route } from 'react-router-dom'

vi.mock('@/modules/auth', async () => {
    const { create } = await import('zustand')
    const useAuthStore = create((set) => ({
        user: null,
        updateUser: (updates) =>
            set((state) => ({
                user: state.user ? { ...state.user, ...updates } : state.user,
            })),
    }))
    return { useAuthStore }
})

vi.mock('../api/userApi', () => ({
    userApi: {
        getMe: vi.fn(),
        updateMe: vi.fn(),
        uploadAvatar: vi.fn(),
        changePassword: vi.fn(),
    },
}))

import { useAuthStore } from '@/modules/auth'
import { userApi } from '../api/userApi'
import { useUserStore } from '../store/userStore'
import OnboardingGuard from './OnboardingGuard'

function renderGuard(initialEntry = '/dashboard') {
    return render(
        <MemoryRouter initialEntries={[initialEntry]}>
            <Routes>
                <Route
                    path="/dashboard"
                    element={
                        <OnboardingGuard>
                            <div>Protected Dashboard</div>
                        </OnboardingGuard>
                    }
                />
                <Route path="/onboarding" element={<div>Onboarding Flow</div>} />
                <Route path="/login" element={<div>Login Page</div>} />
            </Routes>
        </MemoryRouter>
    )
}

describe('OnboardingGuard', () => {
    beforeEach(() => {
        vi.clearAllMocks()
        useAuthStore.setState({ user: null })
        useUserStore.setState({
            profile: null,
            isLoading: false,
            isSaving: false,
            saveSuccess: false,
            error: null,
        })
    })

    it('renders children when user is onboarded', () => {
        useAuthStore.setState({
            user: { id: 'u1', full_name: 'Aarav', is_onboarded: true },
        })
        useUserStore.setState({
            profile: { id: 'u1', full_name: 'Aarav', is_onboarded: true },
        })

        renderGuard()

        expect(screen.getByText('Protected Dashboard')).toBeInTheDocument()
        expect(userApi.getMe).not.toHaveBeenCalled()
    })

    it('redirects to /onboarding when is_onboarded is false', () => {
        useAuthStore.setState({
            user: { id: 'u2', full_name: 'Meera', is_onboarded: false },
        })
        useUserStore.setState({
            profile: { id: 'u2', full_name: 'Meera', is_onboarded: false },
        })

        renderGuard()

        expect(screen.getByText('Onboarding Flow')).toBeInTheDocument()
        expect(screen.queryByText('Protected Dashboard')).not.toBeInTheDocument()
    })

    it('redirects to /login when user is unauthenticated', () => {
        useAuthStore.setState({ user: null })

        renderGuard()

        expect(screen.getByText('Login Page')).toBeInTheDocument()
        expect(screen.queryByText('Protected Dashboard')).not.toBeInTheDocument()
    })

    it('shows Retry UI (not infinite spinner) when loadProfile errors and user.is_onboarded is undefined, and clicking Retry calls loadProfile() again', async () => {
        const user = userEvent.setup()

        useAuthStore.setState({
            user: { id: 'u3', full_name: 'Rohan' }, // is_onboarded is undefined
        })
        userApi.getMe
            .mockRejectedValueOnce(new Error('Network timeout'))
            .mockResolvedValueOnce({ id: 'u3', full_name: 'Rohan', is_onboarded: true })

        renderGuard()

        // First loadProfile() fails -> Retry UI appears instead of infinite spinner
        await waitFor(() => {
            expect(screen.getByText('Network timeout')).toBeInTheDocument()
        })
        const retryButton = screen.getByRole('button', { name: /retry/i })
        expect(retryButton).toBeInTheDocument()
        expect(userApi.getMe).toHaveBeenCalledTimes(1)

        // Clicking Retry calls loadProfile() again and renders children once resolved
        await user.click(retryButton)

        await waitFor(() => {
            expect(screen.getByText('Protected Dashboard')).toBeInTheDocument()
        })
        expect(userApi.getMe).toHaveBeenCalledTimes(2)
    })
})
