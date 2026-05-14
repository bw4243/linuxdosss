import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: process.env.CI ? 1 : undefined,
  reporter: process.env.CI ? 'list' : 'html',
  use: {
    baseURL: 'http://127.0.0.1:8100',
    trace: 'on-first-retry',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
  webServer: {
    command:
      'mkdir -p /tmp/linuxdosss-e2e && rm -f /tmp/linuxdosss-e2e/web_admin.db /tmp/linuxdosss-e2e/watch_profile.json /tmp/linuxdosss-e2e/watch_sources.json && cd ../.. && WEB_ADMIN_DEV_MODE=1 WEB_ADMIN_REFRESH_ENABLED=True WEB_ADMIN_SECRET_KEY=dev-secret-key-for-e2e-1234567890 WEB_ADMIN_DB_PATH=/tmp/linuxdosss-e2e/web_admin.db WEB_ADMIN_WATCH_PROFILE_PATH=/tmp/linuxdosss-e2e/watch_profile.json WEB_ADMIN_WATCH_SOURCES_PATH=/tmp/linuxdosss-e2e/watch_sources.json python3 -m web_admin.main',
    url: 'http://127.0.0.1:8100/health',
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
});
