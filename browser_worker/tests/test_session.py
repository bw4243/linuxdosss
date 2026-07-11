import pytest

from browser_worker.models import FailureCategory
from browser_worker.session import BrowserSession


class _Response:
    def __init__(self, status, payload=None):
        self.status = status
        self._payload = payload or {"ok": True}

    async def json(self):
        return self._payload


class _Request:
    def __init__(self, response):
        self._response = response

    async def get(self, _path):
        return self._response


class _Context:
    def __init__(self, response):
        self.request = _Request(response)


@pytest.mark.asyncio
async def test_session_fetch_json_uses_context_request():
    session = BrowserSession(_Context(_Response(200)))

    result = await session.fetch_json("https://linux.do/latest.json")

    assert result == {"ok": True}


@pytest.mark.asyncio
async def test_session_classifies_challenge_response():
    session = BrowserSession(_Context(_Response(403)))

    with pytest.raises(BrowserSession.FetchFailure) as captured:
        await session.fetch_json("https://linux.do/latest.json")

    assert captured.value.category is FailureCategory.CHALLENGE_REQUIRED
