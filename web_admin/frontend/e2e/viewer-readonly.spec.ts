import { test, expect } from '@playwright/test';
import { e2eUsername, ensureUser, login } from './helpers';

test.describe('Viewer Read-Only', () => {
  test.beforeEach(async ({ page, request }, testInfo) => {
    const username = e2eUsername('viewer', testInfo.title, testInfo.workerIndex);
    await ensureUser(request, username, 'viewer123', 'viewer');
    await login(page, username, 'viewer123');
  });

  test('viewer can access watch page', async ({ page }) => {
    await page.goto('/watch');
    await expect(page.getByRole('heading', { name: /监控状态|Watch/i })).toBeVisible();
  });

  test('viewer cannot see create/edit buttons on rules page', async ({ page }) => {
    await page.goto('/rules');
    await expect(page.locator('button:has-text("新建"), button:has-text("创建")')).toHaveCount(0);
    await expect(page.locator('button:has-text("删除")')).toHaveCount(0);
  });

  test('viewer cannot access admin section', async ({ page }) => {
    await page.goto('/admin');
    await expect(page.getByRole('heading', { name: '403' })).toBeVisible();
    await expect(page.getByText('权限不足，无法访问此页面。')).toBeVisible();
  });

  test('viewer sees read-only navigation and no admin nav item', async ({ page }) => {
    const sidebar = page.getByTestId('sidebar');
    await expect(sidebar).toBeVisible();
    await expect(sidebar.locator('span[title="只读"]')).not.toHaveCount(0);
    await expect(sidebar.locator('a[href="/admin"]')).toHaveCount(0);
  });

  test('viewer cannot toggle watch state', async ({ page }) => {
    await page.goto('/watch');
    await expect(page.locator('button:has-text("启动"), button:has-text("开始"), button:has-text("停止")')).toHaveCount(0);
  });
});
