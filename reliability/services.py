"""Independent local demo services with controllable faults (synthetic data only)."""
import asyncio
from contextlib import asynccontextmanager
import os
import time
from uuid import uuid4
import httpx
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field
from .config import URLS, TIMEOUT
from .instrumentation import configure
from .http_validation import configure_validation
from .resilience import CircuitBreaker
from .emitter import Emitter

class Fault(BaseModel):
    latency_ms: int = Field(default=0, ge=0, le=2500)
    fail: bool = False

SERVICE = os.getenv("SERVICE_NAME", "users")
if SERVICE not in ("users","orders","inventory","payments"):
    raise RuntimeError("Unknown service")
@asynccontextmanager
async def lifespan(app):
    async with httpx.AsyncClient(timeout=TIMEOUT,trust_env=False) as client:
        app.state.client=client
        emitter=Emitter(URLS["gateway"],mode=os.getenv("SERVICE_TELEMETRY_MODE","buffered"),
                        client=client if os.getenv("SERVICE_TELEMETRY_MODE","buffered")=="inline" else None)
        app.state.emitter=await emitter.start()
        try:
            yield
        finally:
            await emitter.close()

app=FastAPI(title=f"CloudReliability {SERVICE}",lifespan=lifespan)
configure_validation(app)
configure(app,SERVICE)
fault=Fault()
breaker_enabled=os.getenv("CIRCUIT_BREAKER_ENABLED","true").lower()=="true"
breakers={name:CircuitBreaker() for name in ("inventory","payments")}

@app.get("/resilience")
async def resilience():
    return {"service":SERVICE,"enabled":breaker_enabled,"dependencies":{name:b.snapshot() for name,b in breakers.items()} if SERVICE=="orders" else {},"telemetry_emitter":app.state.emitter.snapshot()}

@app.get("/health")
async def health():
    return {"service":SERVICE,"status":"available","fault":fault.model_dump()}

@app.post("/fault")
async def set_fault(config: Fault):
    global fault
    fault=config
    return fault

async def apply_fault():
    current=fault
    if current.latency_ms:
        await asyncio.sleep(current.latency_ms/1000)
    if current.fail:
        raise HTTPException(503,"Injected service failure")

async def call(target, path, trace_id):
    started=time.perf_counter()
    started_ts=time.time()
    status=503
    error_kind=None
    payload=None
    client=app.state.client
    breaker=breakers.get(target) if breaker_enabled else None
    token=breaker.acquire() if breaker else 0
    try:
        if token is None:
            error_kind="circuit_open"
        else:
            response=await client.get(URLS[target]+path,headers={"X-Trace-ID":trace_id})
            status=response.status_code
            payload=response.json()
            if status>=400:
                error_kind="downstream_http_error"
    except httpx.TimeoutException:
        status=503
        error_kind="timeout"
    except (httpx.HTTPError, ValueError):
        status=503
        error_kind="transport_error"
    finally:
        if breaker and token is not None:
            breaker.complete(token,status<400)
        span={"trace_id":trace_id,"source":SERVICE,"target":target,"operation":path,
              "duration_ms":round((time.perf_counter()-started)*1000,3),"status":status,
              "started_ts":started_ts,"error_kind":error_kind}
        await app.state.emitter.emit(span)
    if status>=400:
        raise HTTPException(503,f"Dependency {target} unavailable")
    return payload

@app.get("/work")
async def work(request: Request):
    await apply_fault()
    trace_id=request.headers.get("X-Trace-ID",str(uuid4()))
    if SERVICE=="orders":
        inventory=await call("inventory","/work",trace_id)
        payment=await call("payments","/work",trace_id)
        return {"order":"demo-001","inventory":inventory,"payment":payment,"trace_id":trace_id}
    return {"service":SERVICE,"result":"ok"}
