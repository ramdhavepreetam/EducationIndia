import { test, expect } from '@playwright/test'
import { E2E_ENV } from '../fixtures/auth'

test.describe('01 — Public Landing, Auth Guards & Portal Branding', () => {
  test('@smoke landing page renders accurate pricing without fictitious monthly/trial claims', async ({ page }) => {
    await page.goto('/?school=')
    await expect(page).toHaveURL(/\/(\?school=)?$/)

    // Verify updated honest pricing section
    const pricing = page.locator('#pricing')
    await pricing.scrollIntoViewIfNeeded()
    await expect(pricing.getByText('FREE STARTER', { exact: true })).toBeVisible()
    await expect(pricing.getByText('SEASON PASS', { exact: true })).toBeVisible()
    await expect(pricing.getByText('SCHOOLS & COACHING', { exact: true })).toBeVisible()

    // Ensure old misleading claims never return
    await expect(pricing.getByText('7-day free trial', { exact: false })).toHaveCount(0)
    await expect(pricing.getByText('₹299')).toHaveCount(0)
    await expect(pricing.getByText('₹599')).toHaveCount(0)
  })

  test('@smoke unauthenticated users are redirected from protected routes to /login', async ({ page }) => {
    await page.goto('/?school=')
    for (const route of ['/parent', '/dashboard', '/admin', '/school']) {
      await page.goto(route)
      await expect(page).toHaveURL(/\/login/, { timeout: 15_000 })
    }
  })

  test('@smoke invalid email/password login shows error message without crashing', async ({ page }) => {
    await page.goto('/?school=')
    await page.goto('/login')
    await page.locator('#login-email').fill('nonexistent-e2e-user@example.com')
    await page.locator('#login-password').fill('WrongPassword123!')
    await page.locator('#login-submit').click()

    await expect(page.locator('.text-red-600, [role="alert"]').first()).toBeVisible({ timeout: 15_000 })
    await expect(page).toHaveURL(/\/login/)
  })

  test('@smoke school portal loads custom branding, shows student/staff tabs, and clears with ?school=', async ({ page }) => {
    const slug = E2E_ENV.schoolSlug
    await page.goto(`/?school=${encodeURIComponent(slug)}`)
    await expect(page).toHaveURL(/\/login/, { timeout: 15_000 })

    // Student & Staff tabs exist on school portal login
    const tabs = page.getByRole('tab')
    await expect(tabs).toHaveCount(2)
    await expect(page.locator('#roll')).toBeVisible()
    await expect(page.locator('#pin')).toBeVisible()

    // Clearing school override returns to B2C landing page
    await page.goto('/?school=')
    await expect(page.locator('#pricing')).toBeVisible({ timeout: 15_000 })
  })
})
