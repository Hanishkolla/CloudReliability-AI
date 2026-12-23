# Archived V1 verification report

Executed in the project build environment on 22 December 2026 using Python 3.12.16, FastAPI 0.141.1, NetworkX 3.7, Locust 2.48.0, HTTPX 0.28.1, and pytest 9.2.0.

## Automated and live checks

- `python -m pytest -q`: **18 passed** (two dependency deprecation warnings, no failed tests).
- Python compilation and `node --check frontend/app.js`: passed.
- Five real local processes started. Live HTTP requests passed: users and order journeys; all four dependencies observed; three correlated call events for the order journey; payment HTTP 503 propagated to orders; upstream impact included orders and gateway; resetting payment restored successful orders.
- Dashboard API returned test status and actual Locust aggregate reports. Browser-based visual/interaction QA could not run because the Chromium executable was not installed; JavaScript syntax and the API were checked.
- Prometheus metric exposition was checked by API tests. Docker Compose, Azure Bicep deployment, full OTLP delivery to Jaeger, Grafana rendering, Windows-specific runtime, full 90-second stress preset, spike profile and endurance scenario were **not** executed here.

## Measured Locust benchmark

Both runs used the synthetic local workload against the actual FastAPI gateway (not generated example metrics). The first ran via the dashboard's baseline test API. The second was a shorter high-load/stress probe via Locust CLI.

| Metric | Baseline | Higher-load probe |
|---|---:|---:|
| Target virtual users | 10 | 100 |
| Spawn rate (users/sec) | 5 | 20 |
| Configured duration | 30 s | 20 s |
| Total completed requests | 324 | 764 |
| Failed requests | 0 | 146 |
| Failure rate | 0% | 19.11% |
| Throughput (Locust requests/sec) | 11.44 | 39.09 |
| Mean latency | 251.48 ms | 1319.68 ms |
| P95 latency (approx., Locust) | 760 ms | 3400 ms |
| P99 latency (approx., Locust) | 1200 ms | 3900 ms |

The high-load probe caused actual order HTTP 503 failures; a useful finding, not a successful reliability target. It indicates that additional investigation is necessary at higher concurrency. The local service timeout is 3 seconds, and synchronous SQLite telemetry writes and shared single-machine resources may contribute to contention, but this test does not establish root cause. These benchmarks do not demonstrate production capacity or comparable cloud performance. Re-run on your own hardware, profile individual edges, then improve the bottleneck and compare the same workload under the same conditions.

Raw Locust logs and CSV evidence are included under `benchmarks/baseline/` and `benchmarks/high_load/`. The baseline metadata is recorded in `verification.json`. No runtime database or virtual environment is bundled.
