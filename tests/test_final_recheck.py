import json
import math
import socket
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from reliability import gateway,runs,services
from reliability.jsonio import load_json,atomic_json
from reliability.regression import evaluate,read_stats
from device_fundamentals.analysis import summarize_device,finite
from scripts import start

@pytest.mark.parametrize("value",["NaN","Infinity","-Infinity","1e309"])
def test_nonfinite_span_validation(value):
    content='{"trace_id":"bad","source":"gateway","target":"orders","duration_ms":'+value+',"status":200,"operation":"/work"}'
    with TestClient(gateway.app,raise_server_exceptions=False) as client:
        result=client.post("/api/spans",content=content,headers={"Content-Type":"application/json"})
        assert result.status_code==422
        assert result.json()["detail"]

@pytest.mark.parametrize("value",["NaN","Infinity","1e309"])
def test_nonfinite_fault_validation(value):
    with TestClient(services.app,raise_server_exceptions=False) as client:
        result=client.post("/fault",content='{"latency_ms":'+value+'}',headers={"Content-Type":"application/json"})
        assert result.status_code==422

def test_out_of_bounds_timestamp():
    with TestClient(gateway.app) as client:
        assert client.post("/api/spans",json={"trace_id":"bad-ts","source":"gateway","target":"orders",
                   "duration_ms":10,"status":200,"operation":"/work","started_ts":1e308}).status_code==422

@pytest.mark.parametrize("number",["NaN","Infinity","-Infinity","1e999"])
def test_strict_json_rejects_nonfinite(tmp_path,number):
    p=tmp_path/"invalid.json";p.write_text('{"value":'+number+'}')
    with pytest.raises(ValueError):load_json(p)

def test_atomic_json_preserves_existing_on_bad_value(tmp_path):
    p=tmp_path/"profile.json"
    atomic_json(p,{"a":1})
    with pytest.raises(ValueError):atomic_json(p,{"a":float("nan")})
    assert load_json(p)=={"a":1}
    assert list(tmp_path.iterdir())==[p]

def test_bad_profile_does_not_500(tmp_path,monkeypatch):
    monkeypatch.setattr(gateway,"DATA",tmp_path)
    (tmp_path/"device-profile.json").write_text('{"capture":{"samples":[],"inventory":{"logical_cpus":NaN}}}')
    with TestClient(gateway.app,raise_server_exceptions=False) as c:
        r=c.get("/api/device-profile")
        assert r.status_code==200 and r.json()["available"] is False

def test_invalid_device_metrics_excluded():
    capture={"device_id":"test","inventory":{},"samples":[
        {"system_cpu_pct":101,"memory_used_pct":-1,"read_bytes_per_s":-1,"collector_process_cpu_pct":125,"battery":{"available":True,"percent":101}},
        {"system_cpu_pct":10,"memory_used_pct":50,"read_bytes_per_s":2,"collector_process_cpu_pct":50,"battery":{"available":True,"percent":75}}
    ]}
    d=summarize_device(capture)
    assert d["metrics"]["system_cpu_pct"]["mean"]==10
    assert d["metrics"]["memory_used_pct"]["mean"]==50
    assert d["metrics"]["read_bytes_per_s"]["mean"]==2
    assert d["metrics"]["collector_process_cpu_pct"]["mean"]==87.5
    assert d["battery"]["available_samples"]==1

def test_huge_number_does_not_break_summary():
    assert finite([10**1000,4])==[4.0]

@pytest.mark.parametrize("payload",[{},{"dropped":0,"failed":0},{"dropped":False,"failed":0,"pending":0}])
def test_incomplete_telemetry_fails_gate(payload):
    c={"metrics":{"requests":100,"error_pct":0,"p95_ms":10},"metadata":{"emitter":payload}}
    assert evaluate(c)["verdict"]=="FAIL"

def test_modern_gate_requires_telemetry_evidence():
    c={"metrics":{"requests":100,"error_pct":0,"p95_ms":10},"metadata":{"architecture":"end-to-end"}}
    assert evaluate(c)["verdict"]=="FAIL"

@pytest.mark.parametrize("kwargs",[{"max_p95_ms":float("nan")},{"min_requests":0},{"max_error_pct":101},{"max_rps_regression_pct":-1}])
def test_invalid_threshold_rejected(kwargs):
    with pytest.raises(ValueError):evaluate({},**kwargs)

@pytest.mark.parametrize("data",[
    None,
    "Name,Request Count,Failure Count,Requests/s,Average Response Time,95%,99%\nAggregated,0,0,0,0,0,0\n",
    "Name,Request Count,Failure Count,Requests/s,Average Response Time,95%,99%\nAggregated,10,12,1,10,12,15\n",
    "Name,Request Count,Failure Count,Requests/s,Average Response Time,95%,99%\nAggregated,10,0,1,10,12,10\n",
    "Name,Request Count,Failure Count,Requests/s,Average Response Time,95%,99%\nAggregated,NaN,0,1,10,12,15\n",
])
def test_invalid_completed_run_is_not_success(tmp_path,monkeypatch,data):
    monkeypatch.setattr(runs,"DATA",tmp_path)
    directory=tmp_path/"runs"/"bad";directory.mkdir(parents=True)
    atomic_json(directory/"meta.json",{"id":"bad","status":"completed","started_at":"2026-12-23"})
    if data is not None:(directory/"results_stats.csv").write_text(data)
    result=runs.read_runs()
    assert len(result)==1 and result[0]["status"]=="error" and "metrics" not in result[0]

def test_startup_preflight_detects_used_port(monkeypatch):
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1",0));sock.listen(2)
        monkeypatch.setattr(start,"SERVICES",(("gateway",sock.getsockname()[1]),))
        with pytest.raises(RuntimeError,match="unavailable"):start.ports_available()

def test_csv_export_neutralizes_formula(tmp_path,monkeypatch):
    from reliability.store import Store
    import csv
    import io
    monkeypatch.setattr(gateway,"store",Store(tmp_path/"db.sqlite"))
    event={"trace_id":"=1+1","source":"gateway","target":"orders","duration_ms":1,"status":200,"operation":"  @formula"}
    with TestClient(gateway.app) as c:
        assert c.post("/api/spans",json=event).status_code==201
        assert gateway.app.state.collector.flush()
        rows=list(csv.DictReader(io.StringIO(c.get("/api/export/telemetry.csv").text)))
        assert rows[0]["trace_id"]=="'=1+1"
        assert rows[0]["operation"]=="'  @formula"
