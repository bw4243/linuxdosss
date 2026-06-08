"""Static guards for watch runtime wiring inside ``linux_do_gui.py``."""

from __future__ import annotations

from pathlib import Path


def _gui_source() -> str:
    repo_root = Path(__file__).resolve().parents[2]
    path = repo_root / "linux_do_gui.py"
    assert path.exists(), f"linux_do_gui.py not found at {path}"
    return path.read_text(encoding="utf-8")


def _watch_tab_source() -> str:
    repo_root = Path(__file__).resolve().parents[2]
    path = repo_root / "watch_tab_widgets.py"
    assert path.exists(), f"watch_tab_widgets.py not found at {path}"
    return path.read_text(encoding="utf-8")


def _watch_tab_facade_source() -> str:
    repo_root = Path(__file__).resolve().parents[2]
    path = repo_root / "linux_do_gui_watch_tab.py"
    assert path.exists(), f"linux_do_gui_watch_tab.py not found at {path}"
    return path.read_text(encoding="utf-8")


def _watch_runtime_builder_source() -> str:
    repo_root = Path(__file__).resolve().parents[2]
    path = repo_root / "watch_runtime" / "builder.py"
    assert path.exists(), f"watch_runtime/builder.py not found at {path}"
    return path.read_text(encoding="utf-8")


def _watch_runtime_ticks_source() -> str:
    repo_root = Path(__file__).resolve().parents[2]
    path = repo_root / "watch_runtime" / "ticks.py"
    assert path.exists(), f"watch_runtime/ticks.py not found at {path}"
    return path.read_text(encoding="utf-8")


def test_watch_runtime_imports_api_collector_from_concrete_module() -> None:
    """``ApiCollector`` lives in ``content_watch.collectors.api_collector``."""

    source = _watch_runtime_builder_source()
    assert "from content_watch.collectors.api_collector import ApiCollector" in source
    assert "from content_watch.collectors import ApiCollector, CollectorDispatcher" not in source


def test_watch_tab_surfaces_init_error_instead_of_placeholder_only() -> None:
    """Lifecycle wiring should expose init failures through button callbacks."""

    source = _gui_source()
    assert "def _watch_service_error_message" in source
    assert "raise RuntimeError(s._watch_service_error_message())" in source


def test_watch_listener_ignores_background_threads() -> None:
    """Background watch telemetry must not call Tk directly."""

    source = _gui_source()
    assert "threading.current_thread() is not threading.main_thread()" in source
    marker = "def _on_state_change(_snapshot):"
    start = source.index(marker)
    end = source.index("def _ensure_watch_service_listener", start)
    body = source[start:end]
    assert "after_idle(" not in body
    assert 's.rt.after(0, s._sync_watch_tray_menu)' in body
    assert 's.rt.after(0, s._watch_tab.refresh_lifecycle_buttons)' in body


def test_watch_tab_exposes_runtime_log_panel() -> None:
    """Watch tab should surface service logs in the GUI."""

    source = _watch_tab_source()
    assert "debug_titles_var" in source
    assert "输出每轮扫描到的帖子标题列表" in source
    assert "def _build_log_panel" in source
    assert "def _build_debug_panel" in source
    assert "state.attach_log_streaming(" in source
    assert "state.detach_log_streaming()" in source
    assert "from watch_tab_history import show_rule_history_dialog" in source


def test_watch_tab_facade_reexports_split_modules() -> None:
    """Compatibility facade should stay thin after the module split."""

    source = _watch_tab_facade_source()
    assert "from watch_tab_controller import WatchRuleFormDraft, WatchTabController" in source
    assert "from watch_tab_exports import (" in source
    assert "from watch_tab_widgets import (" in source


def test_watch_gui_injects_cdkey_web_admin_entry() -> None:
    """The native GUI should provide an entry to the standalone CDKey page."""

    source = _gui_source()
    assert "cdkey_web_admin_url" in source
    assert "webbrowser.open" in source
    assert "open_cdkey_web_admin=" in source


def test_watch_runtime_emits_success_logs_for_ticks() -> None:
    """Successful scan / push ticks should produce visible INFO logs."""

    gui_source = _gui_source()
    tick_source = _watch_runtime_ticks_source()
    assert "def _watch_debug_titles_enabled" in gui_source
    assert "debug_titles=lambda: _watch_debug_titles_enabled(s)" in gui_source
    source = tick_source
    assert "fetched titles" in source
    assert "watch scan: start" in source
    assert "watch scan: source %s done" in source
    assert "watch push: dispatched=%d failed=%d pending=%d" in source
