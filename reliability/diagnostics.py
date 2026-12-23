"""Trace-level failure attribution, SLO windows and uncertainty-aware analysis."""
from collections import defaultdict,Counter
import math
import time
import networkx as nx
from .analytics import summarize
from .config import EDGES

def wilson(successes,total,z=1.95996398454):
    if total<=0:
        return None
    if not 0<=successes<=total:
        raise ValueError("success count outside range")
    p=successes/total
    center=(p+z*z/(2*total))/(1+z*z/total)
    half=z*math.sqrt(p*(1-p)/total+z*z/(4*total**2))/(1+z*z/total)
    return {"low_pct":round(100*max(0,center-half),3),"high_pct":round(100*min(1,center+half),3)}

def slo_windows(spans, now=None, objective=.99, latency_ms=500, windows=(1,5,15,60)):
    if not 0<objective<1:
        raise ValueError("objective must be between zero and one")
    now=time.time() if now is None else now
    output=[]
    gateway=[r for r in spans if r["source"]=="gateway"]
    for minutes in windows:
        subset=[r for r in gateway if now-minutes*60<=r["ts"]<=now]
        good=sum(r["status"]<400 and r["duration_ms"]<=latency_ms for r in subset)
        total=len(subset)
        bad=total-good
        rate=bad/total if total else None
        output.append({"minutes":minutes,"count":total,"good":good,"bad":bad,
                       "sli_pct":round(good/total*100,3) if total else None,
                       "burn_rate":round(rate/(1-objective),3) if total else None,
                       "confidence_95":wilson(good,total)})
    return output

def investigate_trace(spans):
    if not spans:
        return {"state":"unknown","missing_edges":[],"failure_origin":[],"timeline":[],"root_request_ms":None}
    graph=nx.DiGraph()
    graph.add_edges_from((r["source"],r["target"]) for r in spans)
    failed=[r for r in spans if r["status"]>=400]
    origins=[]
    # Failing dependency with no observed failed downstream call: causal lead, not proof.
    for row in failed:
        target=row["target"]
        if not any(f["source"]==target for f in failed):
            origins.append({"source":row["source"],"target":target,"status":row["status"],
                            "error_kind":row.get("error_kind"),"duration_ms":row["duration_ms"]})
    roots=[r for r in spans if r["source"]=="gateway"]
    root=roots[0] if len(roots)==1 else None
    expected=set()
    if root:
        expected.add(("gateway",root["target"]))
        if root["target"]=="orders" and root["status"]<400:
            expected.update([("orders","inventory"),("orders","payments")])
    missing=sorted(expected-set(graph.edges))
    starts=[r.get("started_ts") for r in spans if r.get("started_ts") is not None]
    zero=min(starts) if starts else None
    timeline=[]
    for r in sorted(spans,key=lambda x:(x.get("started_ts") or x["ts"])):
        start=r.get("started_ts")
        timeline.append({"source":r["source"],"target":r["target"],"status":r["status"],
                         "start_ms":round((start-zero)*1000,2) if zero is not None and start is not None else None,
                         "duration_ms":r["duration_ms"],"error_kind":r.get("error_kind")})
    return {"state":"partial" if root is None or missing else "failed" if root["status"]>=400 else "healthy",
            "missing_edges":[list(e) for e in missing],"failure_origin":origins,"timeline":timeline,
            "root_request_ms":root["duration_ms"] if root else None,
            "note":"Child durations are nested; do not add them to gateway duration. Missing downstream calls during failure may be legitimate short circuiting."}

def incident_summary(spans):
    traces=defaultdict(list)
    for row in spans:
        traces[row["trace_id"]].append(row)
    origins=Counter()
    partial=0
    failed=0
    for rows in traces.values():
        diagnosis=investigate_trace(rows)
        partial+=diagnosis["state"]=="partial"
        failed+=diagnosis["state"]=="failed"
        if diagnosis["state"]=="failed":
            for lead in diagnosis["failure_origin"]:
                origins[(lead["source"],lead["target"],lead["error_kind"] or "http_error")]+=1
    return {"traces":len(traces),"failed_root_traces":failed,"partial_traces":partial,
            "failure_leads":[{"source":s,"target":t,"kind":k,"count":n} for (s,t,k),n in origins.most_common(5)],
            "note":"Evidence-backed failure leads based on observed failure chains; not proof of underlying cause."}

def endpoint_metrics(spans,window_seconds):
    edges=defaultdict(list)
    for row in spans:
        if row["source"]=="gateway":
            edges[row["target"]].append(row)
    return [{"endpoint":"/api/"+target,**summarize(rows,window_seconds)} for target,rows in sorted(edges.items())]
