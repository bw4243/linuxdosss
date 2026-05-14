import { test, expect } from '@playwright/test';
import { login } from './helpers';

test.describe('Login', () => {
  test('shows login page when not authenticated', async ({ page }) => {
    await page.goto('/');
    await expect(page).toHaveURL(/\/login/);
    await expect(page.locator('input[name="username"]')).toBeVisible();
    await expect(page.locator('input[name="password"]')).toBeVisible();
  });

  test('successful login redirects to dashboard', async ({ page }) => {
    await login(page, 'admin', 'admin123');
    await expect(page.getByTestId('sidebar')).toBeVisible();
  });

  test('failed login shows error message', async ({ page }) => {
    await page.goto('/login');
    await page.fill('input[name="username"]', 'wrong');
    await page.fill('input[name="password"]', 'wrong');
    await page.click('button[type="submit"]');

    await expect(page).toHaveURL(/\/login/);
    await expect(page.locator('.login-error, [role="alert"]')).toBeVisible();
  });

  test('logout clears session and redirects to login', async ({ page }) => {
    await login(page, 'admin', 'admin123');
    await page.getByTestId('logout-button').click();
    await expect(page).toHaveURL(/\/login/);
  });
});
