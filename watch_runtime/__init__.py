"""Shared watch runtime assembly.

Provides a GUI/Web-agnostic way to build the full watch orchestration
stack (store + collectors + scanner + pipeline + dedup + push +
semantic judge + service). Used by :mod:`linux_do_gui` and by the
:mod:`web_admin` backend so both share the same watch core without
duplicating initialization code.

The module is deliberately free of Tk / pystray imports and must be
safe to initialize in a pure-CLI or web-server process.

Public surface:

* :class:`WatchRuntimeConfig` — plain-data config that tells the
  factory where the DB lives, which profile file to use, and how to
  source settings.
* :class:`WatchRuntimeAssembly` — high-level bundle wrapping store,
  runtime components, and a :class:`WatchService`. Both GUI and
  Web Admin interact at this layer.
* :func:`build_watch_runtime` — low-level factory returning the
  runtime component dict consumed by :func:`run_scan_tick`.
* :func:`run_scan_tick` / :func:`run_push_tick` — the actual scan and
  push tick implementations, previously inlined in ``linux_do_gui``.
* :func:`normalize_watch_sources_raw` — small helper kept in one place
  so GUI and Web Admin produce identical source strings.
"""

from __future__ import annotations

from .assembly import (
    WatchRuntimeAssembly,
    WatchRuntimeConfig,
    WatchRuntimeError,
)
from .builder import (
    WatchRuntimeComponents,
    build_watch_runtime,
    normalize_watch_sources_raw,
)
from .sources_store import load_sources_config, save_sources_config
from .ticks import run_push_tick, run_scan_tick

__all__ = [
    "WatchRuntimeAssembly",
    "WatchRuntimeComponents",
    "WatchRuntimeConfig",
    "WatchRuntimeError",
    "build_watch_runtime",
    "load_sources_config",
    "normalize_watch_sources_raw",
    "run_push_tick",
    "run_scan_tick",
    "save_sources_config",
]
