import { useEffect, useRef, useCallback } from 'react'
import { attemptApi } from '../api/attemptApi'
import { useAttemptStore } from '../store/attemptStore'

const INITIAL_RETRY_MS = 1000
const MAX_RETRY_MS = 15000

export function useAutoSave() {
    const setSaveStatus = useAttemptStore((s) => s.setSaveStatus)
    const currentAttempt = useAttemptStore((s) => s.currentAttempt)
    const attemptId = currentAttempt?.attempt_id || currentAttempt?.id || null

    // Keep track of pending saves in case of network drops
    const pendingSaves = useRef(new Map())
    const timeoutRef = useRef(null)
    const inFlightRef = useRef(null)
    const retryDelayRef = useRef(INITIAL_RETRY_MS)

    const clearTimer = () => {
        if (timeoutRef.current) {
            clearTimeout(timeoutRef.current)
            timeoutRef.current = null
        }
    }

    const processQueue = useCallback(async () => {
        if (pendingSaves.current.size === 0 || !attemptId) {
            return true
        }
        if (inFlightRef.current) {
            return inFlightRef.current
        }

        // If offline, keep queued and show error/offline state until online event fires
        if (typeof navigator !== 'undefined' && navigator.onLine === false) {
            setSaveStatus('error')
            return false
        }

        const run = (async () => {
            setSaveStatus('saving')
            let allSucceeded = true

            // Drain sequentially until empty or a network error occurs
            while (pendingSaves.current.size > 0) {
                const savesToProcess = new Map(pendingSaves.current)
                pendingSaves.current.clear()

                try {
                    for (const [, payload] of savesToProcess.entries()) {
                        await attemptApi.saveResponse(
                            attemptId,
                            payload.questionId,
                            payload.questionNo,
                            payload.selectedOption,
                            payload.selectedOptions,
                            payload.isMarkedReview,
                            payload.timeTakenSeconds
                        )
                    }
                    retryDelayRef.current = INITIAL_RETRY_MS
                } catch (err) {
                    console.error('Autosave failed. Re-queuing...', err)
                    allSucceeded = false
                    // Re-queue failed items without overwriting newer edits
                    for (const [key, payload] of savesToProcess.entries()) {
                        if (!pendingSaves.current.has(key)) {
                            pendingSaves.current.set(key, payload)
                        }
                    }
                    setSaveStatus('error')
                    const delay = retryDelayRef.current
                    retryDelayRef.current = Math.min(delay * 2, MAX_RETRY_MS)
                    clearTimer()
                    timeoutRef.current = setTimeout(() => {
                        processQueue()
                    }, delay)
                    break
                }
            }

            if (allSucceeded && pendingSaves.current.size === 0) {
                setSaveStatus('saved')
            }
            return allSucceeded
        })()

        inFlightRef.current = run
        try {
            return await run
        } finally {
            inFlightRef.current = null
        }
    }, [attemptId, setSaveStatus])

    const scheduleSave = useCallback((
        questionNo,
        questionId,
        selectedOption,
        selectedOptions,
        isMarkedReview,
        timeTaken = 0
    ) => {
        pendingSaves.current.set(questionNo, {
            questionNo,
            questionId,
            selectedOption,
            selectedOptions,
            isMarkedReview,
            timeTakenSeconds: timeTaken,
        })
        setSaveStatus('pending')

        clearTimer()
        // Wait 500ms before sending to allow for rapid clicks
        timeoutRef.current = setTimeout(() => {
            processQueue()
        }, 500)
    }, [processQueue, setSaveStatus])

    /**
     * Immediately flush any debounced or in-flight saves before submitting the exam.
     * Resolves to true when all queued responses are persisted, false if any failed.
     */
    const flushSaves = useCallback(async () => {
        clearTimer()
        if (inFlightRef.current) {
            await inFlightRef.current
        }
        if (pendingSaves.current.size > 0) {
            return await processQueue()
        }
        return true
    }, [processQueue])

    // Automatically retry queued saves as soon as browser regains connectivity
    useEffect(() => {
        const handleOnline = () => {
            if (pendingSaves.current.size > 0) {
                retryDelayRef.current = INITIAL_RETRY_MS
                processQueue()
            }
        }
        window.addEventListener('online', handleOnline)
        return () => window.removeEventListener('online', handleOnline)
    }, [processQueue])

    // Best-effort flush on unmount
    useEffect(() => {
        return () => {
            clearTimer()
            if (pendingSaves.current.size > 0 && attemptId) {
                processQueue()
            }
        }
    }, [processQueue, attemptId])

    return { scheduleSave, flushSaves }
}
