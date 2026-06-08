from pathlib import Path

from content_watch.cdkey_protocol import extract_cdkey_receive_exchange


FIXTURE = Path(__file__).parent / "fixtures" / "cdkey_claim_receive_get.har.json"


def test_extract_cdkey_receive_exchange_from_har_fixture() -> None:
    exchange = extract_cdkey_receive_exchange(FIXTURE.read_text(encoding="utf-8"))

    assert exchange.method == "GET"
    assert exchange.url == "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"
    assert exchange.status_code == 200
    assert "领取成功" in exchange.response_text
