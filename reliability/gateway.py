"""Local-only demo API, telemetry collector and dashboard."""
import time
import os
import asyncio
import csv
import json
import io
from contextlib import asynccontextmanager
from uuid import uuid4
from typing import Literal
import httpx
from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST, REGISTRY
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily
from .config import ROOT, DATA, URLS, TIMEOUT
from .store import Store
from .jsonio import load_json
from .collector import Collector
from .diagnostics import incident_summary, investigate_trace, slo_windows, endpoint_metrics
from .analytics import summarize, anomalies, trends
from .graph import analyze, impact
from .runs import PRESETS, read_runs, start_run, shutdown_runs
from device_fundamentals.analysis import summarize_device
from .instrumentation import configure
from .http_validation import configure_validation

store=Store()
calls=Counter("reliability_service_calls_total","Observed calls",["source","target","outcome"])
latency=Histogram("reliability_service_call_seconds","Observed call latency",["source","target"],buckets=(.005,.01,.025,.05,.1,.25,.5,1,2,3,5))
Service=Literal["gateway","users","orders","inventory","payments"]

@asynccontextmanager
async def lifespan(app):
    store.prune()
    app.state.collector=Collector(store,mode=os.getenv("TELEMETRY_MODE","buffered"))
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT,trust_env=False) as client:
            app.state.client=client
            yield
    finally:
        await asyncio.to_thread(shutdown_runs)
        app.state.collector.close()

app=FastAPI(title="CloudReliability AI",version="3.1.0",lifespan=lifespan)
configure_validation(app)
class TelemetryMetrics:
    def collect(self):
        collector=getattr(app.state,"collector",None)
        if collector is None:
            return
        snapshot=collector.snapshot()
        counter=CounterMetricFamily("reliability_telemetry_events","Telemetry events since process start",labels=["state"])
        for key in ("accepted","persisted","dropped","write_failed"):
            counter.add_metric([key],snapshot[key])
        pending=GaugeMetricFamily("reliability_telemetry_pending","Accepted events not yet committed or failed",value=snapshot["pending"])
        yield counter
        yield pending

REGISTRY.register(TelemetryMetrics())
configure(app,"gateway")
app.mount("/static",StaticFiles(directory=ROOT/"frontend"),name="static")

class Span(BaseModel):
    trace_id: str=Field(min_length=1,max_length=100)
    source: Service
    target: Service
    duration_ms: float=Field(ge=0,le=120000,allow_inf_nan=False)
    status: int=Field(ge=100,le=599)
    operation: str=Field(min_length=1,max_length=120)
    started_ts: float | None=Field(default=None,ge=0,le=253402300799,allow_inf_nan=False)
    error_kind: str | None=Field(default=None,max_length=100)

class SpanBatch(BaseModel):
    events: list[Span]=Field(min_length=1,max_length=128)

class Fault(BaseModel):
    latency_ms: int=Field(default=0,ge=0,le=2500)
    fail: bool=False

def record(span):
    accepted=app.state.collector.submit(span)
    calls.labels(span["source"],span["target"],"error" if span["status"]>=400 else "success").inc()
    latency.labels(span["source"],span["target"]).observe(span["duration_ms"]/1000)
    return accepted

@app.get("/")
def home():
    return FileResponse(ROOT/"frontend/index.html")

@app.get("/health")
def health():
    return {"status":"ok"}

@app.post("/api/spans",status_code=201)
async def ingest(span:Span):
    if span.source==span.target:
        raise HTTPException(422,"Self-edges are not accepted by the demo collector")
    accepted = await asyncio.to_thread(record,span.model_dump()) if app.state.collector.mode=="sync" else record(span.model_dump())
    if not accepted:
        raise HTTPException(503,"Telemetry collector rejected event")
    return {"received":True}

@app.post("/api/spans/batch")
async def ingest_batch(batch:SpanBatch):
    if any(span.source==span.target for span in batch.events):
        raise HTTPException(422,"Self-edges are not accepted")
    def collect():
        return sum(bool(record(span.model_dump())) for span in batch.events)
    accepted=await asyncio.to_thread(collect) if app.state.collector.mode=="sync" else collect()
    return {"accepted":accepted,"rejected":len(batch.events)-accepted}

async def perform(target):
    trace_id=str(uuid4())
    start=time.perf_counter()
    started_ts=time.time()
    error_kind=None
    status=503
    result=None
    try:
        response=await app.state.client.get(URLS[target]+"/work",headers={"X-Trace-ID":trace_id})
        status=response.status_code
        result=response.json()
        if status>=400: error_kind="downstream_http_error"
    except httpx.TimeoutException:
        status=503
        error_kind="timeout"
    except (httpx.HTTPError,ValueError):
        status=503
        error_kind="transport_error"
    finally:
        record({"trace_id":trace_id,"source":"gateway","target":target,"duration_ms":round((time.perf_counter()-start)*1000,3),"status":status,"operation":"/work","started_ts":started_ts,"error_kind":error_kind})
    if status>=400:
        raise HTTPException(503,{"message":f"{target} unavailable","trace_id":trace_id})
    return {"trace_id":trace_id,"data":result}

@app.get("/api/users")
async def users():
    return await perform("users")

@app.get("/api/orders")
async def orders():
    return await perform("orders")

@app.get("/api/overview")
def overview(minutes:int=Query(60,ge=1,le=120)):
    spans=store.recent(minutes)
    gateway=[s for s in spans if s["source"]=="gateway"]
    graph=analyze(spans,minutes*60)
    errors=[e for e in graph["edges"] if e["errors"]]
    # Prefer deepest failing dependency as an investigation lead, not proof.
    errors.sort(key=lambda e: (-len(impact(spans,e["target"])["affected_callers"]),-e["error_rate"],e["target"]))
    return {"window_minutes":minutes,"summary":summarize(gateway,minutes*60),"graph":graph,
            "anomalies":anomalies(spans),"trends":trends(gateway),"latest_spans":list(reversed(spans[-30:])),
            "suspected_root_causes":errors[:3],"sample_limit":50000,"endpoints":endpoint_metrics(spans,minutes*60),"collector":app.state.collector.snapshot()}

@app.get("/api/diagnostics")
def diagnostics(minutes:int=Query(15,ge=1,le=120)):
    spans=store.recent(minutes)
    return {"incidents":incident_summary(spans),"slo_windows":slo_windows(store.recent(60)),
            "collector":app.state.collector.snapshot(),"window_minutes":minutes}

@app.get("/api/diagnostics/trace/{trace_id}")
def trace_diagnosis(trace_id:str):
    return investigate_trace(store.trace(trace_id))

@app.get("/api/export/telemetry.csv")
def export_telemetry(minutes:int=Query(15,ge=1,le=120)):
    spans=store.recent(minutes)
    buffer=io.StringIO()
    fields=["ts","trace_id","source","target","duration_ms","status","operation","started_ts","error_kind"]
    writer=csv.DictWriter(buffer,fieldnames=fields,extrasaction="ignore")
    writer.writeheader()
    # Text-only formula safety for spreadsheet readers; original values remain in JSON.
    def csv_text(value):
        if isinstance(value,str) and (value.startswith(("\t","\r","\n")) or value.lstrip().startswith(("=","+","-","@"))):
            return "'"+value
        return value
    writer.writerows({k:csv_text(v) for k,v in span.items()} for span in spans)
    return Response(buffer.getvalue(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=telemetry.csv"})

@app.get("/api/collector")
def collector_state():
    return app.state.collector.snapshot()

@app.get("/api/resilience")
async def resilience():
    try:
        response=await app.state.client.get(URLS["orders"]+"/resilience")
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError,ValueError):
        raise HTTPException(503,"Orders service unavailable")

@app.get("/api/impact/{service}")
def blast_radius(service:Service,minutes:int=Query(60,ge=1,le=120)):
    return impact(store.recent(minutes),service)

@app.get("/api/traces/{trace_id}")
def trace(trace_id:str):
    return store.trace(trace_id)

@app.post("/api/fault/{service}")
async def inject_fault(service:Literal["users","orders","inventory","payments"],config:Fault):
    try:
        r=await app.state.client.post(URLS[service]+"/fault",json=config.model_dump())
        r.raise_for_status()
        return r.json()
    except (httpx.HTTPError,ValueError):
        raise HTTPException(503,"Service is not reachable")

@app.get("/api/device-profile")
def device_profile():
    """Fixed local capture only; no arbitrary file access."""
    path=DATA/"device-profile.json"
    try:
        if path.stat().st_size>5_000_000:
            raise ValueError("capture too large")
        report=load_json(path)
        capture=report["capture"]
        return {"available":True,"summary":summarize_device(capture),
                "inventory":capture["inventory"],"windows_events":report.get("windows_events"),
                "note":"Latest local read-only capture; refresh after collecting new samples."}
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return {"available":False,"note":"Collect a device profile first: python scripts/device_profile.py --seconds 10 --windows-events --output data/device-profile.json"}
@app.get("/api/evidence")
def evidence():
    """Read only included benchmark artifacts, never arbitrary user paths."""
    files={
        "comparison":"benchmarks/v2-final-comparison/comparison.json",
        "smoke_gate":"benchmarks/v2-ci-smoke/gate.json",
        "persistence":"benchmarks/telemetry-microbenchmark.json",
        "chaos":"benchmarks/v2-chaos.json",
    }
    results={}
    for name,filename in files.items():
        try:
            results[name]=load_json(ROOT/filename)
        except (OSError,ValueError):
            results[name]=None
    return {"label":"Recorded local synthetic benchmark evidence, not the live observation window.",
            **results}

@app.get("/api/presets")
def presets():
    return PRESETS

@app.get("/api/runs")
def runs():
    return read_runs()

@app.post("/api/runs/{mode}",status_code=202)
def run(mode:Literal["baseline","load","stress","spike","endurance"]):
    try:
        return start_run(mode)
    except RuntimeError as e:
        raise HTTPException(409,str(e))

@app.get("/metrics")
def metrics():
    return Response(generate_latest(),media_type=CONTENT_TYPE_LATEST)
