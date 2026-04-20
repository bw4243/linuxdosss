"""Unit tests for Prometheus metrics exposure (CF-7 subset)."""

from prometheus_client import generate_latest

from linuxdo.prometheus_exporter import PrometheusMetrics


class TestCfClearanceAgeGauge:
    """CF-7 DoD: cf_clearance age must appear in /metrics so operators can
    alert on `linuxdo_cf_clearance_age_seconds > threshold`."""

    def test_gauge_registered_and_defaults_sensibly(self):
        m = PrometheusMetrics()
        body = generate_latest(m.registry).decode()
        assert "linuxdo_cf_clearance_age_seconds" in body

    def test_update_none_surfaces_as_negative_sentinel(self):
        """None (unknown age) → -1 so it's distinguishable from "age 0"
        in Grafana / alerting rules."""
        m = PrometheusMetrics()
        m.update_cf_clearance_age(None)
        body = generate_latest(m.registry).decode()
        # The gauge line for our metric should contain " -1"
        assert any(
            line.startswith("linuxdo_cf_clearance_age_seconds") and line.endswith("-1.0")
            for line in body.splitlines()
        )

    def test_update_integer_surfaces_exact_value(self):
        m = PrometheusMetrics()
        m.update_cf_clearance_age(1800)
        body = generate_latest(m.registry).decode()
        assert any(
            line.startswith("linuxdo_cf_clearance_age_seconds") and line.endswith("1800.0")
            for line in body.splitlines()
        )
