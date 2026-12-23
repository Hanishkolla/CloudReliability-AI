# Windows + Devices Fundamentals Software Engineer: role-to-evidence matrix

Assessment against the supplied job description, not an ATS score or hiring probability.

| Requirement | Evidence | Gap |
|---|---|---|
| Analyze device telemetry and traces | Correlated service calls, OS/process counters, pseudonymous multi-device aggregate | Real Windows ETW and enterprise fleet not verified |
| Investigate software/hardware behavior | Locust tests, NetworkX failure propagation, circuit breaker drill, system resource profiling, optional Windows event query | Personally analyze WPR/WPA trace and learn thread scheduling, memory, storage and driver behavior |
| Identify optimizations | Failed first telemetry hypothesis documented; buffered transport/persistence and matched-output CPU benchmark | Repeat controlled experiments on actual Windows hardware |
| Develop/test code across OS/application layers | Python application code, OS-backed read-only measurements, tests | Not an OS kernel, driver or firmware change |
| Deliver quality | 134 tests; regression gates, loss accounting, bug fixes, CI config | Cloud and Windows CI execution not verified; peer review required |
| Use data to validate decisions | Raw Locust data, CPU and wall-time trials, SLO and percentiles, failed P95 gate preserved | Reproduce in your own hardware context |
| Collaborate with teams | Architecture and runbook | Solo portfolio is not evidence of collaboration; seek code review |
| Windows internals and power | Optional System event aggregation, CPU/RAM/storage/battery sensor observation, WPR/WPA and powercfg practice guide | No native Windows or controlled battery-life benchmark yet |
| Bachelor's degree/coding | User's B.Tech and Python coding project experience | Demonstrate independent coding/DSA and debugging |

## Three-session action plan

1. On your Windows machine, rerun the tests, collect your own short device profile, and check unsupported sensors honestly.
2. Record a WPR ETL, investigate it in WPA, write a short issue/evidence/optimization note, or document permission/tool limitations.
3. Commit your own measurable improvement, request peer review, and record a two-minute demo explaining one measured finding. Share the repo with a relevant recruiter or Windows engineer.

The role's preferred Windows skills are more important than adding more generic cloud frameworks. A project improves the evidence but cannot guarantee an interview.
