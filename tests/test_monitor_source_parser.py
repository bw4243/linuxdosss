from ai_comment_core.monitor_source_parser import MonitorSource, build_candidate_urls


def test_category_candidates_prefer_created_order_json() -> None:
    source = MonitorSource(
        key="category:36",
        type="category",
        value="36",
        interval_minutes=5,
    )

    candidates = build_candidate_urls(source, "https://linux.do")

    assert [candidate.url for candidate in candidates] == [
        "https://linux.do/c/36.json?order=created",
        "https://linux.do/c/36/l/latest.json?order=created",
        "https://linux.do/c/36",
    ]
    assert [candidate.endpoint_type for candidate in candidates] == [
        "json",
        "json",
        "html",
    ]
