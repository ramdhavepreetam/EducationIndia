import React from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useAuthStore } from '@/modules/auth'
import { usePaymentStore } from '../store/paymentStore'

export const PaymentFailedPage = () => {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const user = useAuthStore((s) => s.user)
    const error = usePaymentStore((s) => s.error)
    const pendingVerification = usePaymentStore((s) => s.pendingVerification)
    const isProcessing = usePaymentStore((s) => s.isProcessing)
    const retryVerification = usePaymentStore((s) => s.retryVerification)

    const homeRoute = user?.role === 'parent' ? '/parent' : '/dashboard'
    const isVerifyPending = Boolean(pendingVerification?.razorpay_payment_id)

    return (
        <div className="min-h-[70vh] flex flex-col items-center justify-center p-4">
            <div className={`bg-white rounded-lg shadow-xl max-w-lg w-full p-8 text-center border-t-8 ${isVerifyPending ? 'border-amber-500' : 'border-red-500'}`}>
                <div className={`w-20 h-20 rounded-full flex items-center justify-center mx-auto mb-6 ${isVerifyPending ? 'bg-amber-100' : 'bg-red-100'}`}>
                    {isVerifyPending ? (
                        <svg className="w-10 h-10 text-amber-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2.5" d="M12 9v2m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
                        </svg>
                    ) : (
                        <svg className="w-10 h-10 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="3" d="M6 18L18 6M6 6l12 12" />
                        </svg>
                    )}
                </div>

                <h1 className="text-3xl font-extrabold text-gray-900 mb-2">
                    {isVerifyPending
                        ? t('payment.verification_pending_title', 'Payment Verification Pending')
                        : t('payment.failed_title', 'Payment Failed')}
                </h1>

                <p className="text-base text-gray-600 mb-6">
                    {isVerifyPending
                        ? t(
                            'payment.verification_pending_subtitle',
                            'Your payment may have been received by Razorpay, but confirmation timed out. Please do not pay again — click Retry Verification below or share the Transaction ID with support.'
                        )
                        : t('payment.failed_subtitle', 'We could not process your payment. Your account was not charged.')}
                </p>

                {isVerifyPending && (
                    <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 mb-6 text-left space-y-1">
                        <p className="text-xs font-semibold uppercase tracking-wider text-amber-800">
                            {t('payment.transaction_id', 'Transaction ID')}
                        </p>
                        <p className="font-mono text-sm text-amber-950 break-all">
                            {pendingVerification.razorpay_payment_id}
                        </p>
                    </div>
                )}

                {error && (
                    <div className="bg-red-50 border border-red-200 rounded p-4 mb-8 text-left overflow-hidden">
                        <p className="text-sm font-semibold text-red-800 mb-1">Error Details:</p>
                        <p className="text-sm text-red-700 break-words">{error}</p>
                    </div>
                )}

                <div className="flex flex-col sm:flex-row justify-center gap-4">
                    {isVerifyPending ? (
                        <button
                            onClick={() => retryVerification(navigate)}
                            disabled={isProcessing}
                            className="px-6 py-3 bg-amber-600 hover:bg-amber-700 disabled:opacity-60 text-white font-semibold rounded-lg transition-colors"
                        >
                            {isProcessing
                                ? t('common.verifying', 'Verifying...')
                                : t('payment.retry_verification', 'Retry Verification')}
                        </button>
                    ) : (
                        <button
                            onClick={() => navigate('/upgrade')}
                            className="px-6 py-3 bg-blue-600 hover:bg-blue-700 text-white font-semibold rounded-lg transition-colors"
                        >
                            {t('common.try_again', 'Try Again')}
                        </button>
                    )}
                    <button
                        onClick={() => navigate(homeRoute)}
                        className="px-6 py-3 bg-white border border-gray-300 hover:bg-gray-50 text-gray-700 font-semibold rounded-lg transition-colors"
                    >
                        {t('common.backToDashboard', 'Back to Dashboard')}
                    </button>
                </div>
            </div>
        </div>
    )
}
