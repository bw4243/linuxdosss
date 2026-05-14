import { test, expect } from '@playwright/test';
import { e2eUsername, ensureUser, login } from './helpers';

test.describe('Operator workflows', () => {
  test.beforeEach(async ({ page, request }, testInfo) => {
    const username = e2eUsername('operator', testInfo.title, testInfo.workerIndex);
    await ensureUser(request, username, 'operator123', 'operator');
    await login(page, username, 'operator123');
  });

  test('operator can open rule creation and sees validation', async ({ page }) => {
    await page.goto('/rules/new');
    await expect(page.getByRole('heading', { name: /新建规则/ })).toBeVisible();
    await page.getByRole('button', { name: '保存' }).click();
    await expect(page.getByText('规则名称不能为空')).toBeVisible();
  });

  test('operator can access sources and schedule edit entry points', async ({ page }) => {
    await page.goto('/sources');
    await expect(page.getByRole('heading', { name: /监控源/ })).toBeVisible();
    await expect(page.getByRole('button', { name: /编辑源/ })).toBeVisible();

    await page.goto('/schedule');
    await expect(page.getByRole('heading', { name: /调度配置/ })).toBeVisible();
    await expect(page.getByRole('button', { name: '编辑' })).toBeVisible();
  });

  test('operator cannot access admin page', async ({ page }) => {
    await page.goto('/admin');
    await expect(page.getByRole('heading', { name: '403' })).toBeVisible();
    await expect(page.getByText('权限不足，无法访问此页面。')).toBeVisible();
  });
});
