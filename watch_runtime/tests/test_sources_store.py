"""Tests for ``watch_runtime.sources_store`` and persistence wiring."""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from watch_runtime.assembly import (  # noqa: E402
    WatchRuntimeAssembly,
    WatchRuntimeConfig,
)
from watch_runtime.sources_store import (  # noqa: E402
    WatchSourceConfig,
    build_interval_map,
    load_sources_config,
    load_sources_profile,
    parse_sources_payload,
    profile_from_raw,
    save_sources_config,
    save_sources_profile,
)


class TestSourcesStore(unittest.TestCase):
    def test_load_returns_none_when_path_is_none(self) -> None:
        self.assertIsNone(load_sources_config(None))

    def test_load_returns_none_when_file_missing(self) -> None:
        with TemporaryDirectory() as tmp:
            self.assertIsNone(load_sources_config(Path(tmp) / "nope.json"))

    def test_load_returns_none_when_json_invalid(self) -> None:
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "sources.json"
            p.write_text("{not valid json", encoding="utf-8")
            self.assertIsNone(load_sources_config(p))

    def test_load_returns_none_when_raw_missing(self) -> None:
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "sources.json"
            p.write_text(json.dumps({"foo": "bar"}), encoding="utf-8")
            self.assertIsNone(load_sources_config(p))

    def test_load_returns_none_when_raw_not_string(self) -> None:
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "sources.json"
            p.write_text(json.dumps({"raw": 42}), encoding="utf-8")
            self.assertIsNone(load_sources_config(p))

    def test_save_then_load_roundtrip(self) -> None:
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "sub" / "sources.json"
            save_sources_config(p, "tag:lottery,category:42")
            self.assertEqual(load_sources_config(p), "tag:lottery,category:42")

    def test_save_writes_atomically_replacing_existing(self) -> None:
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "sources.json"
            save_sources_config(p, "first")
            save_sources_config(p, "second")
            self.assertEqual(load_sources_config(p), "second")
            self.assertFalse((p.with_suffix(p.suffix + ".tmp")).exists())

    def test_profile_from_raw_splits_legacy_expression(self) -> None:
        profile = profile_from_raw("latest, tag:deals")
        self.assertEqual(profile.schema_version, 2)
        self.assertEqual([entry.raw for entry in profile.sources], ["latest", "tag:deals"])
        self.assertEqual(profile.enabled_raw(), "latest,tag:deals")

    def test_parse_v2_sources_and_interval_map(self) -> None:
        profile = parse_sources_payload(
            {
                "schema_version": 2,
                "sources": [
                    {"raw": "latest", "enabled": True, "interval_minutes": 5},
                    {"raw": "tag:deals", "enabled": False, "interval_minutes": 30},
                ],
            }
        )

        self.assertEqual(profile.enabled_raw(), "latest")
        self.assertEqual(build_interval_map(profile.sources), {"latest": 5})

    def test_save_and_load_profile_preserves_disabled_interval(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sources.json"
            profile = parse_sources_payload(
                {
                    "sources": [
                        WatchSourceConfig("latest", interval_minutes=5).to_payload(),
                        WatchSourceConfig("tag:deals", enabled=False, interval_minutes=30).to_payload(),
                    ]
                }
            )

            save_sources_profile(path, profile)
            loaded = load_sources_profile(path)

            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(loaded.sources[0].interval_minutes, 5)
            self.assertFalse(loaded.sources[1].enabled)
            self.assertEqual(loaded.sources[1].interval_minutes, 30)

    def test_invalid_payload_returns_none(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sources.json"
            path.write_text("{bad json", encoding="utf-8")

            self.assertIsNone(load_sources_profile(path))
            self.assertIsNone(load_sources_config(path))


class TestAssemblyPersistsSources(unittest.TestCase):
    """Construction reads sources.json; update_sources writes it."""

    def test_init_uses_persisted_value_over_env_override(self) -> None:
        with TemporaryDirectory() as tmp:
            sources_path = Path(tmp) / "sources.json"
            save_sources_config(sources_path, "persisted-source")
            config = WatchRuntimeConfig(
                db_path="/tmp/test.db",
                watch_profile_path=Path(tmp) / "profile.json",
                watch_sources_path=sources_path,
                sources_raw_override="env-source",  # should be overridden
            )
            assembly = WatchRuntimeAssembly(config)
            self.assertEqual(
                assembly.config.sources_raw_override, "persisted-source"
            )

    def test_init_falls_back_to_env_when_file_missing(self) -> None:
        with TemporaryDirectory() as tmp:
            sources_path = Path(tmp) / "missing.json"
            config = WatchRuntimeConfig(
                db_path="/tmp/test.db",
                watch_profile_path=Path(tmp) / "profile.json",
                watch_sources_path=sources_path,
                sources_raw_override="env-source",
            )
            assembly = WatchRuntimeAssembly(config)
            self.assertEqual(assembly.config.sources_raw_override, "env-source")

    def test_init_falls_back_to_env_when_file_corrupt(self) -> None:
        with TemporaryDirectory() as tmp:
            sources_path = Path(tmp) / "sources.json"
            sources_path.write_text("garbage", encoding="utf-8")
            config = WatchRuntimeConfig(
                db_path="/tmp/test.db",
                watch_profile_path=Path(tmp) / "profile.json",
                watch_sources_path=sources_path,
                sources_raw_override="env-source",
            )
            assembly = WatchRuntimeAssembly(config)
            self.assertEqual(assembly.config.sources_raw_override, "env-source")

    def test_update_sources_persists_across_assembly_reload(self) -> None:
        with TemporaryDirectory() as tmp:
            sources_path = Path(tmp) / "sources.json"
            config = WatchRuntimeConfig(
                db_path="/tmp/test.db",
                watch_profile_path=Path(tmp) / "profile.json",
                watch_sources_path=sources_path,
                sources_raw_override="initial",
            )
            assembly = WatchRuntimeAssembly(config)
            assembly.update_sources("after-put")

            # Simulate process restart: build a fresh assembly from a
            # config that points at the same file but has a different
            # env override. The persisted value must win.
            config2 = WatchRuntimeConfig(
                db_path="/tmp/test.db",
                watch_profile_path=Path(tmp) / "profile.json",
                watch_sources_path=sources_path,
                sources_raw_override="stale-env",
            )
            assembly2 = WatchRuntimeAssembly(config2)
            self.assertEqual(
                assembly2.config.sources_raw_override, "after-put"
            )

    def test_update_sources_profile_persists_v2_and_clears_runtime(self) -> None:
        with TemporaryDirectory() as tmp:
            sources_path = Path(tmp) / "sources.json"
            config = WatchRuntimeConfig(
                db_path="/tmp/test.db",
                watch_profile_path=Path(tmp) / "profile.json",
                watch_sources_path=sources_path,
                sources_raw_override="initial",
            )
            assembly = WatchRuntimeAssembly(config)
            assembly._runtime = {"fake": True}
            assembly._service = MagicMock()
            profile = parse_sources_payload(
                {
                    "sources": [
                        {"raw": "latest", "enabled": True, "interval_minutes": 5},
                        {"raw": "tag:deals", "enabled": False, "interval_minutes": 30},
                    ]
                }
            )

            assembly.update_sources_profile(profile)

            self.assertEqual(assembly.config.sources_raw_override, "latest")
            self.assertIsNone(assembly._runtime)
            self.assertIsNone(assembly._service)
            payload = json.loads(sources_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["schema_version"], 2)
            self.assertFalse(payload["sources"][1]["enabled"])

    def test_update_sources_without_path_does_not_write_file(self) -> None:
        with TemporaryDirectory() as tmp:
            config = WatchRuntimeConfig(
                db_path="/tmp/test.db",
                watch_profile_path=Path(tmp) / "profile.json",
                watch_sources_path=None,
                sources_raw_override="initial",
            )
            assembly = WatchRuntimeAssembly(config)
            assembly.update_sources("memory-only")
            self.assertEqual(
                assembly.config.sources_raw_override, "memory-only"
            )
            self.assertEqual(list(Path(tmp).glob("*.json")), [])


if __name__ == "__main__":
    unittest.main()
