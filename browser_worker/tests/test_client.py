import pytest

from browser_worker.client import BrowserWorkerClient
from browser_worker.models import FailureCategory, WorkerRequest


@pytest.mark.asyncio
async def test_missing_socket_returns_worker_unavailable(tmp_path):
    response = await BrowserWorkerClient(tmp_path / "missing.sock").call(
        WorkerRequest(id="req-1", method="health", deadline_ms=20)
    )

    assert response.ok is False
    assert response.error is not None
    assert response.error.category is FailureCategory.WORKER_UNAVAILABLE
