from playwright.sync_api import sync_playwright
import os

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8080")
ADMIN_USER = os.environ.get("ADMIN_USER", "admin")
ADMIN_PASS = os.environ.get("ADMIN_PASS", "admin123")

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()

        page.on("console", lambda msg: print("[console]", msg.type, msg.text))
        page.on("pageerror", lambda err: print("[pageerror]", err))

        # go to login
        page.goto(f"{BASE_URL}/login")
        page.fill('input[name="username"]', ADMIN_USER)
        page.fill('input[name="password"]', ADMIN_PASS)
        page.click('#loginBtn')
        page.wait_for_url("**/")

        # go to admin and allow errors to surface
        page.goto(f"{BASE_URL}/admin")
        try:
            page.wait_for_load_state('networkidle', timeout=8000)
        except Exception:
            pass
        browser.close()

if __name__ == '__main__':
    main()

