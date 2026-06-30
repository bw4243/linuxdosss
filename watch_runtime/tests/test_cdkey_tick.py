from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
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

    def __init__(
        self,
        *,
        error: Exception | None = None,
        content: TopicContent | None = None,
    ) -> None:
        self.error = error
        self.content = content
        self.topic_content_calls: list[tuple[int, int | None]] = []

    async def fetch_topic_content(self, topic_id, *, max_replies=None):
        self.topic_content_calls.append((topic_id, max_replies))
        if self.error is not None:
            raise self.error
        if self.content is not None:
            return self.content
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


class _ExcerptReceiveUrlDispatcher(_FakeDispatcher):
    async def fetch_topics(self, source):
        self.fetch_calls.append(source)
        item = WatchItem(
            topic_id=2331323,
            source_key=source.key,
            title="普通分享帖",
            url="https://linux.do/t/topic/2331323",
            author="alice",
            created_at=NOW,
            excerpt=f"领取地址：{URL}",
        )
        return [item], "json", "api"


class _BodyOnlyReceiveUrlDispatcher(_FakeDispatcher):
    def __init__(self) -> None:
        super().__init__(
            collector=_FakeCollector(
                content=TopicContent(
                    topic_id=2331323,
                    title="普通分享帖",
                    content=f"正文才有领取地址：{URL}",
                    replies=[],
                    reply_count=0,
                )
            )
        )

    async def fetch_topics(self, source):
        self.fetch_calls.append(source)
        item = WatchItem(
            topic_id=2331323,
            source_key=source.key,
            title="普通分享帖",
            url="https://linux.do/t/topic/2331323",
            author="alice",
            created_at=NOW,
            excerpt="普通内容",
        )
        return [item], "json", "api"


class _ApiKeyTokenDispatcher(_FakeDispatcher):
    def __init__(self) -> None:
        super().__init__(
            collector=_FakeCollector(
                content=TopicContent(
                    topic_id=2497062,
                    title="免费分享 DeepSeek key，需要的自取",
                    content="分享一个 DeepSeek key 3.3$ sk-43729105ca364b1ba34663c1f4bce2f8",
                    replies=[],
                    reply_count=0,
                )
            )
        )

    async def fetch_topics(self, source):
        self.fetch_calls.append(source)
        item = WatchItem(
            topic_id=2497062,
            source_key=source.key,
            title="免费分享 DeepSeek key，需要的自取",
            url="https://linux.do/t/topic/2497062",
            author="alice",
            created_at=NOW,
            excerpt="DeepSeek key",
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
        self.should_push = None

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

    def should_push_cdkey_detection(self, detection_id, *, now, cooldown_hours):
        if self.should_push is None:
            return self.inserted
        return self.should_push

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
        self.claim_events: list[dict] = []
        self.claim_runs: list[dict] = []
        self.claim_detections = [
            {
                "id": 1,
                "receive_url": "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
                "topic_title": "CDKey",
                "topic_url": "https://linux.do/t/1",
                "claim_status": "not_attempted",
            }
        ]

    def list_cdkey_detections(self, *, limit=50, offset=0):
        return list(self.claim_detections)

    def count_cdkey_claimed_today(self, *, now):
        assert now == NOW
        return 0

    def cdkey_claim_failed_within_cooldown(self, detection, *, now):
        return False

    def drain_cdkey_manual_claims(self, *, limit=20):
        return []

    def get_cdkey_detection(self, detection_id):
        for detection in self.claim_detections:
            if detection["id"] == detection_id:
                return dict(detection)
        return None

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

    def record_cdkey_claim_event(self, **kwargs):
        self.claim_events.append(kwargs)
        return len(self.claim_events)

    def record_cdkey_run(self, **kwargs):
        if kwargs.get("task_key") == "cdkey::claim":
            self.claim_runs.append(kwargs)
        else:
            self.runs.append(kwargs)
        return len(self.claim_runs) + len(self.runs)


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
async def test_cdkey_scan_detects_receive_url_from_excerpt_without_cdkey_title():
    store = _FakeStore()
    notifier = _FakeNotifier()
    dispatcher = _ExcerptReceiveUrlDispatcher()

    await run_cdkey_scan_tick(
        runtime=_runtime(dispatcher=dispatcher, notifier=notifier),
        store=store,
        now=NOW,
    )

    assert store.runs[0]["candidate_count"] == 1
    assert store.runs[0]["detected_count"] == 1
    assert store.detections[0]["receive_url"] == URL
    assert store.detections[0]["found_in"] == "excerpt"
    assert store.pushed == [1]
    assert len(notifier.payloads) == 1
    assert notifier.payloads[0].url == URL
    assert URL in notifier.payloads[0].body
    assert "https://linux.do/t/topic/2331323" in notifier.payloads[0].body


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
async def test_cdkey_scan_pushes_repeat_after_dedup_cooldown():
    store = _FakeStore()
    store.inserted = False
    store.should_push = True
    store.settings["dedup_cooldown_hours"] = 24
    notifier = _FakeNotifier()

    await run_cdkey_scan_tick(
        runtime=_runtime(notifier=notifier),
        store=store,
        now=NOW,
    )

    assert store.pushed == [1]
    assert store.runs[0]["pushed_count"] == 1
    assert len(notifier.payloads) == 1
    assert "再次发现" in notifier.payloads[0].body


@pytest.mark.asyncio
async def test_cdkey_scan_can_sample_body_when_title_and_excerpt_are_not_candidates():
    store = _FakeStore()
    notifier = _FakeNotifier()
    dispatcher = _BodyOnlyReceiveUrlDispatcher()

    await run_cdkey_scan_tick(
        runtime={
            **_runtime(dispatcher=dispatcher, notifier=notifier),
            "cdkey_body_sample_limit": 1,
        },
        store=store,
        now=NOW,
    )

    assert dispatcher.collector.topic_content_calls == [(2331323, 5)]
    assert store.runs[0]["candidate_count"] == 1
    assert store.runs[0]["detected_count"] == 1
    assert store.detections[0]["found_in"] == "body"


@pytest.mark.asyncio
async def test_cdkey_scan_detects_raw_api_key_tokens_as_topic_detections():
    store = _FakeStore()
    notifier = _FakeNotifier()
    dispatcher = _ApiKeyTokenDispatcher()

    await run_cdkey_scan_tick(
        runtime=_runtime(dispatcher=dispatcher, notifier=notifier),
        store=store,
        now=NOW,
    )

    assert store.runs[0]["candidate_count"] == 1
    assert store.runs[0]["detected_count"] == 1
    assert store.detections[0]["receive_uuid"].startswith("token:")
    assert store.detections[0]["receive_url"] == "https://linux.do/t/topic/2497062"
    assert store.detections[0]["found_in"] == "body"
    assert store.pushed == [1]
    assert notifier.payloads[0].url == "https://linux.do/t/topic/2497062"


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
    assert [event["event_type"] for event in store.claim_events] == [
        "attempting",
        "claimed",
    ]
    assert store.claim_events[-1]["status"] == "claimed"
    assert len(notifier.payloads) == 1
    assert store.claim_runs == [
        {
            "run_at": NOW,
            "task_key": "cdkey::claim",
            "source_key": "claim",
            "collector": "api",
            "fetched_count": 1,
            "candidate_count": 1,
            "detected_count": 0,
            "pushed_count": 0,
            "claimed_count": 1,
            "error": None,
        }
    ]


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
    assert [event["event_type"] for event in store.claim_events] == [
        "attempting",
        "claim_failed",
    ]
    assert store.claim_events[-1]["summary"] == "claim boom"


@pytest.mark.asyncio
async def test_cdkey_claim_tick_paces_multiple_claims_with_configured_delay():
    store = _ClaimStore()
    store.claim_detections = [
        {
            "id": 1,
            "receive_url": "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
            "topic_title": "CDKey 1",
            "topic_url": "https://linux.do/t/1",
            "claim_status": "not_attempted",
        },
        {
            "id": 2,
            "receive_url": "https://cdk.linux.do/receive/22222222-3333-4444-5555-666666666666",
            "topic_title": "CDKey 2",
            "topic_url": "https://linux.do/t/2",
            "claim_status": "not_attempted",
        },
    ]
    calls: list[tuple[str, int]] = []
    sleeps: list[float] = []
    random_ranges: list[tuple[float, float]] = []

    async def claim(detection):
        calls.append(("claim", detection["id"]))
        return "claimed", "领取成功"

    async def sleep(delay):
        sleeps.append(delay)

    def random_uniform(min_seconds, max_seconds):
        random_ranges.append((min_seconds, max_seconds))
        return 4.5

    await run_cdkey_claim_tick(
        runtime={
            "cdkey_claim_executor": SimpleNamespace(claim=claim),
            "cdkey_claim_sleep": sleep,
            "cdkey_claim_random_uniform": random_uniform,
            "notifier": _FakeNotifier(),
        },
        store=store,
        now=NOW,
    )

    assert calls == [("claim", 1), ("claim", 2)]
    assert random_ranges == [(3, 9), (3, 9)]
    assert sleeps == [4.5, 4.5]


@pytest.mark.asyncio
async def test_cdkey_claim_tick_waits_configured_delay_before_claim():
    store = _ClaimStore()
    store.settings["claim_delay_seconds_min"] = 4
    store.settings["claim_delay_seconds_max"] = 4
    sleeps: list[float] = []

    async def sleep(delay):
        sleeps.append(delay)

    async def claim(detection):
        return "claimed", "领取成功"

    await run_cdkey_claim_tick(
        runtime={
            "cdkey_claim_executor": SimpleNamespace(claim=claim),
            "cdkey_claim_sleep": sleep,
            "cdkey_claim_random_uniform": lambda low, high: high,
            "notifier": _FakeNotifier(),
        },
        store=store,
        now=NOW,
    )

    assert sleeps == [4]


@pytest.mark.asyncio
async def test_cdkey_claim_tick_skips_recent_claim_failures_during_cooldown():
    store = _ClaimStore()
    store.settings["claim_failure_cooldown_minutes"] = 60
    store.claim_detections = [
        {
            "id": 1,
            "receive_url": "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
            "topic_title": "CDKey",
            "topic_url": "https://linux.do/t/1",
            "claim_status": "claim_failed",
            "claim_attempted_at": NOW - timedelta(minutes=10),
        }
    ]
    cooldown_checks: list[tuple[int, datetime]] = []
    claim_calls: list[int] = []

    def failed_within_cooldown(detection, *, now):
        cooldown_checks.append((detection["id"], now))
        return True

    async def claim(detection):
        claim_calls.append(detection["id"])
        return "claimed", "领取成功"

    store.cdkey_claim_failed_within_cooldown = failed_within_cooldown

    await run_cdkey_claim_tick(
        runtime={
            "cdkey_claim_executor": SimpleNamespace(claim=claim),
            "notifier": _FakeNotifier(),
        },
        store=store,
        now=NOW,
    )

    assert cooldown_checks == [(1, NOW)]
    assert claim_calls == []
    assert store.claim_updates == []


@pytest.mark.asyncio
async def test_cdkey_claim_tick_skips_manual_queue_failures_during_cooldown():
    store = _ClaimStore()
    store.settings["claim_failure_cooldown_minutes"] = 60
    store.settings["claim_delay_seconds_min"] = 0
    store.settings["claim_delay_seconds_max"] = 0
    store.claim_detections = [
        {
            "id": 1,
            "receive_url": "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
            "topic_title": "Manual",
            "topic_url": "https://linux.do/t/1",
            "claim_status": "claim_failed",
            "claim_attempted_at": NOW - timedelta(minutes=10),
        }
    ]
    cooldown_checks: list[tuple[int, datetime]] = []
    claim_calls: list[int] = []

    store.drain_cdkey_manual_claims = lambda limit=20: [1]
    store.list_cdkey_detections = lambda limit=50, offset=0: []

    def failed_within_cooldown(detection, *, now):
        cooldown_checks.append((detection["id"], now))
        return True

    async def claim(detection):
        claim_calls.append(detection["id"])
        return "claimed", "领取成功"

    store.cdkey_claim_failed_within_cooldown = failed_within_cooldown

    await run_cdkey_claim_tick(
        runtime={
            "cdkey_claim_executor": SimpleNamespace(claim=claim),
            "notifier": _FakeNotifier(),
        },
        store=store,
        now=NOW,
    )

    assert cooldown_checks == [(1, NOW)]
    assert claim_calls == []
    assert store.claim_updates == []


@pytest.mark.asyncio
async def test_cdkey_claim_tick_stops_current_run_after_risk_control():
    store = _ClaimStore()
    store.settings["claim_delay_seconds_min"] = 0
    store.settings["claim_delay_seconds_max"] = 0
    store.claim_detections = [
        {
            "id": 1,
            "receive_url": "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
            "topic_title": "First",
            "topic_url": "https://linux.do/t/1",
            "claim_status": "not_attempted",
        },
        {
            "id": 2,
            "receive_url": "https://cdk.linux.do/receive/22222222-2222-3333-4444-555555555555",
            "topic_title": "Second",
            "topic_url": "https://linux.do/t/2",
            "claim_status": "not_attempted",
        },
    ]
    calls: list[int] = []

    async def claim(detection):
        calls.append(detection["id"])
        return "blocked_by_risk_control", "登录或风控拦截"

    await run_cdkey_claim_tick(
        runtime={
            "cdkey_claim_executor": SimpleNamespace(claim=claim),
            "notifier": _FakeNotifier(),
        },
        store=store,
        now=NOW,
    )

    assert calls == [1]
    assert store.claim_events[-1]["event_type"] == "risk_stop"
    assert store.claim_events[-1]["status"] == "blocked_by_risk_control"


@pytest.mark.asyncio
async def test_cdkey_claim_tick_skips_manual_queue_in_push_only_mode():
    store = _ClaimStore()
    store.settings["mode"] = "push_only"
    store.settings["claim_delay_seconds_min"] = 0
    store.settings["claim_delay_seconds_max"] = 0
    drain_calls: list[int] = []

    def drain(limit=20):
        drain_calls.append(limit)
        return [1]

    store.drain_cdkey_manual_claims = drain
    calls: list[int] = []

    async def claim(detection):
        calls.append(detection["id"])
        return "claimed", "领取成功"

    await run_cdkey_claim_tick(
        runtime={
            "cdkey_claim_executor": SimpleNamespace(claim=claim),
            "notifier": _FakeNotifier(),
        },
        store=store,
        now=NOW,
    )

    assert drain_calls == []
    assert calls == []
    assert store.claim_updates == []
