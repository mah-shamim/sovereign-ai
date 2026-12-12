import { test, expect } from '@playwright/test'

test('browser session restores identity from HttpOnly refresh cookie', async ({ page }) => {
  await page.route('**/auth/session/refresh', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ access_token: 'short-lived-access', expires_in: 900 })
  }))
  await page.route('**/me', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({
      user_id: 'u-1', email: 'risk@example.test', role: 'risk_analyst',
      tenant_id: 'tenant-a', permissions: ['risk.read', 'fraud.cases.read']
    })
  }))
  await page.goto('/')
  await expect(page.getByText('risk@example.test')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Risk Management' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Fraud Investigation' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Users & Roles' })).toHaveCount(0)
})

test('logout calls server revocation endpoint and returns to sign-in', async ({ page }) => {
  await page.route('**/auth/session/refresh', route => route.fulfill({
    status: 200, contentType: 'application/json',
    body: JSON.stringify({ access_token: 'short-lived-access', expires_in: 900 })
  }))
  await page.route('**/me', route => route.fulfill({
    status: 200, contentType: 'application/json',
    body: JSON.stringify({
      user_id: 'u-1', email: 'admin@example.test', role: 'platform_admin',
      tenant_id: 'tenant-a', permissions: ['*']
    })
  }))
  let logoutCalled = false
  await page.route('**/auth/session/logout', async route => {
    logoutCalled = true
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ status: 'logged_out' }) })
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'Logout' }).click()
  await expect(page.getByRole('heading', { name: 'Institution access' })).toBeVisible()
  expect(logoutCalled).toBe(true)
})
