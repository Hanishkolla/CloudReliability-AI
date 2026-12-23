# Engineering case study: diagnosing and isolating observability overhead

## Problem statement

A five-service lab exposed severe latency and HTTP 503 failures as concurrent user traffic increased. The original demonstration was not sufficient evidence of performance engineering: it had a graph and load test, but no regression threshold, confidence estimate, transport integrity accounting, or structured investigation workflow.

## Hypotheses and controlled experiments

1. **Hypothesis A:** synchronous per-event SQLite writes contribute to gateway event-loop and storage overhead. Compare synchronous persistence with a bounded batch writer without changing the user workload. The first 100-user experiment retained inline service telemetry. Both modes failed the quality gate; buffering SQLite alone did not resolve gateway→orders timeouts. Retain this negative result rather than claim a false improvement.
2. **Hypothesis B:** orders performs inventory and payment calls sequentially, and previously awaited a telemetry POST to the gateway after each; under load the data path and observation path compete. Introduce a separate asynchronous event emitter, batched HTTP transport, and single batch persistence worker. Track submitted/delivered/persisted/dropped/rejected/pending counts.
3. **Isolate the persistence mechanism:** benchmark an identical synthetic span collection against synchronous vs buffered SQLite. This isolates event persistence from network, order service and Locust overhead. Measure commit throughput, not just enqueue throughput.
4. **Retest end-to-end:** run same-mix, same-duration, same-target user tests against sync/inline versus buffered/batched. Compare P95, throughput, failures and data-quality counters. Do not claim a production capacity number from a local short benchmark.
5. **Prove resilience:** inject a payment 503, observe propagated order failures, trip the circuit breaker, inspect short-circuited traces and then remove the fault. Only one half-open request probes recovery after cooldown.

All benchmark CSVs, logs and metadata included in benchmarks/ are actual local experiments. The experiments use synthetic application data rather than real customer data. Test harnesses use fresh SQLite databases; CIRCUIT_BREAKER_ENABLED=false for performance comparison to isolate telemetry path. The runtime defaults enable the circuit breaker.

## System design decisions

| Decision | Why | Trade-off |
|---|---|---|
| Async bounded emitter in order service | Isolate telemetry transport from user request latency | Queue overflow and process crashes can lose uncommitted events |
| Batch writer and WAL-backed SQLite | Reduce per-event transaction/connection overhead | Single-machine storage; memory queue is not a durable broker |
| Separate observed edges from expected edges | No invented graph data | Missing instrumentation can leave edges unobserved |
| Trace-level failure lead | Differentiate upstream propagated errors from downstream failing calls | A trace is incomplete if events are missing; failure lead is not confirmed physical root cause |
| Circuit breaker with half-open probe | Prevent repeated calls to a failing dependency | Cooldown can reject some requests after service recovers |
| Wilson SLI confidence interval | Show uncertainty with limited test samples | Assumes Bernoulli trials; correlation can violate independence assumption |
| Fixed quality gate | Make regression evidence actionable | A threshold is workload/environment-specific and must be calibrated |

## Next production-grade work

- Authentication and authorization for fault and run controls; network isolation.
- Persistent distributed event broker (Azure Event Hubs, Kafka or equivalent), idempotent message handling, retries with deduplication and dead letter queues.
- Distributed load generators, stable resource limits and independently provisioned services.
- CPU profiling, memory/connection-pool profiling, repeated randomized stress runs with confidence intervals and full duration.
- Durable run orchestration, version-tagged metrics, Azure Container Apps or Kubernetes deployment and verified cloud dashboards.
- SLA/SLO agreements derived from actual product needs instead of example thresholds.

None of these future items are presented as already implemented.
