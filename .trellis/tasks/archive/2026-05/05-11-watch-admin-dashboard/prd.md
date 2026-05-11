# Dashboard KPI Endpoint

## Goal

Provide a single API endpoint that returns all key metrics for a dashboard view, plus a Prometheus-compatible `/metrics` endpoint.

## Requirements

1. **Dashboard endpoint**
   - `GET /admin/dashboard` (viewer+) — returns aggregated KPIs:
     - Watch status (running/stopped, uptime)
     - Rules: total, enabled, disabled
     - Sources: total, enabled, with errors
     - Hits: today, this week, total
     - Pushes: today, this week, total, failed
     - LLM: calls today, tokens today, cache hit rate, budget remaining
     - Last scan time, last error

2. **Prometheus metrics endpoint**
   - `GET /metrics` (public, no auth) — returns Prometheus text format
   - Counters: watch_hits_total, watch_pushes_total, watch_scans_total, llm_calls_total, llm_tokens_total
   - Gauges: watch_rules_enabled, watch_sources_enabled, watch_running

## Acceptance Criteria

- [ ] Dashboard returns all KPIs in one call.
- [ ] Prometheus endpoint returns valid text format.
- [ ] No external dependencies (no prometheus_client library).
- [ ] Tests cover dashboard response shape and metrics format.

## Out of Scope

- Frontend dashboard UI.
- Historical time-series storage.
- Grafana integration.
