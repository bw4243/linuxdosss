from content_watch.notifier import (
    render_cdkey_claim_payload,
    render_cdkey_detection_payload,
)


def test_render_cdkey_detection_payload() -> None:
    payload = render_cdkey_detection_payload(
        topic_title="分享 CDKey",
        topic_url="https://linux.do/t/topic/2331323",
        receive_url="https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e",
        source_key="latest",
        found_at="2026-06-08T10:00:00+00:00",
        is_repeat=False,
    )

    assert payload.title == "[cdkey] 分享 CDKey"
    assert "新发现" in payload.body
    assert "分享 CDKey" in payload.body
    assert "https://linux.do/t/topic/2331323" in payload.body
    assert "领取链接" in payload.body
    assert (
        "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"
        in payload.body
    )
    assert "latest" in payload.body
    assert "2026-06-08T10:00:00+00:00" in payload.body
    assert payload.url == (
        "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"
    )
    assert payload.source_key == "latest"
    assert payload.reasons == ("cdkey_receive_link",)
    assert not payload.is_batch


def test_render_cdkey_detection_payload_labels_repeat() -> None:
    payload = render_cdkey_detection_payload(
        topic_title="分享 CDKey",
        topic_url="https://linux.do/t/topic/2331323",
        receive_url="https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e",
        source_key="latest",
        found_at="2026-06-08T10:00:00+00:00",
        is_repeat=True,
    )

    assert "再次发现" in payload.body


def test_render_cdkey_detection_payload_truncates_title_consistently() -> None:
    long_title = "T" * 200
    payload = render_cdkey_detection_payload(
        topic_title=long_title,
        topic_url="https://linux.do/t/topic/2331323",
        receive_url="https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e",
        source_key="latest",
        found_at="2026-06-08T10:00:00+00:00",
        is_repeat=False,
    )

    assert payload.title == f"[cdkey] {'T' * 111}…"
    assert f"[{'T' * 119}…](https://linux.do/t/topic/2331323)" in payload.body


def test_render_cdkey_claim_payload() -> None:
    payload = render_cdkey_claim_payload(
        topic_title="分享 CDKey",
        topic_url="https://linux.do/t/topic/2331323",
        receive_url="https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
        claim_status="claimed",
        result_summary="领取成功",
    )

    assert payload.title == "[cdkey] claimed"
    assert "领取成功" in payload.body
    assert "claimed" in payload.body
    assert "原帖" in payload.body
    assert "分享 CDKey" in payload.body
    assert "https://linux.do/t/topic/2331323" in payload.body
    assert (
        "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555"
        in payload.body
    )
    assert payload.url == (
        "https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555"
    )
    assert payload.reasons == ("claimed",)
    assert not payload.is_batch


def test_render_cdkey_claim_payload_falls_back_when_summary_missing() -> None:
    payload = render_cdkey_claim_payload(
        topic_title="分享 CDKey",
        topic_url="https://linux.do/t/topic/2331323",
        receive_url="https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555",
        claim_status="failed",
        result_summary="",
    )

    assert "无详情" in payload.body
