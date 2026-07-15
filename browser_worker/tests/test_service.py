import pytest
from unittest.mock import AsyncMock

from browser_worker.config import BrowserWorkerConfig
from browser_worker.models import WorkerRequest
from browser_worker.service import BrowserWorkerService


@pytest.mark.asyncio
async def test_service_health_round_trip(tmp_path):
    service = BrowserWorkerService(BrowserWorkerConfig.from_root(tmp_path))
    await service.start()
    try:
        response = await service.dispatch(WorkerRequest(id="req-1", method="health", deadline_ms=100))
    finally:
        await service.close()

    assert response.ok is True
    assert response.result["status"] == "ok"
    assert isinstance(response.result["session_revision"], str)
    assert response.result["session_revision"]
    assert not (tmp_path / "browser_worker.sock").exists()


class _Session:
    async def fetch_json(self, url):
        return {"url": url, "topic_list": {"topics": []}}

    async def close(self):
        return None


@pytest.mark.asyncio
async def test_service_close_closes_owned_session_and_unlinks_socket(tmp_path):
    session = _Session()
    session.close = AsyncMock()
    service = BrowserWorkerService(BrowserWorkerConfig.from_root(tmp_path), session=session)
    await service.start()

    await service.close()

    # One close happens during start to reset stale state and one during
    # shutdown to release the persistent browser context.
    assert session.close.await_count == 2
    assert not (tmp_path / "browser_worker.sock").exists()


class _TopicsSession(_Session):
    async def fetch_json(self, url):
        return {
            "topic_list": {
                "topics": [{
                    "id": 42,
                    "slug": "worker-topic",
                    "title": "A valid worker topic",
                    "created_at": "2026-07-11T00:00:00Z",
                    "posters": [{"user_id": 7}],
                }]
            }
        }


class _TopicSession(_Session):
    async def fetch_json(self, url):
        return {
            "id": 42,
            "title": "Worker topic",
            "post_stream": {"posts": [
                {"user_id": 7, "username": "author", "cooked": "<p>Main <b>body</b></p>", "created_at": "2026-07-11T00:00:00Z"},
                {"user_id": 8, "username": "reply", "cooked": "<p>Reply body</p>", "created_at": "2026-07-11T00:01:00Z"},
            ]},
        }


@pytest.mark.asyncio
async def test_service_fetch_json_keeps_response_inside_worker_contract(tmp_path):
    service = BrowserWorkerService(BrowserWorkerConfig.from_root(tmp_path), session=_Session())

    response = await service.dispatch(
        WorkerRequest(id="req-2", method="fetch_json", deadline_ms=100, payload={"url": "https://linux.do/latest.json"})
    )

    assert response.ok is True
    assert response.result == {"data": {"url": "https://linux.do/latest.json", "topic_list": {"topics": []}}}


@pytest.mark.asyncio
async def test_service_fetch_source_returns_normalized_topic_rows(tmp_path):
    service = BrowserWorkerService(BrowserWorkerConfig.from_root(tmp_path), session=_TopicsSession())

    response = await service.dispatch(
        WorkerRequest(id="req-3", method="fetch_source", deadline_ms=100, payload={"url": "https://linux.do/latest.json"})
    )

    assert response.ok is True
    assert response.result == {
        "method": "browser_json",
        "topics": [[42, "https://linux.do/t/worker-topic/42", "A valid worker topic", 7, "2026-07-11T00:00:00Z", "linux.do"]],
    }


@pytest.mark.asyncio
async def test_service_fetch_topic_returns_normalized_content(tmp_path):
    service = BrowserWorkerService(BrowserWorkerConfig.from_root(tmp_path), session=_TopicSession())

    response = await service.dispatch(
        WorkerRequest(id="req-4", method="fetch_topic", deadline_ms=100, payload={"topic_id": 42, "max_replies": 1})
    )

    assert response.ok is True
    assert response.result["topic_id"] == 42
    assert response.result["content"] == "Main body"
    assert response.result["replies"][0]["username"] == "reply"
