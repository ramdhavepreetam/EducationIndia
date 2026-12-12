import { render, screen } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import i18n from '@/config/i18n'
import { useSchoolStore } from '../store/schoolStore'
import { useTenantStore } from '../store/tenantStore'
import { WeeklySummaryPage } from './WeeklySummaryPage'

const SUMMARY = {
    school_name: 'Jnana Prabodhini',
    batch_id: 3, batch_name: '5-A', std_class: 5,
    week_start: '2026-12-07', week_end: '2026-12-13',
    student_count: 30, active_students: 26, tests_taken: 41,
    avg_percentage: 62.4, prev_avg_percentage: 57.1,
    weak_topics: [{ topic_id: 1, name: 'Fractions', name_mr: 'अपूर्णांक', correct: 18, total: 60, accuracy: 30 }],
    needs_attention: [{ user_id: 'u1', full_name: 'Aarav', roll_number: '12', tests_this_week: 1, avg_percentage: 28, reason: 'low_score' }],
    most_improved: [{ user_id: 'u2', full_name: 'Sai', roll_number: '7', avg_this_week: 70, avg_last_week: 50, delta: 20 }],
}

function renderPage() {
    return render(
        <MemoryRouter initialEntries={['/school/batches/3/weekly']}>
            <Routes>
                <Route path="/school/batches/:batchId/weekly" element={<WeeklySummaryPage />} />
            </Routes>
        </MemoryRouter>
    )
}

describe('WeeklySummaryPage', () => {
    beforeEach(() => {
        useTenantStore.setState({ slug: 'jp', branding: { name: 'Jnana Prabodhini' }, status: 'ready' })
        useSchoolStore.setState({ weeklySummary: SUMMARY, isLoading: false, error: null, loadWeeklySummary: vi.fn() })
    })

    it('renders the headline numbers, topics and student lists', async () => {
        await i18n.changeLanguage('en')
        renderPage()
        expect(screen.getByText('Weekly summary')).toBeInTheDocument()
        expect(screen.getByText('26/30')).toBeInTheDocument()
        expect(screen.getByText('62%')).toBeInTheDocument()
        expect(screen.getByText(/▲ 5 vs last week/)).toBeInTheDocument()
        expect(screen.getByText('Fractions')).toBeInTheDocument()
        expect(screen.getByText('Aarav')).toBeInTheDocument()
        expect(screen.getByText('Sai')).toBeInTheDocument()
        expect(screen.getByRole('button', { name: 'Download PDF' })).toBeInTheDocument()
    })

    it('uses Marathi labels and Marathi topic names', async () => {
        await i18n.changeLanguage('mr')
        renderPage()
        expect(screen.getByText('साप्ताहिक सारांश')).toBeInTheDocument()
        expect(screen.getByText('अपूर्णांक')).toBeInTheDocument()
        expect(screen.getByText('लक्ष देण्याची गरज असलेले विद्यार्थी')).toBeInTheDocument()
        await i18n.changeLanguage('en')
    })
})
