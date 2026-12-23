"""Read-only system/process telemetry with explicit unsupported-sensor values.

Does not read file contents, environment secrets, usernames, serial numbers,
hostnames, command lines, or process names. Process metrics refer to this tool.
"""
import platform
import time
from datetime import datetime,timezone
import math
import psutil

def inventory():
    return {"os_family":platform.system(),"release":platform.release(),
            "architecture":platform.machine(),"logical_cpus":psutil.cpu_count(logical=True),
            "physical_cpus":psutil.cpu_count(logical=False),
            "total_memory_bytes":psutil.virtual_memory().total}

def battery_status():
    provider=getattr(psutil,"sensors_battery",None)
    try:
        b=provider() if provider else None
    except (OSError,psutil.Error,NotImplementedError):
        b=None
    if b is None:
        return {"available":False,"percent":None,"plugged_in":None}
    percent=float(b.percent)
    if not math.isfinite(percent) or not 0<=percent<=100:
        return {"available":False,"percent":None,"plugged_in":None}
    return {"available":True,"percent":percent,"plugged_in":bool(b.power_plugged) if b.power_plugged is not None else None}

def disk_snapshot():
    try:
        d=psutil.disk_io_counters()
        return (d.read_bytes,d.write_bytes) if d else None
    except (OSError,psutil.Error,NotImplementedError):
        return None

def disk_delta(before,after,seconds):
    if before is None or after is None or not math.isfinite(seconds) or seconds<=0:
        return {"read_bytes_per_s":None,"write_bytes_per_s":None}
    values=[b-a for a,b in zip(before,after)]
    # Counter reset or device topology change: not valid as a rate.
    return {"read_bytes_per_s":round(values[0]/seconds,1) if values[0]>=0 else None,
            "write_bytes_per_s":round(values[1]/seconds,1) if values[1]>=0 else None}

def sample_device(seconds=10,interval=1,device_id="local-lab"):
    if not math.isfinite(seconds) or not math.isfinite(interval) or not .1<=interval<=10 or not interval<=seconds<=300:
        raise ValueError("require 0.1..10-second interval and duration <= 300 seconds")
    if not device_id or len(device_id)>64 or not all(c.isalnum() or c in "-_" for c in device_id):
        raise ValueError("device ID must be a pseudonymous alphanumeric label")
    proc=psutil.Process()
    psutil.cpu_percent(None)
    proc.cpu_percent(None)
    previous_disk=disk_snapshot()
    started=previous=time.monotonic()
    deadline=started+seconds
    rows=[]
    while True:
        remaining=deadline-time.monotonic()
        if remaining<=0:
            break
        time.sleep(min(interval,remaining))
        now=time.monotonic()
        disk=disk_snapshot()
        memory=psutil.virtual_memory()
        rows.append({"timestamp_utc":datetime.now(timezone.utc).isoformat(),
                     "elapsed_s":round(now-started,4),"sample_interval_s":round(now-previous,4),
                     "system_cpu_pct":psutil.cpu_percent(None),
                     "memory_used_pct":memory.percent,"available_memory_bytes":memory.available,
                     "collector_process_cpu_pct":proc.cpu_percent(None),
                     "collector_process_rss_bytes":proc.memory_info().rss,
                     **disk_delta(previous_disk,disk,now-previous),"battery":battery_status()})
        previous_disk=disk
        previous=now
    return {"schema_version":1,"device_id":device_id,"inventory":inventory(),"samples":rows,
            "scope":"read-only system counters visible to the current OS/container; process counters are collector-only"}
