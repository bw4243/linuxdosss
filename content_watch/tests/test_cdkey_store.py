from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from content_watch.models import WatchRun  # noqa: E402
from content_watch.store import WatchStore, WatchStoreError  # noqa: E402


def _utc(hour: int = 10, *, day: int = 8) -> datetime:
    return datetime(2026, 6, day, hour, 0, tzinfo=timezone.utc)


class _CDKeyStoreCase(unittest.TestCase):
    def setUp(self) -> None:
        fd, self.db_path = tempfile.mkstemp(suffix="_cdkey.db")
        os.close(fd)
        migrations_dir = os.path.join(_REPO_ROOT, "ai_comment_core", "migrations")
        self.store = WatchStore(self.db_path, migrations_dir=migrations_dir)

    def tearDown(self) -> None:
        self.store.close()
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)


class TestCDKeySettings(_CDKeyStoreCase):
    def test_defaults_load_when_no_settings_saved(self) -> None:
        settings = self.store.get_cdkey_settings()
        self.assertFalse(settings["enabled"])
        self.assertEqual(settings["sources"], "latest")
        self.assertEqual(settings["scan_interval_minutes"], 2)
        self.assertEqual(settings["mode"], "push_only")
        self.assertEqual(settings["claim_delay_seconds_min"], 3)
        self.assertEqual(settings["claim_delay_seconds_max"], 9)
        self.assertEqual(settings["daily_claim_limit"], 5)
        self.assertEqual(settings["claim_failure_cooldown_minutes"], 60)
        self.assertEqual(settings["dedup_cooldown_hours"], 24)
        self.assertFalse(settings["risk_acknowledged"])

    def test_save_and_reload_settings(self) -> None:
        self.store.save_cdkey_settings(
            {
                "enabled": True,
                "sources": "latest,tag:deals",
                "scan_interval_minutes": 1,
                "mode": "auto_claim",
                "claim_delay_seconds_min": 3,
                "claim_delay_seconds_max": 9,
                "daily_claim_limit": 5,
                "claim_failure_cooldown_minutes": 60,
                "dedup_cooldown_hours": 12,
                "risk_acknowledged": True,
            }
        )

        settings = self.store.get_cdkey_settings()

        self.assertTrue(settings["enabled"])
        self.assertEqual(settings["sources"], "latest,tag:deals")
        self.assertEqual(settings["scan_interval_minutes"], 1)
        self.assertEqual(settings["mode"], "auto_claim")
        self.assertEqual(settings["claim_delay_seconds_max"], 9)
        self.assertEqual(settings["dedup_cooldown_hours"], 12)
        self.assertTrue(settings["risk_acknowledged"])

    def test_save_settings_rejects_invalid_mode_and_negative_numbers(self) -> None:
        invalid_payloads = [
            {"mode": "claim_first"},
            {"scan_interval_minutes": 0},
            {"scan_interval_minutes": -1},
            {"claim_delay_seconds_min": -1},
            {"claim_delay_seconds_max": -1},
            {"daily_claim_limit": -1},
            {"claim_failure_cooldown_minutes": -1},
            {"dedup_cooldown_hours": -1},
        ]

        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                with self.assertRaises(WatchStoreError):
                    self.store.save_cdkey_settings(payload)


class TestCDKeyDetections(_CDKeyStoreCase):
    def test_upsert_detection_inserts_then_updates_last_seen(self) -> None:
        first_id, inserted = self.store.upsert_cdkey_detection(
            receive_uuid="5efbf0cf-8db9-4e1a-9a93-454d05c33a0e",
            receive_url="https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e",
            topic_id=2331323,
            topic_url="https://linux.do/t/topic/2331323",
            topic_title="分享 CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(10),
        )
        second_id, second_inserted = self.store.upsert_cdkey_detection(
            receive_uuid="5efbf0cf-8db9-4e1a-9a93-454d05c33a0e",
            receive_url="https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e",
            topic_id=2331323,
            topic_url="https://linux.do/t/topic/2331323",
            topic_title="分享 CDKey 更新",
            source_key="latest",
            found_in="reply",
            seen_at=_utc(11),
        )

        self.assertEqual(first_id, second_id)
        self.assertTrue(inserted)
        self.assertFalse(second_inserted)
        row = self.store.list_cdkey_detections(limit=1)[0]
        self.assertEqual(row["topic_title"], "分享 CDKey 更新")
        self.assertEqual(row["found_in"], "reply")
        self.assertEqual(row["first_seen_at"], _utc(10).isoformat())
        self.assertEqual(row["last_seen_at"], _utc(11).isoformat())
        self.assertEqual(row["push_status"], "pending")
        self.assertEqual(row["claim_status"], "not_attempted")

    def test_cdkey_filter_by_push_status_claim_status_source_and_query(self) -> None:
        first_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="11111111-1111-1111-1111-111111111111",
            receive_url="https://cdk.linux.do/receive/11111111-1111-1111-1111-111111111111",
            topic_id=1,
            topic_url="https://linux.do/t/topic/1",
            topic_title="普通 CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(10),
        )
        second_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="22222222-2222-2222-2222-222222222222",
            receive_url="https://cdk.linux.do/receive/22222222-2222-2222-2222-222222222222",
            topic_id=2,
            topic_url="https://linux.do/t/topic/2",
            topic_title="失败 CDKey ABC",
            source_key="latest",
            found_in="body",
            seen_at=_utc(11),
        )
        third_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="33333333-3333-3333-3333-333333333333",
            receive_url="https://cdk.linux.do/receive/33333333-3333-3333-3333-333333333333",
            topic_id=3,
            topic_url="https://linux.do/t/topic/3",
            topic_title="其他来源 CDKey",
            source_key="hot",
            found_in="body",
            seen_at=_utc(12),
        )
        self.store.mark_cdkey_push_failed(second_id, error="push boom")
        self.store.mark_cdkey_claim_status(
            second_id,
            status="claim_failed",
            attempted_at=_utc(12),
            result_summary="claim boom",
        )
        self.store.mark_cdkey_pushed(first_id, pushed_at=_utc(13))
        self.store.mark_cdkey_pushed(third_id, pushed_at=_utc(13))

        rows = self.store.list_cdkey_detections(
            limit=20,
            push_status="push_failed",
            claim_status="claim_failed",
            source_key="latest",
            query="ABC",
        )

        self.assertEqual([row["id"] for row in rows], [second_id])

    def test_cdkey_filter_query_matches_receive_uuid_and_url(self) -> None:
        self.store.upsert_cdkey_detection(
            receive_uuid="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
            receive_url="https://cdk.linux.do/receive/aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
            topic_id=1,
            topic_url="https://linux.do/t/topic/1",
            topic_title="普通 CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(10),
        )
        second_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
            receive_url="https://cdk.linux.do/receive/bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
            topic_id=2,
            topic_url="https://linux.do/t/topic/2",
            topic_title="另一个 CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(11),
        )

        by_uuid = self.store.list_cdkey_detections(limit=20, query="bbbbbbbb")
        by_url = self.store.list_cdkey_detections(limit=20, query="/receive/bbbbbbbb")

        self.assertEqual([row["id"] for row in by_uuid], [second_id])
        self.assertEqual([row["id"] for row in by_url], [second_id])

    def test_cdkey_detection_status_summary_counts_operator_counters(self) -> None:
        first_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="11111111-aaaa-aaaa-aaaa-111111111111",
            receive_url="https://cdk.linux.do/receive/11111111-aaaa-aaaa-aaaa-111111111111",
            topic_id=1,
            topic_url="https://linux.do/t/topic/1",
            topic_title="推送失败 CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(10),
        )
        second_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="22222222-aaaa-aaaa-aaaa-222222222222",
            receive_url="https://cdk.linux.do/receive/22222222-aaaa-aaaa-aaaa-222222222222",
            topic_id=2,
            topic_url="https://linux.do/t/topic/2",
            topic_title="领取失败 CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(11),
        )
        third_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="33333333-aaaa-aaaa-aaaa-333333333333",
            receive_url="https://cdk.linux.do/receive/33333333-aaaa-aaaa-aaaa-333333333333",
            topic_id=3,
            topic_url="https://linux.do/t/topic/3",
            topic_title="风控 CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(12),
        )
        self.store.mark_cdkey_push_failed(first_id, error="push boom")
        self.store.mark_cdkey_claim_status(
            second_id,
            status="claim_failed",
            attempted_at=_utc(13),
            result_summary="claim boom",
        )
        self.store.mark_cdkey_claim_status(
            third_id,
            status="blocked_by_risk_control",
            attempted_at=_utc(14),
            result_summary="risk stop",
        )

        summary = self.store.cdkey_detection_status_summary()

        self.assertEqual(summary["detections_total"], 3)
        self.assertEqual(summary["push_failed"], 1)
        self.assertEqual(summary["claim_failed"], 1)
        self.assertEqual(summary["risk_blocked"], 1)

    def test_mark_push_and_claim_status(self) -> None:
        detection_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="11111111-2222-3333-4444-555555555555",
            receive_url="https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
            topic_id=1,
            topic_url="https://linux.do/t/1",
            topic_title="CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(),
        )

        self.store.mark_cdkey_pushed(detection_id, pushed_at=_utc(11))
        self.store.mark_cdkey_claim_status(
            detection_id,
            status="claimed",
            attempted_at=_utc(12),
            result_summary="ok",
        )

        row = self.store.list_cdkey_detections(limit=1)[0]
        self.assertEqual(row["push_status"], "pushed")
        self.assertEqual(row["pushed_at"], _utc(11).isoformat())
        self.assertEqual(row["claim_status"], "claimed")
        self.assertEqual(row["claim_attempted_at"], _utc(12).isoformat())
        self.assertEqual(row["claim_result_summary"], "ok")

    def test_mark_claim_status_rejects_unknown_status(self) -> None:
        detection_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="22222222-2222-3333-4444-555555555555",
            receive_url="https://cdk.linux.do/receive/22222222-2222-3333-4444-555555555555",
            topic_id=2,
            topic_url="https://linux.do/t/2",
            topic_title="CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(),
        )

        with self.assertRaises(WatchStoreError):
            self.store.mark_cdkey_claim_status(
                detection_id,
                status="unknown",
                attempted_at=_utc(12),
            )

    def test_count_cdkey_claimed_today(self) -> None:
        first_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="33333333-2222-3333-4444-555555555555",
            receive_url="https://cdk.linux.do/receive/33333333-2222-3333-4444-555555555555",
            topic_id=3,
            topic_url="https://linux.do/t/3",
            topic_title="CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(9),
        )
        second_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="44444444-2222-3333-4444-555555555555",
            receive_url="https://cdk.linux.do/receive/44444444-2222-3333-4444-555555555555",
            topic_id=4,
            topic_url="https://linux.do/t/4",
            topic_title="CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(9),
        )
        self.store.mark_cdkey_claim_status(
            first_id,
            status="claimed",
            attempted_at=_utc(23, day=7),
            result_summary="yesterday",
        )
        self.store.mark_cdkey_claim_status(
            second_id,
            status="claimed",
            attempted_at=_utc(12),
            result_summary="today",
        )

        self.assertEqual(self.store.count_cdkey_claimed_today(now=_utc(13)), 1)

    def test_get_cdkey_detection(self) -> None:
        detection_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="55555555-2222-3333-4444-555555555555",
            receive_url="https://cdk.linux.do/receive/55555555-2222-3333-4444-555555555555",
            topic_id=5,
            topic_url="https://linux.do/t/5",
            topic_title="CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(10),
        )

        row = self.store.get_cdkey_detection(detection_id)

        self.assertIsNotNone(row)
        self.assertEqual(row["id"], detection_id)
        self.assertEqual(row["receive_uuid"], "55555555-2222-3333-4444-555555555555")
        self.assertIsNone(self.store.get_cdkey_detection(9999))

    def test_should_push_cdkey_detection_honors_cooldown(self) -> None:
        detection_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="66666666-2222-3333-4444-555555555555",
            receive_url="https://cdk.linux.do/receive/66666666-2222-3333-4444-555555555555",
            topic_id=6,
            topic_url="https://linux.do/t/6",
            topic_title="CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(10),
        )

        self.assertTrue(
            self.store.should_push_cdkey_detection(
                detection_id,
                now=_utc(10),
                cooldown_hours=24,
            )
        )

        self.store.mark_cdkey_pushed(detection_id, pushed_at=_utc(10))

        self.assertFalse(
            self.store.should_push_cdkey_detection(
                detection_id,
                now=_utc(11),
                cooldown_hours=24,
            )
        )
        self.assertTrue(
            self.store.should_push_cdkey_detection(
                detection_id,
                now=_utc(11, day=9),
                cooldown_hours=24,
            )
        )


class TestCDKeyRuns(_CDKeyStoreCase):
    def test_source_due_uses_cdkey_run_history_not_watch_runs(self) -> None:
        self.assertTrue(
            self.store.is_cdkey_source_due(
                "latest", interval_minutes=2, now=_utc(10)
            )
        )
        self.store.record_run(
            WatchRun(
                run_at=_utc(10),
                source_key="latest",
                collector="api",
                fetched_count=5,
                hit_count=1,
                notify_count=1,
                error=None,
            )
        )
        self.assertTrue(
            self.store.is_cdkey_source_due(
                "latest", interval_minutes=2, now=_utc(10) + timedelta(minutes=1)
            )
        )

        self.store.record_cdkey_run(
            run_at=_utc(10),
            task_key="cdkey::latest",
            source_key="latest",
            collector="api",
            fetched_count=5,
            candidate_count=2,
            detected_count=1,
            pushed_count=1,
            claimed_count=0,
            error=None,
        )

        self.assertFalse(
            self.store.is_cdkey_source_due(
                "latest", interval_minutes=2, now=_utc(10) + timedelta(minutes=1)
            )
        )
        self.assertTrue(
            self.store.is_cdkey_source_due(
                "latest", interval_minutes=2, now=_utc(10) + timedelta(minutes=3)
            )
        )

    def test_list_recent_cdkey_runs(self) -> None:
        self.store.record_cdkey_run(
            run_at=_utc(10),
            task_key="cdkey::latest",
            source_key="latest",
            collector="api",
            fetched_count=5,
            candidate_count=2,
            detected_count=1,
            pushed_count=1,
            claimed_count=1,
            error=None,
        )

        rows = self.store.list_recent_cdkey_runs(limit=5)

        self.assertEqual(rows[0]["source_key"], "latest")
        self.assertEqual(rows[0]["claimed_count"], 1)

    def test_record_cdkey_run_accepts_browser_worker(self) -> None:
        run_id = self.store.record_cdkey_run(
            run_at=_utc(10),
            task_key="cdkey::latest",
            source_key="latest",
            collector="browser_worker",
            fetched_count=3,
            candidate_count=1,
            detected_count=1,
            pushed_count=0,
            claimed_count=0,
            error=None,
        )
        self.assertGreater(run_id, 0)

        rows = self.store.list_recent_cdkey_runs(limit=5)
        self.assertEqual(rows[0]["collector"], "browser_worker")
        self.assertEqual(rows[0]["fetched_count"], 3)

    def test_record_cdkey_run_rejects_invalid_collector(self) -> None:
        with self.assertRaises(WatchStoreError) as ctx:
            self.store.record_cdkey_run(
                run_at=_utc(10),
                task_key="cdkey::latest",
                source_key="latest",
                collector="rss",
                fetched_count=0,
                candidate_count=0,
                detected_count=0,
                pushed_count=0,
                claimed_count=0,
                error=None,
            )
        self.assertIn("invalid cdkey collector", str(ctx.exception))

    def test_record_watch_run_accepts_browser_worker(self) -> None:
        run_id = self.store.record_run(
            WatchRun(
                run_at=_utc(10),
                source_key="latest",
                collector="browser_worker",
                fetched_count=4,
                hit_count=1,
                notify_count=0,
                error=None,
            )
        )
        self.assertGreater(run_id, 0)

        rows = self.store.list_recent_runs(limit=5)
        self.assertEqual(rows[0].collector, "browser_worker")
        self.assertEqual(rows[0].fetched_count, 4)


class TestCDKeyManualQueue(_CDKeyStoreCase):
    def test_cdkey_settings_include_failure_cooldown(self) -> None:
        settings = self.store.save_cdkey_settings({"claim_failure_cooldown_minutes": 45})

        self.assertEqual(settings["claim_failure_cooldown_minutes"], 45)

    def test_manual_claim_queue_is_deduplicated_and_persistent(self) -> None:
        self.assertTrue(self.store.enqueue_cdkey_manual_claim(1))
        self.assertFalse(self.store.enqueue_cdkey_manual_claim(1))
        self.assertEqual(self.store.drain_cdkey_manual_claims(limit=10), [1])
        self.assertEqual(self.store.drain_cdkey_manual_claims(limit=10), [])


class TestCDKeyClaimEvents(_CDKeyStoreCase):
    def test_record_and_list_recent_claim_events(self) -> None:
        detection_id, _ = self.store.upsert_cdkey_detection(
            receive_uuid="66666666-2222-3333-4444-555555555555",
            receive_url="https://cdk.linux.do/receive/66666666-2222-3333-4444-555555555555",
            topic_id=6,
            topic_url="https://linux.do/t/6",
            topic_title="CDKey",
            source_key="latest",
            found_in="body",
            seen_at=_utc(10),
        )

        self.store.record_cdkey_claim_event(
            detection_id=detection_id,
            event_type="attempting",
            event_at=_utc(11),
            source="auto",
            status="claim_pending",
            summary="attempting",
        )
        self.store.record_cdkey_claim_event(
            detection_id=detection_id,
            event_type="claimed",
            event_at=_utc(12),
            source="auto",
            status="claimed",
            summary="领取成功",
        )

        rows = self.store.list_recent_cdkey_claim_events(limit=10)

        self.assertEqual([row["event_type"] for row in rows], ["claimed", "attempting"])
        self.assertEqual(rows[0]["detection_id"], detection_id)
        self.assertEqual(rows[0]["receive_uuid"], "66666666-2222-3333-4444-555555555555")
        self.assertEqual(rows[0]["topic_title"], "CDKey")
        self.assertEqual(rows[0]["source_key"], "latest")
        self.assertEqual(rows[0]["status"], "claimed")
        self.assertEqual(rows[0]["summary"], "领取成功")

    def test_manual_claim_queue_count(self) -> None:
        self.assertEqual(self.store.count_cdkey_manual_claim_queue(), 0)
        self.store.enqueue_cdkey_manual_claim(1)
        self.assertEqual(self.store.count_cdkey_manual_claim_queue(), 1)


if __name__ == "__main__":
    unittest.main()
