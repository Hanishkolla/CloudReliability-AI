"""Aggregate device telemetry without inventing unavailable measurements."""
import math
import statistics
from collections import defaultdict
from reliability.analytics import percentile

def finite(values):
    output=[]
    for value in values:
        if type(value) not in (int,float):
            continue
        try: number=float(value)
        except OverflowError: continue
        if math.isfinite(number):
            output.append(number)
    return output

def describe(values):
    clean=finite(values)
    if not clean:
        return {"count":0,"mean":None,"p95":None,"max":None}
    return {"count":len(clean),"mean":round(statistics.mean(clean),3),
            "p95":percentile(clean,.95),"max":round(max(clean),3)}

METRICS=("system_cpu_pct","memory_used_pct","available_memory_bytes","collector_process_cpu_pct",
         "collector_process_rss_bytes","read_bytes_per_s","write_bytes_per_s")

def summarize_device(capture):
    if not isinstance(capture,dict) or not isinstance(capture.get("inventory",{}),dict):
        raise ValueError("invalid device capture")
    rows=capture.get("samples")
    if not isinstance(rows,list) or len(rows)>10000 or not all(isinstance(r,dict) for r in rows):
        raise ValueError("invalid device samples")
    metrics={}
    for name in METRICS:
        values=finite([r.get(name) for r in rows])
        # CPU for an individual process can exceed 100% across cores.
        values=[v for v in values if v>=0 and (name not in ("system_cpu_pct","memory_used_pct") or v<=100)]
        metrics[name]=describe(values)
    battery=[r.get("battery") for r in rows if isinstance(r.get("battery"),dict) and r["battery"].get("available") is True]
    charge=[v for v in finite([b.get("percent") for b in battery]) if 0<=v<=100]
    plugged=[b.get("plugged_in") for b in battery if isinstance(b.get("plugged_in"),bool)]
    return {"device_id":capture.get("device_id"),"os":capture.get("inventory",{}).get("os_family"),
            "sample_count":len(rows),"metrics":metrics,"battery":{
                "available_samples":len(charge),"charge_pct":describe(charge),
                "observed_charge_change_percentage_points":round(charge[-1]-charge[0],3) if len(charge)>1 else None,
                "power_source_changed":len(set(plugged))>1 if plugged else None,
                "note":"Charge percentage is not electrical power (watts); short readings cannot establish battery life."}}

def summarize_fleet(captures):
    """Per-device summaries, aggregate equally weighted device means by OS."""
    grouped=defaultdict(list)
    seen=set()
    output=[]
    for capture in captures:
        if not isinstance(capture,dict): raise ValueError("invalid capture")
        key=capture.get("device_id")
        if not isinstance(key,str) or not key or key in seen:
            raise ValueError("use unique pseudonymous device_id values")
        seen.add(key)
        item=summarize_device(capture)
        output.append(item)
        grouped[item["os"] or "unknown"].append(item)
    groups=[]
    for name,items in sorted(grouped.items()):
        groups.append({"os":name,"devices":len(items),
                       "cpu_device_mean":describe([i["metrics"]["system_cpu_pct"]["mean"] for i in items]),
                       "memory_device_mean":describe([i["metrics"]["memory_used_pct"]["mean"] for i in items])})
    return {"device_count":len(output),"devices":output,"os_groups":groups,
            "note":"One equally weighted summary per pseudonymous device. These are local or user-supplied captures, not enterprise fleet telemetry."}
