"""Tk watch tab widgets, lifecycle state, and event wiring."""

from __future__ import annotations

import logging
import queue
import tkinter as tk
from dataclasses import dataclass, field
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Any, Callable, Optional, Sequence

from content_watch.store import WatchStatusSummary
from content_watch.watch_profile import (
    DEFAULT_PROFILE,
    SCHEDULE_MAX,
    SCHEDULE_MIN,
    WatchProfile,
    WatchProfileError,
    replace_schedule,
)
from watch_tab_controller import WatchTabController
from watch_tab_exports import (
    _STATE_LABELS,
    _format_timestamp,
    _truncate,
    format_csv,
    import_rules_json,
    parse_csv,
    summarize_rule_feedback,
)
from watch_tab_history import show_rule_history_dialog

logger = logging.getLogger("linux_do_gui_watch_tab")

_WATCH_LOGGER_NAMES = (
    "content_watch",
    "ai_comment_core",
    "linux_do_gui",
    "__main__",
    "linux_do_gui_watch_tab",
)
_WATCH_LOG_POLL_MS = 500
CDKEY_WEB_ADMIN_PATH = "/cdkey"


def cdkey_web_admin_label() -> str:
    return "CDKey 监控"


def cdkey_web_admin_url(base_url: str) -> str:
    return f"{base_url.rstrip('/')}{CDKEY_WEB_ADMIN_PATH}"


class _WatchLogQueueHandler(logging.Handler):
    """Queue-based log sink for the watch tab."""

    def __init__(self, sink: "queue.Queue[str]") -> None:
        super().__init__(level=logging.INFO)
        self._sink = sink
        self.setFormatter(
            logging.Formatter(
                "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                datefmt="%H:%M:%S",
            )
        )

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = self.format(record)
        except Exception:  # noqa: BLE001
            self.handleError(record)
            return
        try:
            self._sink.put_nowait(message)
        except queue.Full:
            try:
                self._sink.get_nowait()
                self._sink.put_nowait(message)
            except Exception:  # noqa: BLE001
                pass


# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Pure helpers (Tk-free) — exercised directly by unit tests.
# Snapshot field labels — the placeholder texts P3-3 will replace.
_STATUS_LABELS: Sequence[tuple[str, str, str]] = (
    ("status_state", "状态", "未启动"),
    ("status_source", "当前源", "—"),
    ("status_hits", "命中数", "0"),
    ("status_pending", "待推送", "0"),
    ("status_last_run", "最近运行", "—"),
    ("status_last_error", "最近错误", "—"),
)

_RULE_STATS_LIMIT = 8


def init_watch_tab(
    s: Any,
    *,
    font_family: str,
    font_mono: str,
    controller_factory: Callable[[], WatchTabController],
    lifecycle: Optional["WatchTabLifecycle"] = None,
) -> None:
    """Build the watch tab onto ``s.notebook``.

    Args:
        s: the GUI bot instance (read for ``notebook``; mutated to
           attach ``_watch_tab`` state holding controller + Tk vars).
        font_family / font_mono: fonts inherited from
           ``linux_do_gui.py`` so the tab matches the rest of the UI.
        controller_factory: zero-arg callable returning a fresh
           :class:`WatchTabController`. Indirected so callers can
           defer ``WatchStore`` instantiation until first use.
        lifecycle: optional :class:`WatchTabLifecycle` providing
           start / stop / restart / is_running callbacks. When ``None``
           the buttons display a "未接入" placeholder dialog (P3-1
           fallback).
    """
    tab = tk.Frame(s.notebook, bg="#1a1a2e")
    s.notebook.add(tab, text="内容监控")
    s._watch_tab_frame = tab

    controller = controller_factory()

    state = _WatchTabViewState(controller=controller, lifecycle=lifecycle)
    s._watch_tab = state

    _build_status_panel(state, tab, font_family=font_family)
    _build_rule_stats_panel(state, tab, font_family=font_family)
    _build_lifecycle_row(state, tab, font_family=font_family)
    _build_schedule_row(state, tab, font_family=font_family)
    _build_debug_panel(state, tab, font_family=font_family)
    _build_log_panel(state, tab, font_family=font_family, font_mono=font_mono)
    _build_rule_editor(state, tab, font_family=font_family, font_mono=font_mono)

    state.attach_log_streaming(
        after=lambda ms, fn: tab.after(ms, fn),
        after_cancel=tab.after_cancel,
        interval_ms=_WATCH_LOG_POLL_MS,
    )

    def _detach_jobs(_event: Any = None) -> None:
        state.detach_status_polling()
        state.detach_log_streaming()

    # Initial population. We catch errors so the tab still renders even
    # if the DB / migrations are temporarily unavailable; the user sees
    # an empty list and an error toast rather than a half-broken window.
    try:
        state.refresh_rule_list()
    except Exception as exc:  # noqa: BLE001
        logger.exception("watch tab: initial reload failed")
        messagebox.showerror("内容监控", f"加载规则失败：{exc}")

    # Sync the lifecycle button enable/disable state once at the end so
    # the tab matches whatever the service is currently doing.
    state.refresh_lifecycle_buttons()

    # Status polling (P3-3): 3-second cadence using the tab's own
    # ``after`` so the job dies cleanly when the widget is destroyed.
    if lifecycle is not None and (
        lifecycle.snapshot is not None or lifecycle.summary_provider is not None
    ):
        state.attach_status_polling(
            after=lambda ms, fn: tab.after(ms, fn),
            after_cancel=tab.after_cancel,
            interval_ms=3000,
        )
    # Cancel the polls if the tab is destroyed (e.g. window close).
    tab.bind("<Destroy>", _detach_jobs, add="+")


# ---------------------------------------------------------------------------
# Internal view-state holder.
# ---------------------------------------------------------------------------


@dataclass
class WatchTabLifecycle:
    """Plug-in for the start / stop / restart buttons (P3-2).

    Decouples the tab from :class:`content_watch.service.WatchService`
    so tests can drive the tab with a stub. Each callback is expected
    to be **non-blocking** — long-running stop work should happen on
    the watch background thread, not the Tk main loop.

    ``snapshot`` is optional and used by P3-3 status polling: when
    present the tab pulls the live :class:`WatchSnapshot` shape
    (state / current_source / last_error / etc.) on every poll tick.
    """

    start: Callable[[], None]
    stop: Callable[[], None]
    restart: Callable[[], None]
    is_running: Callable[[], bool]
    snapshot: Optional[Callable[[], Any]] = None
    summary_provider: Optional[Callable[[], Optional[WatchStatusSummary]]] = None
    schedule_provider: Optional[Callable[[], WatchProfile]] = None
    save_schedule: Optional[Callable[[WatchProfile], WatchProfile]] = None
    is_available: Optional[Callable[[], bool]] = None
    open_cdkey_web_admin: Optional[Callable[[], None]] = None


@dataclass
class _WatchTabViewState:
    """Holds Tk vars + widget refs the callbacks need to mutate.

    Kept as a dataclass so debugging in a REPL prints the live values
    cleanly. Not part of the public surface — callers should reach
    through ``s._watch_tab`` only.
    """

    controller: WatchTabController
    lifecycle: Optional[WatchTabLifecycle] = None
    # Filled in during _build_* below.
    rule_tree: Optional[ttk.Treeview] = None
    rule_stats_tree: Optional[ttk.Treeview] = None
    feedback_var: Optional[tk.StringVar] = None
    comparison_var: Optional[tk.StringVar] = None
    name_var: Optional[tk.StringVar] = None
    enabled_var: Optional[tk.BooleanVar] = None
    source_var: Optional[tk.StringVar] = None
    include_var: Optional[tk.StringVar] = None
    exclude_var: Optional[tk.StringVar] = None
    regex_var: Optional[tk.StringVar] = None
    blacklist_var: Optional[tk.StringVar] = None
    threshold_var: Optional[tk.StringVar] = None
    weight_var: Optional[tk.StringVar] = None
    dirty_var: Optional[tk.StringVar] = None
    save_btn: Optional[tk.Button] = None
    delete_btn: Optional[tk.Button] = None
    start_btn: Optional[tk.Button] = None
    stop_btn: Optional[tk.Button] = None
    restart_btn: Optional[tk.Button] = None
    cdkey_web_admin_btn: Optional[tk.Button] = None
    debug_titles_var: Optional[tk.BooleanVar] = None
    log_widget: Optional[scrolledtext.ScrolledText] = None
    status_vars: dict[str, tk.StringVar] = field(default_factory=dict)
    schedule_scan_var: Optional[tk.StringVar] = None
    schedule_push_var: Optional[tk.StringVar] = None
    # Status polling state (P3-3).
    _poll_after_id: Optional[str] = None
    _poll_after: Optional[Callable[..., Any]] = None
    _poll_cancel: Optional[Callable[[str], None]] = None
    _poll_interval_ms: int = 3000
    # Log streaming state.
    _log_queue: "queue.Queue[str]" = field(
        default_factory=lambda: queue.Queue(maxsize=1000)
    )
    _log_after_id: Optional[str] = None
    _log_after: Optional[Callable[..., Any]] = None
    _log_cancel: Optional[Callable[[str], None]] = None
    _log_interval_ms: int = _WATCH_LOG_POLL_MS
    _log_handler: Optional[logging.Handler] = None
    _log_logger_names: tuple[str, ...] = field(default_factory=tuple)
    _log_logger_levels: dict[str, int] = field(default_factory=dict)
    # Suppresses the trace_add → controller.update_field round-trip
    # while we programmatically refresh the form on selection / save.
    _suppress_var_trace: bool = False

    # ----- rule list refresh -----------------------------------------

    def refresh_rule_list(self) -> None:
        rules = self.controller.reload()
        if self.rule_tree is not None:
            self.rule_tree.delete(*self.rule_tree.get_children())
            for rule in rules:
                self.rule_tree.insert(
                    "",
                    tk.END,
                    iid=rule.name,
                    values=(rule.name, "启用" if rule.enabled else "停用", rule.source_expr),
                )
            # Re-select the controller's current rule if any so the UI does
            # not drop selection after a save.
            selected = self.controller.selected_name
            if selected is not None and self.rule_tree.exists(selected):
                self.rule_tree.selection_set(selected)
                self.rule_tree.see(selected)
        self._refresh_form_from_controller()
        self.refresh_rule_stats()

    def refresh_rule_stats(self) -> None:
        try:
            summaries = self.controller.rule_summaries(limit=_RULE_STATS_LIMIT)
        except Exception:
            logger.exception("watch tab: rule stats reload failed")
            if self.feedback_var is not None:
                self.feedback_var.set("反馈：统计失败")
            if self.comparison_var is not None:
                self.comparison_var.set("最近对比：统计失败")
            return
        if self.comparison_var is not None:
            self.comparison_var.set(self.controller.latest_rule_version_comparison())
        if self.rule_stats_tree is None:
            if self.feedback_var is not None:
                self.feedback_var.set(summarize_rule_feedback(summaries))
            return
        self.rule_stats_tree.delete(*self.rule_stats_tree.get_children())
        for summary in summaries:
            self.rule_stats_tree.insert(
                "",
                tk.END,
                iid=summary.rule_name,
                values=(
                    summary.rule_name,
                    "启用" if summary.enabled else "停用",
                    summary.hits_total,
                    summary.pending_count,
                    summary.notified_count,
                    summary.skipped_count,
                    summary.source_expr,
                    _format_timestamp(summary.last_seen_at),
                ),
            )
        if self.feedback_var is not None:
            self.feedback_var.set(summarize_rule_feedback(summaries))

    # ----- form ↔ controller sync ------------------------------------

    def _refresh_form_from_controller(self) -> None:
        draft = self.controller.draft
        self._suppress_var_trace = True
        try:
            if self.name_var is not None:
                self.name_var.set(draft.name)
            if self.enabled_var is not None:
                self.enabled_var.set(bool(draft.enabled))
            if self.source_var is not None:
                self.source_var.set(draft.source_expr)
            if self.include_var is not None:
                self.include_var.set(draft.include_keywords)
            if self.exclude_var is not None:
                self.exclude_var.set(draft.exclude_keywords)
            if self.regex_var is not None:
                self.regex_var.set(draft.regex_patterns)
            if self.blacklist_var is not None:
                self.blacklist_var.set(draft.author_blacklist)
            if self.threshold_var is not None:
                self.threshold_var.set(draft.threshold)
            if self.weight_var is not None:
                self.weight_var.set(draft.weight)
        finally:
            self._suppress_var_trace = False
        self._update_dirty_indicator()

    def push_field_change(self, field_name: str, value: Any) -> None:
        if self._suppress_var_trace:
            return
        self.controller.update_field(field_name, value)
        self._update_dirty_indicator()

    def _update_dirty_indicator(self) -> None:
        if self.dirty_var is None:
            return
        self.dirty_var.set("● 未保存" if self.controller.is_dirty() else "")

    def sync_form_to_controller(self) -> None:
        """Force-sync the live form vars back into the controller draft.

        Normal editing relies on ``trace_add`` callbacks to keep the
        controller draft in sync with the Entry widgets.  That is fine
        for the steady state, but the save path should not depend on the
        timing of those callbacks: if the last keystroke / IME commit
        has not propagated yet, saving the stale draft can silently drop
        freshly typed fields such as ``include_keywords``.

        By re-reading the vars at save time we make the button robust to
        trace timing and keep the GUI as the single source of truth for
        the user's final visible input.
        """
        field_vars = (
            ("name", self.name_var),
            ("enabled", self.enabled_var),
            ("source_expr", self.source_var),
            ("include_keywords", self.include_var),
            ("exclude_keywords", self.exclude_var),
            ("regex_patterns", self.regex_var),
            ("author_blacklist", self.blacklist_var),
            ("threshold", self.threshold_var),
            ("weight", self.weight_var),
        )
        for field_name, var in field_vars:
            if var is None:
                continue
            try:
                value = var.get()
            except Exception:  # noqa: BLE001 — Tk vars can fail mid-teardown
                continue
            self.controller.update_field(field_name, value)
        self._update_dirty_indicator()

    # ----- log streaming ---------------------------------------------

    def attach_log_streaming(
        self,
        *,
        after: Callable[..., Any],
        after_cancel: Callable[[str], None],
        interval_ms: int = _WATCH_LOG_POLL_MS,
        logger_names: Sequence[str] = _WATCH_LOGGER_NAMES,
    ) -> None:
        """Attach the watch log bridge and start polling the queue."""
        self._log_after = after
        self._log_cancel = after_cancel
        self._log_interval_ms = max(200, int(interval_ms))
        if self._log_handler is None:
            self._log_handler = _WatchLogQueueHandler(self._log_queue)
            self._log_logger_names = tuple(logger_names)
            for name in self._log_logger_names:
                logger_obj = logging.getLogger(name)
                self._log_logger_levels[name] = logger_obj.level
                if logger_obj.getEffectiveLevel() > logging.INFO:
                    logger_obj.setLevel(logging.INFO)
                logger_obj.addHandler(self._log_handler)
        self._schedule_log_poll()

    def detach_log_streaming(self) -> None:
        """Stop log polling and remove the queue handler."""
        if self._log_after_id is not None and self._log_cancel is not None:
            try:
                self._log_cancel(self._log_after_id)
            except Exception:  # noqa: BLE001
                pass
        self._log_after_id = None
        if self._log_handler is not None:
            for name in self._log_logger_names:
                logger_obj = logging.getLogger(name)
                try:
                    logger_obj.removeHandler(self._log_handler)
                except Exception:  # noqa: BLE001
                    pass
                if name in self._log_logger_levels:
                    try:
                        logger_obj.setLevel(self._log_logger_levels[name])
                    except Exception:  # noqa: BLE001
                        pass
            self._log_logger_names = ()
            self._log_logger_levels.clear()
            try:
                self._log_handler.close()
            except Exception:  # noqa: BLE001
                pass
            self._log_handler = None

    def _schedule_log_poll(self) -> None:
        if self._log_after is None or self._log_handler is None:
            return
        try:
            self._log_after_id = self._log_after(
                self._log_interval_ms,
                self._on_log_tick,
            )
        except Exception:  # noqa: BLE001
            self._log_after_id = None

    def _on_log_tick(self) -> None:
        try:
            self._drain_log_queue()
        except Exception:  # noqa: BLE001
            logger.exception("watch tab: log poll render failed")
        self._schedule_log_poll()

    def _drain_log_queue(self) -> None:
        if self.log_widget is None:
            return
        pending: list[str] = []
        while True:
            try:
                pending.append(self._log_queue.get_nowait())
            except queue.Empty:
                break
        if not pending:
            return
        widget = self.log_widget
        widget.config(state=tk.NORMAL)
        try:
            for line in pending:
                widget.insert(tk.END, line if line.endswith("\n") else f"{line}\n")
            widget.see(tk.END)
        finally:
            widget.config(state=tk.DISABLED)

    # ----- lifecycle button sync -------------------------------------

    def refresh_lifecycle_buttons(self) -> None:
        """Toggle start / stop / restart enable state from the service.

        Called after init and from the snapshot poll (P3-3). Robust to
        ``lifecycle`` being ``None`` (P3-1 placeholder mode) — the
        buttons stay enabled but their callbacks display the "未接入"
        notice.
        """
        running = False
        if self.lifecycle is not None:
            try:
                running = bool(self.lifecycle.is_running())
            except Exception:  # noqa: BLE001
                running = False
        start_state = tk.DISABLED if running else tk.NORMAL
        stop_state = tk.NORMAL if running else tk.DISABLED
        restart_state = tk.NORMAL if running else tk.DISABLED
        if self.start_btn is not None:
            self.start_btn.config(state=start_state)
        if self.stop_btn is not None:
            self.stop_btn.config(state=stop_state)
        if self.restart_btn is not None:
            self.restart_btn.config(state=restart_state)
        if "status_state" in self.status_vars:
            self.status_vars["status_state"].set("运行中" if running else "未启动")

    # ----- status polling (P3-3) -------------------------------------

    def attach_status_polling(
        self,
        *,
        after: Callable[..., Any],
        after_cancel: Callable[[str], None],
        interval_ms: int = 3000,
    ) -> None:
        """Wire the 3-second snapshot poll into the Tk main loop.

        ``after`` / ``after_cancel`` are passed in (rather than reaching
        for ``self.tab.tk``) so unit tests can substitute a fake
        scheduler. Polling stops when :meth:`detach_status_polling` is
        called or when ``after`` raises (e.g. window destroyed).
        """
        self._poll_after = after
        self._poll_cancel = after_cancel
        self._poll_interval_ms = max(500, int(interval_ms))
        self._schedule_next_poll()

    def detach_status_polling(self) -> None:
        """Cancel the scheduled poll job. Safe to call multiple times."""
        if self._poll_after_id is not None and self._poll_cancel is not None:
            try:
                self._poll_cancel(self._poll_after_id)
            except Exception:  # noqa: BLE001
                pass
        self._poll_after_id = None

    def poll_status_now(self) -> None:
        """Run one render pass synchronously (for tests / forced refresh)."""
        self._render_status()
        self.refresh_lifecycle_buttons()

    def _schedule_next_poll(self) -> None:
        if self._poll_after is None:
            return
        try:
            self._poll_after_id = self._poll_after(
                self._poll_interval_ms, self._on_poll_tick
            )
        except Exception:  # noqa: BLE001
            self._poll_after_id = None

    def _on_poll_tick(self) -> None:
        # Render first; if it raises we still re-schedule so a transient
        # store error does not silently kill the polling loop.
        try:
            self._render_status()
            self.refresh_lifecycle_buttons()
        except Exception:  # noqa: BLE001
            logger.exception("watch tab: status poll render failed")
        self._schedule_next_poll()

    def _render_status(self) -> None:
        """Pull snapshot + store summary into the status labels."""
        if not self.status_vars:
            return

        # ----- service snapshot side ---------------------------------
        snap = None
        if self.lifecycle is not None and self.lifecycle.snapshot is not None:
            try:
                snap = self.lifecycle.snapshot()
            except Exception:  # noqa: BLE001
                snap = None

        running_text = "未启动"
        current_source = "—"
        last_error = "—"
        if snap is not None:
            running_text = _STATE_LABELS.get(getattr(snap, "state", ""), running_text)
            current_source = getattr(snap, "current_source", None) or "—"
            err = getattr(snap, "last_error", None)
            if err:
                last_error = _truncate(err, 60)

        if "status_state" in self.status_vars:
            self.status_vars["status_state"].set(running_text)
        if "status_source" in self.status_vars:
            self.status_vars["status_source"].set(current_source)
        if "status_last_error" in self.status_vars:
            self.status_vars["status_last_error"].set(last_error)

        # ----- store summary side ------------------------------------
        summary: Optional[WatchStatusSummary] = None
        if self.lifecycle is not None and self.lifecycle.summary_provider is not None:
            try:
                summary = self.lifecycle.summary_provider()
            except Exception:  # noqa: BLE001
                summary = None

        if summary is not None:
            if "status_hits" in self.status_vars:
                self.status_vars["status_hits"].set(str(summary.hits_total))
            if "status_pending" in self.status_vars:
                self.status_vars["status_pending"].set(str(summary.pending_count))
            if "status_last_run" in self.status_vars:
                self.status_vars["status_last_run"].set(
                    _format_timestamp(summary.last_run_at)
                )
            # Prefer per-run error from the store if the service did not
            # report one in-memory — restored across restarts.
            if (
                summary.last_run_error
                and "status_last_error" in self.status_vars
                and self.status_vars["status_last_error"].get() == "—"
            ):
                self.status_vars["status_last_error"].set(
                    _truncate(summary.last_run_error, 60)
                )

        self.refresh_rule_stats()


# ---------------------------------------------------------------------------
# Widget builders.
# ---------------------------------------------------------------------------


def _build_status_panel(
    state: _WatchTabViewState,
    parent: tk.Frame,
    *,
    font_family: str,
) -> None:
    box = tk.LabelFrame(
        parent,
        text=" 运行状态 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    box.pack(fill=tk.X, padx=15, pady=(8, 4))

    inner = tk.Frame(box, bg="#1a1a2e")
    inner.pack(fill=tk.X, padx=10, pady=6)

    state.status_vars = {}
    for col, (key, label, default) in enumerate(_STATUS_LABELS):
        cell = tk.Frame(inner, bg="#1a1a2e")
        cell.grid(row=0, column=col, padx=8, sticky=tk.W)
        tk.Label(
            cell,
            text=f"{label}:",
            bg="#1a1a2e",
            fg="#7aa2f7",
            font=(font_family, 9),
        ).pack(side=tk.LEFT)
        var = tk.StringVar(value=default)
        state.status_vars[key] = var
        tk.Label(
            cell,
            textvariable=var,
            bg="#1a1a2e",
            fg="#eaeaea",
            font=(font_family, 9, "bold"),
        ).pack(side=tk.LEFT, padx=(4, 0))


def _build_rule_stats_panel(
    state: _WatchTabViewState,
    parent: tk.Frame,
    *,
    font_family: str,
) -> None:
    box = tk.LabelFrame(
        parent,
        text=" 规则统计 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    box.pack(fill=tk.X, padx=15, pady=(0, 4))

    header = tk.Frame(box, bg="#1a1a2e")
    header.pack(fill=tk.X, padx=10, pady=(6, 2))
    tk.Label(
        header,
        text="按命中数 / 待推送数排序，优先暴露最吵的规则",
        bg="#1a1a2e",
        fg="#9fb3c8",
        font=(font_family, 9),
        anchor="w",
    ).pack(side=tk.LEFT)
    tk.Button(
        header,
        text="刷新统计",
        command=state.refresh_rule_stats,
        bg="#2c3e50",
        fg="#ffffff",
        activebackground="#34495e",
        activeforeground="#ffffff",
        relief=tk.FLAT,
        cursor="hand2",
        padx=10,
    ).pack(side=tk.RIGHT)
    tk.Button(
        header,
        text="导出报表",
        command=lambda: _on_export_report(state),
        bg="#2c3e50",
        fg="#ffffff",
        activebackground="#34495e",
        activeforeground="#ffffff",
        relief=tk.FLAT,
        cursor="hand2",
        padx=10,
    ).pack(side=tk.RIGHT, padx=(0, 6))

    columns = (
        "rule_name",
        "enabled",
        "hits_total",
        "pending_count",
        "notified_count",
        "skipped_count",
        "source_expr",
        "last_seen_at",
    )
    tree = ttk.Treeview(box, columns=columns, show="headings", height=_RULE_STATS_LIMIT)
    headings = {
        "rule_name": "规则",
        "enabled": "状态",
        "hits_total": "命中",
        "pending_count": "待推送",
        "notified_count": "已通知",
        "skipped_count": "已跳过",
        "source_expr": "来源",
        "last_seen_at": "最近命中",
    }
    widths = {
        "rule_name": 150,
        "enabled": 60,
        "hits_total": 60,
        "pending_count": 70,
        "notified_count": 70,
        "skipped_count": 70,
        "source_expr": 150,
        "last_seen_at": 120,
    }
    for col in columns:
        tree.heading(col, text=headings[col])
        tree.column(
            col,
            width=widths[col],
            anchor="w",
            stretch=col in {"rule_name", "source_expr"},
        )
    tree.pack(fill=tk.X, padx=10, pady=(4, 10))
    state.rule_stats_tree = tree

    state.feedback_var = tk.StringVar(value="反馈：暂无有效命中")
    tk.Label(
        box,
        textvariable=state.feedback_var,
        bg="#1a1a2e",
        fg="#ffb86c",
        font=(font_family, 9),
        anchor="w",
        justify=tk.LEFT,
        wraplength=860,
    ).pack(fill=tk.X, padx=10, pady=(0, 10))

    state.comparison_var = tk.StringVar(value="最近对比：请选择规则")
    tk.Label(
        box,
        textvariable=state.comparison_var,
        bg="#1a1a2e",
        fg="#9fb3c8",
        font=(font_family, 9),
        anchor="w",
        justify=tk.LEFT,
        wraplength=860,
    ).pack(fill=tk.X, padx=10, pady=(0, 10))


def _on_export_report(state: _WatchTabViewState) -> None:
    path = filedialog.asksaveasfilename(
        title="导出规则报表",
        defaultextension=".md",
        filetypes=[
            ("Markdown 文件", "*.md"),
            ("CSV 文件", "*.csv"),
            ("所有文件", "*.*"),
        ],
        initialfile="watch-rule-report.md",
    )
    if not path:
        return
    fmt = "csv" if path.lower().endswith(".csv") else "md"
    try:
        payload = state.controller.export_rule_report(format=fmt)
    except Exception as exc:  # noqa: BLE001
        logger.exception("watch tab: export report failed")
        messagebox.showerror("内容监控", f"导出报表失败：{exc}")
        return
    try:
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(payload)
    except Exception as exc:  # noqa: BLE001
        logger.exception("watch tab: write report failed")
        messagebox.showerror("内容监控", f"写入报表失败：{exc}")
        return
    messagebox.showinfo("内容监控", f"已导出报表：{path}")


def _build_lifecycle_row(
    state: _WatchTabViewState,
    parent: tk.Frame,
    *,
    font_family: str,
) -> None:
    """Start / stop / restart buttons.

    When ``state.lifecycle`` is set (P3-2 onwards), the buttons drive
    the :class:`content_watch.service.WatchService`. Without a
    lifecycle (legacy / partial init) they show a "未接入" dialog so
    the tab still renders cleanly.
    """
    bar = tk.Frame(parent, bg="#1a1a2e")
    bar.pack(fill=tk.X, padx=15, pady=4)

    def _placeholder(action: str) -> Callable[[], None]:
        def _impl() -> None:
            messagebox.showinfo(
                "内容监控",
                f"{action} 暂未接入（请确认 watch 服务是否初始化）",
            )

        return _impl

    def _wrap_lifecycle(action: str, callback: Callable[[], None]) -> Callable[[], None]:
        def _impl() -> None:
            try:
                callback()
            except Exception as exc:  # noqa: BLE001
                logger.exception("watch tab: %s callback raised", action)
                messagebox.showerror("内容监控", f"{action}失败：{exc}")
                return
            state.refresh_lifecycle_buttons()

        return _impl

    lifecycle_available = state.lifecycle is not None
    if lifecycle_available and state.lifecycle.is_available is not None:
        try:
            lifecycle_available = bool(state.lifecycle.is_available())
        except Exception:  # noqa: BLE001
            lifecycle_available = False

    if state.lifecycle is not None:
        start_cmd = _wrap_lifecycle("启动", state.lifecycle.start)
        stop_cmd = _wrap_lifecycle("停止", state.lifecycle.stop)
        restart_cmd = _wrap_lifecycle("重启", state.lifecycle.restart)
    else:
        start_cmd = _placeholder("启动")
        stop_cmd = _placeholder("停止")
        restart_cmd = _placeholder("重启")

    state.start_btn = tk.Button(
        bar,
        text="启动监控",
        command=start_cmd,
        width=10,
        bg="#0f3460",
        fg="white",
        font=(font_family, 10, "bold"),
    )
    state.start_btn.pack(side=tk.LEFT, padx=(0, 6))

    state.stop_btn = tk.Button(
        bar,
        text="停止",
        command=stop_cmd,
        width=8,
        bg="#e94560",
        fg="white",
    )
    state.stop_btn.pack(side=tk.LEFT, padx=(0, 6))

    state.restart_btn = tk.Button(
        bar,
        text="重启",
        command=restart_cmd,
        width=8,
        bg="#16213e",
        fg="white",
    )
    state.restart_btn.pack(side=tk.LEFT, padx=(0, 6))

    if state.lifecycle is not None and state.lifecycle.open_cdkey_web_admin is not None:
        state.cdkey_web_admin_btn = tk.Button(
            bar,
            text=cdkey_web_admin_label(),
            command=_wrap_lifecycle("打开 CDKey 监控", state.lifecycle.open_cdkey_web_admin),
            width=12,
            bg="#264653",
            fg="white",
        )
        state.cdkey_web_admin_btn.pack(side=tk.LEFT, padx=(0, 6))

    if state.lifecycle is None:
        tk.Label(
            bar,
            text="（启停未接入；P3-2 启停联动负责注入 lifecycle）",
            bg="#1a1a2e",
            fg="#888888",
            font=(font_family, 8),
        ).pack(side=tk.LEFT, padx=10)
    elif not lifecycle_available:
        tk.Label(
            bar,
            text="（watch 服务初始化失败；点击按钮可查看原因）",
            bg="#1a1a2e",
            fg="#888888",
            font=(font_family, 8),
        ).pack(side=tk.LEFT, padx=10)
    else:
        tk.Label(
            bar,
        text="（运行中修改规则 / 调度，需点‘重启’才能生效）",
        bg="#1a1a2e",
        fg="#888888",
        font=(font_family, 8),
    ).pack(side=tk.LEFT, padx=10)


def _build_log_panel(
    state: _WatchTabViewState,
    parent: tk.Frame,
    *,
    font_family: str,
    font_mono: str,
) -> None:
    box = tk.LabelFrame(
        parent,
        text=" 运行日志 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    box.pack(fill=tk.X, padx=15, pady=4)

    tk.Label(
        box,
        text="显示 watch 服务与依赖初始化日志",
        bg="#1a1a2e",
        fg="#888888",
        font=(font_family, 8),
    ).pack(anchor=tk.W, padx=10, pady=(6, 0))

    state.log_widget = scrolledtext.ScrolledText(
        box,
        height=8,
        bg="#16213e",
        fg="#eaeaea",
        font=(font_mono, 9),
        insertbackground="#eaeaea",
    )
    state.log_widget.pack(fill=tk.BOTH, expand=True, padx=10, pady=6)
    state.log_widget.config(state=tk.DISABLED)


def _build_debug_panel(
    state: _WatchTabViewState,
    parent: tk.Frame,
    *,
    font_family: str,
) -> None:
    box = tk.LabelFrame(
        parent,
        text=" 调试 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    box.pack(fill=tk.X, padx=15, pady=4)

    state.debug_titles_var = tk.BooleanVar(value=False)
    tk.Checkbutton(
        box,
        text="输出每轮扫描到的帖子标题列表",
        variable=state.debug_titles_var,
        bg="#1a1a2e",
        fg="#eaeaea",
        selectcolor="#0f3460",
        activebackground="#1a1a2e",
        font=(font_family, 9),
    ).pack(anchor=tk.W, padx=10, pady=6)

    tk.Label(
        box,
        text="仅影响 watch 扫描日志；开启后每个 source 会输出 fetched 标题列表。",
        bg="#1a1a2e",
        fg="#888888",
        font=(font_family, 8),
    ).pack(anchor=tk.W, padx=10, pady=(0, 6))


def _build_schedule_row(
    state: _WatchTabViewState,
    parent: tk.Frame,
    *,
    font_family: str,
) -> None:
    """Schedule (scan / push) inputs with explicit save (P3-4).

    Persistence is delegated to ``state.lifecycle.save_schedule`` —
    typically backed by :func:`content_watch.watch_profile.save_watch_profile`.
    The save is **not** automatic: the user must press "保存调度";
    runtime tasks pick up the new schedule on the next service
    ``restart``, matching Plans.md §3 ("不做保存后热更新").
    """
    bar = tk.LabelFrame(
        parent,
        text=" 调度配置 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    bar.pack(fill=tk.X, padx=15, pady=4)

    inner = tk.Frame(bar, bg="#1a1a2e")
    inner.pack(fill=tk.X, padx=10, pady=6)

    # Initial values come from the configured provider, falling back
    # to the package-default so a fresh install renders sane numbers.
    initial = DEFAULT_PROFILE
    if state.lifecycle is not None and state.lifecycle.schedule_provider is not None:
        try:
            loaded = state.lifecycle.schedule_provider()
            if isinstance(loaded, WatchProfile):
                initial = loaded
        except Exception:
            logger.exception("watch tab: schedule_provider failed; using defaults")

    tk.Label(
        inner,
        text="扫描间隔(分钟):",
        bg="#1a1a2e",
        fg="#eaeaea",
        font=(font_family, 9),
    ).pack(side=tk.LEFT)
    state.schedule_scan_var = tk.StringVar(
        value=str(initial.schedule.scan_interval_minutes)
    )
    tk.Entry(
        inner,
        textvariable=state.schedule_scan_var,
        width=6,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
    ).pack(side=tk.LEFT, padx=(4, 16))

    tk.Label(
        inner,
        text="批量推送间隔(分钟):",
        bg="#1a1a2e",
        fg="#eaeaea",
        font=(font_family, 9),
    ).pack(side=tk.LEFT)
    state.schedule_push_var = tk.StringVar(
        value=str(initial.schedule.batch_push_interval_minutes)
    )
    tk.Entry(
        inner,
        textvariable=state.schedule_push_var,
        width=6,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
    ).pack(side=tk.LEFT, padx=4)

    def _on_save_schedule() -> None:
        if state.lifecycle is None or state.lifecycle.save_schedule is None:
            messagebox.showinfo("内容监控", "调度保存未接入")
            return
        try:
            base = (
                state.lifecycle.schedule_provider()
                if state.lifecycle.schedule_provider is not None
                else DEFAULT_PROFILE
            )
            if not isinstance(base, WatchProfile):
                base = DEFAULT_PROFILE
            scan_raw = (
                state.schedule_scan_var.get()
                if state.schedule_scan_var is not None
                else ""
            )
            push_raw = (
                state.schedule_push_var.get()
                if state.schedule_push_var is not None
                else ""
            )
            updated = replace_schedule(
                base,
                scan_interval_minutes=int(scan_raw) if scan_raw.strip() else None,
                batch_push_interval_minutes=int(push_raw) if push_raw.strip() else None,
            )
        except WatchProfileError as exc:
            messagebox.showerror("内容监控", str(exc))
            return
        except (TypeError, ValueError):
            messagebox.showerror(
                "内容监控",
                f"间隔必须是 {SCHEDULE_MIN}..{SCHEDULE_MAX} 之间的整数",
            )
            return
        try:
            state.lifecycle.save_schedule(updated)
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: save_schedule failed")
            messagebox.showerror("内容监控", f"保存调度失败：{exc}")
            return
        running_hint = ""
        if state.lifecycle is not None:
            try:
                if state.lifecycle.is_running():
                    running_hint = "\n（运行中：请点‘重启’让新调度生效）"
            except Exception:
                pass
        messagebox.showinfo("内容监控", "调度已保存。" + running_hint)

    tk.Button(
        inner,
        text="保存调度",
        command=_on_save_schedule,
        bg="#0f3460",
        fg="white",
        font=(font_family, 9, "bold"),
    ).pack(side=tk.LEFT, padx=(12, 0))

    tk.Label(
        inner,
        text=f"取值范围 {SCHEDULE_MIN}..{SCHEDULE_MAX} 分钟；运行中需重启生效",
        bg="#1a1a2e",
        fg="#888888",
        font=(font_family, 8),
    ).pack(side=tk.LEFT, padx=10)


def _build_rule_editor(
    state: _WatchTabViewState,
    parent: tk.Frame,
    *,
    font_family: str,
    font_mono: str,
) -> None:
    main = tk.Frame(parent, bg="#1a1a2e")
    main.pack(fill=tk.BOTH, expand=True, padx=15, pady=8)

    # ----- left: rule list ---------------------------------------------
    left = tk.LabelFrame(
        main,
        text=" 规则列表 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))

    tree = ttk.Treeview(
        left,
        columns=("name", "enabled", "source"),
        show="headings",
        height=14,
    )
    tree.heading("name", text="名称")
    tree.heading("enabled", text="状态")
    tree.heading("source", text="源")
    tree.column("name", width=150, anchor=tk.W)
    tree.column("enabled", width=60, anchor=tk.CENTER)
    tree.column("source", width=140, anchor=tk.W)
    tree.pack(fill=tk.Y, padx=8, pady=6)
    state.rule_tree = tree

    def _on_select(event: Any = None) -> None:
        sel = tree.selection()
        if not sel:
            return
        try:
            state.controller.select(sel[0])
        except KeyError:
            return
        state._refresh_form_from_controller()
        state.refresh_rule_stats()

    tree.bind("<<TreeviewSelect>>", _on_select)

    btn_bar = tk.Frame(left, bg="#1a1a2e")
    btn_bar.pack(fill=tk.X, padx=8, pady=(0, 6))

    def _on_new() -> None:
        state.controller.begin_new()
        if state.rule_tree is not None:
            state.rule_tree.selection_remove(state.rule_tree.selection())
        state._refresh_form_from_controller()

    def _on_delete() -> None:
        if state.controller.selected_name is None:
            messagebox.showinfo("内容监控", "请先选择要删除的规则")
            return
        if not messagebox.askyesno(
            "内容监控",
            f"确认删除规则 '{state.controller.selected_name}' ？",
        ):
            return
        try:
            state.controller.delete_selected()
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: delete failed")
            messagebox.showerror("内容监控", f"删除失败：{exc}")
            return
        state.refresh_rule_list()

    def _on_export() -> None:
        try:
            payload = state.controller.export_rules_json()
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: export failed")
            messagebox.showerror("内容监控", f"导出失败：{exc}")
            return
        path = filedialog.asksaveasfilename(
            title="导出规则",
            defaultextension=".json",
            filetypes=[("JSON 文件", "*.json"), ("所有文件", "*.*")],
            initialfile="watch-rules.json",
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.write("\n")
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: export write failed")
            messagebox.showerror("内容监控", f"写入失败：{exc}")
            return
        messagebox.showinfo("内容监控", f"已导出到：{path}")

    def _on_import() -> None:
        path = filedialog.askopenfilename(
            title="导入规则",
            filetypes=[("JSON 文件", "*.json"), ("所有文件", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as fh:
                imported = import_rules_json(fh.read())
        except ValueError as exc:
            messagebox.showerror("内容监控", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: import read failed")
            messagebox.showerror("内容监控", f"读取失败：{exc}")
            return
        if not imported:
            messagebox.showinfo("内容监控", "导入文件里没有规则")
            return
        if not messagebox.askyesno(
            "内容监控",
            f"确认导入 {len(imported)} 条规则？同名规则会被覆盖。",
        ):
            return
        try:
            count = state.controller.import_rules(imported)
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: import failed")
            messagebox.showerror("内容监控", f"导入失败：{exc}")
            return
        state.refresh_rule_list()
        messagebox.showinfo("内容监控", f"已导入 {count} 条规则")

    def _on_suggest_exclude() -> None:
        try:
            suggestions = state.controller.suggest_exclude_keywords()
        except KeyError:
            messagebox.showinfo("内容监控", "请先选择一条规则")
            return
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: suggest exclude failed")
            messagebox.showerror("内容监控", f"建议排除词失败：{exc}")
            return
        if not suggestions:
            messagebox.showinfo("内容监控", "没有找到足够稳定的排除词候选")
            return
        suggestion_text = ", ".join(suggestions)
        if not messagebox.askyesno(
            "内容监控",
            f"建议排除词：{suggestion_text}\n\n是否填入当前规则？",
        ):
            return
        current = parse_csv(state.exclude_var.get() if state.exclude_var is not None else "")
        merged = tuple(dict.fromkeys((*current, *suggestions)))
        if state.exclude_var is not None:
            state.exclude_var.set(format_csv(merged))
        messagebox.showinfo("内容监控", f"已填入：{suggestion_text}")

    def _on_auto_clean() -> None:
        try:
            suggestions = state.controller.suggest_exclude_keywords()
        except KeyError:
            messagebox.showinfo("内容监控", "请先选择一条规则")
            return
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: auto clean preview failed")
            messagebox.showerror("内容监控", f"预览失败：{exc}")
            return
        if not suggestions:
            messagebox.showinfo("内容监控", "没有找到可自动清理的噪声词")
            return
        if not messagebox.askyesno(
            "内容监控",
            f"将自动补充并保存：{', '.join(suggestions)}\n\n是否继续？",
        ):
            return
        try:
            applied = state.controller.auto_clean_selected_rule()
        except ValueError as exc:
            messagebox.showerror("内容监控", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: auto clean failed")
            messagebox.showerror("内容监控", f"自动清理失败：{exc}")
            return
        state.refresh_rule_list()
        messagebox.showinfo(
            "内容监控",
            f"已自动清理并保存：{', '.join(applied)}",
        )

    def _on_history() -> None:
        show_rule_history_dialog(
            state,
            main,
            font_family=font_family,
            font_mono=font_mono,
        )

    tk.Button(
        btn_bar,
        text="新建",
        command=_on_new,
        bg="#0f3460",
        fg="white",
    ).pack(side=tk.LEFT, padx=(0, 4))
    state.delete_btn = tk.Button(
        btn_bar,
        text="删除",
        command=_on_delete,
        bg="#e94560",
        fg="white",
    )
    state.delete_btn.pack(side=tk.LEFT)
    tk.Button(
        btn_bar,
        text="导出JSON",
        command=_on_export,
        bg="#2c3e50",
        fg="white",
    ).pack(side=tk.LEFT, padx=(6, 4))
    tk.Button(
        btn_bar,
        text="导入JSON",
        command=_on_import,
        bg="#2c3e50",
        fg="white",
    ).pack(side=tk.LEFT)
    tk.Button(
        btn_bar,
        text="建议排除词",
        command=_on_suggest_exclude,
        bg="#2c3e50",
        fg="white",
    ).pack(side=tk.LEFT, padx=(6, 0))
    tk.Button(
        btn_bar,
        text="自动清理",
        command=_on_auto_clean,
        bg="#2c3e50",
        fg="white",
    ).pack(side=tk.LEFT, padx=(6, 0))
    tk.Button(
        btn_bar,
        text="版本历史",
        command=_on_history,
        bg="#2c3e50",
        fg="white",
    ).pack(side=tk.LEFT, padx=(6, 0))

    # ----- right: edit form --------------------------------------------
    right = tk.LabelFrame(
        main,
        text=" 规则编辑 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    body = tk.Frame(right, bg="#1a1a2e")
    body.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

    state.name_var = _row_entry(body, "规则名称:", row=0, font_family=font_family)
    state.enabled_var = _row_check(body, "启用", row=1, font_family=font_family)
    state.source_var = _row_entry(
        body,
        "源表达式:",
        row=2,
        font_family=font_family,
        hint="支持 latest / category:5 / tag:foo（逗号分隔多源）",
    )
    state.include_var = _row_entry(
        body,
        "包含关键词:",
        row=3,
        font_family=font_family,
        hint="逗号分隔，命中其一即匹配",
    )
    state.exclude_var = _row_entry(
        body,
        "排除关键词:",
        row=4,
        font_family=font_family,
        hint="逗号分隔，命中其一直接淘汰",
    )
    state.regex_var = _row_entry(
        body,
        "正则表达式:",
        row=5,
        font_family=font_family,
        hint="逗号分隔，每个表达式独立匹配",
    )
    state.blacklist_var = _row_entry(
        body,
        "作者黑名单:",
        row=6,
        font_family=font_family,
        hint="逗号分隔的用户名",
    )
    state.threshold_var = _row_entry(
        body,
        "阈值:",
        row=7,
        font_family=font_family,
        width=8,
    )
    state.weight_var = _row_entry(
        body,
        "权重:",
        row=8,
        font_family=font_family,
        width=8,
    )

    # Wire all vars → controller.update_field on every keystroke.
    _bind_var(state, "name", state.name_var)
    _bind_var(state, "enabled", state.enabled_var)
    _bind_var(state, "source_expr", state.source_var)
    _bind_var(state, "include_keywords", state.include_var)
    _bind_var(state, "exclude_keywords", state.exclude_var)
    _bind_var(state, "regex_patterns", state.regex_var)
    _bind_var(state, "author_blacklist", state.blacklist_var)
    _bind_var(state, "threshold", state.threshold_var)
    _bind_var(state, "weight", state.weight_var)

    footer = tk.Frame(right, bg="#1a1a2e")
    footer.pack(fill=tk.X, padx=10, pady=(0, 8))

    state.dirty_var = tk.StringVar(value="")
    tk.Label(
        footer,
        textvariable=state.dirty_var,
        bg="#1a1a2e",
        fg="#ffb86c",
        font=(font_family, 9, "bold"),
    ).pack(side=tk.LEFT)

    def _on_save() -> None:
        try:
            state.sync_form_to_controller()
            state.controller.save()
        except ValueError as exc:
            messagebox.showerror("内容监控", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: save failed")
            messagebox.showerror("内容监控", f"保存失败：{exc}")
            return
        state.refresh_rule_list()

    state.save_btn = tk.Button(
        footer,
        text="保存规则",
        command=_on_save,
        bg="#0f3460",
        fg="white",
        font=(font_family, 10, "bold"),
    )
    state.save_btn.pack(side=tk.RIGHT, padx=(0, 0))


def _row_entry(
    parent: tk.Frame,
    label: str,
    *,
    row: int,
    font_family: str,
    width: int = 38,
    hint: str = "",
) -> tk.StringVar:
    tk.Label(
        parent,
        text=label,
        bg="#1a1a2e",
        fg="#eaeaea",
        font=(font_family, 9),
    ).grid(row=row, column=0, sticky=tk.W, padx=(0, 8), pady=2)
    var = tk.StringVar(value="")
    tk.Entry(
        parent,
        textvariable=var,
        width=width,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
    ).grid(row=row, column=1, sticky=tk.W, pady=2)
    if hint:
        tk.Label(
            parent,
            text=hint,
            bg="#1a1a2e",
            fg="#7aa2f7",
            font=(font_family, 8),
        ).grid(row=row, column=2, sticky=tk.W, padx=(8, 0), pady=2)
    return var


def _row_check(
    parent: tk.Frame,
    label: str,
    *,
    row: int,
    font_family: str,
) -> tk.BooleanVar:
    var = tk.BooleanVar(value=True)
    tk.Checkbutton(
        parent,
        text=label,
        variable=var,
        bg="#1a1a2e",
        fg="#eaeaea",
        selectcolor="#0f3460",
        activebackground="#1a1a2e",
        font=(font_family, 9),
    ).grid(row=row, column=1, sticky=tk.W, pady=2)
    return var


def _bind_var(
    state: _WatchTabViewState,
    field_name: str,
    var: Optional[tk.Variable],
) -> None:
    if var is None:
        return

    def _on_write(*_args: Any) -> None:
        try:
            value = var.get()
        except Exception:  # noqa: BLE001 — Tk var read can fail mid-teardown
            return
        state.push_field_change(field_name, value)

    try:
        var.trace_add("write", _on_write)
    except Exception:  # noqa: BLE001 — older Tk may not have trace_add
        pass


