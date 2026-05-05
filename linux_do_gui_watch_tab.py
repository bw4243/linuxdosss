"""Watch tab UI builder + form controller (P3-1).

Builds the "内容监控" tab onto ``s.notebook`` with:

- A **status panel** (placeholder labels at this phase; populated by the
  3000ms snapshot poll added in P3-3).
- A **lifecycle control row** (start / stop / restart buttons; the
  callbacks are wired into the watch service in P3-2).
- A **rule list + editor** with **explicit save** semantics — the form
  is dirty-tracked but never auto-persisted; the user must press
  "保存" for the change to land in :class:`content_watch.store.WatchStore`.
- A **schedule config row** (P3-4 fills the actual polling cadence; the
  inputs are part of the layout placeholder so the tab reads complete
  even while later phases are catching up).

The Tk-free helpers (:func:`parse_csv`, :class:`WatchRuleFormDraft`,
:class:`WatchTabController`) carry the validation + CRUD plumbing so
unit tests can drive the controller without spinning up a display.
"""

from __future__ import annotations

import logging
import tkinter as tk
from dataclasses import dataclass, field, fields, replace
from tkinter import messagebox, ttk
from typing import Any, Callable, Iterable, List, Optional, Sequence

from content_watch.models import WatchRule
from content_watch.store import WatchStatusSummary, WatchStore
from content_watch.watch_profile import (
    DEFAULT_PROFILE,
    SCHEDULE_MAX,
    SCHEDULE_MIN,
    WatchProfile,
    WatchProfileError,
    replace_schedule,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Display helpers (P3-3 status panel).
# ---------------------------------------------------------------------------


_STATE_LABELS = {
    "stopped": "未启动",
    "starting": "启动中",
    "running": "运行中",
    "stopping": "停止中",
}


def _format_timestamp(value: Any) -> str:
    """Render a UTC :class:`datetime` to local-naive ``HH:MM:SS`` for the panel.

    Falls back to ``"—"`` for ``None`` and to ``str(value)`` for non-datetime
    inputs so a misbehaving telemetry source does not crash the poll.
    """
    if value is None:
        return "—"
    try:
        # Mimic the GUI's other timestamp displays (lottery tab) which
        # show local wall-clock; the timezone-naive ``astimezone()``
        # without args converts UTC → local.
        return value.astimezone().strftime("%Y-%m-%d %H:%M:%S")
    except Exception:  # noqa: BLE001
        return str(value)


def _truncate(text: str, limit: int) -> str:
    if not text:
        return "—"
    text = str(text).replace("\n", " ").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Pure helpers (Tk-free) — exercised directly by unit tests.
# ---------------------------------------------------------------------------


def parse_csv(value: str) -> tuple[str, ...]:
    """Split a comma-separated GUI string into a normalised tuple.

    Empty fragments (``"a,,b"``) and surrounding whitespace are dropped
    so the rule engine sees a clean ``tuple[str, ...]``. Returns an
    empty tuple for ``None`` or empty input.
    """
    if not value:
        return ()
    parts = [chunk.strip() for chunk in str(value).split(",")]
    return tuple(part for part in parts if part)


def format_csv(values: Iterable[str]) -> str:
    """Render a tuple back to a single GUI-friendly comma-joined string."""
    return ", ".join(str(v) for v in values if v)


@dataclass
class WatchRuleFormDraft:
    """In-progress edit state for a single rule.

    Mirrors :class:`WatchRule` fields one-to-one but stores list-valued
    fields as raw comma-separated strings so the user can edit them
    inline. :meth:`to_rule` validates and converts; :meth:`from_rule`
    is the inverse used to populate the form on selection.
    """

    name: str = ""
    enabled: bool = True
    source_expr: str = "latest"
    include_keywords: str = ""
    exclude_keywords: str = ""
    regex_patterns: str = ""
    author_blacklist: str = ""
    threshold: str = "1.0"
    weight: str = "1.0"

    @classmethod
    def from_rule(cls, rule: WatchRule) -> "WatchRuleFormDraft":
        return cls(
            name=rule.name,
            enabled=rule.enabled,
            source_expr=rule.source_expr,
            include_keywords=format_csv(rule.include_keywords),
            exclude_keywords=format_csv(rule.exclude_keywords),
            regex_patterns=format_csv(rule.regex_patterns),
            author_blacklist=format_csv(rule.author_blacklist),
            threshold=str(rule.threshold),
            weight=str(rule.weight),
        )

    def to_rule(self) -> WatchRule:
        """Validate the draft and produce a :class:`WatchRule`.

        Raises :class:`ValueError` with a user-readable Chinese message
        on any validation failure. The caller (the GUI save handler)
        surfaces these via ``messagebox.showerror``.
        """
        name = (self.name or "").strip()
        if not name:
            raise ValueError("规则名称不能为空")
        source = (self.source_expr or "").strip()
        if not source:
            raise ValueError("源表达式不能为空")
        threshold = _parse_non_negative_float(self.threshold, "阈值")
        weight = _parse_non_negative_float(self.weight, "权重")
        return WatchRule(
            name=name,
            enabled=bool(self.enabled),
            source_expr=source,
            include_keywords=parse_csv(self.include_keywords),
            exclude_keywords=parse_csv(self.exclude_keywords),
            regex_patterns=parse_csv(self.regex_patterns),
            author_blacklist=parse_csv(self.author_blacklist),
            threshold=threshold,
            weight=weight,
        )

    def update(self, field_name: str, value: Any) -> "WatchRuleFormDraft":
        """Return a copy with one field overridden.

        ``replace`` keeps the dataclass immutable-ish at the call site
        which makes dirty-tracking a one-line equality compare in
        :class:`WatchTabController`.
        """
        if field_name not in {f.name for f in fields(self)}:
            raise KeyError(f"WatchRuleFormDraft has no field {field_name!r}")
        return replace(self, **{field_name: value})


def _parse_non_negative_float(raw: str, label: str) -> float:
    text = (str(raw) if raw is not None else "").strip()
    if not text:
        raise ValueError(f"{label}必须填写")
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"{label}必须是数字") from exc
    if value < 0:
        raise ValueError(f"{label}不能为负数")
    return value


class WatchTabController:
    """Headless rule-editor state machine for the watch tab.

    The Tk widgets in :func:`init_watch_tab` push variable changes into
    this controller via :meth:`update_field`; the controller owns the
    dirty flag, the currently-loaded rule list and the
    :class:`WatchStore` round-trips. Tests instantiate the controller
    directly with a fake/in-memory store.
    """

    EMPTY_DRAFT = WatchRuleFormDraft()

    def __init__(self, store_provider: Callable[[], WatchStore]) -> None:
        self._store_provider = store_provider
        self._rules: List[WatchRule] = []
        self._selected_name: Optional[str] = None
        self._draft = WatchRuleFormDraft()
        self._baseline = WatchRuleFormDraft()

    # ----- read-only views --------------------------------------------

    @property
    def rules(self) -> tuple[WatchRule, ...]:
        return tuple(self._rules)

    @property
    def selected_name(self) -> Optional[str]:
        return self._selected_name

    @property
    def draft(self) -> WatchRuleFormDraft:
        return self._draft

    def is_dirty(self) -> bool:
        return self._draft != self._baseline

    # ----- rule list mutation -----------------------------------------

    def reload(self) -> tuple[WatchRule, ...]:
        """Refresh the in-memory rule list from the store.

        Preserves the current selection if the rule still exists;
        otherwise falls back to "no selection" and clears the form.
        """
        store = self._store_provider()
        self._rules = list(store.list_rules())
        if self._selected_name is not None:
            existing = self._find_rule(self._selected_name)
            if existing is None:
                self._selected_name = None
                self._set_draft(WatchRuleFormDraft())
        return tuple(self._rules)

    def select(self, name: str) -> WatchRuleFormDraft:
        """Load an existing rule into the form.

        Replaces the current draft + baseline so :meth:`is_dirty`
        reads false until the user edits a field.
        """
        rule = self._find_rule(name)
        if rule is None:
            raise KeyError(f"unknown rule: {name!r}")
        self._selected_name = name
        self._set_draft(WatchRuleFormDraft.from_rule(rule))
        return self._draft

    def begin_new(self) -> WatchRuleFormDraft:
        """Switch the form into "new rule" mode with empty defaults."""
        self._selected_name = None
        self._set_draft(WatchRuleFormDraft())
        return self._draft

    def update_field(self, field_name: str, value: Any) -> None:
        self._draft = self._draft.update(field_name, value)

    # ----- store round-trips ------------------------------------------

    def save(self) -> WatchRule:
        """Validate the draft and upsert it into the store.

        The rule list is reloaded so the GUI sees the new ordering and
        the baseline is rebuilt from the persisted shape (which may
        differ in whitespace / parsed weights from what the user typed).
        """
        rule = self._draft.to_rule()
        store = self._store_provider()
        store.upsert_rule(rule)
        self._selected_name = rule.name
        self.reload()
        canonical = self._find_rule(rule.name) or rule
        self._set_draft(WatchRuleFormDraft.from_rule(canonical))
        return canonical

    def delete_selected(self) -> bool:
        """Delete the currently-selected rule, if any.

        Returns ``True`` on a successful delete. The form clears so the
        user is not left staring at a phantom row.
        """
        if self._selected_name is None:
            return False
        store = self._store_provider()
        deleted = store.delete_rule(self._selected_name)
        self._selected_name = None
        self._set_draft(WatchRuleFormDraft())
        self.reload()
        return deleted

    # ----- internals ---------------------------------------------------

    def _find_rule(self, name: str) -> Optional[WatchRule]:
        for rule in self._rules:
            if rule.name == name:
                return rule
        return None

    def _set_draft(self, draft: WatchRuleFormDraft) -> None:
        self._draft = draft
        self._baseline = draft


# ---------------------------------------------------------------------------
# Tk widget tree.
# ---------------------------------------------------------------------------


# Snapshot field labels — the placeholder texts P3-3 will replace.
_STATUS_LABELS: Sequence[tuple[str, str, str]] = (
    ("status_state", "状态", "未启动"),
    ("status_source", "当前源", "—"),
    ("status_hits", "命中数", "0"),
    ("status_pending", "待推送", "0"),
    ("status_last_run", "最近运行", "—"),
    ("status_last_error", "最近错误", "—"),
)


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
    _build_lifecycle_row(state, tab, font_family=font_family)
    _build_schedule_row(state, tab, font_family=font_family)
    _build_rule_editor(state, tab, font_family=font_family, font_mono=font_mono)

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
        # Cancel the poll if the tab is destroyed (e.g. window close).
        tab.bind("<Destroy>", lambda _event: state.detach_status_polling(), add="+")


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
    status_vars: dict[str, tk.StringVar] = field(default_factory=dict)
    schedule_scan_var: Optional[tk.StringVar] = None
    schedule_push_var: Optional[tk.StringVar] = None
    # Status polling state (P3-3).
    _poll_after_id: Optional[str] = None
    _poll_after: Optional[Callable[..., Any]] = None
    _poll_cancel: Optional[Callable[[str], None]] = None
    _poll_interval_ms: int = 3000
    # Suppresses the trace_add → controller.update_field round-trip
    # while we programmatically refresh the form on selection / save.
    _suppress_var_trace: bool = False

    # ----- rule list refresh -----------------------------------------

    def refresh_rule_list(self) -> None:
        rules = self.controller.reload()
        if self.rule_tree is None:
            return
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

        if summary is None:
            return

        if "status_hits" in self.status_vars:
            self.status_vars["status_hits"].set(str(summary.hits_total))
        if "status_pending" in self.status_vars:
            self.status_vars["status_pending"].set(str(summary.pending_count))
        if "status_last_run" in self.status_vars:
            self.status_vars["status_last_run"].set(_format_timestamp(summary.last_run_at))
        # Prefer per-run error from the store if the service did not
        # report one in-memory — restored across restarts.
        if (
            summary.last_run_error
            and "status_last_error" in self.status_vars
            and self.status_vars["status_last_error"].get() == "—"
        ):
            self.status_vars["status_last_error"].set(_truncate(summary.last_run_error, 60))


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

    if state.lifecycle is None:
        tk.Label(
            bar,
            text="（启停未接入；P3-2 启停联动负责注入 lifecycle）",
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


__all__ = [
    "WatchRuleFormDraft",
    "WatchTabController",
    "format_csv",
    "init_watch_tab",
    "parse_csv",
]
