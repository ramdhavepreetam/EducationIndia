import { test, expect } from '@playwright/test'
import { E2E_ENV, hasCreds, loginAsAdmin, loginAsParent } from '../fixtures/auth'

test.describe('06 — Platform Admin Panel & Role Enforcement', () => {
  test('non-admin parent cannot access /admin routes', async ({ page }) => {
    test.skip(
      !hasCreds(E2E_ENV.parentEmail, E2E_ENV.parentPassword),
      'Set E2E_PARENT_EMAIL and E2E_PARENT_PASSWORD to test admin route guard'
    )
    await loginAsParent(page)
    await page.goto('/admin')
    await expect(page.getByText(/access denied|not authorized|forbidden/i).first()).toBeVisible({ timeout: 15_000 })
  })

  test('admin dashboard, question manager, exam publisher, and subscriptions load cleanly', async ({ page }) => {
    test.skip(
      !hasCreds(E2E_ENV.adminEmail, E2E_ENV.adminPassword),
      'Set E2E_ADMIN_EMAIL and E2E_ADMIN_PASSWORD to run Admin Panel E2E tests'
    )

    await loginAsAdmin(page)
    await expect(page).toHaveURL(/\/admin/)
    await expect(page.getByText(/admin panel/i).first()).toBeVisible({ timeout: 15_000 })

    // Navigate across core admin surfaces and ensure none crash or hit error boundaries
    for (const path of ['/admin/questions', '/admin/publish', '/admin/stats', '/admin/subscriptions', '/admin/settings']) {
      await page.goto(path)
      await page.waitForLoadState('networkidle')
      await expect(page.getByText(/something went wrong/i)).toHaveCount(0)
    }
  })
})
