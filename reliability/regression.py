"""Reproducible release-gate checks against actual Locust CSV artifacts."""
import csv
import json
import math
from pathlib import Path
from .jsonio import load_json

METRIC_KEYS=("Request Count","Failure Count","Requests/s","Average Response Time","95%","99%")
MATCH_FIELDS=("users","spawn_rate","duration_s","workload")

def read_stats(path):
    with Path(path).open(newline="",encoding="utf-8-sig") as file:
        row=next((r for r in csv.DictReader(file) if r.get("Name")=="Aggregated"),None)
    if not row:
        raise ValueError("Locust aggregate row missing")
    metrics={key:float(row[key]) for key in METRIC_KEYS}
    if any(not math.isfinite(v) or v<0 for v in metrics.values()):
        raise ValueError("invalid benchmark metrics")
    if metrics["99%"]<metrics["95%"]:
        raise ValueError("P99 latency is lower than P95")
    if metrics["Failure Count"]>metrics["Request Count"]:
        raise ValueError("failure count exceeds total")
    if metrics["Request Count"] % 1 or metrics["Failure Count"] % 1:
        raise ValueError("non-integer request counts")
    return {"requests":int(metrics["Request Count"]),"failures":int(metrics["Failure Count"]),
            "rps":round(metrics["Requests/s"],3),"mean_ms":round(metrics["Average Response Time"],3),
            "p95_ms":metrics["95%"],"p99_ms":metrics["99%"],
            "error_pct":round(100*metrics["Failure Count"]/metrics["Request Count"],4) if metrics["Request Count"] else None}

def load_run(directory):
    path=Path(directory)
    metadata=load_json(path/"experiment.json")
    return {"metadata":metadata,"metrics":read_stats(path/"results_stats.csv")}

def evaluate(candidate,baseline=None,*,min_requests=30,max_error_pct=1,max_p95_ms=1000,max_p95_regression_pct=20,max_rps_regression_pct=15):
    if type(min_requests) is not int or min_requests<1:
        raise ValueError("min_requests must be a positive integer")
    for name,value in (("error threshold",max_error_pct),("P95 limit",max_p95_ms),
                       ("P95 regression limit",max_p95_regression_pct),("throughput regression limit",max_rps_regression_pct)):
        if type(value) not in (int,float) or not math.isfinite(value) or value<0:
            raise ValueError(f"{name} must be finite and nonnegative")
    if max_error_pct>100 or max_rps_regression_pct>100:
        raise ValueError("percentage threshold exceeds 100")
    metrics=candidate["metrics"]
    checks=[]
    def check(name,passed,actual,limit):
        checks.append({"name":name,"passed":bool(passed),"actual":actual,"limit":limit})
    check("minimum sample",metrics["requests"]>=min_requests,metrics["requests"],min_requests)
    check("error rate",metrics["error_pct"] is not None and metrics["error_pct"]<=max_error_pct,metrics["error_pct"],max_error_pct)
    check("P95 latency",metrics["p95_ms"]<=max_p95_ms,metrics["p95_ms"],max_p95_ms)
    def delivery_check(key,name,fields):
        source=candidate["metadata"].get(key)
        # Historical artifacts may predate a transport. End-to-end captures must include both.
        if key not in candidate["metadata"] and candidate["metadata"].get("architecture")!="end-to-end":
            return
        valid=isinstance(source,dict) and all(type(source.get(k)) is int and source[k]>=0 for k in fields)
        values={k:source[k] for k in fields} if valid else "unavailable or incomplete"
        check(name,valid and all(source[k]==0 for k in fields),values,0)
    delivery_check("collector","telemetry delivery",("dropped","write_failed","pending"))
    delivery_check("emitter","service telemetry delivery",("dropped","failed","pending"))
    if baseline:
        metadata=(candidate["metadata"],baseline["metadata"])
        comparable=all(k in metadata[0] and k in metadata[1] and metadata[0][k]==metadata[1][k] for k in MATCH_FIELDS)
        check("workload comparability",comparable,{"candidate":{k:metadata[0].get(k) for k in MATCH_FIELDS},"baseline":{k:metadata[1].get(k) for k in MATCH_FIELDS}},"same workload")
        old=baseline["metrics"]
        check("baseline sample",old["requests"]>=min_requests,old["requests"],min_requests)
        if comparable:
            if old["p95_ms"]>0:
                delta=(metrics["p95_ms"]/old["p95_ms"]-1)*100
                check("P95 regression",delta<=max_p95_regression_pct,round(delta,3),max_p95_regression_pct)
            else:
                check("P95 regression",False,None,max_p95_regression_pct)
            if old["rps"]>0:
                decline=(1-metrics["rps"]/old["rps"])*100
                check("throughput regression",decline<=max_rps_regression_pct,round(decline,3),max_rps_regression_pct)
            else:
                check("throughput regression",False,None,max_rps_regression_pct)
    return {"verdict":"PASS" if all(c["passed"] for c in checks) else "FAIL","checks":checks,
            "metrics":metrics,"baseline_metrics":baseline["metrics"] if baseline else None}
