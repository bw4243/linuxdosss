from watch_runtime.cdkey_schedule import describe_cdkey_cadence


def test_effective_interval_is_global_scan_when_global_is_slower() -> None:
    result = describe_cdkey_cadence(
        cdkey_scan_interval_minutes=2,
        global_scan_interval_minutes=10,
    )

    assert result["configured_interval_minutes"] == 2
    assert result["global_scan_interval_minutes"] == 10
    assert result["effective_min_interval_minutes"] == 10
    assert result["bounded_by_global_scan"] is True
    assert "全局 watch 扫描周期" in result["cadence_note"]


def test_effective_interval_is_cdkey_interval_when_global_is_faster() -> None:
    result = describe_cdkey_cadence(
        cdkey_scan_interval_minutes=5,
        global_scan_interval_minutes=1,
    )

    assert result["effective_min_interval_minutes"] == 5
    assert result["bounded_by_global_scan"] is False
    assert "CDKey 配置周期" in result["cadence_note"]


def test_invalid_values_are_clamped_to_one_minute() -> None:
    result = describe_cdkey_cadence(
        cdkey_scan_interval_minutes=0,
        global_scan_interval_minutes=-3,
    )

    assert result["configured_interval_minutes"] == 1
    assert result["global_scan_interval_minutes"] == 1
    assert result["effective_min_interval_minutes"] == 1
