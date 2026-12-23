"""Isolated local telemetry persistence microbenchmark.

Measures producer submission time and end-to-end drain time for identical
synthetic event sets. Does NOT measure HTTP request throughput.
"""
import argparse
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reliability.collector import Collector
from reliability.store import Store

def benchmark(mode,count):
    with tempfile.TemporaryDirectory(prefix="telemetry-bench-") as path:
        store=Store(Path(path)/"spans.sqlite")
        c=Collector(store,mode=mode,capacity=count,batch_size=128,flush_interval=.02)
        try:
            now=time.time()
            rows=[{"trace_id":f"synthetic-{i}","source":"gateway","target":"orders","duration_ms":2.5,
                   "status":200,"operation":"/work","ts":now} for i in range(count)]
            start=time.perf_counter()
            for row in rows:
                if not c.submit(row): raise RuntimeError("event rejected")
            submitted=time.perf_counter()-start
            if not c.flush(timeout=30): raise RuntimeError("drain deadline exceeded")
            drained=time.perf_counter()-start
            snapshot=c.snapshot()
            assert snapshot["persisted"]==count and snapshot["dropped"]==snapshot["write_failed"]==0
            return {"mode":mode,"events":count,"submit_s":round(submitted,6),"commit_s":round(drained,6),
                    "committed_events_per_second":round(count/drained,2),"collector":snapshot}
        finally: c.close()

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--events",type=int,default=2000)
    parser.add_argument("--repeats",type=int,default=3)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if not 100<=args.events<=20000 or not 1<=args.repeats<=10:
        parser.error("events 100-20000; repeats 1-10")
    results=[]
    for i in range(args.repeats):
        # Alternate order to reduce systematic warm-up bias.
        for mode in (("sync","buffered") if i%2==0 else ("buffered","sync")):
            row=benchmark(mode,args.events);row["repeat"]=i+1;results.append(row)
    medians={mode:round(statistics.median(r["committed_events_per_second"] for r in results if r["mode"]==mode),2) for mode in ["sync","buffered"]}
    result={"scope":"isolated SQLite persistence; synthetic spans, not HTTP traffic",
            "results":results,"median_committed_events_per_second":medians,
            "buffered_vs_sync_ratio":round(medians["buffered"]/medians["sync"],2)}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
