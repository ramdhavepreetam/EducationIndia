/**
 * schoolStore — the signed-in user's membership on this school portal, plus
 * teacher-dashboard data (batches, students, weak topics, weekly summary).
 */
import { create } from 'zustand'
import { schoolApi } from '../api/schoolApi'

const errMsg = (e, fallback) => e?.response?.data?.error || e?.response?.data?.detail || fallback

export const useSchoolStore = create((set, get) => ({
    // membership: { school_id, name, slug, status, member_role } | null
    membership: null,
    membershipStatus: 'idle',   // idle | loading | ok | mismatch | error

    batches: [],
    batchStudents: {},          // batchId → rows
    batchWeakTopics: {},        // batchId → response
    studentWeakTopics: {},      // userId  → response
    weeklySummary: null,

    isLoading: false,
    error: null,

    loadMembership: async () => {
        set({ membershipStatus: 'loading' })
        try {
            const membership = await schoolApi.getMe()
            set({ membership, membershipStatus: 'ok' })
        } catch (e) {
            set({ membership: null, membershipStatus: e?.response?.status === 403 ? 'mismatch' : 'error' })
        }
    },

    isStaff: () => ['school_admin', 'teacher'].includes(get().membership?.member_role),
    isSchoolAdmin: () => get().membership?.member_role === 'school_admin',

    _load: async (fn, fallback) => {
        set({ isLoading: true, error: null })
        try {
            return await fn()
        } catch (e) {
            set({ error: errMsg(e, fallback) })
            return null
        } finally {
            set({ isLoading: false })
        }
    },

    loadBatches: async () => {
        const batches = await get()._load(() => schoolApi.getBatches(), 'Failed to load batches')
        if (batches) set({ batches })
    },

    loadBatchStudents: async (batchId) => {
        const rows = await get()._load(() => schoolApi.getBatchStudents(batchId), 'Failed to load students')
        if (rows) set((s) => ({ batchStudents: { ...s.batchStudents, [batchId]: rows } }))
    },

    loadBatchWeakTopics: async (batchId) => {
        const data = await get()._load(() => schoolApi.getBatchWeakTopics(batchId), 'Failed to load weak topics')
        if (data) set((s) => ({ batchWeakTopics: { ...s.batchWeakTopics, [batchId]: data } }))
    },

    loadStudentWeakTopics: async (userId) => {
        const data = await get()._load(() => schoolApi.getStudentWeakTopics(userId), 'Failed to load weak topics')
        if (data) set((s) => ({ studentWeakTopics: { ...s.studentWeakTopics, [userId]: data } }))
    },

    loadWeeklySummary: async (batchId, weekStart) => {
        set({ weeklySummary: null })
        const data = await get()._load(() => schoolApi.getWeeklySummary(batchId, weekStart), 'Failed to load summary')
        if (data) set({ weeklySummary: data })
    },

    clearError: () => set({ error: null }),

    reset: () => set({
        membership: null, membershipStatus: 'idle', batches: [], batchStudents: {},
        batchWeakTopics: {}, studentWeakTopics: {}, weeklySummary: null, isLoading: false, error: null,
    }),
}))
