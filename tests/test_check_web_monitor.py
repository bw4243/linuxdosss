from scripts.check_web_monitor import build_commands


def test_build_commands_lists_keyword_and_cdkey_monitor_suites() -> None:
    commands = build_commands("python3")

    assert commands == [
        ["python3", "-m", "pytest", "tests/test_watch_monitor_status.py", "-q"],
        ["python3", "-m", "pytest", "watch_runtime/tests/test_cdkey_schedule.py", "-q"],
        ["python3", "-m", "pytest", "content_watch/tests/test_cdkey_store.py", "-q"],
        ["python3", "-m", "pytest", "watch_runtime/tests/test_cdkey_tick.py", "-q"],
        ["python3", "-m", "pytest", "content_watch/tests", "-q"],
        ["python3", "-m", "pytest", "watch_runtime/tests", "-q"],
        [
            "python3",
            "-m",
            "pytest",
            "web_admin/tests/test_watch_api.py",
            "web_admin/tests/test_settings_api.py",
            "-q",
        ],
    ]
