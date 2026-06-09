from __future__ import annotations

from pathlib import Path

import pytest

from scripts.capture_cdkey_live_har import (
    RAW_HAR_ROOT,
    REPO_ROOT,
    build_capture_command,
    default_raw_har_path,
    main,
    normalize_raw_har_output_path,
)


URL = "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"


def test_default_raw_har_path_is_under_evidence_directory() -> None:
    path = default_raw_har_path(URL)

    assert path.parent == RAW_HAR_ROOT
    assert path.name.endswith(".har.json")
    assert "5efbf0cf-8db9-4e1a-9a93-454d05c33a0e" in path.name


def test_build_capture_command_uses_frontend_playwright_script(tmp_path: Path) -> None:
    output = tmp_path / "capture.har.json"

    command = build_capture_command(URL, output)

    assert command.cwd == REPO_ROOT / "web_admin" / "frontend"
    assert command.args[0] == "node"
    assert "scripts/capture-cdkey-live-har.mjs" in command.args
    assert URL in command.args
    assert str(output) in command.args


def test_build_capture_command_rejects_invalid_receive_url(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="invalid CDKey receive URL"):
        build_capture_command("https://example.com/receive/not-a-cdkey", tmp_path / "x.har.json")


def test_capture_output_path_must_stay_under_raw_evidence_root(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="raw HAR output must be under"):
        normalize_raw_har_output_path(
            REPO_ROOT / "content_watch" / "tests" / "fixtures" / "cdkey_live_receive_get.har.json"
        )

    nested = normalize_raw_har_output_path(RAW_HAR_ROOT / "manual" / "capture.har.json")
    assert nested == RAW_HAR_ROOT / "manual" / "capture.har.json"


def test_capture_cli_dry_run_prints_command_without_running_browser(capsys) -> None:
    before_exists = RAW_HAR_ROOT.exists()
    exit_code = main(["--url", URL, "--dry-run"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "node" in captured.out
    assert "capture-cdkey-live-har.mjs" in captured.out
    assert URL in captured.out
    assert RAW_HAR_ROOT.exists() is before_exists


def test_playwright_script_does_not_auto_visit_receive_url() -> None:
    script = (
        REPO_ROOT
        / "web_admin"
        / "frontend"
        / "scripts"
        / "capture-cdkey-live-har.mjs"
    ).read_text(encoding="utf-8")

    assert 'page.goto("about:blank")' in script
    assert "page.goto(args.url" not in script
    assert "page.goto(url" not in script
    assert ".goto(args.url" not in script
