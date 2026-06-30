"""Tests for CDKey receive-link detection."""

from __future__ import annotations

import pytest

from content_watch.cdkey import (
    CDKeyDetection,
    FoundIn,
    extract_api_key_tokens,
    extract_cdkey_links,
    is_cdkey_candidate_text,
    normalize_cdkey_receive_url,
)


UUID = "5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"
URL = f"https://cdk.linux.do/receive/{UUID}"
OTHER_UUID = "11111111-2222-3333-4444-555555555555"
OTHER_URL = f"https://cdk.linux.do/receive/{OTHER_UUID}"


def test_found_in_accepts_expected_locations() -> None:
    value: FoundIn = "body"

    assert value == "body"


def test_normalize_accepts_canonical_receive_url() -> None:
    normalized = normalize_cdkey_receive_url(URL)

    assert normalized == (UUID, URL)


def test_normalize_removes_query_fragment_and_trailing_slash() -> None:
    normalized = normalize_cdkey_receive_url(f"{URL}/?utm=x#frag")

    assert normalized == (UUID, URL)


def test_normalize_accepts_whitespace_after_scheme() -> None:
    normalized = normalize_cdkey_receive_url(f"https:// cdk.linux.do/receive/{UUID}")

    assert normalized == (UUID, URL)


def test_normalize_rejects_http_scheme() -> None:
    assert normalize_cdkey_receive_url(f"http://cdk.linux.do/receive/{UUID}") is None


def test_normalize_rejects_non_cdkey_domain() -> None:
    assert normalize_cdkey_receive_url(f"https://example.com/receive/{UUID}") is None


def test_normalize_rejects_wrong_path() -> None:
    assert normalize_cdkey_receive_url(f"https://cdk.linux.do/view/{UUID}") is None


def test_normalize_rejects_malformed_uuid() -> None:
    assert normalize_cdkey_receive_url("https://cdk.linux.do/receive/not-a-uuid") is None


def test_extract_plain_markdown_html_and_multiple_links() -> None:
    html = (
        f"plain {URL} "
        f"[领取]({URL}?x=1) "
        f'<a href="{URL}#frag">href</a> '
        f"{OTHER_URL}"
    )
    detections = extract_cdkey_links(html, found_in="body")

    assert [d.receive_uuid for d in detections] == [UUID, OTHER_UUID]
    assert detections[0] == CDKeyDetection(
        receive_uuid=UUID,
        receive_url=URL,
        found_in="body",
        raw_url=URL,
    )


def test_extract_decodes_html_href_entities() -> None:
    text = f'<a href="{URL}?utm=x&amp;from=topic">领取</a>'

    detections = extract_cdkey_links(text, found_in="href")

    assert detections == (
        CDKeyDetection(
            receive_uuid=UUID,
            receive_url=URL,
            found_in="href",
            raw_url=f"{URL}?utm=x&from=topic",
        ),
    )


def test_extract_deduplicates_by_uuid_per_call() -> None:
    text = f"{URL}?a=1 {URL}#again {OTHER_URL}"

    detections = extract_cdkey_links(text, found_in="reply")

    assert [d.receive_uuid for d in detections] == [UUID, OTHER_UUID]


def test_extracts_linux_do_shared_topic_body_shape() -> None:
    text = (
        "分享一个 CDKey："
        "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"
        "，先到先得"
    )

    detections = extract_cdkey_links(text, found_in="body")

    assert [d.receive_url for d in detections] == [URL]


def test_candidate_prefilter_detects_receive_url_without_cdkey_word() -> None:
    assert is_cdkey_candidate_text(URL)


@pytest.mark.parametrize(
    ("text", "found_in"),
    [
        (f"标题领取 {URL}", "title"),
        (f"摘要领取 {URL}", "excerpt"),
        (f"正文领取 {URL}", "body"),
        (f"回复领取 {URL}", "reply"),
        (f'<a href="{URL}">领取</a>', "href"),
        (f"[领取]({URL})", "body"),
        (f"{URL}?utm=linuxdo#topic", "body"),
        (f"https:// cdk.linux.do/receive/{UUID}", "body"),
    ],
)
def test_extracts_receive_url_variants_from_expected_locations(
    text: str,
    found_in: FoundIn,
) -> None:
    detections = extract_cdkey_links(text, found_in=found_in)

    assert [d.receive_url for d in detections] == [URL]
    assert detections[0].found_in == found_in


def test_candidate_text_prefilter() -> None:
    assert is_cdkey_candidate_text("分享一个 cdk.linux.do 链接")
    assert is_cdkey_candidate_text("这里有兑换码")
    assert is_cdkey_candidate_text("CDKey 活动")
    assert not is_cdkey_candidate_text("普通 Linux.do 讨论帖")


def test_extract_api_key_tokens_detects_sk_tokens_without_storing_secret() -> None:
    token = "sk-43729105ca364b1ba34663c1f4bce2f8"

    detections = extract_api_key_tokens(
        f"免费分享 DeepSeek key，需要的自取 {token}",
        found_in="body",
        topic_url="https://linux.do/t/topic/2497062",
    )

    assert len(detections) == 1
    assert detections[0].receive_uuid.startswith("token:")
    assert detections[0].receive_url == "https://linux.do/t/topic/2497062"
    assert detections[0].raw_url == "sk-437291...e2f8"
    assert token not in detections[0].receive_uuid
    assert token not in detections[0].raw_url


def test_extract_api_key_tokens_detects_named_auth_token_assignment() -> None:
    detections = extract_api_key_tokens(
        '"ANTHROPIC_AUTH_TOKEN": "WVd0Zk1rVTVOSFZRTVZkSE5XeHdNa05qTlZaU01EWnRPWGRRTlRWSk4zQQ"',
        found_in="body",
        topic_url="https://linux.do/t/topic/2498392",
    )

    assert len(detections) == 1
    assert detections[0].receive_uuid.startswith("token:")
    assert detections[0].receive_url == "https://linux.do/t/topic/2498392"
    assert detections[0].found_in == "body"
