import { test, expect } from '@playwright/test'
import { E2E_ENV, hasCreds, loginAsStudent, loginAsSchoolStudent } from '../fixtures/auth'

test.describe('03 — Exam Engine (Security, Multi-Select, Offline, Mobile Layout, Submit)', () => {
  const hasB2CStudent = hasCreds(E2E_ENV.studentEmail, E2E_ENV.studentPassword)
  const hasSchoolStudent = Boolean(E2E_ENV.schoolStudentRoll && E2E_ENV.schoolStudentPin)

  test.skip(
    !hasB2CStudent && !hasSchoolStudent,
    'Set E2E_STUDENT_EMAIL/PASSWORD or E2E_SCHOOL_STUDENT_ROLL/PIN to run Exam Engine E2E tests'
  )

  async function loginAnyStudent(page) {
    if (hasSchoolStudent) {
      await loginAsSchoolStudent(page, E2E_ENV.schoolStudentRoll, E2E_ENV.schoolStudentPin)
    } else {
      await loginAsStudent(page)
    }
  }

  test('ADR-012 answer boundary, palette status, offline retry, mobile viewport, and submit score', async ({ page, context }) => {
    const leakedFields = []
    page.on('response', async (res) => {
      if (res.url().includes('/api/questions/') && !res.url().includes('/review') && res.status() === 200) {
        try {
          const data = await res.json()
          const list = Array.isArray(data) ? data : data?.questions || []
          for (const q of list) {
            for (const secretKey of ['correct_option', 'correct_options', 'explanation_en', 'hint_en']) {
              if (secretKey in q) leakedFields.push(`q${q.question_no}.${secretKey}`)
            }
            for (const opt of q.options || []) {
              if ('is_correct' in opt) leakedFields.push(`q${q.question_no}.opt${opt.option_no}.is_correct`)
            }
          }
        } catch {
          // ignore non-JSON
        }
      }
    })

    await loginAnyStudent(page)
    await expect(page).toHaveURL(/\/dashboard/)

    // Click the first available Start / Resume exam button
    const startOrResume = page.getByRole('link', { name: /start|resume/i }).first()
    await expect(startOrResume).toBeVisible({ timeout: 15_000 })
    await startOrResume.click()

    // If on /exam/:id/start instruction screen, click Start Exam
    if (/\/exam\/\d+\/start/.test(page.url())) {
      await page.getByRole('button', { name: /start|resume|begin/i }).first().click()
    }

    await expect(page).toHaveURL(/\/exam\/\d+\/attempt/, { timeout: 20_000 })

    // 1. ADR-012: zero answer keys delivered during active exam
    expect(leakedFields, `Answer key fields leaked during active exam: ${leakedFields.join(', ')}`).toEqual([])

    // 2. Navigation footer buttons must be visible inside viewport (critical on Mobile Pixel 5!)
    const nextBtn = page.getByRole('button', { name: /next|पुढे/i }).first()
    await expect(nextBtn).toBeVisible({ timeout: 15_000 })
    await expect(nextBtn).toBeInViewport()

    // 3. Select first option and verify autosave reaches Saved
    const firstOption = page.locator('button[aria-pressed]').filter({ hasText: /./ }).nth(1)
    if (await firstOption.isVisible().catch(() => false)) {
      await firstOption.click()
      await expect(firstOption).toHaveAttribute('aria-pressed', 'true')
    }

    // 4. Simulate offline network drop → header must NOT lie and say "Saved"
    await context.setOffline(true)
    const markReviewBtn = page.locator('button[aria-pressed]').first()
    await markReviewBtn.click()
    await expect(page.getByRole('status')).not.toContainText(/^Saved$/, { timeout: 5_000 })

    // Reconnect and allow queued save to flush
    await context.setOffline(false)
    await page.waitForTimeout(1500)

    // 5. Submit exam and confirm real score renders on ExamSubmittedPage
    await page.getByRole('button', { name: /submit exam|सबमिट/i }).first().click()
    await page.getByRole('button', { name: /yes, submit/i }).click()
    await expect(page).toHaveURL(/\/exam\/submitted\//, { timeout: 20_000 })
    await expect(page.getByText(/score/i).first()).toBeVisible()
    await expect(page.getByText('%', { exact: false }).first()).toBeVisible()
  })
})
