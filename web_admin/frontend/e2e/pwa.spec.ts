import { test, expect } from '@playwright/test';

/**
 * E2E: PWA manifest and service worker registration
 *
 * Prerequisites:
 * - FastAPI backend running and serving the built frontend
 * - `npm run build` has been run so SW is generated
 */

test.describe('PWA', () => {
  test('manifest.json is accessible and valid', async ({ page }) => {
    const response = await page.goto('/manifest.json');
    expect(response?.status()).toBe(200);

    const manifest = await response?.json();
    expect(manifest).toHaveProperty('name');
    expect(manifest).toHaveProperty('short_name');
    expect(manifest).toHaveProperty('start_url');
    expect(manifest).toHaveProperty('display');
    expect(manifest.display).toBe('standalone');
    expect(manifest).toHaveProperty('icons');
    expect(manifest.icons.length).toBeGreaterThan(0);
  });

  test('service worker registers successfully', async ({ page }) => {
    await page.goto('/');

    // Wait for SW registration
    const swRegistered = await page.evaluate(async () => {
      if (!('serviceWorker' in navigator)) return false;
      try {
        const registration = await navigator.serviceWorker.getRegistration('/');
        return !!registration;
      } catch {
        return false;
      }
    });

    expect(swRegistered).toBe(true);
  });

  test('offline page exists', async ({ page }) => {
    const response = await page.goto('/offline.html');
    expect(response?.status()).toBe(200);

    // Should contain some offline messaging
    const content = await page.textContent('body');
    expect(content).toMatch(/离线|offline|网络/i);
  });

  test('HTML includes manifest link tag', async ({ page }) => {
    await page.goto('/');

    const manifestLink = page.locator('link[rel="manifest"]');
    await expect(manifestLink).toHaveAttribute('href', /manifest/);
  });

  test('app is installable (has required manifest fields)', async ({ page }) => {
    const response = await page.goto('/manifest.json');
    const manifest = await response?.json();

    // Required fields for installability
    expect(manifest.name).toBeTruthy();
    expect(manifest.icons?.some((i: { sizes?: string }) => {
      const size = parseInt(i.sizes?.split('x')[0] ?? '0');
      return size >= 192;
    })).toBe(true);
    expect(manifest.start_url).toBeTruthy();
    expect(['standalone', 'fullscreen', 'minimal-ui']).toContain(manifest.display);
  });
});
