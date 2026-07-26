import pytest
from unittest import mock

from browser_worker.models import FailureCategory
from browser_worker.session import (
    BrowserSession,
    PersistentBrowserSession,
    _is_context_dead_error,
)


class TargetClosedError(Exception):
    """Stand-in for playwright's TargetClosedError (matched by type name)."""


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


def test_is_context_dead_error_matches_type_name_and_messages():
    assert _is_context_dead_error(TargetClosedError("boom")) is True
    assert _is_context_dead_error(
        RuntimeError("Target page, context or browser has been closed")
    ) is True
    assert _is_context_dead_error(RuntimeError("Connection closed")) is True
    assert _is_context_dead_error(RuntimeError("browser has been closed")) is True


def test_is_context_dead_error_ignores_ordinary_errors():
    assert _is_context_dead_error(ValueError("socket hang up")) is False
    assert _is_context_dead_error(TimeoutError("navigation timeout")) is False
    assert _is_context_dead_error(
        BrowserSession.FetchFailure(FailureCategory.INTERNAL, "internal")
    ) is False


class _DeadRequest:
    async def get(self, _path):
        raise TargetClosedError("Target page, context or browser has been closed")


@pytest.mark.asyncio
async def test_fetch_json_dead_context_resets_then_relaunches(tmp_path):
    """A1: dead context is reset; the next fetch_json relaunches and succeeds."""

    dead_context = _Context(_Response(200), cookies=[_cookie("cf_clearance")])
    dead_context.request = _DeadRequest()
    dead_context.close = mock.AsyncMock(side_effect=TargetClosedError("already closed"))

    good_context = _Context(_Response(200), cookies=[_cookie("cf_clearance")])
    good_context.close = mock.AsyncMock()

    session = PersistentBrowserSession(tmp_path / "profile")
    with (
        mock.patch(
            "cloakbrowser.launch_persistent_context_async",
            mock.AsyncMock(side_effect=[dead_context, good_context]),
        ) as mock_launch,
        mock.patch.object(session, "_warmup", mock.AsyncMock()),
    ):
        with pytest.raises(TargetClosedError):
            await session.fetch_json("https://linux.do/latest.json")

        # Dead context was dropped so a relaunch happens on the next request.
        assert session._context is None
        assert session._warmup_page is None
        assert session._warmed_up is False

        result = await session.fetch_json("https://linux.do/latest.json")

    assert result == {"ok": True}
    assert mock_launch.await_count == 2


@pytest.mark.asyncio
async def test_fetch_json_fetch_failure_does_not_reset_context(tmp_path):
    context = _Context(_Response(403), cookies=[_cookie("cf_clearance"), _cookie("_t")])
    context.close = mock.AsyncMock()
    session = PersistentBrowserSession(tmp_path / "profile")
    with (
        mock.patch(
            "cloakbrowser.launch_persistent_context_async",
            mock.AsyncMock(return_value=context),
        ),
        mock.patch.object(session, "_warmup", mock.AsyncMock()),
    ):
        with pytest.raises(BrowserSession.FetchFailure):
            await session.fetch_json("https://linux.do/latest.json")

    assert session._context is context


@pytest.mark.asyncio
async def test_cookie_names_dead_context_resets(tmp_path):
    context = _Context(_Response(200), cookies=[_cookie("cf_clearance")])
    context.cookies = mock.AsyncMock(side_effect=TargetClosedError("closed"))
    context.close = mock.AsyncMock()
    session = PersistentBrowserSession(tmp_path / "profile")
    with mock.patch(
        "cloakbrowser.launch_persistent_context_async",
        mock.AsyncMock(return_value=context),
    ):
        names = await session._cookie_names()

    assert names == set()
    assert session._context is None
    assert session._warmed_up is False


@pytest.mark.asyncio
async def test_public_json_ok_dead_context_resets(tmp_path):
    context = _Context(_Response(200), cookies=[_cookie("cf_clearance")])
    context.request = _DeadRequest()
    context.close = mock.AsyncMock()
    session = PersistentBrowserSession(tmp_path / "profile")
    with mock.patch(
        "cloakbrowser.launch_persistent_context_async",
        mock.AsyncMock(return_value=context),
    ):
        assert await session._public_json_ok() is False

    assert session._context is None


def _warmup_page_mock(*, closed: bool = False, goto_error: Exception | None = None):
    page = mock.Mock()
    page.is_closed = mock.Mock(return_value=closed)
    page.goto = mock.AsyncMock(side_effect=goto_error)
    page.close = mock.AsyncMock()
    return page


@pytest.mark.asyncio
async def test_warmup_dead_goto_resets_context_without_polling(tmp_path):
    dead_error = TargetClosedError("Target page, context or browser has been closed")
    page = _warmup_page_mock(goto_error=dead_error)
    context = _Context(_Response(200), cookies=[])
    context.close = mock.AsyncMock()
    context.new_page = mock.AsyncMock(return_value=page)
    session = PersistentBrowserSession(tmp_path / "profile")
    with mock.patch(
        "cloakbrowser.launch_persistent_context_async",
        mock.AsyncMock(return_value=context),
    ):
        await session._warmup()

    assert session._context is None
    assert session._warmup_page is None
    assert session._warmed_up is False


@pytest.mark.asyncio
async def test_warmup_reopens_page_when_previous_page_is_closed(tmp_path):
    dead_error = TargetClosedError("browser has been closed")
    fresh_page = _warmup_page_mock(goto_error=dead_error)
    context = _Context(_Response(200), cookies=[])
    context.close = mock.AsyncMock()
    context.new_page = mock.AsyncMock(return_value=fresh_page)
    session = PersistentBrowserSession(tmp_path / "profile")
    session._warmup_page = _warmup_page_mock(closed=True)
    with mock.patch(
        "cloakbrowser.launch_persistent_context_async",
        mock.AsyncMock(return_value=context),
    ):
        await session._warmup()

    # Closed page was replaced before navigation.
    assert context.new_page.await_count == 1
