from __future__ import annotations

import queue
import threading


class FakeRoot:
    def __init__(self) -> None:
        self.after_calls = []

    def after(self, delay, callback):
        self.after_calls.append((delay, callback))
        return len(self.after_calls)


def test_post_ui_from_worker_thread_queues_without_touching_tk(monkeypatch):
    monkeypatch.syspath_prepend(".")
    from linux_do_gui import GUI

    gui = object.__new__(GUI)
    gui.rt = FakeRoot()
    gui._ui_queue = queue.Queue()
    gui._ui_main_thread_id = threading.get_ident()
    gui._ui_queue_poll_job = None
    calls = []

    def worker():
        gui._post_ui(lambda value: calls.append(value), "queued")

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join(timeout=2)

    assert thread.is_alive() is False
    assert calls == []
    assert gui.rt.after_calls == []
    assert gui._ui_queue.qsize() == 1

    gui._drain_ui_queue()

    assert calls == ["queued"]
    assert gui.rt.after_calls

