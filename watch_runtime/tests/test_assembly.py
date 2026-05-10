"""Tests for ``watch_runtime.assembly`` and ``normalize_watch_sources_raw``."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from watch_runtime.assembly import (  # noqa: E402
    WatchRuntimeAssembly,
    WatchRuntimeConfig,
    WatchRuntimeError,
)
from watch_runtime.builder import normalize_watch_sources_raw  # noqa: E402


class TestWatchRuntimeConfigValidation(unittest.TestCase):
    """WatchRuntimeConfig validation via WatchRuntimeAssembly.__init__."""

    def test_missing_db_path_raises(self) -> None:
        config = WatchRuntimeConfig(db_path="", watch_profile_path=Path("/tmp/p.json"))
        with self.assertRaises(WatchRuntimeError):
            WatchRuntimeAssembly(config)

    def test_none_db_path_raises(self) -> None:
        config = WatchRuntimeConfig(db_path=None, watch_profile_path=Path("/tmp/p.json"))  # type: ignore[arg-type]
        with self.assertRaises(WatchRuntimeError):
            WatchRuntimeAssembly(config)

    def test_missing_watch_profile_path_raises(self) -> None:
        config = WatchRuntimeConfig(db_path="/tmp/test.db", watch_profile_path=None)  # type: ignore[arg-type]
        with self.assertRaises(WatchRuntimeError):
            WatchRuntimeAssembly(config)


class TestWatchRuntimeAssemblyConstruction(unittest.TestCase):
    """Construction and lazy initialization semantics."""

    def _make_assembly(self) -> WatchRuntimeAssembly:
        config = WatchRuntimeConfig(
            db_path="/tmp/test.db",
            watch_profile_path=Path("/tmp/profile.json"),
        )
        return WatchRuntimeAssembly(config)

    def test_construction_does_not_create_store(self) -> None:
        assembly = self._make_assembly()
        self.assertIsNone(assembly._store)

    def test_construction_does_not_create_runtime(self) -> None:
        assembly = self._make_assembly()
        self.assertIsNone(assembly._runtime)

    def test_construction_does_not_create_service(self) -> None:
        assembly = self._make_assembly()
        self.assertIsNone(assembly._service)

    def test_config_accessible(self) -> None:
        assembly = self._make_assembly()
        self.assertEqual(assembly.config.db_path, "/tmp/test.db")


class TestNormalizeWatchSourcesRaw(unittest.TestCase):
    """normalize_watch_sources_raw helper."""

    def test_none_returns_latest(self) -> None:
        self.assertEqual(normalize_watch_sources_raw(None), "latest")

    def test_blank_returns_latest(self) -> None:
        self.assertEqual(normalize_watch_sources_raw(""), "latest")

    def test_whitespace_only_returns_latest(self) -> None:
        self.assertEqual(normalize_watch_sources_raw("   "), "latest")

    def test_valid_string_preserved(self) -> None:
        self.assertEqual(normalize_watch_sources_raw("42,100"), "42,100")

    def test_valid_string_stripped(self) -> None:
        self.assertEqual(normalize_watch_sources_raw("  42  "), "42")


class TestAssemblyClose(unittest.TestCase):
    """Assembly.close() lifecycle."""

    def _make_assembly(self) -> WatchRuntimeAssembly:
        config = WatchRuntimeConfig(
            db_path="/tmp/test.db",
            watch_profile_path=Path("/tmp/profile.json"),
        )
        return WatchRuntimeAssembly(config)

    def test_close_on_fresh_assembly_is_noop(self) -> None:
        assembly = self._make_assembly()
        # Should not raise
        assembly.close()

    def test_close_stops_service_and_closes_store(self) -> None:
        assembly = self._make_assembly()
        mock_service = MagicMock()
        mock_store = MagicMock()
        assembly._service = mock_service
        assembly._store = mock_store
        assembly._runtime = {"fake": True}

        assembly.close()

        mock_service.stop.assert_called_once()
        mock_store.close.assert_called_once()
        self.assertIsNone(assembly._service)
        self.assertIsNone(assembly._store)
        self.assertIsNone(assembly._runtime)

    def test_close_tolerates_service_stop_failure(self) -> None:
        assembly = self._make_assembly()
        mock_service = MagicMock()
        mock_service.stop.side_effect = RuntimeError("stop failed")
        mock_store = MagicMock()
        assembly._service = mock_service
        assembly._store = mock_store

        # Should not raise
        assembly.close()
        mock_store.close.assert_called_once()


class TestUpdateSources(unittest.TestCase):
    def test_update_sources_changes_config_and_clears_runtime(self):
        config = WatchRuntimeConfig(
            db_path="/tmp/test.db",
            watch_profile_path=Path("/tmp/profile.json"),
            sources_raw_override="latest",
        )
        assembly = WatchRuntimeAssembly(config)
        # Simulate a cached runtime
        assembly._runtime = {"fake": True}
        assembly._service = MagicMock()

        assembly.update_sources("tag:lottery,category:deals")

        self.assertEqual(assembly._config.sources_raw_override, "tag:lottery,category:deals")
        self.assertIsNone(assembly._runtime)
        self.assertIsNone(assembly._service)


if __name__ == "__main__":
    unittest.main()
