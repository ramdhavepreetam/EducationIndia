/**
 * Playwright global setup — warms the backend (Cloud Run cold start)
 * before browser specs run so the first test never flakes on a cold container.
 */
export default async function globalSetup() {
  const apiUrl = (process.env.E2E_API_URL || 'https://scholarpath-backend-aceranzi2a-uc.a.run.app').replace(/\/$/, '')
  try {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 25_000)
    await fetch(`${apiUrl}/health`, { signal: controller.signal })
    clearTimeout(timer)
  } catch {
    // Non-fatal: local dev or custom target may not use this URL
  }
}
