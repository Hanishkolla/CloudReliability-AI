# V2 verification and measured results

**Latest release:** [V3.1 verification and defect fixes, 23 December 2026](docs/RECHECK_2026_12_23.md). This file preserves prior benchmark evidence.

Build environment: Linux, Python 3.12.16, Locust 2.48.0, NetworkX 3.7, date 22 Dec 2026. Local synthetic workload; no production service or Azure resources were used.

## Key engineering results

### 1. Initial hypothesis failed: collector-only buffering at 100 target users

In this earlier V2 iteration, the service telemetry transport remained inline; only the SQLite collector mode changed. 20-second run, target 100 users, spawn 20/s, same approximately 30/70 user/order journey mix.

| Metric | Sync collector | Buffered collector only |
|---|---:|---:|
| Completed Locust requests | 371 | 321 |
| Failures | 227 | 188 |
| Error rate | 61.19% | 58.57% |
| P95 latency | 5,600 ms | 7,000 ms |
| Throughput | 19.97 req/s | 16.73 req/s |

**Quality gate: FAIL.** No defensible end-to-end optimization from this change alone. Observed failing root traces chiefly showed gateway→orders timeouts. An initial follow-up at 100 users also encountered an unavailable diagnostics endpoint after a heavily loaded synchronous run; it was not a complete comparable experiment. The final harness now retries diagnostic retrieval and treats unavailable telemetry-quality evidence as a failed gate.

Raw first experiment: benchmarks/v2-comparison/.

### 2. End-to-end telemetry isolation at 50 target users

Fixed 20-second runs, target 50 user concurrency, 10/s spawn, same mixed workload, circuit breaker disabled in both modes, separate fresh database. Sync mode uses inline service telemetry + synchronous SQLite; buffered mode separates the service emitter and uses batched HTTP ingestion + batched SQLite.

| Metric | Sync + inline | Buffered + batched |
|---|---:|---:|
| Completed Locust requests | 312 | 392 |
| Failed requests | 172 | 1 |
| Failure rate | 55.1282% | 0.2551% |
| Mean latency | 1,891.22 ms | 1,256.78 ms |
| P95 latency | 3,200 ms | 3,800 ms |
| P99 latency | 3,400 ms | 5,400 ms |
| Throughput | 16.491 req/s | 20.696 req/s |
| Collector accepted / committed | 828 / 828 | 1,092 / 1,092 |
| Emitter accepted / delivered | 474 / 474 | 650 / 650 |
| Observed loss or pending at snapshot | 0 | 0 |

The error rate fell by 54.8731 percentage points in this paired observation and throughput rose by approximately 25.5%. Mean latency improved, but P95 worsened by 18.75%. **Quality gate: FAIL** (3,800 ms P95 exceeded the 1,000 ms absolute gate), even though error rate and relative-regression checks passed. This is not production performance. These are individual short runs; repeat with interleaved trials and independent resources before generalizing or claiming causality.

Raw evidence: benchmarks/v2-final-comparison/{sync,buffered}/ and comparison.json.

### 3. Isolated persistence microbenchmark, three repeats

Identical synthetic span sets of 2,000 events per run, alternate synchronous/buffered order, report end-to-end **committed** throughput after drain (not just enqueue time).

| Mode | Median committed spans/sec | Trial outcomes |
|---|---:|---|
| Sync SQLite | 987.65 | All 2,000 events committed in each repeat |
| Buffered batch writer | 15,093.26 | All 2,000 events committed in each repeat |

**15.28× median committed-event throughput** in this isolated local storage microbenchmark. Six trials (3 per mode) all persisted all events, with zero observed drops or write failures. It does **not** imply 15.28× HTTP throughput.

Evidence: benchmarks/telemetry-microbenchmark.json.

### 4. Small local CI smoke quality gate

5 target virtual users, 5/s spawn, 15 seconds, buffered mode and breaker disabled: **104 requests, zero failures, 160 ms P95, 7.771 req/s**. Collector 268 accepted/committed; emitter 158 accepted/delivered; zero pending/dropped/failed in the snapshots. Passed all smoke gate checks: min 20 requests, max 2% errors, max 3,000 ms P95 plus delivery accounting. A successful smoke gate establishes basic integration confidence, not a load/stress capacity guarantee.

Evidence: benchmarks/v2-ci-smoke/buffered/ and gate.json.

## Validation scope and warnings

- Local automated tests cover statistical calculations, graph traversal, API contracts, SQLite migration, collector and emitter behavior, breaker concurrency generation, fault/diagnostic evidence, and release gate decisions. See the final check log below.
- V1 evidence is archived under benchmarks/baseline/, benchmarks/high_load/ and docs/V1_VERIFICATION.md. Do not conflate old V1 measurements with V2.
- OpenTelemetry/Azure Monitor optional cloud backend, Grafana and Jaeger Docker stack, Azure Bicep, Azure Pipelines execution and full-duration spike/endurance/stress presets remain unverified in this environment. Local Prometheus metric exposition is tested.
- A single short synthetic run is noisy and reports only completed Locust requests. Gateway trace counts may differ because requests can finish after Locust stops, and warm-up events are included in collector counters.
- No hiring or ATS guarantee; the project is educational and should be personally reproduced and extended.

## Final validation log

- Final pytest suite: **67 passed**, 2 dependency deprecation warnings, 0 failed (re-executed after adding benchmark evidence endpoint).
- Python compilation and JavaScript syntax checks passed.
- Real five-service live smoke: passed healthy users/orders, four observed dependencies, correlated order trace, payment failure propagation and recovery, and expected NetworkX upstream callers.
- Real chaos drill: passed. Three injected payment failures opened the breaker; the next 2 probes were short-circuited. First observed successful order after reset: **4.907 seconds**. The trace identifies payment edge with circuit_open; breaker recovered to closed. Additional recovery polling generated rejected requests until cooldown expired. See benchmarks/v2-chaos.json.
- Dashboard's API, recorded evidence endpoint, HTML serving and JavaScript syntax verified. Browser visual/interaction QA could not launch because the environment's Chromium executable was missing behind its wrapper; visual responsiveness remains unverified.
