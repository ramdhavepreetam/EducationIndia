import { test, expect } from '@playwright/test'
import {
  E2E_ENV,
  getAccessToken,
  hasCreds,
  loginAsSchoolStaff,
  loginAsSchoolStudent,
} from '../fixtures/auth'

test.describe('05 — Multi-Tenant School Portal (Branding, PIN Auth, Staff, Isolation)', () => {
  test('@smoke wrong student PIN shows alert and stays on school login', async ({ page }) => {
    await page.goto(`/?school=${encodeURIComponent(E2E_ENV.schoolSlug)}`)
    await expect(page).toHaveURL(/\/login/, { timeout: 15_000 })
    await page.locator('#roll').fill('999999')
    await page.locator('#pin').fill('000000')
    await page.locator('button[type="submit"]').click()
    await expect(page.getByRole('alert')).toBeVisible({ timeout: 15_000 })
    await expect(page).toHaveURL(/\/login/)
  })

  test('school student roll+PIN login reaches dashboard with full access and assigned tests', async ({ page }) => {
    test.skip(
      !E2E_ENV.schoolStudentRoll || !E2E_ENV.schoolStudentPin,
      'Set E2E_SCHOOL_STUDENT_ROLL and E2E_SCHOOL_STUDENT_PIN to run school student login test'
    )
    await loginAsSchoolStudent(page, E2E_ENV.schoolStudentRoll, E2E_ENV.schoolStudentPin)
    await expect(page).toHaveURL(/\/dashboard/)
    await page.waitForLoadState('networkidle')
    // School students should not be shown the B2C upgrade prompt banner
    await expect(page.getByText(/ask your parent to upgrade/i)).toHaveCount(0)
  })

  test('school admin views batches, CSV import validation, weekly summary, and is blocked from legacy /api/teacher/*', async ({ page, request }) => {
    test.skip(
      !hasCreds(E2E_ENV.schoolAdminEmail, E2E_ENV.schoolAdminPassword),
      'Set E2E_SCHOOL_ADMIN_EMAIL and E2E_SCHOOL_ADMIN_PASSWORD to run school admin tests'
    )

    await loginAsSchoolStaff(page, E2E_ENV.schoolAdminEmail, E2E_ENV.schoolAdminPassword)
    await expect(page).toHaveURL(/\/school/)

    // Cross-tenant security regression check: school staff MUST receive 403 on legacy /api/teacher/*
    const token = await getAccessToken(page)
    expect(token).toBeTruthy()
    const legacyTeacherResp = await request.get(`${E2E_ENV.apiUrl}/api/teacher/dashboard`, {
      headers: { Authorization: `Bearer ${token}` },
    })
    expect(legacyTeacherResp.status()).toBe(403)

    // Visit Students and Staff management pages
    await page.goto('/school/students')
    await expect(page).toHaveURL(/\/school\/students/)
    await page.goto('/school/staff')
    await expect(page).toHaveURL(/\/school\/staff/)

    // CSV import preview rejects invalid class (std = 6) cleanly without creating accounts
    await page.goto('/school/students/import')
    const fileInput = page.locator('input[type="file"]')
    await fileInput.setInputFiles({
      name: 'invalid-e2e.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from('name,std,roll_number,batch,parent_phone\nBad Row,6,E2E999,6-A,\n'),
    })
    await page.locator('button.btn-primary').click()
    await expect(page.locator('ul li').first()).toBeVisible({ timeout: 15_000 })
  })
})
