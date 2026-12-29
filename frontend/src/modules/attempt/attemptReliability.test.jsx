import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { useAttemptStore } from './store/attemptStore'
import QuestionPalette from './components/QuestionPalette'

vi.mock('./api/attemptApi', () => ({
    attemptApi: {
        submit: vi.fn(),
        saveResponse: vi.fn(),
        getExamDeliveryQuestions: vi.fn(),
        start: vi.fn(),
        getState: vi.fn(),
        listAttempts: vi.fn(),
    },
}))

import { attemptApi } from './api/attemptApi'

describe('Phase 2 attempt reliability', () => {
    beforeEach(() => {
        useAttemptStore.getState().reset()
        vi.clearAllMocks()
    })

    it('submitExam merges result into currentAttempt so ExamSubmittedPage renders score', async () => {
        useAttemptStore.setState({
            currentAttempt: { attempt_id: 'att-1', status: 'ongoing' },
        })
        attemptApi.submit.mockResolvedValue({
            attempt_id: 'att-1',
            status: 'submitted',
            total_score: 120,
            total_correct: 60,
            total_wrong: 10,
            total_skipped: 5,
            percentage: 80.0,
            grade: 'Good',
        })

        await useAttemptStore.getState().submitExam('att-1')
        const state = useAttemptStore.getState()
        expect(state.currentAttempt.status).toBe('submitted')
        expect(state.currentAttempt.total_score).toBe(120)
        expect(state.currentAttempt.percentage).toBe(80.0)
        expect(state.currentAttempt.grade).toBe('Good')
    })

    it('QuestionPalette marks multi-select answered questions as green (answered)', () => {
        useAttemptStore.setState({
            currentQuestionNo: 2,
            responses: {
                1: {
                    selectedOption: null,
                    selectedOptions: [1, 3],
                    isMarkedReview: false,
                    visitCount: 1,
                    questionId: 101,
                },
                2: {
                    selectedOption: null,
                    selectedOptions: [],
                    isMarkedReview: false,
                    visitCount: 1,
                    questionId: 102,
                },
            },
        })

        const questions = [
            { id: 101, question_no: 1, is_multi_select: true },
            { id: 102, question_no: 2, is_multi_select: true },
            { id: 103, question_no: 3, is_cancelled: true },
        ]
        render(<QuestionPalette questions={questions} onNavigate={vi.fn()} />)

        const q1 = screen.getByRole('button', { name: 'Question 1' })
        const q2 = screen.getByRole('button', { name: 'Question 2' })
        const q3 = screen.getByRole('button', { name: 'Question 3' })

        expect(q1.className).toContain('bg-green-500')
        expect(q2.className).toContain('bg-white')
        expect(q3.className).toContain('line-through')
    })
})
