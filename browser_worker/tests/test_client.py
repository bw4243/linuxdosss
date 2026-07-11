import pytest

from browser_worker.client import BrowserWorkerClient
from browser_worker.models import FailureCategory, WorkerRequest
from browser_worker.config import BrowserWorkerConfig
from browser_worker.service import BrowserWorkerService
from browser_worker.session import BrowserSession


@pytest.mark.asyncio
async def test_missing_socket_returns_worker_unavailable(tmp_path):
    response = await BrowserWorkerClient(tmp_path / "missing.sock").call(
        WorkerRequest(id="req-1", method="health", deadline_ms=20)
    )

    assert response.ok is False
    assert response.error is not None
    assert response.error.category is FailureCategory.WORKER_UNAVAILABLE


class _ChallengeSession:
    async def fetch_json(self, _url):
        raise BrowserSession.FetchFailure(FailureCategory.CHALLENGE_REQUIRED, "browser session requires verification")

    async def close(self):
        return None


@pytest.mark.asyncio
async def test_socket_preserves_challenge_failure_category(tmp_path):
    service = BrowserWorkerService(BrowserWorkerConfig.from_root(tmp_path), session=_ChallengeSession())
    await service.start()
    try:
        response = await BrowserWorkerClient(tmp_path / "browser_worker.sock").call(
            WorkerRequest("req-2", "fetch_source", 500, {"url": "https://linux.do/latest.json"})
        )
    finally:
        await service.close()

    assert response.error is not None
    assert response.error.category is FailureCategory.CHALLENGE_REQUIRED
