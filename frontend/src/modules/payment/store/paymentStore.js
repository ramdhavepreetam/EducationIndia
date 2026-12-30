import { create } from 'zustand'
import { paymentApi } from '../api/paymentApi'
import { useAuthStore } from '@/modules/auth/store/authStore'

let _razorpayLoadPromise = null

/**
 * Lazy-load Razorpay checkout.js on demand instead of render-blocking every
 * page via <head> (saves bandwidth & startup latency for students & schools).
 */
function loadRazorpaySdk() {
    if (typeof window !== 'undefined' && window.Razorpay) {
        return Promise.resolve(window.Razorpay)
    }
    if (_razorpayLoadPromise) return _razorpayLoadPromise

    _razorpayLoadPromise = new Promise((resolve, reject) => {
        const script = document.createElement('script')
        script.src = 'https://checkout.razorpay.com/v1/checkout.js'
        script.async = true
        script.onload = () => {
            if (window.Razorpay) resolve(window.Razorpay)
            else {
                _razorpayLoadPromise = null
                reject(new Error('Razorpay SDK loaded but window.Razorpay is unavailable'))
            }
        }
        script.onerror = () => {
            _razorpayLoadPromise = null
            reject(new Error('Razorpay SDK failed to load. Please check your internet connection.'))
        }
        document.body.appendChild(script)
    })
    return _razorpayLoadPromise
}

/**
 * Global store for Payment module (ADR-014).
 * Handles fetching plans, checking user subscription status,
 * and completely encapsulating the Razorpay checkout flow.
 */
export const usePaymentStore = create((set, get) => ({
    plans: [],
    plan: null,
    status: null,
    lastPayment: null,          // populated after successful payment for receipt display
    pendingVerification: null,  // populated if Razorpay captured payment but /verify failed
    history: [],
    isLoading: false,
    isLoadingHistory: false,
    isProcessing: false,
    error: null,

    loadPlan: async () => {
        set({ isLoading: true, error: null })
        try {
            const plans = await paymentApi.getPlans()
            const planList = Array.isArray(plans) ? plans : [plans].filter(Boolean)
            set({ plans: planList, plan: planList[0] || null, isLoading: false })
        } catch (err) {
            set({ error: err.response?.data?.detail || 'Failed to load plan', isLoading: false })
        }
    },

    loadStatus: async () => {
        set({ isLoading: true, error: null })
        try {
            const status = await paymentApi.getStatus()
            set({ status, isLoading: false })
        } catch (err) {
            set({ error: err.response?.data?.detail || 'Failed to check status', isLoading: false })
        }
    },

    loadHistory: async () => {
        set({ isLoadingHistory: true })
        try {
            const history = await paymentApi.getHistory()
            set({ history, isLoadingHistory: false })
        } catch {
            set({ isLoadingHistory: false })
        }
    },

    initiatePayment: async (navigate, planId) => {
        set({ isProcessing: true, error: null, pendingVerification: null })
        try {
            const selectedPlan = get().plans.find(p => p.id === planId) || get().plan
            if (!selectedPlan?.id) {
                throw new Error('Please select a subscription plan.')
            }
            // 1. Create order on backend
            const order = await paymentApi.createOrder(selectedPlan.id)

            // 2. Get user details for prefill
            const { user } = useAuthStore.getState()

            // 3. Open Razorpay modal
            const options = {
                key: order.key_id,
                amount: order.amount,
                currency: order.currency,
                name: 'ScholarPath',
                description: selectedPlan.name,
                order_id: order.order_id,
                prefill: {
                    name: user?.full_name || '',
                    email: user?.email || '',
                    contact: user?.phone || '',
                },
                handler: async (response) => {
                    const verifyPayload = {
                        razorpay_order_id: response.razorpay_order_id,
                        razorpay_payment_id: response.razorpay_payment_id,
                        razorpay_signature: response.razorpay_signature,
                    }
                    try {
                        // 4. Verify payment on backend
                        const result = await paymentApi.verifyPayment(verifyPayload)
                        set({
                            status: result,
                            isProcessing: false,
                            pendingVerification: null,
                            lastPayment: {
                                razorpay_payment_id: response.razorpay_payment_id,
                                amount_inr: selectedPlan.price_inr,
                                plan_id: selectedPlan.id,
                                plan_name: result.plan_name,
                                paid_at: new Date().toISOString(),
                            },
                        })

                        if (result.is_active) {
                            navigate('/payment/success', { replace: true })
                        } else {
                            set({
                                pendingVerification: {
                                    ...verifyPayload,
                                    amount_inr: selectedPlan.price_inr,
                                    plan_id: selectedPlan.id,
                                    plan_name: selectedPlan.name,
                                },
                            })
                            navigate('/payment/failed', { replace: true })
                        }
                    } catch (verifyErr) {
                        // Payment was captured by Razorpay — preserve transaction ID so parent
                        // is NOT told they weren't charged and can retry verification safely.
                        set({
                            error: verifyErr.response?.data?.detail || verifyErr.message || 'Verification failed',
                            isProcessing: false,
                            pendingVerification: {
                                ...verifyPayload,
                                amount_inr: selectedPlan.price_inr,
                                plan_id: selectedPlan.id,
                                plan_name: selectedPlan.name,
                            },
                        })
                        navigate('/payment/failed', { replace: true })
                    }
                },
                modal: {
                    ondismiss: () => {
                        set({ isProcessing: false })
                    },
                },
                theme: {
                    color: '#2563EB', // blue-600
                },
            }

            const RazorpayCtor = await loadRazorpaySdk()
            const rzp = new RazorpayCtor(options)
            rzp.on('payment.failed', function (response) {
                try { rzp.close() } catch { /* ignore */ }
                set({
                    error: response.error?.description || 'Payment failed',
                    isProcessing: false,
                    pendingVerification: null,
                })
                navigate('/payment/failed', { replace: true })
            })
            rzp.open()
        } catch (err) {
            set({
                error: err.response?.data?.detail || err.message || 'Payment initiation failed',
                isProcessing: false,
            })
        }
    },

    retryVerification: async (navigate) => {
        const pending = get().pendingVerification
        if (!pending) return
        set({ isProcessing: true, error: null })
        try {
            const result = await paymentApi.verifyPayment({
                razorpay_order_id: pending.razorpay_order_id,
                razorpay_payment_id: pending.razorpay_payment_id,
                razorpay_signature: pending.razorpay_signature,
            })
            set({
                status: result,
                isProcessing: false,
                pendingVerification: null,
                lastPayment: {
                    razorpay_payment_id: pending.razorpay_payment_id,
                    amount_inr: pending.amount_inr,
                    plan_id: pending.plan_id,
                    plan_name: result.plan_name || pending.plan_name,
                    paid_at: new Date().toISOString(),
                },
            })
            if (result.is_active) {
                navigate('/payment/success', { replace: true })
            } else {
                set({ error: 'Subscription is still not active yet. Please wait a moment or contact support.' })
            }
        } catch (err) {
            set({
                error: err.response?.data?.detail || err.message || 'Verification failed',
                isProcessing: false,
            })
        }
    },

    reset: () => set({ plans: [], plan: null, status: null, lastPayment: null, pendingVerification: null, history: [], error: null, isLoading: false, isLoadingHistory: false, isProcessing: false }),
}))
