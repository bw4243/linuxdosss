"""Behavior tests for the watch tab log bridge."""

from __future__ import annotations

import logging
import queue

from linux_do_gui_watch_tab import _WatchLogQueueHandler, _WatchTabViewState


class _DummyController:
    def reload(self):  # pragma: no cover - not used here
        return []


class _FakeWidget:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []
        self.lines: list[str] = []

    def config(self, **kwargs):
        self.calls.append(("config", kwargs))

    def insert(self, _index, text):
        self.lines.append(text)

    def see(self, _index):
        self.calls.append(("see", _index))


def test_watch_log_queue_handler_formats_records() -> None:
    sink: "queue.Queue[str]" = queue.Queue(maxsize=4)
    handler = _WatchLogQueueHandler(sink)
    record = logging.LogRecord(
        name="content_watch.service",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="WatchService started",
        args=(),
        exc_info=None,
    )

    handler.emit(record)

    payload = sink.get_nowait()
    assert "WatchService started" in payload
    assert "content_watch.service" in payload


def test_watch_tab_state_drains_log_queue_into_widget() -> None:
    state = _WatchTabViewState(controller=_DummyController())
    state.log_widget = _FakeWidget()  # type: ignore[assignment]
    state._log_queue.put("line 1")
    state._log_queue.put("line 2")

    state._drain_log_queue()

    assert state.log_widget.lines == ["line 1\n", "line 2\n"]


def test_watch_log_targets_include_main_module_alias() -> None:
    from linux_do_gui_watch_tab import _WATCH_LOGGER_NAMES

    assert "__main__" in _WATCH_LOGGER_NAMES
    assert "content_watch.service" not in _WATCH_LOGGER_NAMES
