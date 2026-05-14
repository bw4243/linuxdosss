import { expect, type APIRequestContext, type Page } from '@playwright/test';

export async function login(page: Page, username: string, password: string) {
  await page.goto('/login');
  await page.fill('input[name="username"]', username);
  await page.fill('input[name="password"]', password);
  await page.click('button[type="submit"]');
  await expect(page).toHaveURL(/\/(dashboard)?$/);
}

export async function adminToken(request: APIRequestContext): Promise<string> {
  const resp = await request.post('/auth/login', {
    data: { username: 'admin', password: 'admin123' },
  });
  expect(resp.ok()).toBeTruthy();
  const body = await resp.json();
  return body.access_token as string;
}

export async function ensureUser(
  request: APIRequestContext,
  username: string,
  password: string,
  role: 'viewer' | 'operator' | 'admin',
) {
  const token = await adminToken(request);
  const resp = await request.post('/admin/users', {
    headers: { Authorization: `Bearer ${token}` },
    data: { username, password, role },
  });
  if (![201, 409].includes(resp.status())) {
    throw new Error(`failed to ensure user ${username}: ${resp.status()} ${await resp.text()}`);
  }
  if (resp.status() === 409) {
    const roleResp = await request.put(`/admin/users/${encodeURIComponent(username)}/role`, {
      headers: { Authorization: `Bearer ${token}` },
      data: { role },
    });
    expect(roleResp.ok()).toBeTruthy();
    const passwordResp = await request.put(`/admin/users/${encodeURIComponent(username)}/password`, {
      headers: { Authorization: `Bearer ${token}` },
      data: { password },
    });
    expect(passwordResp.ok()).toBeTruthy();
  }
}

export function e2eUsername(prefix: string, title: string, workerIndex: number): string {
  const slug = title
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
    .slice(0, 36);
  return `${prefix}-${workerIndex}-${slug}`;
}
