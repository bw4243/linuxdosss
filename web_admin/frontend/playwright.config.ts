import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: process.env.CI ? 1 : undefined,
  reporter: 'html',
  use: {
    baseURL: 'http://localhost:8100',
    trace: 'on-first-retry',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
  /* Start the FastAPI backend before running E2E tests */
  // webServer: {
  //   command: 'WEB_ADMIN_DEV_MODE=1 WEB_ADMIN_SECRET_KEY=dev-secret python -m web_admin.main',
  //   url: 'http://localhost:8100/health',
  //   reuseExistingServer: !process.env.CI,
  // },
});
