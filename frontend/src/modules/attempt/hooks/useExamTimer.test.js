import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { renderHook, act } from '@testing-library/react'
import { useExamTimer } from './useExamTimer'
import { useAttemptStore } from '../store/attemptStore'

describe('useExamTimer', () => {
    const originalVisibilityDescriptor = Object.getOwnPropertyDescriptor(
        Document.prototype,
        'visibilityState'
    )

    const setVisibilityState = (state) => {
        Object.defineProperty(document, 'visibilityState', {
            value: state,
            configurable: true,
        })
    }

    beforeEach(() => {
        vi.useFakeTimers()
        vi.setSystemTime(new Date('2026-06-01T10:00:00.000Z'))
        useAttemptStore.getState().reset()
        setVisibilityState('visible')
    })

    afterEach(() => {
        vi.useRealTimers()
        if (originalVisibilityDescriptor) {
            Object.defineProperty(Document.prototype, 'visibilityState', originalVisibilityDescriptor)
        } else {
            delete document.visibilityState
        }
    })

    it('decrements wall-clock countdown accurately and sets warning/urgent flags', () => {
        useAttemptStore.setState({
            currentAttempt: { attempt_id: 'att-1', status: 'ongoing' },
            timeRemaining: 302,
        })

        const onExpire = vi.fn()
        const { result, unmount } = renderHook(() => useExamTimer(onExpire))

        expect(result.current.timeRemaining).toBe(302)
        expect(result.current.isWarning).toBe(false)
        expect(result.current.isUrgent).toBe(false)

        act(() => {
            vi.advanceTimersByTime(2000)
        })
        expect(result.current.timeRemaining).toBe(300)
        expect(result.current.isWarning).toBe(true)
        expect(result.current.isUrgent).toBe(false)

        act(() => {
            vi.advanceTimersByTime(240_000)
        })
        expect(result.current.timeRemaining).toBe(60)
        expect(result.current.isWarning).toBe(true)
        expect(result.current.isUrgent).toBe(true)
        expect(onExpire).not.toHaveBeenCalled()

        unmount()
    })

    it('resyncs timeRemaining immediately without drift on a 120s Date.now() jump + visibilitychange', () => {
        useAttemptStore.setState({
            currentAttempt: { attempt_id: 'att-2', status: 'ongoing' },
            timeRemaining: 600,
        })

        const onExpire = vi.fn()
        const { result, unmount } = renderHook(() => useExamTimer(onExpire))

        // 5 seconds of normal ticking
        act(() => {
            vi.advanceTimersByTime(5000)
        })
        expect(result.current.timeRemaining).toBe(595)

        // Simulate mobile tab sleep: system clock jumps 120s while interval callbacks do NOT run
        act(() => {
            setVisibilityState('hidden')
            document.dispatchEvent(new Event('visibilitychange'))

            vi.setSystemTime(Date.now() + 120_000)

            setVisibilityState('visible')
            document.dispatchEvent(new Event('visibilitychange'))
        })

        // Immediately resynced to 595 - 120 = 475 without waiting for the next interval tick
        expect(result.current.timeRemaining).toBe(475)
        expect(useAttemptStore.getState().timeRemaining).toBe(475)
        expect(onExpire).not.toHaveBeenCalled()

        unmount()
    })

    it('calls onExpire exactly once when countdown reaches 0', () => {
        useAttemptStore.setState({
            currentAttempt: { attempt_id: 'att-3', status: 'ongoing' },
            timeRemaining: 3,
        })

        const onExpire = vi.fn()
        const { result, unmount } = renderHook(() => useExamTimer(onExpire))

        act(() => {
            vi.advanceTimersByTime(2000)
        })
        expect(result.current.timeRemaining).toBe(1)
        expect(onExpire).not.toHaveBeenCalled()

        // Cross 0
        act(() => {
            vi.advanceTimersByTime(1000)
        })
        expect(result.current.timeRemaining).toBe(0)
        expect(onExpire).toHaveBeenCalledTimes(1)

        // Additional ticks and visibilitychange events must NOT fire onExpire again
        act(() => {
            vi.advanceTimersByTime(5000)
            document.dispatchEvent(new Event('visibilitychange'))
        })
        expect(result.current.timeRemaining).toBe(0)
        expect(onExpire).toHaveBeenCalledTimes(1)

        unmount()
    })
})
