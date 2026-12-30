import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { renderHook, act } from '@testing-library/react'
import { useAutoSave } from './useAutoSave'
import { useAttemptStore } from '../store/attemptStore'

vi.mock('../api/attemptApi', () => ({
    attemptApi: {
        saveResponse: vi.fn(),
        submit: vi.fn(),
        getExamDeliveryQuestions: vi.fn(),
        start: vi.fn(),
        getState: vi.fn(),
        listAttempts: vi.fn(),
    },
}))

import { attemptApi } from '../api/attemptApi'

describe('useAutoSave', () => {
    const originalOnLineDescriptor = Object.getOwnPropertyDescriptor(Navigator.prototype, 'onLine')

    const setNavigatorOnLine = (value) => {
        Object.defineProperty(window.navigator, 'onLine', {
            value,
            configurable: true,
            writable: true,
        })
    }

    beforeEach(() => {
        vi.useFakeTimers()
        vi.clearAllMocks()
        useAttemptStore.getState().reset()
        useAttemptStore.setState({
            currentAttempt: { attempt_id: 'attempt-42', status: 'ongoing' },
            saveStatus: 'saved',
        })
        setNavigatorOnLine(true)
    })

    afterEach(() => {
        vi.useRealTimers()
        if (originalOnLineDescriptor) {
            Object.defineProperty(Navigator.prototype, 'onLine', originalOnLineDescriptor)
        }
        delete window.navigator.onLine
    })

    it('debounces rapid scheduleSave clicks (500ms) and sends only the latest payload', async () => {
        attemptApi.saveResponse.mockResolvedValue({ ok: true })
        const { result, unmount } = renderHook(() => useAutoSave())

        act(() => {
            result.current.scheduleSave(1, 101, 1, [1], false, 5)
        })
        expect(useAttemptStore.getState().saveStatus).toBe('pending')

        // Click again before 500ms elapses
        await act(async () => {
            await vi.advanceTimersByTimeAsync(250)
            result.current.scheduleSave(1, 101, 2, [2], false, 7)
        })

        // Another rapid click before 500ms elapses
        await act(async () => {
            await vi.advanceTimersByTimeAsync(300)
            result.current.scheduleSave(1, 101, 3, [3], true, 9)
        })

        // Still within 500ms of the latest click — no API call yet
        await act(async () => {
            await vi.advanceTimersByTimeAsync(499)
        })
        expect(attemptApi.saveResponse).not.toHaveBeenCalled()

        // Crossing 500ms flushes once with the latest payload
        await act(async () => {
            await vi.advanceTimersByTimeAsync(1)
        })

        expect(attemptApi.saveResponse).toHaveBeenCalledTimes(1)
        expect(attemptApi.saveResponse).toHaveBeenCalledWith(
            'attempt-42',
            101,
            1,
            3,
            [3],
            true,
            9
        )
        expect(useAttemptStore.getState().saveStatus).toBe('saved')
        unmount()
    })

    it('flushSaves() immediately flushes pending saves before submit and resolves true', async () => {
        attemptApi.saveResponse.mockResolvedValue({ ok: true })
        const { result, unmount } = renderHook(() => useAutoSave())

        act(() => {
            result.current.scheduleSave(5, 105, 4, [4], false, 12)
        })

        expect(attemptApi.saveResponse).not.toHaveBeenCalled()
        expect(useAttemptStore.getState().saveStatus).toBe('pending')

        let flushed
        await act(async () => {
            flushed = await result.current.flushSaves()
        })

        expect(flushed).toBe(true)
        expect(attemptApi.saveResponse).toHaveBeenCalledTimes(1)
        expect(attemptApi.saveResponse).toHaveBeenCalledWith(
            'attempt-42',
            105,
            5,
            4,
            [4],
            false,
            12
        )
        expect(useAttemptStore.getState().saveStatus).toBe('saved')

        // Subsequent flush with empty queue also resolves true without extra API calls
        await act(async () => {
            flushed = await result.current.flushSaves()
        })
        expect(flushed).toBe(true)
        expect(attemptApi.saveResponse).toHaveBeenCalledTimes(1)
        unmount()
    })

    it('keeps saves queued and sets saveStatus to "error" (never "saved") when navigator.onLine is false', async () => {
        setNavigatorOnLine(false)
        attemptApi.saveResponse.mockResolvedValue({ ok: true })

        const statusHistory = []
        const unsubscribe = useAttemptStore.subscribe((state) => {
            statusHistory.push(state.saveStatus)
        })

        const { result, unmount } = renderHook(() => useAutoSave())

        act(() => {
            result.current.scheduleSave(2, 102, 1, [1], false, 10)
        })

        await act(async () => {
            await vi.advanceTimersByTimeAsync(500)
        })

        expect(attemptApi.saveResponse).not.toHaveBeenCalled()
        expect(useAttemptStore.getState().saveStatus).toBe('error')
        expect(statusHistory).not.toContain('saved')

        // flushSaves also returns false while offline and keeps item queued
        let flushResult
        await act(async () => {
            flushResult = await result.current.flushSaves()
        })
        expect(flushResult).toBe(false)
        expect(attemptApi.saveResponse).not.toHaveBeenCalled()
        expect(useAttemptStore.getState().saveStatus).toBe('error')
        expect(statusHistory).not.toContain('saved')

        // When browser regains connectivity, the queued save flushes automatically
        setNavigatorOnLine(true)
        await act(async () => {
            window.dispatchEvent(new Event('online'))
            await Promise.resolve()
        })

        expect(attemptApi.saveResponse).toHaveBeenCalledTimes(1)
        expect(attemptApi.saveResponse).toHaveBeenCalledWith(
            'attempt-42',
            102,
            2,
            1,
            [1],
            false,
            10
        )
        expect(useAttemptStore.getState().saveStatus).toBe('saved')

        unsubscribe()
        unmount()
    })

    it('on API error re-queues failed saves and retries with exponential backoff', async () => {
        const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => {})
        attemptApi.saveResponse
            .mockRejectedValueOnce(new Error('Network down 1'))
            .mockRejectedValueOnce(new Error('Network down 2'))
            .mockResolvedValueOnce({ ok: true })

        const { result, unmount } = renderHook(() => useAutoSave())

        act(() => {
            result.current.scheduleSave(3, 103, 2, [2], true, 15)
        })

        // Initial debounced attempt at 500ms fails -> schedules retry after 1000ms
        await act(async () => {
            await vi.advanceTimersByTimeAsync(500)
        })
        expect(attemptApi.saveResponse).toHaveBeenCalledTimes(1)
        expect(useAttemptStore.getState().saveStatus).toBe('error')

        // Not retried before 1000ms
        await act(async () => {
            await vi.advanceTimersByTimeAsync(999)
        })
        expect(attemptApi.saveResponse).toHaveBeenCalledTimes(1)

        // First retry at +1000ms fails -> backoff doubles to 2000ms
        await act(async () => {
            await vi.advanceTimersByTimeAsync(1)
        })
        expect(attemptApi.saveResponse).toHaveBeenCalledTimes(2)
        expect(useAttemptStore.getState().saveStatus).toBe('error')

        // Not retried before 2000ms
        await act(async () => {
            await vi.advanceTimersByTimeAsync(1999)
        })
        expect(attemptApi.saveResponse).toHaveBeenCalledTimes(2)

        // Second retry at +2000ms succeeds -> saveStatus becomes 'saved'
        await act(async () => {
            await vi.advanceTimersByTimeAsync(1)
        })
        expect(attemptApi.saveResponse).toHaveBeenCalledTimes(3)
        expect(attemptApi.saveResponse).toHaveBeenLastCalledWith(
            'attempt-42',
            103,
            3,
            2,
            [2],
            true,
            15
        )
        expect(useAttemptStore.getState().saveStatus).toBe('saved')

        errorSpy.mockRestore()
        unmount()
    })
})
