from __future__ import annotations

import importlib
from pathlib import Path


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def test_gui_default_window_size_is_clamped_to_small_screen(monkeypatch):
    monkeypatch.syspath_prepend(str(_repo_root()))
    linux_do_gui = importlib.import_module("linux_do_gui")

    size = linux_do_gui._fit_gui_window_to_screen(700, 950, 1366, 768)

    assert size.width <= 1366
    assert size.height <= 768
    assert size.min_width <= size.width
    assert size.min_height <= size.height


def test_gui_saved_window_size_is_clamped_to_current_screen(monkeypatch):
    monkeypatch.syspath_prepend(str(_repo_root()))
    linux_do_gui = importlib.import_module("linux_do_gui")

    size = linux_do_gui._fit_gui_window_to_screen(1200, 1100, 1024, 720)

    assert size.width <= 1024
    assert size.height <= 720
    assert size.min_width <= size.width
    assert size.min_height <= size.height
