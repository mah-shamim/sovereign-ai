import { test, expect } from '@playwright/test'

test('Sovereign AI console renders in supported browser', async ({ page }) => {
  await page.goto('/')
  await expect(page).toHaveTitle(/Sovereign AI/i)
  await expect(page.getByRole('heading', { name: 'Institution access' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Private AI assistant' })).toBeVisible()
  await expect(page.locator('input[type="email"]')).toBeVisible()
  await expect(page.locator('input[type="password"]')).toBeVisible()
})

test('login form displays client-side validation feedback', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: /Authenticate/i }).click()
  await expect(page.locator('.hint')).toContainText('Enter a valid email')
})

test('console remains usable at a mobile viewport', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Institution access' })).toBeVisible()
  const dimensions = await page.evaluate(() => ({
    viewport: document.documentElement.clientWidth,
    content: document.documentElement.scrollWidth
  }))
  expect(dimensions.content).toBeLessThanOrEqual(dimensions.viewport)
})


test('forgot password uses a generic anti-enumeration response', async ({ page }) => {
  await page.route('**/auth/password/forgot', route => route.fulfill({
    status: 202,
    contentType: 'application/json',
    body: JSON.stringify({ message: 'If the account exists, password reset instructions will be sent.' })
  }))
  await page.goto('/')
  await page.getByRole('button', { name: /Forgot password/i }).click()
  await page.locator('input[type="email"]').fill('person@example.test')
  await page.getByRole('button', { name: /Send reset link/i }).click()
  await expect(page.getByText(/If the account exists/i)).toBeVisible()
})

test('password reset form submits a one-time token and new password', async ({ page }) => {
  let submitted: any = null
  await page.route('**/auth/password/reset', async route => {
    submitted = route.request().postDataJSON()
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ status: 'password_reset', message: 'Password updated. Please sign in again.' })
    })
  })
  await page.goto('/?token=one-time-reset-token-12345678901234567890')
  await expect(page.locator('input[autocomplete="new-password"]')).toBeVisible()
  await page.locator('input[autocomplete="new-password"]').fill('New-secure-password-123!')
  await page.getByRole('button', { name: /Update password/i }).click()
  await expect(page.getByText(/Password updated/i)).toBeVisible()
  expect(submitted.token).toBe('one-time-reset-token-12345678901234567890')
  expect(submitted.password).toBe('New-secure-password-123!')
})
