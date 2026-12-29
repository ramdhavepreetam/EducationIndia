import { describe, it, expect, vi, beforeEach } from 'vitest'
import { useParentStore } from './parentStore'

vi.mock('../api/parentApi', () => ({
    parentApi: {
        createChild: vi.fn(),
        deleteChild: vi.fn(),
        getChildDetail: vi.fn(),
        getRecentMistakes: vi.fn(),
    },
}))

import { parentApi } from '../api/parentApi'

describe('parentStore createChild and deleteChild selection', () => {
    beforeEach(() => {
        useParentStore.getState().reset()
        vi.clearAllMocks()
    })

    it('createChild loads childDetail for the newly created child', async () => {
        const child = { id: 'child-new', name: 'Riya', std_class: 5 }
        parentApi.createChild.mockResolvedValue(child)
        parentApi.getChildDetail.mockResolvedValue({ profile: child, stats: {}, recent_attempts: [] })
        parentApi.getRecentMistakes.mockResolvedValue(null)

        const res = await useParentStore.getState().createChild({ name: 'Riya', std_class: 5 })
        expect(res.success).toBe(true)
        expect(parentApi.getChildDetail).toHaveBeenCalledWith('child-new')
        expect(useParentStore.getState().selectedChildId).toBe('child-new')
        expect(useParentStore.getState().childDetail?.profile?.id).toBe('child-new')
    })

    it('deleteChild loads childDetail for the next remaining child', async () => {
        const c1 = { id: 'child-1', name: 'Aarav', std_class: 5 }
        const c2 = { id: 'child-2', name: 'Sai', std_class: 8 }
        useParentStore.setState({
            children: [c1, c2],
            selectedChildId: 'child-1',
            childDetail: { profile: c1 },
        })
        parentApi.deleteChild.mockResolvedValue({ ok: true })
        parentApi.getChildDetail.mockResolvedValue({ profile: c2, stats: {}, recent_attempts: [] })
        parentApi.getRecentMistakes.mockResolvedValue(null)

        const res = await useParentStore.getState().deleteChild('child-1')
        expect(res.success).toBe(true)
        expect(parentApi.getChildDetail).toHaveBeenCalledWith('child-2')
        expect(useParentStore.getState().selectedChildId).toBe('child-2')
        expect(useParentStore.getState().childDetail?.profile?.id).toBe('child-2')
    })
})
