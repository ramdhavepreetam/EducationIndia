import { useEffect, useRef } from 'react'
import { useAttemptStore } from '../store/attemptStore'

/**
 * Wall-clock anchored exam countdown timer.
 * Resyncs accurately on tab wake/visibilitychange so mobile browser
 * interval throttling never causes timer drift.
 */
export function useExamTimer(onExpire) {
    const timeRemaining = useAttemptStore((s) => s.timeRemaining)
    const currentAttempt = useAttemptStore((s) => s.currentAttempt)
    const attemptId = currentAttempt?.attempt_id || currentAttempt?.id || null

    const onExpireRef = useRef(onExpire)
    onExpireRef.current = onExpire

    const endTimeRef = useRef(null)
    const expiredRef = useRef(false)

    const isWarning = timeRemaining !== null && timeRemaining <= 300 // <= 5 minutes
    const isUrgent = timeRemaining !== null && timeRemaining <= 60   // <= 1 minute

    useEffect(() => {
        const initial = useAttemptStore.getState().timeRemaining
        if (!attemptId || initial === null || useAttemptStore.getState().isSubmitting) {
            return
        }

        expiredRef.current = false
        endTimeRef.current = Date.now() + Math.max(0, initial) * 1000

        const tick = () => {
            const state = useAttemptStore.getState()
            if (state.isSubmitting || expiredRef.current) {
                return
            }

            const remaining = Math.max(0, Math.ceil((endTimeRef.current - Date.now()) / 1000))
            if (remaining !== state.timeRemaining) {
                state.setTimeRemaining(remaining)
            }

            if (remaining <= 0) {
                expiredRef.current = true
                if (onExpireRef.current) {
                    onExpireRef.current()
                } else {
                    state.autoExpire()
                }
            }
        }

        tick()
        const interval = setInterval(tick, 1000)
        const handleVisibility = () => {
            if (document.visibilityState === 'visible') {
                tick()
            }
        }
        document.addEventListener('visibilitychange', handleVisibility)

        return () => {
            clearInterval(interval)
            document.removeEventListener('visibilitychange', handleVisibility)
        }
    }, [attemptId])

    return { timeRemaining, isWarning, isUrgent }
}
