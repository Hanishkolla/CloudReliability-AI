# Final QA audit (Windows & Device Fundamentals edition)

The exact V2 ZIP was extracted as input. Original 67-test V2 suite passed. The new edition preserves prior benchmark evidence, addresses reproducible reliability edge cases and adds device diagnostics. This is a local educational project, not certified production software.

## Review fixes
- Stale Locust run records no longer leave the dashboard permanently disabled after restart; interrupted state, duplicate run rejection, bounded shutdown/child cleanup and finite metric validation added.
- Malformed telemetry acknowledgements and boolean accepted counts rejected; batch size respects API bound; cancellation while collecting a batch accounts for pending events.
- Smoke and chaos scripts poll for asynchronously committed spans rather than assuming 150 ms is sufficient; chaos initial recovery checked.
- Prevent overlapping UI refresh calls, add recorded device profile panel and unavailable states.
- Supervisor catches Ctrl+C/SIGTERM and stops backends before the gateway where possible, waits for children.

## Verified checks
- 103 automated tests passed, no failures, two dependency deprecation warnings. Original V2 regression suite included.
- Python compilation, JavaScript syntax, dependency integrity (pip check: no broken requirements) and Compose/Prometheus/CI YAML parsing passed.
- Real Linux device profiling: 10 sampled observations; battery and Windows Event Log unavailable, reported accurately (benchmarks/device-profile-linux.json).
- Identical-output aggregation experiment: 100,000 synthetic events, 100 groups, three paired repeats. Reference wall-time median 3369.1476 ms; optimized 91.1679 ms (~36.955x for this repeated-scan workload), process CPU median 3370 vs 90 ms. This demonstrates an application algorithm optimization only (benchmarks/device-workload-linux.json).
- Live healthy calls, graceful recovery, correlated trace, four NetworkX edges, device profile/evidence endpoints, metrics/export: passed.
- Real chaos drill saved in benchmarks/final-chaos.json.
- Dashboard API actually initiated baseline and spike tests, rejected concurrent runs and returned actual Locust aggregates. Baseline: 399 requests, 0 failed, P95 240 ms, throughput 14.04 requests/sec. Spike: 891 requests, 284 failed, P95 4200 ms, 18.51 requests/sec. Spike arrival scenario completed and exposed real overload; the performance objective was not met. Evidence: benchmarks/final-run-controller.json and raw reports.
- Earlier V2 actual 50-user error-rate improvement, persistence microbenchmark and negative P95 gate are retained in VERIFICATION.md. They are historical measurements, not newly measured V3 benchmarks.

## Unverified or not passing
- No physical Windows PC: native Windows PowerShell event query tested through mocks, not live Windows. Battery sensor unavailable. Manual WPR/WPA and powercfg not run. Windows CI runner configured but not executed.
- Browser visual/interaction QA unavailable: Chromium binary missing; attempted download failed. HTML-serving/API and JavaScript syntax checks passed, not visual layout.
- Docker CLI not available; Compose and alerts YAML parsed. Grafana, Jaeger and full Docker stack not run; local Prometheus metrics API tested.
- Azure resources/credentials unavailable; optional Azure Monitor/Bicep/DevOps deployment unverified. No claim of actual cloud deployment.
- Full-duration normal load, stress and endurance presets not run in this final pass; baseline and distinct spike profile run live. Spike failures and prior V2 P95 failed gate are documented, not concealed.
- No finite test suite can guarantee no bugs or no production errors. Run on Windows, review traces and personally measure your own results.

Final chaos recovery: first successful order observed 4.834 seconds after resetting the payment fault. This is a measured local drill, not a contractual MTTR.
