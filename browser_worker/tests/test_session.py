import pytest
from unittest import mock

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
    def __init__(self, response, cookies=None):
        self.request = _Request(response)
        self._cookies = list(cookies or [])

    async def cookies(self):
        return list(self._cookies)


def _cookie(name: str, domain: str = ".linux.do") -> dict:
    return {"name": name, "domain": domain}


@pytest.mark.asyncio
async def test_session_fetch_json_uses_context_request():
    session = BrowserSession(
        _Context(
            _Response(200),
            cookies=[_cookie("cf_clearance"), _cookie("_t")],
        )
    )

    result = await session.fetch_json("https://linux.do/latest.json")

    assert result == {"ok": True}


@pytest.mark.asyncio
async def test_session_classifies_missing_forum_auth_as_auth_expired():
    session = BrowserSession(
        _Context(_Response(403), cookies=[_cookie("cf_clearance")])
    )

    with pytest.raises(BrowserSession.FetchFailure) as captured:
        await session.fetch_json("https://linux.do/latest.json")

    assert captured.value.category is FailureCategory.AUTH_EXPIRED


@pytest.mark.asyncio
async def test_session_classifies_challenge_when_auth_cookies_present():
    session = BrowserSession(
        _Context(
            _Response(403),
            cookies=[_cookie("cf_clearance"), _cookie("_t")],
        )
    )

    with pytest.raises(BrowserSession.FetchFailure) as captured:
        await session.fetch_json("https://linux.do/latest.json")

    assert captured.value.category is FailureCategory.CHALLENGE_REQUIRED


@pytest.mark.asyncio
async def test_assert_session_ready_allows_cf_only_by_default():
    session = BrowserSession(_Context(_Response(200), cookies=[_cookie("cf_clearance")]))
    names = await session.assert_session_ready()
    assert "cf_clearance" in names


@pytest.mark.asyncio
async def test_assert_session_ready_can_require_forum_auth_cookies():
    session = BrowserSession(_Context(_Response(200), cookies=[_cookie("cf_clearance")]))

    with pytest.raises(BrowserSession.FetchFailure) as captured:
        await session.assert_session_ready(require_forum_auth=True)

    assert captured.value.category is FailureCategory.AUTH_EXPIRED


@pytest.mark.asyncio
async def test_page_fetch_is_preferred_when_available():
    class _Page:
        async def evaluate(self, _script, url):
            assert url.endswith("latest.json")
            return {"status": 200, "data": {"topic_list": {"topics": []}}}

    context = _Context(
        _Response(500, {"should": "not-use-request"}),
        cookies=[_cookie("cf_clearance"), _cookie("_t")],
    )
    session = BrowserSession(context)
    result = await session.fetch_json("https://linux.do/latest.json", page=_Page())
    assert result == {"topic_list": {"topics": []}}


@pytest.mark.asyncio
async def test_persistent_session_lazily_launches_and_closes(tmp_path):
    context = _Context(
        _Response(200),
        cookies=[_cookie("cf_clearance"), _cookie("_t")],
    )
    context.close = mock.AsyncMock()
    context.new_page = mock.AsyncMock()
    session = PersistentBrowserSession(tmp_path / "profile")

    with (
        mock.patch(
            "cloakbrowser.launch_persistent_context_async",
            mock.AsyncMock(return_value=context),
        ) as mock_launch,
        mock.patch.object(session, "_warmup", mock.AsyncMock()) as mock_warmup,
    ):
        result = await session.fetch_json("https://linux.do/latest.json")
        assert result == {"ok": True}
        mock_launch.assert_called_once()
        call_args, call_kwargs = mock_launch.call_args
        assert call_args[0] == str(tmp_path / "profile")
        assert call_kwargs["stealth_args"] is True
        assert call_kwargs["humanize"] is True
        mock_warmup.assert_called_once()

    await session.close()


@pytest.mark.asyncio
async def test_persistent_session_ready_gate_blocks_without_cf_clearance(tmp_path):
    context = _Context(_Response(200), cookies=[])
    context.close = mock.AsyncMock()
    context.new_page = mock.AsyncMock()
    session = PersistentBrowserSession(tmp_path / "profile")

    with (
        mock.patch(
            "cloakbrowser.launch_persistent_context_async",
            mock.AsyncMock(return_value=context),
        ),
        mock.patch.object(session, "_warmup", mock.AsyncMock()),
    ):
        with pytest.raises(BrowserSession.FetchFailure) as captured:
            await session.fetch_json("https://linux.do/latest.json")
    assert captured.value.category is FailureCategory.CHALLENGE_REQUIRED


@pytest.mark.asyncio
async def test_persistent_session_allows_cf_only_public_json(tmp_path):
    context = _Context(_Response(200, {"ok": True}), cookies=[_cookie("cf_clearance")])
    context.close = mock.AsyncMock()
    context.new_page = mock.AsyncMock()
    session = PersistentBrowserSession(tmp_path / "profile")

    with (
        mock.patch(
            "cloakbrowser.launch_persistent_context_async",
            mock.AsyncMock(return_value=context),
        ),
        mock.patch.object(session, "_warmup", mock.AsyncMock()),
    ):
        result = await session.fetch_json("https://linux.do/latest.json")
    assert result == {"ok": True}


@pytest.mark.asyncio
async def test_public_json_ok_requires_latest_payload(tmp_path):
    context = _Context(
        _Response(200, {"topic_list": {"topics": []}}),
        cookies=[_cookie("cf_clearance")],
    )
    context.close = mock.AsyncMock()
    session = PersistentBrowserSession(tmp_path / "profile")
    with mock.patch(
        "cloakbrowser.launch_persistent_context_async",
        mock.AsyncMock(return_value=context),
    ):
        assert await session._public_json_ok() is True


@pytest.mark.asyncio
async def test_public_json_ok_false_without_cf(tmp_path):
    context = _Context(_Response(200, {"topic_list": {"topics": []}}), cookies=[])
    context.close = mock.AsyncMock()
    session = PersistentBrowserSession(tmp_path / "profile")
    with mock.patch(
        "cloakbrowser.launch_persistent_context_async",
        mock.AsyncMock(return_value=context),
    ):
        assert await session._public_json_ok() is False


@pytest.mark.asyncio
async def test_ensure_cf_fails_when_warmup_not_ready(tmp_path):
    context = _Context(_Response(403), cookies=[_cookie("cf_clearance")])
    context.close = mock.AsyncMock()
    session = PersistentBrowserSession(tmp_path / "profile")
    with (
        mock.patch(
            "cloakbrowser.launch_persistent_context_async",
            mock.AsyncMock(return_value=context),
        ),
        mock.patch.object(session, "_warmup", mock.AsyncMock()),
        mock.patch.object(session, "_public_json_ok", mock.AsyncMock(return_value=False)),
    ):
        session._warmed_up = False
        with pytest.raises(BrowserSession.FetchFailure) as captured:
            await session.ensure_cf()
    assert captured.value.category is FailureCategory.CHALLENGE_REQUIRED


@pytest.mark.asyncio
async def test_ensure_cf_success_returns_names_only(tmp_path):
    context = _Context(
        _Response(200, {"topic_list": {"topics": []}}),
        cookies=[_cookie("cf_clearance"), _cookie("_t"), _cookie("_forum_session")],
    )
    context.close = mock.AsyncMock()
    session = PersistentBrowserSession(tmp_path / "profile")
    with (
        mock.patch(
            "cloakbrowser.launch_persistent_context_async",
            mock.AsyncMock(return_value=context),
        ),
        mock.patch.object(session, "_warmup", mock.AsyncMock()),
        mock.patch.object(session, "_public_json_ok", mock.AsyncMock(return_value=True)),
    ):
        session._warmed_up = True
        result = await session.ensure_cf()
    assert result["cf_ready"] is True
    assert "cf_clearance" in result["cookie_names"]
    assert result["has_auth"] is True
    # no cookie values in result
    assert all(not isinstance(v, dict) for v in result.values())
