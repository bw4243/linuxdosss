"""General AI reply tab builder, extracted from ``linux_do_gui.py``.

This module owns the Tk widget tree for the "通用AI回复" tab.
``init_lottery_ai_tab`` is a plain function that takes the GUI instance
plus the small set of module constants the body reads — explicit
dependencies, no module globals, no circular import.

Behavioural changes versus the inlined version: **none**. Reads of
``s.*`` and ``s.cfg[...]`` are preserved verbatim so the existing GUI
state contract still holds.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import scrolledtext
from typing import Any, Callable


def init_lottery_ai_tab(
    s: Any,
    *,
    font_family: str,
    font_mono: str,
    current_ai_reply_mode: Callable[[], str],
) -> None:
    """Build the general AI reply monitoring tab onto ``s.notebook``.

    Args:
        s: the GUI instance — needs ``notebook``, ``ai_cats``, ``cfg``,
            and the ``_setting`` / ``_choice_setting`` / ``_bool_setting``
            / ``_resolve_ai_*`` helpers used below.
        font_family: ``FONT_FAMILY`` from the GUI module.
        font_mono: ``FONT_MONO`` from the GUI module.
        current_ai_reply_mode: callable returning ``"off"|"dry_run"|"review"|"live"``.
    """
    ai_tab = tk.Frame(s.notebook, bg="#1a1a2e")
    s.notebook.add(ai_tab, text="通用AI回复")
    s._lottery_tab = ai_tab

    intro = tk.LabelFrame(
        ai_tab,
        text=" 通用 AI 回复说明 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    intro.pack(fill=tk.X, padx=15, pady=5)

    intro_text = (
        "用于普通帖子的一般性 AI 回复。\n"
        "会自动屏蔽抽奖/赠送/福利/活动类帖子；可选择预览、待审或直接发布。"
    )
    tk.Label(
        intro,
        text=intro_text,
        justify=tk.LEFT,
        anchor="w",
        bg="#1a1a2e",
        fg="#eaeaea",
        font=(font_family, 9),
    ).pack(fill=tk.X, padx=10, pady=8)

    mode_frame = tk.LabelFrame(
        ai_tab,
        text=" 运行模式 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    mode_frame.pack(fill=tk.X, padx=15, pady=5)

    mode_inner = tk.Frame(mode_frame, bg="#1a1a2e")
    mode_inner.pack(fill=tk.X, padx=10, pady=8)

    s.ai_run_mode_var = tk.StringVar(
        value=s._choice_setting(
            "lottery_ai",
            "run_mode",
            "endless",
            {"endless", "topics", "time"},
        )
    )
    tk.Radiobutton(
        mode_inner,
        text="新帖监控",
        variable=s.ai_run_mode_var,
        value="endless",
        bg="#1a1a2e",
        fg="#eaeaea",
        selectcolor="#16213e",
        activebackground="#1a1a2e",
        activeforeground="#00d9ff",
        font=(font_family, 9),
    ).pack(side=tk.LEFT, padx=10)
    tk.Radiobutton(
        mode_inner,
        text="帖子数量:",
        variable=s.ai_run_mode_var,
        value="topics",
        bg="#1a1a2e",
        fg="#eaeaea",
        selectcolor="#16213e",
        activebackground="#1a1a2e",
        activeforeground="#00d9ff",
        font=(font_family, 9),
    ).pack(side=tk.LEFT, padx=10)
    s.ai_topics_var = tk.StringVar(
        value=str(s._setting("lottery_ai", "topics", "20"))
    )
    tk.Entry(
        mode_inner,
        textvariable=s.ai_topics_var,
        width=8,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
    ).pack(side=tk.LEFT, padx=2)
    tk.Label(mode_inner, text="个", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT)
    tk.Radiobutton(
        mode_inner,
        text="时间限制:",
        variable=s.ai_run_mode_var,
        value="time",
        bg="#1a1a2e",
        fg="#eaeaea",
        selectcolor="#16213e",
        activebackground="#1a1a2e",
        activeforeground="#00d9ff",
        font=(font_family, 9),
    ).pack(side=tk.LEFT, padx=10)
    s.ai_time_var = tk.StringVar(
        value=str(s._setting("lottery_ai", "time_minutes", "30"))
    )
    tk.Entry(
        mode_inner,
        textvariable=s.ai_time_var,
        width=8,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
    ).pack(side=tk.LEFT, padx=2)
    tk.Label(mode_inner, text="分钟", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT)

    ctrl = tk.Frame(ai_tab, bg="#1a1a2e", pady=5)
    ctrl.pack(fill=tk.X, padx=15)
    tk.Label(ctrl, text="代理:", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT)
    s.ai_proxy_var = tk.StringVar(
        value=str(s._setting("lottery_ai", "proxy", s.cfg["proxy"]))
    )
    tk.Entry(
        ctrl,
        textvariable=s.ai_proxy_var,
        width=18,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
    ).pack(side=tk.LEFT, padx=5)

    s.ai_start_btn = tk.Button(
        ctrl,
        text="开始通用AI",
        command=s._start_lottery,
        width=12,
        bg="#0f3460",
        fg="white",
        font=(font_family, 10, "bold"),
    )
    s.ai_start_btn.pack(side=tk.LEFT, padx=10)
    s.ai_stop_btn = tk.Button(
        ctrl,
        text="停止",
        command=s._stop,
        width=8,
        bg="#e94560",
        fg="white",
        state=tk.DISABLED,
    )
    s.ai_stop_btn.pack(side=tk.LEFT)

    s.ai_countdown_var = tk.StringVar(value="")
    tk.Label(
        ctrl,
        textvariable=s.ai_countdown_var,
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    ).pack(side=tk.LEFT, padx=15)

    main = tk.Frame(ai_tab, bg="#1a1a2e")
    main.pack(fill=tk.BOTH, expand=True, padx=15, pady=10)

    left = tk.LabelFrame(
        main,
        text=" 通用回复板块 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))

    s.ai_cat_vars = {}
    for cat in s.ai_cats:
        var = tk.BooleanVar(value=cat.get("e", True))
        s.ai_cat_vars[cat["n"]] = var
        tk.Checkbutton(
            left,
            text=cat["n"],
            variable=var,
            bg="#1a1a2e",
            fg="#eaeaea",
            selectcolor="#0f3460",
            activebackground="#1a1a2e",
            command=lambda n=cat["n"], v=var: s._toggle_cat(n, v, target="ai"),
        ).pack(anchor=tk.W, pady=1)

    right = tk.Frame(main, bg="#1a1a2e")
    right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

    tk.Label(
        right,
        text="通用 AI 日志",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    ).pack(anchor=tk.W)
    s.ai_log = scrolledtext.ScrolledText(
        right,
        height=14,
        bg="#16213e",
        fg="#eaeaea",
        font=(font_mono, 9),
        insertbackground="#eaeaea",
    )
    s.ai_log.pack(fill=tk.BOTH, expand=True, pady=5)
    s.ai_log.config(state=tk.DISABLED)

    param = tk.Frame(right, bg="#1a1a2e")
    param.pack(fill=tk.X, pady=5)

    row1 = tk.Frame(param, bg="#1a1a2e")
    row1.pack(fill=tk.X, pady=2)
    s.enable_reply_var = tk.BooleanVar(value=False)
    s.reply_checkbox = tk.Checkbutton(
        row1,
        text="启用通用AI回复",
        variable=s.enable_reply_var,
        bg="#1a1a2e",
        fg="#eaeaea",
        selectcolor="#0f3460",
        activebackground="#1a1a2e",
        command=s._on_reply_toggle,
    )
    s.reply_checkbox.pack(side=tk.LEFT, padx=(0, 8))

    tk.Label(row1, text="模式:", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT)
    env_mode = current_ai_reply_mode()
    if env_mode not in {"dry_run", "review", "live"}:
        env_mode = "dry_run"
    s.ai_reply_mode_var = tk.StringVar(
        value=s._choice_setting(
            "lottery_ai",
            "reply_mode",
            env_mode,
            {"dry_run", "review", "live"},
        )
    )
    tk.Radiobutton(
        row1,
        text="预览(dry_run)",
        variable=s.ai_reply_mode_var,
        value="dry_run",
        bg="#1a1a2e",
        fg="#eaeaea",
        selectcolor="#16213e",
        activebackground="#1a1a2e",
    ).pack(side=tk.LEFT, padx=(5, 5))
    tk.Radiobutton(
        row1,
        text="待审(review)",
        variable=s.ai_reply_mode_var,
        value="review",
        bg="#1a1a2e",
        fg="#eaeaea",
        selectcolor="#16213e",
        activebackground="#1a1a2e",
    ).pack(side=tk.LEFT, padx=(0, 5))
    tk.Radiobutton(
        row1,
        text="发布(live，需 settings 开启)",
        variable=s.ai_reply_mode_var,
        value="live",
        bg="#1a1a2e",
        fg="#eaeaea",
        selectcolor="#16213e",
        activebackground="#1a1a2e",
    ).pack(side=tk.LEFT, padx=(0, 10))

    tk.Label(row1, text="关键词:", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT)
    s.ai_keywords_var = tk.StringVar(
        value=str(
            s._setting(
                "lottery_ai",
                "keywords",
                s._resolve_ai_keyword_default(),
            )
        )
    )
    tk.Entry(
        row1,
        textvariable=s.ai_keywords_var,
        width=34,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
    ).pack(side=tk.LEFT, padx=5)

    row_keywords = tk.Frame(param, bg="#1a1a2e")
    row_keywords.pack(fill=tk.X, pady=2)
    tk.Label(row_keywords, text="排除标题关键词:", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT)
    s.ai_exclude_keywords_var = tk.StringVar(
        value=str(
            s._setting(
                "lottery_ai",
                "exclude_keywords",
                s._resolve_ai_exclude_keyword_default(),
            )
        )
    )
    tk.Entry(
        row_keywords,
        textvariable=s.ai_exclude_keywords_var,
        width=32,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
    ).pack(side=tk.LEFT, padx=5)
    tk.Label(
        row_keywords,
        text="逗号分隔，命中后直接跳过",
        bg="#1a1a2e",
        fg="#7aa2f7",
    ).pack(side=tk.LEFT)

    row2 = tk.Frame(param, bg="#1a1a2e")
    row2.pack(fill=tk.X, pady=2)
    s.ai_enable_wait_var = tk.BooleanVar(
        value=s._bool_setting("lottery_ai", "enable_wait", True)
    )
    tk.Checkbutton(
        row2,
        text="启用等待",
        variable=s.ai_enable_wait_var,
        bg="#1a1a2e",
        fg="#eaeaea",
        selectcolor="#0f3460",
        activebackground="#1a1a2e",
    ).pack(side=tk.LEFT, padx=(0, 5))
    tk.Label(row2, text="等待:", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT)
    s.ai_wait_var = tk.StringVar(
        value=str(s._setting("lottery_ai", "wait_range", "3-8"))
    )
    tk.Entry(
        row2,
        textvariable=s.ai_wait_var,
        width=6,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
    ).pack(side=tk.LEFT)
    tk.Label(row2, text="秒", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT, padx=(0, 10))

    tk.Label(row2, text="AI上下文:", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT)
    s.ai_context_reply_target_var = tk.StringVar(
        value=str(
            s._setting(
                "lottery_ai",
                "context_replies",
                s._ai_default_int("ai_reply_context_replies", 2),
            )
        )
    )
    tk.Entry(
        row2,
        textvariable=s.ai_context_reply_target_var,
        width=4,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
    ).pack(side=tk.LEFT)
    tk.Label(row2, text="条", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT, padx=(0, 10))

    tk.Label(row2, text="最小回复:", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT)
    s.ai_min_replies_var = tk.StringVar(
        value=str(
            s._setting(
                "lottery_ai",
                "min_existing_replies",
                s._ai_default_int("ai_reply_min_existing_replies", 5),
            )
        )
    )
    tk.Entry(
        row2,
        textvariable=s.ai_min_replies_var,
        width=4,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
    ).pack(side=tk.LEFT)
    tk.Label(row2, text="条", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT, padx=(0, 10))

    tk.Label(row2, text="最近:", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT)
    s.ai_recent_days_var = tk.StringVar(
        value=str(
            s._setting(
                "lottery_ai",
                "recent_days",
                s.cfg.get("ai_recent_days", 2),
            )
        )
    )
    tk.Entry(
        row2,
        textvariable=s.ai_recent_days_var,
        width=6,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
    ).pack(side=tk.LEFT)
    tk.Label(
        row2,
        text="天（0=不限，小数支持小时级，例如 0.5=12小时）",
        bg="#1a1a2e",
        fg="#eaeaea",
    ).pack(side=tk.LEFT, padx=(0, 10))

    row3 = tk.Frame(param, bg="#1a1a2e")
    row3.pack(fill=tk.X, pady=2)
    s.ai_interval_var = tk.StringVar(value="0")
    tk.Label(row3, text="回复节奏:", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT)
    tk.Label(
        row3,
        text="跟随等待",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 9, "bold"),
    ).pack(side=tk.LEFT, padx=(0, 10))

    tk.Label(row3, text="单轮上限:", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT)
    s.ai_max_per_run_var = tk.StringVar(
        value=str(
            s._setting(
                "lottery_ai",
                "max_per_run",
                s._ai_default_int("ai_reply_max_per_run", 5),
            )
        )
    )
    tk.Entry(
        row3,
        textvariable=s.ai_max_per_run_var,
        width=5,
        bg="#16213e",
        fg="#eaeaea",
        insertbackground="#eaeaea",
    ).pack(side=tk.LEFT)
    tk.Label(row3, text="条", bg="#1a1a2e", fg="#eaeaea").pack(side=tk.LEFT, padx=(0, 10))

    tk.Label(
        row3,
        text="(速度由等待 + 单轮上限共同控制)",
        bg="#1a1a2e",
        fg="#888888",
        font=(font_family, 8),
    ).pack(side=tk.LEFT)

    stats_frame = tk.LabelFrame(
        right,
        text=" 本次统计 ",
        bg="#1a1a2e",
        fg="#00d9ff",
        font=(font_family, 10, "bold"),
    )
    stats_frame.pack(fill=tk.X, pady=5)

    stats_inner = tk.Frame(stats_frame, bg="#1a1a2e")
    stats_inner.pack(fill=tk.X, padx=10, pady=5)

    s.ai_stats_topic = tk.StringVar(value="帖子: 0")
    s.ai_stats_floors = tk.StringVar(value="爬楼: 0")
    s.ai_stats_total = tk.StringVar(value="已读: 0")
    s.ai_stats_like = tk.StringVar(value="点赞: 0")
    s.ai_stats_reply = tk.StringVar(value="回复: 0")

    for var, fg, bold in (
        (s.ai_stats_topic, "#eaeaea", False),
        (s.ai_stats_floors, "#eaeaea", False),
        (s.ai_stats_total, "#00ff88", True),
        (s.ai_stats_like, "#eaeaea", False),
        (s.ai_stats_reply, "#eaeaea", False),
    ):
        tk.Label(
            stats_inner,
            textvariable=var,
            bg="#1a1a2e",
            fg=fg,
            font=(font_family, 10, "bold" if bold else "normal"),
        ).pack(side=tk.LEFT, padx=10)
