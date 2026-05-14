import { test, expect } from '@playwright/test';

/**
 * E2E: Login flow
 *
 * Prerequisites:
 * - FastAPI backend running with WEB_ADMIN_DEV_MODE=1
 * - Default dev credentials: admin / admin123
 */

test.describe('Login', () => {
  test('shows login page when not authenticated', async ({ page }) => {
    await page.goto('/');
    // Should redirect to login
    await expect(page).toHaveURL(/\/login/);
    await expect(page.locator('input[name="username"]')).toBeVisible();
    await expect(page.locator('input[name="password"]')).toBeVisible();
  });

  test('successful login redirects to dashboard', async ({ page }) => {
    await page.goto('/login');

    await page.fill('input[name="username"]', 'admin');
    await page.fill('input[name="password"]', 'admin123');
    await page.click('button[type="submit"]');

    // Should redirect to dashboard after login
    await expect(page).toHaveURL('/');
    await expect(page.locator('[data-testid="sidebar"]')).toBeVisible();
  });

  test('failed login shows error message', async ({ page }) => {
    await page.goto('/login');

    await page.fill('input[name="username"]', 'wrong');
    await page.fill('input[name="password"]', 'wrong');
    await page.click('button[type="submit"]');

    // Should stay on login page with error
    await expect(page).toHaveURL(/\/login/);
    await expect(page.locator('.error-message, [role="alert"]')).toBeVisible();
  });

  test('logout clears session and redirects to login', async ({ page }) => {
    // Login first
    await page.goto('/login');
    await page.fill('input[name="username"]', 'admin');
    await page.fill('input[name="password"]', 'admin123');
    await page.click('button[type="submit"]');
    await expect(page).toHaveURL('/');

    // Click logout
    await page.click('[data-testid="logout-button"], button:has-text("退出")');

    // Should redirect to login
    await expect(page).toHaveURL(/\/login/);
  });
});
