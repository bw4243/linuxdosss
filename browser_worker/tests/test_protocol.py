import pytest

from browser_worker.models import FailureCategory, WorkerError, WorkerRequest
from browser_worker.protocol import decode_message, encode_message


def test_protocol_round_trip_preserves_request_id():
    request = WorkerRequest(id="req-1", method="health", deadline_ms=500)

    assert WorkerRequest.from_dict(decode_message(encode_message(request.to_dict()))) == request


def test_worker_error_rejects_sensitive_detail():
    with pytest.raises(ValueError, match="sensitive"):
        WorkerError(category=FailureCategory.INTERNAL, detail="cookie=session-secret")


def test_protocol_rejects_sensitive_payload_keys():
    with pytest.raises(ValueError, match="sensitive"):
        WorkerRequest(id="req-1", method="health", deadline_ms=500, payload={"token": "secret"})
