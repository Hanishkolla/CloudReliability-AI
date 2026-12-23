"""Run against an already-started local stack: python scripts/smoke.py."""
import httpx
import time

with httpx.Client(base_url="http://127.0.0.1:8000",trust_env=False,timeout=10) as c:
    assert c.get("/health").status_code==200
    assert c.get("/api/users").status_code==200
    order=c.get("/api/orders")
    assert order.status_code==200,order.text
    deadline=time.monotonic()+5
    while time.monotonic()<deadline:
        trace=c.get("/api/traces/"+order.json()["trace_id"]).json()
        if len(trace)==3: break
        time.sleep(.05)
    assert len(trace)==3,trace
    graph=c.get("/api/overview").json()["graph"]
    observed={(e["source"],e["target"]) for e in graph["edges"]}
    assert {("gateway","users"),("gateway","orders"),("orders","inventory"),("orders","payments")}<=observed
    try:
        assert c.post("/api/fault/payments",json={"fail":True}).status_code==200
        assert c.get("/api/orders").status_code==503
        assert c.get("/api/impact/payments").json()["affected_callers"]==["gateway","orders"]
    finally:
        c.post("/api/fault/payments",json={"fail":False,"latency_ms":0}).raise_for_status()
    assert c.get("/api/orders").status_code==200
print("PASS: healthy requests, correlated trace, four observed edges, simulated payment failure, upstream impact and recovery.")
