# CloudReliability AI — Windows & Device Fundamentals Edition
**V3.1 — Distributed reliability and read-only Windows device diagnostics lab**

A reproducible software engineering portfolio project. It intentionally uses synthetic service journeys and real local benchmarks, not fabricated metrics. V2 turns a simple Locust/NetworkX demo into an investigation workbench: measure, diagnose, change, compare, validate.

**Latest release recheck:** [V3.1 independent QA report](docs/RECHECK_2026_12_23.md) (23 December 2026).

**Start here:** read [the verification report](VERIFICATION.md), [engineering case study](docs/ENGINEERING_CASE_STUDY.md), and [demo and interview guide](docs/DEMO_AND_INTERVIEW.md).

## New Windows-device diagnostics extension

This edition adds a local OS/process telemetry collector, optional Windows System event-log aggregation, per-device and fleet summaries, and a measured application-level CPU optimization exercise. The original reliability lab is retained.

    python scripts/device_profile.py --seconds 10 --interval 0.5 --device-id my-windows-lab --windows-events --output data/device-profile.json
    python scripts/device_workload.py --output data/device-workload.json

Open the dashboard and reload **Device fundamentals**. Missing sensors and restricted event-log access are reported as unavailable. Read [Windows guide](docs/WINDOWS_DEVICE_FUNDAMENTALS.md), [role alignment](docs/MICROSOFT_ROLE_ALIGNMENT.md), and [final QA](docs/FINAL_QA.md). Linux profiling verified; Windows event query tested via mocks. Real Windows ETW/battery tests need your own Windows PC. No kernel or driver changes.

## Measured local engineering evidence

| Experiment | Recorded result |
|---|---|
| End-to-end 50-user paired trial | Error rate 55.13% → 0.26%; throughput 16.49 → 20.70 req/s |
| Persistence microbenchmark | 15.28× median committed synthetic-span throughput, 3 paired repeats |
| Small CI smoke gate | 104 requests, 0 failures, 160 ms P95, PASS |
| Failure-recovery drill | Breaker opened after three failures and recovered ~4.9 s after reset |
| Automated validation | 134 passing tests (V3.1) |

The 50-user run **still fails** the absolute P95 gate (3,800 ms versus 1,000 ms target). These are local measurements taken in a build environment. The microbenchmark is isolated storage throughput, not HTTP throughput; rerun before generalizing. Raw CSVs and JSON evidence are contained in benchmarks/; see VERIFICATION.md for failed initial hypothesis, limitations and checks.

## What is implemented

| Capability | Implementation |
|---|---|
| Load/stress testing | Real Locust user journeys; baseline, load, stress, spike, endurance presets; bounded local run controller |
| Distributed services | Five independent FastAPI processes, synthetic user and order journeys |
| NetworkX dependency graph | Observed directed edges, upstream callers, possible cascading failure impact, cycle detection, estimated P95-weighted critical path |
| Correlated traces | Timestamped per-call events, failure-type evidence, root request duration, child timing bars |
| Resilience | Delay/HTTP 503 fault injection; closed/open/half-open circuit breaker with generation tokens and single recovery probe |
| Telemetry pipeline | Bounded async emitter and HTTP batching; bounded single SQLite batch writer, explicit accepted/sent/committed/rejected/pending counters |
| Statistical analysis | Mean, P50/P95/P99, throughput, error rate, anomaly threshold, per-endpoint measures, Wilson confidence intervals, example multi-window SLO burn rate |
| Regression gates | Locust CSV parsing, comparable workload checks, samples, absolute error/P95 targets, relative latency/throughput limits, telemetry integrity |
| Observability | Live dashboard, CSV export, Prometheus counters/histograms + alert rules; optional Grafana, Jaeger/OTLP or Azure Monitor Application Insights |
| Engineering workflow | Pytest, independent smoke and chaos drills, repeated synthetic persistence microbenchmark, GitHub Actions and Azure Pipelines configuration |

## Architecture

```mermaid
flowchart LR
  Locust --> Gateway
  Gateway --> Users
  Gateway --> Orders
  Orders --> Inventory
  Orders --> Payments
  Orders -. bounded emitter .-> BatchAPI[Telemetry batch API]
  Gateway -. gateway events .-> Queue[Bounded event queue]
  BatchAPI --> Queue
  Queue --> Writer[Single batch writer]
  Writer --> DB[(SQLite WAL)]
  DB --> Analytics[NetworkX and statistical analytics]
  Analytics --> Dashboard
  Locust --> CSV[Raw benchmark CSV]
  CSV --> Gate[Quality gate]
  Gateway --> Prometheus
  Prometheus --> Grafana
  Gateway -. optional OTLP .-> Jaeger
  Orders -. optional Azure exporter .-> Azure[Azure Monitor]
```

The dependency graph is discovered from local observed call events. Optional tracing exporters create separate correlated OTLP traces. Only one tracing backend is enabled at a time.

## Quick start (Windows)

Extract the ZIP and open PowerShell in the directory containing requirements.txt.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-tested.txt
python -m pytest -q
python scripts/start.py
```

If PowerShell blocks environment activation, use `.\.venv\Scripts\python.exe` for pip, tests and start.py; there is no need to change security policy. On macOS/Linux use `source .venv/bin/activate`.

Open **http://127.0.0.1:8000**. Ctrl+C stops the local services.

### Demo the failure investigation

1. Generate traffic. Observe gateway→users, gateway→orders, orders→inventory and orders→payments.
2. Select payments; apply a fault with HTTP 503 and delay. Generate traffic until the breaker opens.
3. Observe failure propagation and failure leads. Inspect blast radius and click a trace ID.
4. Reset payments, wait the five-second breaker cooldown, then generate traffic to recover.
5. Look at multi-window SLI, burn rate and confidence interval; export telemetry CSV.
6. Run a real baseline or load scenario from the dashboard. The dashboard reads completed Locust CSVs, not predicted results.

Independent verification in another terminal, while the services are running:

```powershell
python scripts/smoke.py
python scripts/chaos.py --output data/chaos.json
```

## Benchmark and release gate

**Stop the local stack first.** The experiment harness starts and stops its own private services, uses a fresh SQLite database per mode and collects raw evidence.

```powershell
python scripts/experiment.py --output data/repeated-comparison --users 50 --rate 10 --seconds 20
python scripts/gate.py data/repeated-comparison/buffered --baseline data/repeated-comparison/sync --output data/repeated-comparison/gate.json
python scripts/telemetry_benchmark.py --events 2000 --repeats 3 --output data/telemetry-benchmark.json
```

For a short passing-smoke candidate, use:

```powershell
python scripts/experiment.py --output data/smoke --mode buffered --users 5 --rate 5 --seconds 15
python scripts/gate.py data/smoke/buffered --min-requests 20 --max-error-pct 2 --max-p95-ms 3000
```

The gate exits **2** on failure, **0** on a pass. A relative improvement can still fail an absolute performance target. Do not use a passing short smoke gate as a claim of production capacity. The included benchmark metadata distinguishes collector-only first experiment and end-to-end buffered emitter + persistence comparison. The microbenchmark measures committed synthetic events/sec, **not HTTP throughput**.

### User-load presets (local lab defaults)

| Scenario | Users | Spawn rate | Duration |
|---|---:|---:|---:|
| Baseline | 10 | 5/s | 30 sec |
| Load | 50 | 10/s | 60 sec |
| Stress | 100 | 15/s | 90 sec |
| Spike | 10→100→10 | up to 40/s | up to 60 sec |
| Endurance | 30 | 10/s | 300 sec |

Higher user targets may fail on a laptop; increase only on authorized infrastructure. Full preset stress/spike/endurance duration is not certified by short probes.

## Observability and Azure

```bash
docker compose up --build
```

Dashboard: 8000; Jaeger: 16686; Prometheus: 9090; Grafana: 3000. All exposed endpoints bind to loopback. Provisioned dashboards and alert-rule examples are included. Default Grafana demo credentials must be changed. Docker/Jaeger/Grafana execution remains unverified unless you run it.

For optional **Azure Monitor + Application Insights** integration and KQL, see [Azure guide](docs/AZURE_MONITOR.md). The optional Bicep template creates SSH-restricted VM infrastructure; it has not been deployed or validated on Azure. Azure resources and telemetry can incur costs. Azure Pipelines configuration exists but has not been run on Azure DevOps.

## Important APIs

| Endpoint | Purpose |
|---|---|
| GET /api/overview?minutes=15 | Aggregate performance, graph, endpoint metrics |
| GET /api/diagnostics | Trace failure leads, SLO windows, collector integrity |
| GET /api/diagnostics/trace/{id} | Failure attribution, request and child timings |
| GET /api/resilience | Breaker and service emitter health |
| GET /api/device-profile | Read latest local device profile |
| GET /api/evidence | Read recorded benchmark artifacts for the dashboard |
| GET /api/collector | Accepted/persisted/pending/dropped/write failures |
| GET /api/export/telemetry.csv | Export observed event data |
| GET /api/impact/payments | NetworkX upstream blast radius |
| POST /api/spans/batch | Bounded telemetry batch ingestion |
| POST /api/fault/payments | Synthetic latency/503 injection |
| POST /api/runs/baseline | Start a local Locust scenario |
| GET /metrics | Prometheus metrics |
| GET /docs | Interactive API reference |

## Safety, limitations and methodology

This is a **local portfolio lab, not production cloud software**. Fault and load-start APIs lack authentication by design: never expose them publicly. The bounded queues are in-memory; there is no durable broker, exactly-once guarantee, replay on crash or distributed scheduler. Delivery/persistence metrics are process-lifetime counters. A successful enqueue is not a durable acknowledgement. A collector query includes at most 50,000 recent events; retention pruning occurs at startup. Compare runs only under similar workload and environments; report uncertainty. Latency anomaly detection is a transparent heuristic, not a trained AI model. Example SLO: 99% gateway calls succeed below/equal to 500 ms. Confidence intervals are indicative, not a guarantee of independent trials. The graph estimates potential failure propagation; an observed failing edge is not proof of a physical root cause.

## Publish to GitHub

Create an empty repository named CloudReliability-AI, then:

```powershell
git init
git add .
git commit -m "Build telemetry-driven cloud service reliability engineering lab"
git branch -M main
git remote add origin https://github.com/Hanishkolla/CloudReliability-AI.git
git push -u origin main
```

If a repository already exists, use your existing remote and commit V2 updates instead. Do not force-push over existing work. See RESUME.md for truthful resume phrasing and docs/DEMO_AND_INTERVIEW.md for the demo script. Review and personally reproduce the results before claiming them as your own work.
