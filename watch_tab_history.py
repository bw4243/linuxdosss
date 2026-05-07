"""Rule history / rollback dialog for the watch tab."""

from __future__ import annotations

import logging
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Any, Optional

from content_watch.store import WatchRuleVersion
from watch_tab_exports import (
    _RULE_VERSION_EVENT_LABELS,
    _format_timestamp,
    _truncate,
    format_csv,
    render_rule_version_details,
    summarize_rule_version_comparison,
)

logger = logging.getLogger("linux_do_gui_watch_tab")


def _write_export_file(path: str, payload: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(payload)
        fh.write("\n")


def show_rule_history_dialog(
    state: Any,
    main: tk.Misc,
    *,
    font_family: str,
    font_mono: str,
) -> None:
    current_rule = state.controller.current_rule()
    if current_rule is None:
        messagebox.showinfo("内容监控", "请先选择一条规则")
        return
    try:
        versions = list(state.controller.rule_versions(current_rule.name, limit=30))
        version_summaries = {
            str(summary.id): summary
            for summary in state.controller.rule_version_summaries(
                current_rule.name,
                limit=30,
            )
        }
    except Exception as exc:  # noqa: BLE001
        logger.exception("watch tab: load history failed")
        messagebox.showerror("内容监控", f"加载版本历史失败：{exc}")
        return
    if not versions:
        messagebox.showinfo("内容监控", "当前规则还没有历史版本")
        return

    dialog = tk.Toplevel(main.winfo_toplevel())
    dialog.title(f"规则版本历史 - {current_rule.name}")
    dialog.configure(bg="#1a1a2e")
    dialog.geometry("980x520")
    dialog.transient(main.winfo_toplevel())
    dialog.grab_set()

    header = tk.Label(
        dialog,
        text=f"规则：{current_rule.name}（最近 {len(versions)} 条快照）",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
        anchor="w",
    )
    header.pack(fill=tk.X, padx=12, pady=(12, 6))

    content = tk.Frame(dialog, bg="#1a1a2e")
    content.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 10))

    version_tree = ttk.Treeview(
        content,
        columns=("id", "event", "created_at", "source", "threshold", "keywords"),
        show="headings",
        height=12,
    )
    version_tree.heading("id", text="版本ID")
    version_tree.heading("event", text="事件")
    version_tree.heading("created_at", text="时间")
    version_tree.heading("source", text="来源")
    version_tree.heading("threshold", text="阈值")
    version_tree.heading("keywords", text="包含词")
    version_tree.column("id", width=70, anchor=tk.CENTER)
    version_tree.column("event", width=80, anchor=tk.CENTER)
    version_tree.column("created_at", width=150, anchor=tk.W)
    version_tree.column("source", width=150, anchor=tk.W)
    version_tree.column("threshold", width=70, anchor=tk.CENTER)
    version_tree.column("keywords", width=220, anchor=tk.W)
    version_tree.pack(side=tk.LEFT, fill=tk.Y)

    details = scrolledtext.ScrolledText(
        content,
        width=60,
        height=18,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
        relief=tk.FLAT,
        font=(font_mono, 9),
        wrap=tk.WORD,
    )
    details.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10, 0))

    versions_by_id = {str(version.id): version for version in versions}

    def _set_details(text: str) -> None:
        details.config(state=tk.NORMAL)
        try:
            details.delete("1.0", tk.END)
            details.insert("1.0", text)
        finally:
            details.config(state=tk.DISABLED)

    for version in versions:
        version_tree.insert(
            "",
            tk.END,
            iid=str(version.id),
            values=(
                version.id,
                _RULE_VERSION_EVENT_LABELS.get(version.event, version.event),
                _format_timestamp(version.created_at),
                version.rule.source_expr,
                f"{version.rule.threshold:g}",
                _truncate(format_csv(version.rule.include_keywords), 28),
            ),
        )

    def _selected_version() -> Optional[WatchRuleVersion]:
        selection = version_tree.selection()
        if not selection:
            return None
        return versions_by_id.get(selection[0])

    def _refresh_details(_event: Any = None) -> None:
        latest_current = state.controller.current_rule() or current_rule
        latest_summary = state.controller.rule_summary(current_rule.name)
        version = _selected_version()
        if version is None:
            _set_details("请选择左侧一个版本查看详情。")
            return
        version_summary = version_summaries.get(str(version.id))
        comparison = summarize_rule_version_comparison(
            version_summary,
            latest_summary,
        )
        _set_details(
            "\n\n".join(
                [
                    render_rule_version_details(version, current_rule=latest_current),
                    comparison,
                ]
            )
        )

    def _on_rollback_version() -> None:
        version = _selected_version()
        if version is None:
            messagebox.showinfo("内容监控", "请先选择要回滚的版本", parent=dialog)
            return
        dirty_hint = ""
        if state.controller.is_dirty():
            dirty_hint = "\n\n当前表单有未保存修改，回滚后会被覆盖。"
        if not messagebox.askyesno(
            "内容监控",
            (
                f"确认将规则 '{version.rule_name}' 回滚到版本 #{version.id} "
                f"（{_RULE_VERSION_EVENT_LABELS.get(version.event, version.event)}）？"
                f"{dirty_hint}"
            ),
            parent=dialog,
        ):
            return
        try:
            state.controller.rollback_rule_version(version.id)
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: rollback version failed")
            messagebox.showerror("内容监控", f"回滚失败：{exc}", parent=dialog)
            return
        state.refresh_rule_list()
        messagebox.showinfo(
            "内容监控",
            f"已回滚到版本 #{version.id}",
            parent=dialog,
        )
        dialog.destroy()

    def _export_text(*, kind: str, title: str, default_file: str, payload_factory) -> None:
        path = filedialog.asksaveasfilename(
            title=title,
            defaultextension=".md",
            filetypes=[
                ("Markdown 文件", "*.md"),
                ("CSV 文件", "*.csv"),
                ("所有文件", "*.*"),
            ],
            initialfile=default_file,
            parent=dialog,
        )
        if not path:
            return
        fmt = "csv" if path.lower().endswith(".csv") else "md"
        try:
            payload = payload_factory(fmt)
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: export %s failed", kind)
            messagebox.showerror("内容监控", f"导出{kind}失败：{exc}", parent=dialog)
            return
        try:
            _write_export_file(path, payload)
        except Exception as exc:  # noqa: BLE001
            logger.exception("watch tab: export %s write failed", kind)
            messagebox.showerror("内容监控", f"写入失败：{exc}", parent=dialog)
            return
        messagebox.showinfo("内容监控", f"已导出到：{path}", parent=dialog)

    def _on_export_history() -> None:
        _export_text(
            kind="历史",
            title="导出规则历史",
            default_file=f"watch-rule-history-{current_rule.name}.md",
            payload_factory=lambda fmt: state.controller.export_rule_history(
                current_rule.name,
                format=fmt,
            ),
        )

    def _on_export_comparison() -> None:
        version = _selected_version()
        if version is None:
            messagebox.showinfo("内容监控", "请先选择要导出的版本", parent=dialog)
            return
        _export_text(
            kind="对比",
            title="导出回滚前后对比",
            default_file=f"watch-rule-compare-{current_rule.name}-{version.id}.md",
            payload_factory=lambda fmt: state.controller.export_rule_version_comparison(
                version.id,
                rule_name=current_rule.name,
                format=fmt,
            ),
        )

    version_tree.bind("<<TreeviewSelect>>", _refresh_details)
    if versions:
        version_tree.selection_set(str(versions[0].id))
    _refresh_details()

    footer = tk.Frame(dialog, bg="#1a1a2e")
    footer.pack(fill=tk.X, padx=12, pady=(0, 12))
    tk.Button(
        footer,
        text="导出历史",
        command=_on_export_history,
        bg="#2c3e50",
        fg="white",
    ).pack(side=tk.RIGHT, padx=(6, 0))
    tk.Button(
        footer,
        text="导出对比",
        command=_on_export_comparison,
        bg="#2c3e50",
        fg="white",
    ).pack(side=tk.RIGHT, padx=(6, 0))
    tk.Button(
        footer,
        text="回滚到所选版本",
        command=_on_rollback_version,
        bg="#e67e22",
        fg="white",
    ).pack(side=tk.RIGHT)
    tk.Button(
        footer,
        text="关闭",
        command=dialog.destroy,
        bg="#2c3e50",
        fg="white",
    ).pack(side=tk.RIGHT, padx=(0, 6))
