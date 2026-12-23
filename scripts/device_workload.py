"""Real controlled per-process application optimization experiment.

Aggregate event records repeatedly (reference implementation) vs one-pass
dictionary aggregation, comparing exactly equivalent outputs. OS-reported
CPU time, wall time and process RSS are collected. This is a synthetic
application-layer computation, not Windows kernel or measured power optimization.
"""
import argparse
import json
import os
import statistics
import sys
import time
import psutil
from pathlib import Path

def reference(rows,keys):
    return {key:sum(value for name,value in rows if name==key) for key in keys}

def optimized(rows,keys):
    result=dict.fromkeys(keys,0)
    for key,value in rows: result[key]+=value
    return result

def measure(fn,rows,keys):
    proc=psutil.Process()
    rss_before=proc.memory_info().rss
    cpu_before=proc.cpu_times()
    start=time.perf_counter()
    result=fn(rows,keys)
    elapsed=time.perf_counter()-start
    cpu_after=proc.cpu_times()
    return result,{"wall_ms":round(elapsed*1000,4),
                   "process_cpu_ms":round(((cpu_after.user+cpu_after.system)-(cpu_before.user+cpu_before.system))*1000,4),
                   "rss_before_bytes":rss_before,"rss_after_bytes":proc.memory_info().rss}

def experiment(events=100000,groups=100,repeats=3):
    if not 1000<=events<=500000 or not 2<=groups<=500 or not 1<=repeats<=10:
        raise ValueError("events 1k..500k; groups 2..500; repeats 1..10")
    keys=[f"component-{i}" for i in range(groups)]
    rows=[(keys[i%groups],i%97) for i in range(events)]
    expected=reference(rows,keys)
    assert optimized(rows,keys)==expected
    trials=[]
    for i in range(repeats):
        for name,fn in ((("reference",reference),("optimized",optimized)) if i%2==0 else (("optimized",optimized),("reference",reference))):
            result,metric=measure(fn,rows,keys)
            if result!=expected: raise AssertionError("optimization changed result")
            trials.append({"mode":name,"repeat":i+1,**metric})
    medians={name:{
        "wall_ms":round(statistics.median(r["wall_ms"] for r in trials if r["mode"]==name),4),
        "process_cpu_ms":round(statistics.median(r["process_cpu_ms"] for r in trials if r["mode"]==name),4),
    } for name in ("reference","optimized")}
    new=medians["optimized"]["wall_ms"]
    return {"scope":"synthetic application aggregation; NOT OS kernel or battery optimization","events":events,
            "groups":groups,"repeats":repeats,"same_output":True,"trials":trials,"medians":medians,
            "wall_time_ratio":round(medians["reference"]["wall_ms"]/new,3) if new>0 else None,
            "note":"Process RSS endpoint snapshots are not peak memory. CPU time resolution may be coarse; no power measurements."}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--events",type=int,default=100000)
    p.add_argument("--groups",type=int,default=100)
    p.add_argument("--repeats",type=int,default=3)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    result=experiment(args.events,args.groups,args.repeats)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result["medians"],indent=2))
