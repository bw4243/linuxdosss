"""
Minimal Playwright E2E script to verify admin auth flow:

1) Unauthenticated visit to /admin redirects to /login
2) Login succeeds and redirect to /
3) Visit /admin shows admin panel
4) Click logout, redirected to /login

Usage:
  pip install playwright
  playwright install
  python e2e/e2e_admin_auth.py

Optional env:
  BASE_URL=http://localhost:8080  (default)
  ADMIN_USER=admin
  ADMIN_PASS=admin123
"""

import os
import sys
from playwright.sync_api import sync_playwright, expect


BASE_URL = os.environ.get("BASE_URL", "http://localhost:8080")
ADMIN_USER = os.environ.get("ADMIN_USER", "admin")
ADMIN_PASS = os.environ.get("ADMIN_PASS", "admin123")


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()

        # Step 1: Unauthenticated → /admin should redirect to /login
        page.goto(f"{BASE_URL}/admin")
        page.wait_for_url("**/login", timeout=10_000)
        print("[OK] /admin redirects to /login when unauthenticated")

        # Step 2: Login with admin credentials
        page.fill('input[name="username"]', ADMIN_USER)
        page.fill('input[name="password"]', ADMIN_PASS)
        page.click('#loginBtn')
        page.wait_for_url("**/", timeout=10_000)
        print("[OK] Login succeeded and redirected to /")

        # Step 3: Visit /admin → admin panel should render
        page.goto(f"{BASE_URL}/admin")
        # Wait for user info and logout button to appear
        expect(page.locator('#userName')).to_be_visible(timeout=10_000)
        expect(page.locator('#logoutBtn')).to_be_visible(timeout=10_000)
        print("[OK] /admin shows admin panel elements when authenticated")

        # Step 4: Logout → should end at /login
        page.click('#logoutBtn')
        page.wait_for_url("**/login", timeout=10_000)
        print("[OK] Logout succeeded and redirected to /login")

        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

