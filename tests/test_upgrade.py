import csv
import math
import time
from threading import Event
import pytest
from reliability.collector import Collector
from reliability.store import Store
from reliability.resilience import CircuitBreaker
from reliability.diagnostics import wilson,slo_windows,investigate_trace,incident_summary,endpoint_metrics
from reliability.regression import evaluate,read_stats

def span(src="gateway",target="orders",status=200,ms=10,ts=100,trace="one",kind=None):
    return {"trace_id":trace,"source":src,"target":target,"status":status,"duration_ms":ms,
            "ts":ts,"started_ts":ts-ms/1000,"error_kind":kind,"operation":"/work"}

@pytest.mark.parametrize("mode",["sync","buffered"])
def test_collector_durable(tmp_path,mode):
    store=Store(tmp_path/"events.sqlite")
    collector=Collector(store,mode=mode)
    try:
        assert all(collector.submit(span(trace=str(i))) for i in range(250))
        assert collector.flush()
        state=collector.snapshot()
        assert state["accepted"]==state["persisted"]==250
        assert state["pending"]==state["dropped"]==state["write_failed"]==0
        assert len(store.recent(minutes=1e8))==250
    finally:
        collector.close()

def test_queue_backpressure():
    started=Event();release=Event()
    class SlowStore:
        def add_many(self,rows):
            started.set()
            release.wait(timeout=3)
    collector=Collector(SlowStore(),capacity=1,batch_size=1,flush_interval=.01)
    try:
        assert collector.submit(span())
        assert started.wait(timeout=2)
        assert collector.submit(span())
        assert not collector.submit(span())
        assert collector.snapshot()["dropped"]==1
    finally:
        release.set()
        assert collector.flush()
        collector.close()

@pytest.mark.parametrize("mode",["sync","buffered"])
def test_collector_failed_write(mode):
    class BadStore:
        def add_many(self,rows):
            raise OSError("disk unavailable")
    c=Collector(BadStore(),mode=mode)
    try:
        c.submit(span())
        assert c.flush()
        assert c.snapshot()["write_failed"]==1
        assert c.snapshot()["persisted"]==0
    finally: c.close()

def test_close_drains(tmp_path):
    c=Collector(Store(tmp_path/"db.sqlite"))
    c.submit(span())
    assert c.close()["persisted"]==1
    assert not c.submit(span())

@pytest.mark.parametrize("config",[{"capacity":0},{"batch_size":0},{"mode":"bad"},{"flush_interval":0}])
def test_invalid_collector(config):
    with pytest.raises(ValueError):Collector(None,**config)

def test_migration(tmp_path):
    import sqlite3
    path=tmp_path/"old.sqlite"
    with sqlite3.connect(path) as c:
        c.execute("CREATE TABLE spans(id INTEGER PRIMARY KEY, ts REAL NOT NULL, trace_id TEXT NOT NULL, source TEXT NOT NULL, target TEXT NOT NULL, duration_ms REAL NOT NULL,status INTEGER NOT NULL,operation TEXT NOT NULL)")
    s=Store(path);s.add(span(kind="timeout"))
    assert s.trace("one")[0]["error_kind"]=="timeout"

def test_breaker_transitions():
    now=[0]
    b=CircuitBreaker(failure_threshold=2,cooldown=5,clock=lambda:now[0])
    for _ in range(2): b.complete(b.acquire(),False)
    assert b.snapshot()["state"]=="open"
    assert b.acquire() is None
    now[0]=5
    token=b.acquire()
    assert token is not None and b.snapshot()["state"]=="half_open"
    assert b.acquire() is None
    b.complete(token,True)
    assert b.snapshot()["state"]=="closed"

def test_breaker_stale_completion():
    b=CircuitBreaker(failure_threshold=1)
    a=b.acquire();other=b.acquire()
    b.complete(a,False);b.complete(other,True)
    assert b.snapshot()["state"]=="open"

def test_half_open_failure_reopens():
    now=[0]
    b=CircuitBreaker(1,1,lambda:now[0])
    b.complete(b.acquire(),False)
    now[0]=1
    b.complete(b.acquire(),False)
    assert b.snapshot()["state"]=="open"

def test_success_resets_streak():
    b=CircuitBreaker()
    b.complete(b.acquire(),False);b.complete(b.acquire(),True)
    assert b.snapshot()["consecutive_failures"]==0

@pytest.mark.parametrize("threshold,cooldown",[(0,5),(1,0)])
def test_invalid_breaker(threshold,cooldown):
    with pytest.raises(ValueError):CircuitBreaker(threshold,cooldown)

@pytest.mark.parametrize("good,total",[(0,100),(100,100),(50,100),(1,1)])
def test_wilson_bounds(good,total):
    interval=wilson(good,total)
    assert 0<=interval["low_pct"]<=good/total*100<=interval["high_pct"]<=100

def test_wilson_empty():
    assert wilson(0,0) is None

def test_slo_window():
    rows=[span(ts=100),span(ts=100,status=503),span(ts=10)]
    result=slo_windows(rows,now=110,windows=[1])[0]
    assert result["count"]==2 and result["sli_pct"]==50 and result["burn_rate"]==50

def test_empty_slo():
    assert slo_windows([],now=100,windows=[1])[0]["burn_rate"] is None

def test_trace_failure_leaf():
    rows=[span(status=503,ms=100),span("orders","inventory"),span("orders","payments",503,50,kind="timeout")]
    result=investigate_trace(rows)
    assert result["state"]=="failed"
    assert result["failure_origin"][0]["target"]=="payments"
    assert result["root_request_ms"]==100

def test_trace_partial():
    assert investigate_trace([span()])["state"]=="partial"

def test_trace_missing_root():
    assert investigate_trace([span("orders","inventory")])["state"]=="partial"

def test_trace_healthy_complete():
    assert investigate_trace([span(),span("orders","inventory"),span("orders","payments")])["state"]=="healthy"

def test_incident_counts():
    result=incident_summary([span(status=503),span("orders","payments",503,kind="circuit_open")])
    assert result["failed_root_traces"]==1 and result["failure_leads"][0]["kind"]=="circuit_open"

def test_endpoint_metrics():
    assert endpoint_metrics([span(),span("orders","payments")],60)[0]["count"]==1

def run(p95=100,error=0,rps=10,users=10,requests=100,collector=None):
    return {"metadata":{"users":users,"spawn_rate":5,"duration_s":20,"workload":"mixed",**({"collector":collector} if collector is not None else {})},
            "metrics":{"requests":requests,"failures":0,"rps":rps,"mean_ms":50,"p95_ms":p95,"p99_ms":p95,"error_pct":error}}

def test_gate_pass():
    assert evaluate(run(),run())["verdict"]=="PASS"

@pytest.mark.parametrize("candidate,baseline",[
    (run(error=5),run()),(run(p95=250),run()),(run(rps=2),run()),
    (run(users=20),run()),(run(requests=2),None),
    (run(collector={"dropped":1,"write_failed":0,"pending":0}),None),
    (run(error=None),None),(run(),run(requests=2)),
])
def test_gate_fail(candidate,baseline):
    assert evaluate(candidate,baseline)["verdict"]=="FAIL"

def test_parse_csv(tmp_path):
    path=tmp_path/"stats.csv"
    path.write_text("Name,Request Count,Failure Count,Requests/s,Average Response Time,95%,99%\nAggregated,100,2,10,30,50,70\n")
    assert read_stats(path)["error_pct"]==2

@pytest.mark.parametrize("count,failures",[("0","1"),("NaN","0"),("10.5","0")])
def test_invalid_csv(tmp_path,count,failures):
    path=tmp_path/"stats.csv"
    path.write_text(f"Name,Request Count,Failure Count,Requests/s,Average Response Time,95%,99%\nAggregated,{count},{failures},10,30,50,70\n")
    with pytest.raises(ValueError):read_stats(path)

@pytest.mark.parametrize("mode",["inline","buffered"])
def test_emitter_delivery(mode):
    import asyncio
    import httpx
    from reliability.emitter import Emitter
    async def run():
        requests=[]
        def handler(request):
            import json
            payload=json.loads(request.content)
            requests.append(payload)
            return httpx.Response(200,json={"accepted":len(payload["events"])} if "events" in payload else {"received":True})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            e=await Emitter("http://gateway",mode=mode,client=client,flush_interval=.005).start()
            for _ in range(10): assert await e.emit(span())
            state=await e.close()
            assert state["sent"]==state["accepted"]==10
            assert state["dropped"]==state["failed"]==state["pending"]==0
            if mode=="buffered": assert len(requests)<10
    asyncio.run(run())

def test_emitter_rejection():
    import asyncio,httpx
    from reliability.emitter import Emitter
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r:httpx.Response(503))) as client:
            e=await Emitter("http://gateway",client=client,flush_interval=.005).start()
            await e.emit(span())
            state=await e.close()
            assert state["failed"]==1 and state["sent"]==0
    asyncio.run(run())

def test_emitter_queue_backpressure():
    import asyncio,httpx
    from reliability.emitter import Emitter
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r:httpx.Response(200,json={"accepted":1}))) as client:
            e=await Emitter("http://gateway",client=client,capacity=1,flush_interval=.005).start()
            assert await e.emit(span())
            assert not await e.emit(span())
            assert (await e.close())["dropped"]==1
    asyncio.run(run())
