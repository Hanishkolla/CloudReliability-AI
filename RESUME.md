# Resume project entry — Windows + Devices Fundamentals application

**CloudReliability AI — Distributed Reliability & Device Diagnostics**  
Python, FastAPI, Locust, NetworkX, psutil, SQLite, OpenTelemetry, Prometheus, Pytest

- Built a five-service FastAPI reliability lab with Locust workloads and NetworkX-based service dependency mapping, upstream failure-impact analysis and cycle/critical path detection.
- Designed bounded asynchronous telemetry delivery and batched persistence with integrity counters, trace-level failure attribution, per-endpoint latency percentiles, SLO burn rates and confidence intervals.
- Added read-only CPU, memory, disk I/O and process telemetry with optional Windows System-event aggregation, unavailable-sensor handling and per-device statistical summaries. Windows execution and ETW analysis still require verification.
- Implemented fault injection and a three-state circuit breaker, 134 passing automated tests and reproducible performance release gates to identify and prevent reliability regressions.

Optional Azure bullet only after personally running the integration: instrumented FastAPI and HTTPX for distributed tracing in Application Insights and investigated requests and dependencies using KQL. The exporter and queries are provided but actual cloud delivery is not verified.

Keep the bullets concise and truthfully explain your role. Add measured figures from VERIFICATION.md only once you independently reproduce and understand each result. The CLI and tests were run in the build environment, not on your computer. Avoid fabricated ATS scores, production claims or guarantees of getting an interview.

## Recommended resume project order

1. CloudReliability AI — directly relevant to telemetry, debugging, dependency graphs, load testing and reliability.
2. DataLineage AI — preserve original verified metrics (380+ tests in the supplied resume) and existing project details.
3. Lakehouse project — only describe completed functionality; omit or label in development.

The strongest interview evidence is a real, understandable engineering case study, not a long list of frameworks.

### Evidence-driven bullet (stronger after personal reproduction)

- Compared inline/synchronous against buffered/batched telemetry in a controlled 50-user local Locust experiment, reducing observed request error rate from 55.13% to 0.26%; documented the remaining P95 gate failure and follow-up profiling plan.
- Achieved 15.28× median committed telemetry event throughput in a three-repeat isolated SQLite persistence benchmark (2,000 synthetic events per trial; no observed drops).

These claims describe particular local tests only, not production reliability. Rerun on your hardware and substitute your own measurements.

## After personally running on Windows
Add verified Windows WPR/WPA investigation and actual CPU/memory measurements. Do not claim Windows kernel/firmware/driver or battery-life optimization.
