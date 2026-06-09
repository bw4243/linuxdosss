from pathlib import Path
import json

from content_watch.cdkey_protocol import extract_cdkey_receive_exchange


FIXTURE = Path(__file__).parent / "fixtures" / "cdkey_claim_receive_get.har.json"


def test_extract_cdkey_receive_exchange_from_har_fixture() -> None:
    exchange = extract_cdkey_receive_exchange(FIXTURE.read_text(encoding="utf-8"))

    assert exchange.method == "GET"
    assert exchange.url == "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"
    assert exchange.status_code == 200
    assert "领取成功" in exchange.response_text


def _har_with_response(text: str, *, status: int = 200) -> str:
    return json.dumps(
        {
            "log": {
                "entries": [
                    {
                        "request": {
                            "method": "GET",
                            "url": "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e",
                        },
                        "response": {"status": status, "content": {"text": text}},
                    }
                ]
            }
        }
    )


def test_extract_cdkey_receive_exchange_classifies_success() -> None:
    exchange = extract_cdkey_receive_exchange(_har_with_response("领取成功，奖励已发放"))
    assert exchange.state == "success"


def test_extract_cdkey_receive_exchange_classifies_risk_states() -> None:
    cases = [
        ("请先登录后再领取", 200, "login_required"),
        ("请求过于频繁，请稍后再试", 429, "rate_limited"),
        ("Cloudflare captcha challenge", 403, "risk_blocked"),
        ("已经领取过该兑换码", 200, "already_claimed"),
        ("兑换码已过期或不可用", 200, "expired_or_unavailable"),
        ("无法识别的响应", 200, "unknown"),
    ]
    for text, status, expected in cases:
        exchange = extract_cdkey_receive_exchange(_har_with_response(text, status=status))
        assert exchange.state == expected


def test_extract_cdkey_receive_exchange_does_not_treat_failure_success_text_as_success() -> None:
    cases = [
        ('{"success": false, "message": "兑换失败"}', 200),
        ("internal error: success marker from template", 500),
        ("not found", 404),
    ]
    for text, status in cases:
        exchange = extract_cdkey_receive_exchange(_har_with_response(text, status=status))
        assert exchange.state == "unknown"
