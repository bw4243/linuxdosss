import { test, expect } from '@playwright/test';

/**
 * E2E: Viewer role read-only enforcement
 *
 * Prerequisites:
 * - FastAPI backend running with a viewer-role user configured
 * - Viewer credentials available (e.g., viewer / viewer123)
 */

test.describe('Viewer Read-Only', () => {
  test.beforeEach(async ({ page }) => {
    // Login as viewer
    await page.goto('/login');
    await page.fill('input[name="username"]', 'viewer');
    await page.fill('input[name="password"]', 'viewer123');
    await page.click('button[type="submit"]');
    await expect(page).toHaveURL('/');
  });

  test('viewer can access watch page', async ({ page }) => {
    await page.goto('/watch');
    await expect(page.locator('h1, h2')).toContainText(/监控|Watch/i);
  });

  test('viewer cannot see create/edit buttons on rules page', async ({ page }) => {
    await page.goto('/rules');

    // Should not have write action buttons
    await expect(page.locator('button:has-text("新建"), button:has-text("创建")')).toHaveCount(0);
    await expect(page.locator('button:has-text("删除")')).toHaveCount(0);
  });

  test('viewer cannot access admin section', async ({ page }) => {
    await page.goto('/admin');

    // Should show 403 or redirect
    const forbidden = page.locator('text=403, text=权限不足');
    const redirected = page.locator('input[name="username"]');
    await expect(forbidden.or(redirected)).toBeVisible();
  });

  test('viewer sees read-only indicator in navigation', async ({ page }) => {
    // Sidebar should show read-only markers for viewer
    const sidebar = page.locator('[data-testid="sidebar"], nav');
    await expect(sidebar).toBeVisible();

    // Viewer should not see admin nav items
    await expect(sidebar.locator('a[href="/admin"]')).toHaveCount(0);
  });

  test('viewer cannot toggle watch state', async ({ page }) => {
    await page.goto('/watch');

    // Start/stop buttons should be disabled or hidden for viewer
    const startBtn = page.locator('button:has-text("启动"), button:has-text("开始")');
    const stopBtn = page.locator('button:has-text("停止")');

    if (await startBtn.count() > 0) {
      await expect(startBtn.first()).toBeDisabled();
    }
    if (await stopBtn.count() > 0) {
      await expect(stopBtn.first()).toBeDisabled();
    }
  });
});
