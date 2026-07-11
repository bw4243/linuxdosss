from web_admin.middleware.log_sanitizer import sanitize_headers, sanitize_request_target


def test_sanitize_request_target_removes_credential_query_parameters():
    assert sanitize_request_target("/stream?token=secret&limit=1&access_token=other") == "/stream?limit=1"


def test_sanitize_headers_redacts_credentials_case_insensitively():
    assert sanitize_headers(
        {"Authorization": "Bearer secret", "Cookie": "access_token=secret", "Accept": "text/event-stream"}
    ) == {
        "Authorization": "[REDACTED]",
        "Cookie": "[REDACTED]",
        "Accept": "text/event-stream",
    }
