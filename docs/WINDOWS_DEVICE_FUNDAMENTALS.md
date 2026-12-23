# Windows + Devices Fundamentals extension

The supplied Microsoft role emphasizes telemetry from devices, debugging, optimization, and hardware/OS/application interaction. This edition adds a read-only device diagnostics workflow alongside the service reliability lab.

## Collect real device telemetry on your Windows PC

From the project folder, in the activated Python environment:

    python scripts/device_profile.py --seconds 10 --interval 0.5 --device-id my-windows-lab --windows-events --output data/device-profile.json

Open the dashboard (python scripts/start.py; http://127.0.0.1:8000). The Device fundamentals panel reads the fixed local capture data/device-profile.json. Click Reload profile after collecting new data; you can also inspect the JSON directly.

The sampler measures real system CPU activity, memory usage and available memory, disk I/O byte rates calculated from cumulative counters, and utilization/resident memory of the collector process. It records OS family/release, architecture and CPU counts. Process CPU percentages may exceed 100% on a multi-core system; this is not system-wide CPU. In containers, the counters may be host-visible rather than physically isolated device readings.

Battery charge percentage and AC status are recorded only if a battery sensor exists. Unavailable is not zero. Charge changes are not watts, energy or a battery-life forecast. The Windows event adapter reads a bounded sample of System critical/error/warning events and aggregates only provider, event ID, level and count. No event messages, hostnames, serial numbers, usernames, command lines or file contents are exported. Query access can be restricted; an unavailable state is reported instead of requesting elevation. The query cap may truncate the window. Severity counts identify leads, not proof of an underlying hardware issue.

## Compare multiple devices

Collect with unique pseudonymous IDs on separate authorized devices; aggregate locally:

    python scripts/device_profile.py --fleet data/laptop-a.json data/laptop-b.json --output data/fleet-summary.json

This produces per-device summaries and equal-weighted OS-group statistics. It does not constitute an actual enterprise fleet deployment or upload telemetry.

## Application optimization experiment

    python scripts/device_workload.py --events 100000 --groups 100 --repeats 3 --output data/device-workload.json

The reference repeatedly scans all events per component (O(n*g)); the optimized code uses one-pass dictionary aggregation (O(n+g)). Outputs must be identical. Three paired runs measure application wall and OS process CPU time plus before/after RSS. This is synthetic application-layer optimization, not a kernel, firmware, device driver or measured battery optimization. RSS endpoints are not peak memory. CPU time is not power.

## Manual Windows Performance Recorder/Analyzer exercise

On a Windows PC you administer, use Microsoft's Windows Performance Recorder (WPR) and Windows Performance Analyzer (WPA) from the Windows Performance Toolkit. Check WPR availability and do not disrupt someone else's active recording:

    wpr -profiles
    wpr -status

If GeneralProfile is listed, no other recording is running, and your permissions allow it, create data folder then record a short trace:

    wpr -start GeneralProfile -filemode
    python scripts/device_workload.py --output data/device-workload.json
    wpr -stop data/device-workload.etl

If this profile is unavailable, select a supported profile in WPR or the GUI. Stop your own trace promptly to avoid a large ETL. In WPA, inspect recorded CPU Usage (Sampled), Disk I/O and other available views; correlate the workload process and time interval with application output. Compare equivalent workload runs under similar conditions. Write a concise investigation note describing evidence, hypothesis, measurement and limitations. The project does not automatically capture or parse ETW. Review sensitive contents before sharing any traces.

Official WPR options: https://learn.microsoft.com/en-us/windows-hardware/test/wpt/wpr-command-line-options

## Manual battery investigation

On a battery-powered Windows PC, with data folder created:

    powercfg /batteryreport /output data/battery-report.html

The report can include device-specific information; keep it private. Compare power source, screen brightness, thermal state, background tasks and workload under controlled conditions. Do not claim energy or battery life savings from a brief charge percentage reading. The project does not change power settings, drivers, firmware or registry.

Official powercfg: https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/powercfg-command-line-options
Get-WinEvent filtering: https://learn.microsoft.com/en-us/powershell/scripting/samples/creating-get-winevent-queries-with-filterhashtable

## Verification scope

Real Linux OS/process counters and application experiments verified in build environment. Windows event response handling tested via mocks. Native Windows behavior, battery sensors, WPR/WPA not verified on a Windows PC. The GitHub Windows CI runner is configured but has not executed. Personally collect and analyze a Windows trace before claiming Windows-specific hands-on skills.
