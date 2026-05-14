import { test, expect } from '@playwright/test';
import { login } from './helpers';

test.describe('Admin pages', () => {
  test.beforeEach(async ({ page }) => {
    await login(page, 'admin', 'admin123');
  });

  for (const path of ['/admin', '/admin/settings', '/admin/notifier', '/admin/llm', '/admin/audit']) {
    test(`admin can access ${path}`, async ({ page }) => {
      await page.goto(path);
      await expect(page.locator('text=403')).toHaveCount(0);
      await expect(page.locator('h1, h2').first()).toBeVisible();
    });
  }
});
