from scripts.check_web_monitor import CommandSpec, build_commands


def test_build_commands_lists_keyword_and_cdkey_monitor_suites() -> None:
    commands = build_commands("python3")

    assert commands == [
        CommandSpec(["python3", "-m", "pytest", "tests/test_api_scraper_browser_fallback.py", "-q"]),
        CommandSpec(["python3", "-m", "pytest", "tests/test_watch_monitor_status.py", "-q"]),
        CommandSpec(["python3", "-m", "pytest", "tests/test_watchdog_web_admin.py", "-q"]),
        CommandSpec(["python3", "-m", "pytest", "watch_runtime/tests/test_cdkey_schedule.py", "-q"]),
        CommandSpec(["python3", "-m", "pytest", "tests/test_cdkey_auto_claim_gate.py", "-q"]),
        CommandSpec(["python3", "-m", "pytest", "content_watch/tests/test_cdkey_live_har.py", "-q"]),
        CommandSpec(["python3", "-m", "pytest", "tests/test_cdkey_live_har_capture_cli.py", "-q"]),
        CommandSpec(["python3", "-m", "pytest", "content_watch/tests/test_cdkey_store.py", "-q"]),
        CommandSpec(["python3", "-m", "pytest", "watch_runtime/tests/test_cdkey_tick.py", "-q"]),
        CommandSpec(["python3", "-m", "pytest", "watch_runtime/tests/test_ticks.py", "-q"]),
        CommandSpec(["python3", "-m", "pytest", "content_watch/tests/test_store.py", "-q"]),
        CommandSpec(["python3", "-m", "pytest", "content_watch/tests", "-q"]),
        CommandSpec(["python3", "-m", "pytest", "watch_runtime/tests", "-q"]),
        CommandSpec(
            [
                "python3",
                "-m",
                "pytest",
                "web_admin/tests/test_watch_api.py",
                "web_admin/tests/test_settings_api.py",
                "-q",
            ]
        ),
        CommandSpec(
            ["npm", "test", "--", "src/pages/__tests__/CDKeyPage.test.tsx"],
            cwd="web_admin/frontend",
        ),
    ]
