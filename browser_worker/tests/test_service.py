import pytest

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
    assert response.result == {"status": "ok", "session_revision": 0}
    assert not (tmp_path / "browser_worker.sock").exists()


class _Session:
    async def fetch_json(self, url):
        return {"url": url, "topic_list": {"topics": []}}

    async def close(self):
        return None


@pytest.mark.asyncio
async def test_service_fetch_json_keeps_response_inside_worker_contract(tmp_path):
    service = BrowserWorkerService(BrowserWorkerConfig.from_root(tmp_path), session=_Session())

    response = await service.dispatch(
        WorkerRequest(id="req-2", method="fetch_json", deadline_ms=100, payload={"url": "https://linux.do/latest.json"})
    )

    assert response.ok is True
    assert response.result == {"data": {"url": "https://linux.do/latest.json", "topic_list": {"topics": []}}}
