# Five-minute portfolio demo and technical interview guide

## Demo sequence

1. Launch the five services using `python scripts/start.py`, open the dashboard.
2. Generate traffic. Show observed edges vs expected topology and endpoint metrics.
3. Show NetworkX ancestor-based blast radius for payments: orders and gateway.
4. Inject 503 and 150 ms latency on payments. Generate several orders. Show failure leads, open circuit, short circuits, and correlated timing bars. Reset payment. After the five-second cooldown, show the breaker closing on a successful half-open probe.
5. Explain the real benchmark results in VERIFICATION.md and point to raw CSVs. Explain why the first optimization hypothesis failed the high-load gate. Show data-quality counters and the isolated persistence benchmark; do not describe an ingestion speedup as an HTTP throughput improvement.
6. Run `python -m pytest -q`. Show the gate script and pass/fail artifact.

## Microsoft-relevant technical discussion

- **Distributed systems:** what happens when a service dependency times out? Why don't we blindly retry payments? The lab uses synthetic GET journeys and a breaker, not financial transactions.
- **Graph algorithms:** caller → dependency edges; NetworkX ancestors represent potential upstream blast radius. Explain cycle detection, graph longest-path assumptions, and why nested trace durations must not be added.
- **Observability:** distinguish service call events from OTLP spans, trace IDs from W3C OperationId, accepted events from committed events, and sampling vs loss.
- **Performance engineering:** how does workload shape affect P95? Why compare fixed user mix, duration and spawn rate? Why cannot a short run certify maximum capacity?
- **Data analytics:** calculate error rate, percentiles, confidence interval, burn rate and latency anomaly threshold. Explain Wilson interval and when correlated requests violate the independence assumption.
- **Debugging:** explain gateway timeout evidence, queue latency, event-loop blocking and service telemetry feedback loop. Propose CPU profiles, resource isolation and repeated experiments to establish cause.
- **Resilience:** closed/open/half-open; concurrency generation tokens prevent stale successes closing an open circuit; trade-offs of rejecting a request.
- **Release engineering:** absolute threshold vs relative regression; quality gate blocks even when a relative change is positive but absolute SLO fails.
- **Azure:** how optional Application Insights backend exports OpenTelemetry spans; how to investigate AppRequests and AppDependencies with KQL; avoid claiming actual Azure deployment unless you deploy it.
- **Testing:** boundaries, transport errors, concurrency and migration tests, deterministic unit tests vs end-to-end benchmarks.

Study each module, reproduce the results on your machine, then speak from your own experience. An employer can assess your understanding; generated code alone does not guarantee an interview.

## Suggested GitHub presentation

- Pin this repository along with DataLineage AI. Add the measured result summary near the top of the README.
- Upload a short personal screen recording (2–3 minutes) demonstrating the failure/recovery drill and explaining one engineering decision.
- Use issues/commits to show your own work: reproduce the benchmark, improve one bottleneck, add a test, compare results.
- Share the repository with a relevant Microsoft employee or engineering recruiter, highlighting the exact role and matching requirements, not a generic request for a job.
