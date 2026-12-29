import { create } from 'zustand'
import { attemptApi } from '../api/attemptApi'

export const useAttemptStore = create((set, get) => ({
    // State shape
    currentAttempt: null,
    questions: [],
    responses: {}, // { [questionNo]: { selectedOption, selectedOptions, isMarkedReview, visitCount, questionId } }
    currentQuestionNo: 1,
    timeRemaining: null,
    isLoading: false,
    isSaving: false,
    saveStatus: 'saved', // 'saved' | 'saving' | 'pending' | 'error'
    error: null,
    isSubmitting: false,

    // Actions
    setSavingState: (isSaving) => set({ isSaving, saveStatus: isSaving ? 'saving' : 'saved' }),
    setSaveStatus: (saveStatus) => set({ saveStatus, isSaving: saveStatus === 'saving' }),

    startExam: async (examId, childProfileId) => {
        set({ isLoading: true, error: null })
        try {
            // Fetch safe delivery questions (no correct_option) + start attempt
            const deliveryQuestions = await attemptApi.getExamDeliveryQuestions(examId, childProfileId)

            // Start attempt
            const attempt = await attemptApi.start(examId, childProfileId)
            const firstQNo = deliveryQuestions?.[0]?.question_no ?? 1

            set({
                currentAttempt: attempt,
                questions: deliveryQuestions || [],
                responses: {},
                currentQuestionNo: firstQNo,
                timeRemaining: attempt.time_remaining_seconds,
                saveStatus: 'saved',
                isLoading: false
            })

            // Mark first question as visited
            if (deliveryQuestions?.length > 0) {
                get().navigateTo(firstQNo)
            }
        } catch (err) {
            if (err.response?.status === 409) {
                // If an ongoing attempt exists (409 Conflict), find it and resume it automatically
                try {
                    const list = await attemptApi.listAttempts(examId)
                    const ongoing = list.find(a => a.status === 'ongoing')
                    if (ongoing) {
                        await get().resumeExam(ongoing.attempt_id, examId, childProfileId)
                        return // Store will be populated by resumeExam
                    }
                } catch (resumeErr) {
                    set({ error: resumeErr.message || 'Failed to resume ongoing exam', isLoading: false })
                    throw resumeErr
                }
            }
            // Otherwise it's a real error
            const detail = err.response?.data?.detail ? JSON.stringify(err.response.data.detail) : err.message
            set({ error: detail || 'Failed to start exam', isLoading: false })
            throw err
        }
    },

    resumeExam: async (attemptId, examId, childProfileId) => {
        set({ isLoading: true, error: null })
        try {
            const deliveryQuestions = await attemptApi.getExamDeliveryQuestions(examId, childProfileId)
            const state = await attemptApi.getState(attemptId)

            // Reconstruct responses dictionary from array
            const responsesMap = {}
            if (state.responses) {
                state.responses.forEach(r => {
                    responsesMap[r.question_no] = {
                        selectedOption: r.selected_option,
                        selectedOptions: r.selected_options || [],
                        isMarkedReview: r.is_marked_review,
                        visitCount: r.visit_count,
                        questionId: r.question_id
                    }
                })
            }

            const firstQNo = deliveryQuestions?.[0]?.question_no ?? 1
            set({
                currentAttempt: state,
                questions: deliveryQuestions || [],
                responses: responsesMap,
                timeRemaining: state.time_remaining_seconds,
                currentQuestionNo: firstQNo,
                saveStatus: 'saved',
                isLoading: false
            })

            // Mark first question as visited if we haven't already
            if (!responsesMap[firstQNo] || !responsesMap[firstQNo].visitCount) {
                get().navigateTo(firstQNo)
            }

        } catch (err) {
            const detail = err.response?.data?.detail ? JSON.stringify(err.response.data.detail) : err.message
            set({ error: detail || 'Failed to resume exam state', isLoading: false })
            throw err
        }
    },

    selectOption: (questionNo, questionId, selectedOption, isMultiSelect = false) => {
        // Optimistic update
        set(state => {
            const existing = state.responses[questionNo] || {}
            let newOptions = existing.selectedOptions || []

            if (isMultiSelect) {
                if (newOptions.includes(selectedOption)) {
                    newOptions = newOptions.filter(o => o !== selectedOption)
                } else {
                    if (newOptions.length < 2) {
                        newOptions = [...newOptions, selectedOption]
                    } else {
                        // Replace the last one if we already have 2? 
                        // Or just ignore? Scholarship rules: Select TWO.
                        newOptions = [newOptions[1], selectedOption]
                    }
                }
            } else {
                newOptions = [selectedOption]
            }

            return {
                responses: {
                    ...state.responses,
                    [questionNo]: {
                        ...existing,
                        selectedOption: isMultiSelect ? null : selectedOption,
                        selectedOptions: newOptions,
                        questionId
                    }
                }
            }
        })
    },

    toggleMarkReview: (questionNo, questionId) => {
        set(state => {
            const existing = state.responses[questionNo] || {}
            return {
                responses: {
                    ...state.responses,
                    [questionNo]: {
                        ...existing,
                        isMarkedReview: !existing.isMarkedReview,
                        questionId
                    }
                }
            }
        })
    },

    navigateTo: (questionNo) => {
        set(state => {
            const existing = state.responses[questionNo] || {}
            return {
                currentQuestionNo: questionNo,
                responses: {
                    ...state.responses,
                    [questionNo]: {
                        ...existing,
                        // Increment visit count immediately on client
                        visitCount: (existing.visitCount || 0) + 1
                    }
                }
            }
        })
    },

    setTimeRemaining: (seconds) => {
        set({ timeRemaining: seconds })
    },

    autoExpire: async () => {
        const { currentAttempt, submitExam } = get()
        if (currentAttempt) {
            console.log("Timer expired! Auto-submitting...")
            const attemptId = currentAttempt.attempt_id || currentAttempt.id
            if (attemptId) {
                await submitExam(attemptId)
            }
        }
    },

    submitExam: async (attemptId) => {
        set({ isSubmitting: true, error: null })
        try {
            const result = await attemptApi.submit(attemptId)
            set((state) => ({
                isSubmitting: false,
                currentAttempt: {
                    ...(state.currentAttempt || {}),
                    ...result,
                    status: result?.status || 'submitted',
                },
            }))
            return result
        } catch (err) {
            const msg = err.response?.data?.detail || err.message || 'Failed to submit exam'
            set({ error: msg, isSubmitting: false })
            throw err
        }
    },

    reset: () => {
        set({
            currentAttempt: null,
            questions: [],
            responses: {},
            currentQuestionNo: 1,
            timeRemaining: null,
            isLoading: false,
            isSaving: false,
            saveStatus: 'saved',
            error: null,
            isSubmitting: false
        })
    }
}))
