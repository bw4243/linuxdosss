import pytest

from browser_worker.models import FailureCategory
from browser_worker.session import BrowserSession, PersistentBrowserSession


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


class _PersistentContext(_Context):
    def __init__(self):
        super().__init__(_Response(200))
        self.closed = False

    async def close(self):
        self.closed = True


class _Chromium:
    def __init__(self, context):
        self.context = context
        self.calls = []

    async def launch_persistent_context(self, path, **kwargs):
        self.calls.append((path, kwargs))
        return self.context


class _Playwright:
    def __init__(self, chromium):
        self.chromium = chromium
        self.stopped = False

    async def stop(self):
        self.stopped = True


@pytest.mark.asyncio
async def test_persistent_session_lazily_launches_and_closes(tmp_path):
    context = _PersistentContext()
    playwright = _Playwright(_Chromium(context))
    session = PersistentBrowserSession(tmp_path / "profile", playwright_factory=lambda: playwright)

    assert await session.fetch_json("https://linux.do/latest.json") == {"ok": True}
    assert playwright.chromium.calls[0][0] == str(tmp_path / "profile")

    await session.close()
    assert context.closed is True
    assert playwright.stopped is True
