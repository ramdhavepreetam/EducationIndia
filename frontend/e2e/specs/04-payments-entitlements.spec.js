import { test, expect } from '@playwright/test'
import { E2E_ENV, hasCreds, loginAsParent } from '../fixtures/auth'

test.describe('04 — Payments, Razorpay Checkout & Verification Recovery', () => {
  test.skip(
    !hasCreds(E2E_ENV.parentEmail, E2E_ENV.parentPassword),
    'Set E2E_PARENT_EMAIL and E2E_PARENT_PASSWORD to run Payment E2E tests'
  )

  test('upgrade page loads active plans from API', async ({ page }) => {
    await loginAsParent(page)
    await page.goto('/upgrade')
    await expect(page).toHaveURL(/\/upgrade/)
    await expect(page.getByText(/unlock full access|free plan/i).first()).toBeVisible({ timeout: 15_000 })
  })

  test('verification failure after Razorpay capture shows Verification Pending + Txn ID + Retry (never charges twice)', async ({ page }) => {
    await loginAsParent(page)

    let verifyAttempts = 0
    await page.route('**/api/payment/create-order', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          order_id: 'order_e2e_mock_1',
          amount: 49900,
          currency: 'INR',
          key_id: 'rzp_test_mock',
        }),
      })
    })

    await page.route('**/api/payment/verify', async (route) => {
      verifyAttempts += 1
      if (verifyAttempts === 1) {
        // First verification call times out / fails transiently after Razorpay capture
        await route.fulfill({
          status: 503,
          contentType: 'application/json',
          body: JSON.stringify({ detail: 'Temporary upstream timeout' }),
        })
      } else {
        // Retry verification succeeds
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            is_active: true,
            plan_name: 'Season Pass',
            expires_at: '2027-06-01T00:00:00Z',
          }),
        })
      }
    })

    // Stub window.Razorpay so zero real money or external checkout runs
    await page.addInitScript(() => {
      window.Razorpay = class MockRazorpay {
        constructor(options) {
          this.options = options
        }
        on() {}
        close() {}
        open() {
          setTimeout(() => {
            this.options.handler({
              razorpay_order_id: 'order_e2e_mock_1',
              razorpay_payment_id: 'pay_e2e_captured_999',
              razorpay_signature: 'sig_e2e_mock_999',
            })
          }, 50)
        }
      }
    })

    await page.goto('/upgrade')
    const payBtn = page.getByRole('button', { name: /pay|upgrade|razorpay/i }).first()
    await expect(payBtn).toBeVisible({ timeout: 15_000 })
    await payBtn.click()

    // Should navigate to /payment/failed in Verification Pending mode with Txn ID
    await expect(page).toHaveURL(/\/payment\/failed/, { timeout: 15_000 })
    await expect(page.getByText('Payment Verification Pending')).toBeVisible()
    await expect(page.getByText('pay_e2e_captured_999')).toBeVisible()
    await expect(page.getByText('Your account was not charged')).toHaveCount(0)

    // Click Retry Verification → succeeds and navigates to /payment/success
    await page.getByRole('button', { name: /retry verification/i }).click()
    await expect(page).toHaveURL(/\/payment\/success/, { timeout: 15_000 })
    await expect(page.getByText('pay_e2e_captured_999')).toBeVisible()
  })
})
