import { describe, it, expect, vi, beforeEach } from 'vitest'
import { usePaymentStore } from './paymentStore'

vi.mock('../api/paymentApi', () => ({
    paymentApi: {
        getPlans: vi.fn(),
        getStatus: vi.fn(),
        getHistory: vi.fn(),
        createOrder: vi.fn(),
        verifyPayment: vi.fn(),
    },
}))

import { paymentApi } from '../api/paymentApi'

describe('paymentStore verification recovery', () => {
    beforeEach(() => {
        usePaymentStore.getState().reset()
        vi.clearAllMocks()
    })

    it('retryVerification activates pending captured payment and navigates to success', async () => {
        usePaymentStore.setState({
            pendingVerification: {
                razorpay_order_id: 'order_1',
                razorpay_payment_id: 'pay_1',
                razorpay_signature: 'sig_1',
                amount_inr: 499,
                plan_id: 1,
                plan_name: 'Season Pass',
            },
        })
        paymentApi.verifyPayment.mockResolvedValue({
            is_active: true,
            plan_name: 'Season Pass',
            expires_at: '2027-06-01T00:00:00Z',
        })
        const navigate = vi.fn()

        await usePaymentStore.getState().retryVerification(navigate)

        const state = usePaymentStore.getState()
        expect(state.pendingVerification).toBeNull()
        expect(state.status?.is_active).toBe(true)
        expect(state.lastPayment?.razorpay_payment_id).toBe('pay_1')
        expect(navigate).toHaveBeenCalledWith('/payment/success', { replace: true })
    })
})
