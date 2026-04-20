"""Unit tests for chrome_cookie_sync launch / platform probing (CF-5)."""
import threading
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from linuxdo import chrome_cookie_sync as ccs


class TestChromeExecutableCandidates:
    """CHROME_EXECUTABLE override + per-OS default path lists."""

    def test_explicit_env_short_circuits_platform_probe(self, monkeypatch):
        monkeypatch.setenv('CHROME_EXECUTABLE', '/opt/my-chrome/chrome')
        candidates = ccs._chrome_executable_candidates()
        assert candidates == [Path('/opt/my-chrome/chrome')]

    def test_linux_candidates_cover_common_distros(self, monkeypatch):
        monkeypatch.delenv('CHROME_EXECUTABLE', raising=False)
        monkeypatch.setattr(ccs.sys, 'platform', 'linux')
        paths = [p.as_posix() for p in ccs._chrome_executable_candidates()]
        # Debian/Ubuntu stable + upstream chromium + snap all matter in practice
        assert '/usr/bin/google-chrome' in paths
        assert '/usr/bin/chromium-browser' in paths
        assert '/snap/bin/chromium' in paths

    def test_macos_candidates_include_applications_bundle(self, monkeypatch):
        monkeypatch.delenv('CHROME_EXECUTABLE', raising=False)
        monkeypatch.setattr(ccs.sys, 'platform', 'darwin')
        paths = [p.as_posix() for p in ccs._chrome_executable_candidates()]
        assert any('Google Chrome.app/Contents/MacOS/Google Chrome' in p for p in paths)

    def test_windows_candidates_use_program_files(self, monkeypatch):
        monkeypatch.delenv('CHROME_EXECUTABLE', raising=False)
        monkeypatch.setattr(ccs.sys, 'platform', 'win32')
        monkeypatch.setenv('PROGRAMFILES', r'C:\Program Files')
        monkeypatch.setenv('PROGRAMFILES(X86)', r'C:\Program Files (x86)')
        monkeypatch.setenv('LOCALAPPDATA', r'C:\Users\u\AppData\Local')
        paths = [str(p) for p in ccs._chrome_executable_candidates()]
        assert any('Program Files' in p and 'chrome.exe' in p for p in paths)


class TestLaunchChromeWithCdp:
    """Concurrency guard + dedicated-profile launch behavior."""

    def test_refuses_when_chrome_already_running(self, monkeypatch):
        """Popen must not fire when _is_chrome_running reports True —
        spawning would fight SingletonLock and neither instance gets DevTools."""
        monkeypatch.setattr(ccs, '_is_chrome_running', lambda: True)
        with patch.object(ccs.subprocess, 'Popen') as popen:
            assert ccs._launch_chrome_with_cdp(user_data_dir=None) is False
            popen.assert_not_called()

    def test_allows_dedicated_profile_when_chrome_already_running(self, monkeypatch, tmp_path):
        """CHROME_USER_DATA_DIR is the explicit workaround for running a
        separate DevTools-enabled instance beside the user's normal Chrome."""
        monkeypatch.setattr(ccs, '_is_chrome_running', lambda: True)
        fake_chrome = tmp_path / 'google-chrome'
        fake_chrome.write_text('#!/bin/sh\nexit 0\n')
        dedicated_dir = tmp_path / 'cdp-profile'
        dedicated_dir.mkdir()
        monkeypatch.setattr(ccs, '_chrome_executable_candidates', lambda: [fake_chrome])
        monkeypatch.setattr(ccs._time, 'sleep', lambda *_: None)

        with patch.object(ccs.subprocess, 'Popen') as popen:
            assert ccs._launch_chrome_with_cdp(user_data_dir=dedicated_dir) is True
            popen.assert_called_once()
            args_list = popen.call_args.args[0]
            assert f'--user-data-dir={dedicated_dir}' in args_list

    def test_returns_false_when_no_executable_found(self, monkeypatch):
        """Missing Chrome on Linux: don't Popen, log tried paths."""
        monkeypatch.setattr(ccs, '_is_chrome_running', lambda: False)
        monkeypatch.setattr(ccs.sys, 'platform', 'linux')
        # All candidates report non-existent
        monkeypatch.setattr(ccs, '_chrome_executable_candidates',
                            lambda: [Path('/nowhere/chrome'), Path('/also/nowhere')])
        with patch.object(ccs.subprocess, 'Popen') as popen:
            assert ccs._launch_chrome_with_cdp(user_data_dir=None) is False
            popen.assert_not_called()

    def test_launches_when_candidate_exists_and_chrome_not_running(self, monkeypatch, tmp_path):
        """Happy path: chrome not running + candidate exists → Popen fires."""
        monkeypatch.setattr(ccs, '_is_chrome_running', lambda: False)
        fake_chrome = tmp_path / 'google-chrome'
        fake_chrome.write_text('#!/bin/sh\nexit 0\n')
        monkeypatch.setattr(ccs, '_chrome_executable_candidates', lambda: [fake_chrome])
        monkeypatch.setattr(ccs._time, 'sleep', lambda *_: None)  # no real delay in tests

        with patch.object(ccs.subprocess, 'Popen') as popen:
            assert ccs._launch_chrome_with_cdp(user_data_dir=None) is True
            popen.assert_called_once()
            # First positional arg is the args list; index 0 is the exe
            args_list = popen.call_args.args[0]
            assert args_list[0] == str(fake_chrome)
            assert any('--remote-debugging-port=' in a for a in args_list)


class TestLoadFromCdpConcurrency:
    """Only one caller should perform the launch path when the endpoint is down."""

    def test_concurrent_loaders_only_launch_once(self, monkeypatch):
        ready = threading.Event()
        launch_calls = []
        start_barrier = threading.Barrier(2)

        class FakeWs:
            def close(self):
                return None

        def fake_find_running_cdp(host, port):
            if ready.is_set():
                return "ws://127.0.0.1:9223/devtools/browser/test"
            return None

        def fake_launch(user_data_dir, profile_dir=None):
            launch_calls.append((user_data_dir, profile_dir))
            time.sleep(0.05)  # keep the first thread inside the critical section
            ready.set()
            return True

        def fake_cdp_request(ws, method, params=None, session_id=None, msg_id=1):
            if method == 'Target.createTarget':
                return msg_id, {'result': {'targetId': 'target-1'}}
            if method == 'Target.attachToTarget':
                return msg_id, {'result': {'sessionId': 'session-1'}}
            if method == 'Storage.getCookies':
                return msg_id, {'result': {'cookies': [
                    {'domain': '.linux.do', 'name': '_t', 'value': 'token'},
                    {'domain': '.linux.do', 'name': 'cf_clearance', 'value': 'clearance'},
                ]}}
            return msg_id, {'result': {}}

        monkeypatch.setattr(ccs, '_find_running_cdp', fake_find_running_cdp)
        monkeypatch.setattr(ccs, '_launch_chrome_with_cdp', fake_launch)
        monkeypatch.setattr(ccs, '_cdp_connect', lambda ws_url: FakeWs())
        monkeypatch.setattr(ccs, '_cdp_request', fake_cdp_request)
        monkeypatch.setattr(ccs, '_print_cdp_troubleshooting', lambda *args, **kwargs: None)
        monkeypatch.setattr(ccs._time, 'sleep', lambda *_: None)

        results = []

        def worker():
            start_barrier.wait(timeout=1)
            results.append(ccs._load_from_cdp('linux.do'))

        threads = [threading.Thread(target=worker) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=2)

        assert len(results) == 2
        assert all(r.get('_t') == 'token' for r in results)
        assert len(launch_calls) == 1


class TestChromeNotLaunchedTroubleshooting:
    """Platform-specific diagnostic content."""

    def test_linux_advice_mentions_apt(self, monkeypatch):
        monkeypatch.setattr(ccs.sys, 'platform', 'linux')
        lines = ccs._chrome_not_launched_troubleshooting()
        joined = '\n'.join(lines)
        assert 'Linux' in joined
        assert 'apt install' in joined or 'chromium' in joined

    def test_macos_advice_mentions_applications(self, monkeypatch):
        monkeypatch.setattr(ccs.sys, 'platform', 'darwin')
        lines = ccs._chrome_not_launched_troubleshooting()
        joined = '\n'.join(lines)
        assert 'macOS' in joined
        assert 'Applications/Google Chrome.app' in joined

    def test_windows_advice_mentions_program_files(self, monkeypatch):
        monkeypatch.setattr(ccs.sys, 'platform', 'win32')
        lines = ccs._chrome_not_launched_troubleshooting()
        joined = '\n'.join(lines)
        assert 'Windows' in joined
        assert 'Program Files' in joined


class TestIsChromeRunning:
    """Cross-platform process name detection."""

    def test_detects_linux_chrome_process_via_psutil(self, monkeypatch):
        class FakeProc:
            def __init__(self, name):
                self.info = {'name': name}

        class FakePsutil:
            @staticmethod
            def process_iter(fields):
                return [FakeProc('google-chrome'), FakeProc('bash')]

        monkeypatch.setitem(__import__('sys').modules, 'psutil', FakePsutil)
        assert ccs._is_chrome_running() is True

    def test_returns_false_when_no_chrome_process(self, monkeypatch):
        class FakeProc:
            def __init__(self, name):
                self.info = {'name': name}

        class FakePsutil:
            @staticmethod
            def process_iter(fields):
                return [FakeProc('bash'), FakeProc('firefox')]

        monkeypatch.setitem(__import__('sys').modules, 'psutil', FakePsutil)
        assert ccs._is_chrome_running() is False
