import asyncio

import pytest
from unittest.mock import AsyncMock

from browser_worker.config import BrowserWorkerConfig
from browser_worker.models import FailureCategory, WorkerRequest
from browser_worker.protocol import decode_message, encode_message
from browser_worker.service import BrowserWorkerService
from browser_worker.session import BrowserSession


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


# --- probe_auth dispatch (R1, task 07-26-watch) ------------------------------


class _ProbeAuthSession(_Session):
    def __init__(self, result=None, error=None):
        self._result = result
        self._error = error

    async def probe_auth(self):
        if self._error is not None:
            raise self._error
        return self._result


@pytest.mark.asyncio
async def test_service_probe_auth_returns_login_shape(tmp_path):
    session = _ProbeAuthSession(
        result={"logged_in": True, "user_id": 7, "username": "tester", "extra": "x"}
    )
    service = BrowserWorkerService(BrowserWorkerConfig.from_root(tmp_path), session=session)

    response = await service.dispatch(
        WorkerRequest(id="req-pa1", method="probe_auth", deadline_ms=100)
    )

    assert response.ok is True
    assert response.result == {"logged_in": True, "user_id": 7, "username": "tester"}


@pytest.mark.asyncio
async def test_service_probe_auth_logged_out_is_ok_response(tmp_path):
    session = _ProbeAuthSession(
        result={"logged_in": False, "user_id": None, "username": None}
    )
    service = BrowserWorkerService(BrowserWorkerConfig.from_root(tmp_path), session=session)

    response = await service.dispatch(
        WorkerRequest(id="req-pa2", method="probe_auth", deadline_ms=100)
    )

    assert response.ok is True
    assert response.result == {"logged_in": False, "user_id": None, "username": None}


@pytest.mark.asyncio
async def test_service_probe_auth_classified_failure_propagates(tmp_path):
    session = _ProbeAuthSession(
        error=BrowserSession.FetchFailure(
            FailureCategory.CHALLENGE_REQUIRED, "cf challenge"
        )
    )
    service = BrowserWorkerService(BrowserWorkerConfig.from_root(tmp_path), session=session)

    response = await service.dispatch(
        WorkerRequest(id="req-pa3", method="probe_auth", deadline_ms=100)
    )

    assert response.ok is False
    assert response.error.category is FailureCategory.CHALLENGE_REQUIRED


@pytest.mark.asyncio
async def test_service_probe_auth_unsupported_session_is_invalid_request(tmp_path):
    service = BrowserWorkerService(BrowserWorkerConfig.from_root(tmp_path), session=_Session())

    response = await service.dispatch(
        WorkerRequest(id="req-pa4", method="probe_auth", deadline_ms=100)
    )

    assert response.ok is False
    assert response.error.category is FailureCategory.INVALID_REQUEST


# --- R2/R3: consecutive-failure fallback and health observability -----------


class _CrashSession(_Session):
    """Raises an unclassified error so the worker responds INTERNAL."""

    async def fetch_json(self, url):
        raise RuntimeError("browser gone")


class _ChallengeSession(_Session):
    async def fetch_json(self, url):
        raise BrowserSession.FetchFailure(
            FailureCategory.CHALLENGE_REQUIRED, "browser session requires verification"
        )


class _SlowSession(_Session):
    async def fetch_json(self, url):
        await asyncio.sleep(5)
        return {"ok": True}


class _ScriptedSession(_Session):
    """Serves each request according to a script of "fail" / "ok" steps."""

    def __init__(self, script) -> None:
        self._script = list(script)

    async def fetch_json(self, url):
        step = self._script.pop(0) if self._script else "ok"
        if step == "fail":
            raise RuntimeError("browser gone")
        return {"topic_list": {"topics": []}}


async def _health_counter(service: BrowserWorkerService) -> int:
    """Read the failure counter via the public health response.

    health responses never touch the counter (neither reset nor increment),
    so probing is side-effect free whether it goes through the socket or,
    as here, through direct dispatch.
    """

    response = await service.dispatch(
        WorkerRequest(id="req-health-probe", method="health", deadline_ms=100)
    )
    assert response.ok is True
    return response.result["consecutive_failures"]


def _config(tmp_path, limit: int) -> BrowserWorkerConfig:
    return BrowserWorkerConfig(
        socket_path=tmp_path / "browser_worker.sock",
        profile_path=tmp_path / "browser_profile",
        max_consecutive_failures=limit,
    )


def _fetch_request(request_id: str, *, deadline_ms: int = 1_000) -> WorkerRequest:
    return WorkerRequest(
        id=request_id,
        method="fetch_json",
        deadline_ms=deadline_ms,
        payload={"url": "https://linux.do/latest.json"},
    )


async def _roundtrip(socket_path, request: WorkerRequest) -> dict:
    reader, writer = await asyncio.open_unix_connection(str(socket_path))
    try:
        writer.write(encode_message(request.to_dict()))
        await writer.drain()
        return decode_message(await reader.readline())
    finally:
        writer.close()
        await writer.wait_closed()


@pytest.mark.asyncio
async def test_consecutive_internal_failures_set_shutdown_event(tmp_path):
    socket_path = tmp_path / "browser_worker.sock"
    service = BrowserWorkerService(_config(tmp_path, limit=2), session=_CrashSession())
    await service.start()
    try:
        first = await _roundtrip(socket_path, _fetch_request("req-f1"))
        assert first["ok"] is False
        assert first["error"]["category"] == "internal"
        assert service.shutdown_event.is_set() is False

        second = await _roundtrip(socket_path, _fetch_request("req-f2"))
        assert second["ok"] is False
        # Threshold reached: the current request is still answered normally.
        assert service.shutdown_event.is_set() is True
    finally:
        await service.close()


@pytest.mark.asyncio
async def test_success_resets_consecutive_failure_counter(tmp_path):
    socket_path = tmp_path / "browser_worker.sock"
    service = BrowserWorkerService(
        _config(tmp_path, limit=2),
        session=_ScriptedSession(["fail", "ok", "fail"]),
    )
    await service.start()
    try:
        failed = await _roundtrip(socket_path, _fetch_request("req-r1"))
        assert failed["ok"] is False
        assert await _health_counter(service) == 1

        ok = await _roundtrip(socket_path, _fetch_request("req-r2"))
        assert ok["ok"] is True
        assert await _health_counter(service) == 0

        # After the reset, one later failure stays below the limit of 2.
        again = await _roundtrip(socket_path, _fetch_request("req-r3"))
        assert again["ok"] is False
        assert await _health_counter(service) == 1
        assert service.shutdown_event.is_set() is False
    finally:
        await service.close()


@pytest.mark.asyncio
async def test_health_success_does_not_reset_failure_counter(tmp_path):
    """Interleaved health probes (which keep succeeding while the browser is
    dead) must not clear the failure streak, or periodic web_admin health
    checks would keep the systemd exit fallback from ever firing."""

    socket_path = tmp_path / "browser_worker.sock"
    service = BrowserWorkerService(_config(tmp_path, limit=3), session=_CrashSession())
    await service.start()
    try:
        for index in range(3):
            failed = await _roundtrip(socket_path, _fetch_request(f"req-hf{index}"))
            assert failed["ok"] is False
            # Health goes through the socket so connection-level bookkeeping
            # runs for it -- it must neither reset nor increment the counter.
            health = await _roundtrip(
                socket_path,
                WorkerRequest(id=f"req-hh{index}", method="health", deadline_ms=1_000),
            )
            assert health["ok"] is True
            assert health["result"]["consecutive_failures"] == index + 1
        assert service.shutdown_event.is_set() is True
    finally:
        await service.close()


@pytest.mark.asyncio
async def test_classified_challenge_failures_do_not_count(tmp_path):
    socket_path = tmp_path / "browser_worker.sock"
    service = BrowserWorkerService(_config(tmp_path, limit=2), session=_ChallengeSession())
    await service.start()
    try:
        for index in range(4):
            response = await _roundtrip(socket_path, _fetch_request(f"req-c{index}"))
            assert response["ok"] is False
            assert response["error"]["category"] == "challenge_required"
        assert await _health_counter(service) == 0
        assert service.shutdown_event.is_set() is False
    finally:
        await service.close()


@pytest.mark.asyncio
async def test_dispatch_timeouts_count_toward_shutdown(tmp_path):
    socket_path = tmp_path / "browser_worker.sock"
    service = BrowserWorkerService(_config(tmp_path, limit=2), session=_SlowSession())
    await service.start()
    try:
        for request_id in ("req-t1", "req-t2"):
            response = await _roundtrip(socket_path, _fetch_request(request_id, deadline_ms=50))
            assert response["ok"] is False
            assert response["error"]["category"] == "worker_unavailable"
        assert service.shutdown_event.is_set() is True
    finally:
        await service.close()


@pytest.mark.asyncio
async def test_zero_threshold_disables_shutdown_fallback(tmp_path):
    socket_path = tmp_path / "browser_worker.sock"
    service = BrowserWorkerService(_config(tmp_path, limit=0), session=_CrashSession())
    await service.start()
    try:
        for index in range(6):
            response = await _roundtrip(socket_path, _fetch_request(f"req-z{index}"))
            assert response["ok"] is False
        assert await _health_counter(service) == 6
        assert service.shutdown_event.is_set() is False
    finally:
        await service.close()


@pytest.mark.asyncio
async def test_health_returns_immediately_while_dispatch_lock_is_held(tmp_path):
    """R2 (07-26): health is served without the global dispatch lock.

    While a slow browser request (stand-in for a long warmup/fetch) holds
    the lock, a health probe must return immediately with the state fields
    instead of timing out — before this change, a 600s warmup made every
    health probe report worker_unavailable exactly when it mattered.
    """

    service = BrowserWorkerService(_config(tmp_path, limit=5), session=_SlowSession())
    slow = asyncio.create_task(
        service.dispatch(_fetch_request("req-slow", deadline_ms=10_000))
    )
    # Let the slow fetch enter dispatch and acquire the lock.
    await asyncio.sleep(0.05)

    response = await asyncio.wait_for(
        service.dispatch(WorkerRequest(id="req-lockfree", method="health", deadline_ms=100)),
        timeout=0.5,
    )

    assert response.ok is True
    assert response.result["status"] == "ok"
    assert response.result["browser_ok"] is False
    assert response.result["consecutive_failures"] == 0

    slow.cancel()
    with pytest.raises(asyncio.CancelledError):
        await slow


@pytest.mark.asyncio
async def test_health_reports_browser_state_fields(tmp_path):
    class _WarmedSession(_Session):
        _warmed_up = True

    service = BrowserWorkerService(_config(tmp_path, limit=5), session=_WarmedSession())

    response = await service.dispatch(WorkerRequest(id="req-h1", method="health", deadline_ms=100))

    assert response.ok is True
    assert response.result["status"] == "ok"
    assert response.result["browser_ok"] is True
    assert response.result["consecutive_failures"] == 0


@pytest.mark.asyncio
async def test_health_browser_ok_defaults_false_without_warmup_state(tmp_path):
    service = BrowserWorkerService(_config(tmp_path, limit=5), session=_Session())

    response = await service.dispatch(WorkerRequest(id="req-h2", method="health", deadline_ms=100))

    assert response.ok is True
    assert response.result["browser_ok"] is False
    assert response.result["consecutive_failures"] == 0
