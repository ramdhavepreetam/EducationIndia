import { expect } from '@playwright/test'

export const E2E_ENV = {
  baseUrl: process.env.E2E_BASE_URL || 'http://localhost:5173',
  apiUrl: process.env.E2E_API_URL || 'https://scholarpath-backend-aceranzi2a-uc.a.run.app',
  parentEmail: process.env.E2E_PARENT_EMAIL || '',
  parentPassword: process.env.E2E_PARENT_PASSWORD || '',
  studentEmail: process.env.E2E_STUDENT_EMAIL || '',
  studentPassword: process.env.E2E_STUDENT_PASSWORD || '',
  adminEmail: process.env.E2E_ADMIN_EMAIL || '',
  adminPassword: process.env.E2E_ADMIN_PASSWORD || '',
  schoolSlug: process.env.E2E_SCHOOL_SLUG || 'demo-school',
  schoolAdminEmail: process.env.E2E_SCHOOL_ADMIN_EMAIL || '',
  schoolAdminPassword: process.env.E2E_SCHOOL_ADMIN_PASSWORD || '',
  schoolTeacherEmail: process.env.E2E_SCHOOL_TEACHER_EMAIL || '',
  schoolTeacherPassword: process.env.E2E_SCHOOL_TEACHER_PASSWORD || '',
  schoolStudentRoll: process.env.E2E_SCHOOL_STUDENT_ROLL || '',
  schoolStudentPin: process.env.E2E_SCHOOL_STUDENT_PIN || '',
}

export function hasCreds(email, password) {
  return Boolean(email && password)
}

/**
 * Email + password login on the main B2C /login page.
 */
export async function loginWithEmail(page, email, password, expectedUrlPattern) {
  await page.goto('/?school=')
  await page.goto('/login')
  await page.locator('#login-email').fill(email)
  await page.locator('#login-password').fill(password)
  await page.locator('#login-submit').click()
  if (expectedUrlPattern) {
    await expect(page).toHaveURL(expectedUrlPattern, { timeout: 20_000 })
  }
}

export async function loginAsParent(page) {
  await loginWithEmail(page, E2E_ENV.parentEmail, E2E_ENV.parentPassword, /\/(parent|onboarding)/)
}

export async function loginAsStudent(page) {
  await loginWithEmail(page, E2E_ENV.studentEmail, E2E_ENV.studentPassword, /\/(dashboard|onboarding)/)
}

export async function loginAsAdmin(page) {
  await loginWithEmail(page, E2E_ENV.adminEmail, E2E_ENV.adminPassword, /\/admin/)
}

/**
 * Staff login on a branded school portal (/?school=<slug>).
 */
export async function loginAsSchoolStaff(page, email, password, slug = E2E_ENV.schoolSlug) {
  await page.goto(`/?school=${encodeURIComponent(slug)}`)
  await expect(page).toHaveURL(/\/login/, { timeout: 15_000 })
  const staffTab = page.getByRole('tab').nth(1)
  await staffTab.click()
  await page.locator('#email').fill(email)
  await page.locator('#password').fill(password)
  await page.locator('button[type="submit"]').click()
  await expect(page).toHaveURL(/\/school/, { timeout: 20_000 })
}

/**
 * Student roll number + 6-digit PIN login on a branded school portal.
 */
export async function loginAsSchoolStudent(page, roll, pin, slug = E2E_ENV.schoolSlug) {
  await page.goto(`/?school=${encodeURIComponent(slug)}`)
  await expect(page).toHaveURL(/\/login/, { timeout: 15_000 })
  await page.locator('#roll').fill(String(roll))
  await page.locator('#pin').fill(String(pin))
  await page.locator('button[type="submit"]').click()
  await expect(page).toHaveURL(/\/dashboard/, { timeout: 20_000 })
}

/**
 * Read current Supabase access token from localStorage for API-level checks.
 */
export async function getAccessToken(page) {
  return page.evaluate(() => {
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i)
      if (k && k.startsWith('sb-') && k.endsWith('-auth-token')) {
        try {
          const parsed = JSON.parse(localStorage.getItem(k) || '{}')
          if (parsed?.access_token) return parsed.access_token
        } catch {
          // ignore malformed storage entry
        }
      }
    }
    return null
  })
}
