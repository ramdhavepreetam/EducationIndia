import apiClient from '@/config/apiClient'

export const schoolApi = {
    // Public
    getBranding: (slug) => apiClient.get(`/api/schools/by-slug/${encodeURIComponent(slug)}`).then((r) => r.data),
    getMyPortal: () => apiClient.get('/api/schools/my-portal').then((r) => r.data),
    studentLogin: (slug, payload) =>
        apiClient.post(`/api/schools/${encodeURIComponent(slug)}/student-login`, payload, {
            skipAuthRedirect: true,
        }).then((r) => r.data),

    // School-scoped (X-Tenant-Slug is added by apiClient)
    getMe: () => apiClient.get('/api/school/me').then((r) => r.data),
    previewImport: (file) => {
        const form = new FormData()
        form.append('file', file)
        return apiClient.post('/api/school/students/import/preview', form, {
            headers: { 'Content-Type': 'multipart/form-data' },
        }).then((r) => r.data)
    },
    commitImport: (file) => {
        const form = new FormData()
        form.append('file', file)
        return apiClient.post('/api/school/students/import', form, {
            headers: { 'Content-Type': 'multipart/form-data' },
            timeout: 300_000,
        }).then((r) => r.data)
    },
    resetPin: (userId) => apiClient.post(`/api/school/students/${userId}/reset-pin`).then((r) => r.data),
    getBatches: () => apiClient.get('/api/school/batches').then((r) => r.data),
    getBatchStudents: (batchId) => apiClient.get(`/api/school/batches/${batchId}/students`).then((r) => r.data),
    getBatchWeakTopics: (batchId) => apiClient.get(`/api/school/batches/${batchId}/weak-topics`).then((r) => r.data),
    getStudentWeakTopics: (userId) => apiClient.get(`/api/school/students/${userId}/weak-topics`).then((r) => r.data),
    getWeeklySummary: (batchId, weekStart) =>
        apiClient.get(`/api/school/batches/${batchId}/weekly-summary`, {
            params: weekStart ? { week_start: weekStart } : {},
        }).then((r) => r.data),

    // Pilot readiness: student / staff management, batch assignments
    listStudents: (params = {}) => apiClient.get('/api/school/students', { params }).then((r) => r.data),
    addStudent: (payload) => apiClient.post('/api/school/students', payload).then((r) => r.data),
    updateStudent: (userId, payload) => apiClient.patch(`/api/school/students/${userId}`, payload).then((r) => r.data),
    deactivateStudent: (userId) => apiClient.post(`/api/school/students/${userId}/deactivate`).then((r) => r.data),
    reactivateStudent: (userId) => apiClient.post(`/api/school/students/${userId}/reactivate`).then((r) => r.data),
    listStaff: () => apiClient.get('/api/school/staff').then((r) => r.data),
    addTeacher: (payload) => apiClient.post('/api/school/staff', payload).then((r) => r.data),
    removeTeacher: (userId) => apiClient.delete(`/api/school/staff/${userId}`).then((r) => r.data),
    listExams: (batchId) => apiClient.get('/api/school/exams', { params: batchId ? { batch_id: batchId } : {} }).then((r) => r.data),
    getBatchAssignments: (batchId) => apiClient.get(`/api/school/batches/${batchId}/assignments`).then((r) => r.data),
    assignExam: (batchId, payload) => apiClient.post(`/api/school/batches/${batchId}/assignments`, payload).then((r) => r.data),
    getAssignmentProgress: (batchId, examId) => apiClient.get(`/api/school/batches/${batchId}/assignments/${examId}`).then((r) => r.data),
    unassignExam: (batchId, examId) => apiClient.delete(`/api/school/batches/${batchId}/assignments/${examId}`).then((r) => r.data),
    getMyAssignments: () => apiClient.get('/api/school/my-assignments').then((r) => r.data),
}
