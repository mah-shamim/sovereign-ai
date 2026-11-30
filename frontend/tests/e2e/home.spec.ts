import { expect, test } from '@playwright/test'

test('production homepage renders and remains usable across browsers', async ({ page }) => {
  await page.goto('/')

  await expect(page).toHaveTitle(/Sovereign AI/i)
  await expect(page.getByRole('heading', { name: /Your intelligence/i })).toBeVisible()
  await expect(page.locator('.brand')).toContainText('SOVEREIGN')
  await expect(page.getByRole('heading', { name: 'Institution access' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Private AI assistant' })).toBeVisible()

  const email = page.locator('input[type="email"]')
  const password = page.locator('input[type="password"]')
  await expect(email).toBeVisible()
  await expect(password).toBeVisible()
  await email.fill('ci@example.test')
  await password.fill('not-a-real-password')
  await expect(email).toHaveValue('ci@example.test')
})
