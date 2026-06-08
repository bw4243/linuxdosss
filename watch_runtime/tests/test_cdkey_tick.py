from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from ai_comment_core.api_scraper import Reply, TopicContent
from content_watch.models import WatchItem
from watch_runtime.cdkey_tick import run_cdkey_claim_tick, run_cdkey_scan_tick


UUID = "5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"
URL = f"https://cdk.linux.do/receive/{UUID}"
NOW = datetime(2026, 6, 8, 10, 0, tzinfo=timezone.utc)


@dataclass
class _FakeSource:
    key: str = "latest"
    type: str = "latest"
    value: str | None = None
    interval_minutes: int = 10


class _FakeCollector:
    KIND = "api"

    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error
        self.topic_content_calls: list[tuple[int, int | None]] = []

    async def fetch_topic_content(self, topic_id, *, max_replies=None):
        self.topic_content_calls.append((topic_id, max_replies))
        if self.error is not None:
            raise self.error
        return TopicContent(
            topic_id=topic_id,
            title="分享 CDKey",
            content=f"领取 {URL}",
            replies=[
                Reply(
                    user_id=1,
                    username="alice",
                    content=f"reply duplicate {URL}",
                    created_at="2026-06-08T10:00:00Z",
                )
            ],
            reply_count=1,
        )


class _FakeDispatcher:
    def __init__(self, *, collector: _FakeCollector | None = None) -> None:
        self.collector = collector or _FakeCollector()
        self.fetch_calls: list[_FakeSource] = []

    def get_collector(self, source):
        return self.collector

    async def fetch_topics(self, source):
        self.fetch_calls.append(source)
        item = WatchItem(
            topic_id=2331323,
            source_key=source.key,
            title="分享 CDKey",
            url="https://linux.do/t/topic/2331323",
            author="alice",
            created_at=NOW,
            excerpt="cdkey",
        )
        return [item], "json", "api"


class _FakeStore:
    def __init__(self) -> None:
        self.settings = {
            "enabled": True,
            "sources": "latest",
            "scan_interval_minutes": 1,
            "mode": "push_only",
            "claim_delay_seconds_min": 3,
            "claim_delay_seconds_max": 9,
            "daily_claim_limit": 5,
            "dedup_cooldown_hours": 24,
            "risk_acknowledged": False,
        }
        self.detections: list[dict] = []
        self.runs: list[dict] = []
        self.pushed: list[int] = []
        self.push_failures: list[tuple[int, str]] = []
        self.due = True
        self.inserted = True

    def get_cdkey_settings(self):
        return dict(self.settings)

    def is_cdkey_source_due(self, source_key, *, interval_minutes, now):
        assert source_key == "latest"
        assert interval_minutes == 1
        assert now == NOW
        return self.due

    def upsert_cdkey_detection(self, **kwargs):
        self.detections.append(kwargs)
        return len(self.detections), self.inserted

    def mark_cdkey_pushed(self, detection_id, *, pushed_at):
        self.pushed.append(detection_id)

    def mark_cdkey_push_failed(self, detection_id, *, error):
        self.push_failures.append((detection_id, error))

    def record_cdkey_run(self, **kwargs):
        self.runs.append(kwargs)
        return len(self.runs)


class _FakeNotifier:
    def __init__(self, result=True) -> None:
        self.result = result
        self.payloads = []

    def notify(self, payload):
        self.payloads.append(payload)
        return self.result


def _runtime(*, dispatcher=None, notifier=None):
    return {
        "parse_sources": lambda raw: [_FakeSource()],
        "dispatcher": dispatcher or _FakeDispatcher(),
        "notifier": notifier or _FakeNotifier(),
        "watch_settings": SimpleNamespace(max_replies_per_topic=5),
    }


class _ClaimStore(_FakeStore):
    def __init__(self) -> None:
        super().__init__()
        self.settings["mode"] = "auto_claim"
        self.settings["risk_acknowledged"] = True
        self.settings["daily_claim_limit"] = 5
        self.claim_updates: list[tuple[int, str, str]] = []

    def list_cdkey_detections(self, *, limit=50, offset=0):
        return [
            {
                "id": 1,
                "receive_url": "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
                "topic_title": "CDKey",
                "topic_url": "https://linux.do/t/1",
                "claim_status": "not_attempted",
            }
        ]

    def count_cdkey_claimed_today(self, *, now):
        assert now == NOW
        return 0

    def mark_cdkey_claim_status(
        self,
        detection_id,
        *,
        status,
        attempted_at,
        result_summary="",
    ):
        assert attempted_at == NOW
        self.claim_updates.append((detection_id, status, result_summary))
        return True


@pytest.mark.asyncio
async def test_cdkey_scan_detects_persists_and_pushes():
    store = _FakeStore()
    notifier = _FakeNotifier()
    dispatcher = _FakeDispatcher()

    await run_cdkey_scan_tick(
        runtime=_runtime(dispatcher=dispatcher, notifier=notifier),
        store=store,
        now=NOW,
    )

    assert dispatcher.collector.topic_content_calls == [(2331323, 5)]
    assert store.detections[0]["receive_uuid"] == UUID
    assert store.detections[0]["receive_url"] == URL
    assert store.detections[0]["source_key"] == "latest"
    assert store.detections[0]["found_in"] == "body"
    assert store.pushed == [1]
    assert len(notifier.payloads) == 1
    assert store.runs[0]["detected_count"] == 1
    assert store.runs[0]["pushed_count"] == 1
    assert store.runs[0]["error"] is None


@pytest.mark.asyncio
async def test_cdkey_scan_skips_when_disabled():
    store = _FakeStore()
    store.settings["enabled"] = False
    dispatcher = _FakeDispatcher()

    await run_cdkey_scan_tick(
        runtime=_runtime(dispatcher=dispatcher),
        store=store,
        now=NOW,
    )

    assert dispatcher.fetch_calls == []
    assert store.detections == []
    assert store.runs == []


@pytest.mark.asyncio
async def test_cdkey_scan_skips_source_when_not_due():
    store = _FakeStore()
    store.due = False
    dispatcher = _FakeDispatcher()

    await run_cdkey_scan_tick(
        runtime=_runtime(dispatcher=dispatcher),
        store=store,
        now=NOW,
    )

    assert dispatcher.fetch_calls == []
    assert store.detections == []
    assert store.runs == []


@pytest.mark.asyncio
async def test_cdkey_scan_does_not_push_duplicate_insertions():
    store = _FakeStore()
    store.inserted = False
    notifier = _FakeNotifier()

    await run_cdkey_scan_tick(
        runtime=_runtime(notifier=notifier),
        store=store,
        now=NOW,
    )

    assert len(store.detections) == 1
    assert notifier.payloads == []
    assert store.pushed == []
    assert store.runs[0]["detected_count"] == 1
    assert store.runs[0]["pushed_count"] == 0


@pytest.mark.asyncio
async def test_cdkey_scan_records_per_source_fetch_error():
    store = _FakeStore()
    dispatcher = _FakeDispatcher(collector=_FakeCollector(error=RuntimeError("boom")))

    await run_cdkey_scan_tick(
        runtime=_runtime(dispatcher=dispatcher),
        store=store,
        now=NOW,
    )

    assert store.detections == []
    assert store.pushed == []
    assert len(store.runs) == 1
    assert store.runs[0]["source_key"] == "latest"
    assert store.runs[0]["fetched_count"] == 1
    assert store.runs[0]["candidate_count"] == 1
    assert store.runs[0]["detected_count"] == 0
    assert store.runs[0]["error"] == "boom"


@pytest.mark.asyncio
async def test_cdkey_claim_tick_uses_executor_when_enabled():
    store = _ClaimStore()
    notifier = _FakeNotifier()

    async def claim(detection):
        assert detection["id"] == 1
        return "claimed", "领取成功"

    await run_cdkey_claim_tick(
        runtime={
            "cdkey_claim_executor": SimpleNamespace(claim=claim),
            "notifier": notifier,
        },
        store=store,
        now=NOW,
    )

    assert store.claim_updates == [
        (1, "claim_pending", "attempting"),
        (1, "claimed", "领取成功"),
    ]
    assert len(notifier.payloads) == 1


@pytest.mark.asyncio
async def test_cdkey_claim_tick_skips_without_executor():
    store = _ClaimStore()

    await run_cdkey_claim_tick(
        runtime={"notifier": _FakeNotifier()},
        store=store,
        now=NOW,
    )

    assert store.claim_updates == []


@pytest.mark.asyncio
async def test_cdkey_claim_tick_records_executor_failure():
    store = _ClaimStore()

    async def claim(detection):
        raise RuntimeError("claim boom")

    await run_cdkey_claim_tick(
        runtime={
            "cdkey_claim_executor": SimpleNamespace(claim=claim),
            "notifier": _FakeNotifier(),
        },
        store=store,
        now=NOW,
    )

    assert store.claim_updates == [
        (1, "claim_pending", "attempting"),
        (1, "claim_failed", "claim boom"),
    ]
