import { test, expect } from '@playwright/test'

test('Sovereign AI console renders in supported browser', async ({ page }) => {
  await page.goto('/')
  await expect(page).toHaveTitle(/Sovereign AI/i)
  await expect(page.getByRole('heading', { name: 'Institution access' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Private AI assistant' })).toBeVisible()
  await expect(page.locator('input[type="email"]')).toBeVisible()
  await expect(page.locator('input[type="password"]')).toBeVisible()
})

test('login form displays a result message', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: /Authenticate/i }).click()
  await expect(page.getByText(/Login failed|Signed in/i)).toBeVisible()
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
