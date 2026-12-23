from fastapi.testclient import TestClient
from reliability import gateway
from reliability.store import Store

def test_ingestion_and_overview(tmp_path,monkeypatch):
    monkeypatch.setattr(gateway,"store",Store(tmp_path/"api.sqlite"))
    with TestClient(gateway.app) as client:
        assert client.get("/").status_code==200
        assert client.get("/health").json()=={"status":"ok"}
        span={"trace_id":"trace1","source":"gateway","target":"orders","duration_ms":25,"status":200,"operation":"/work"}
        assert client.post("/api/spans",json=span).status_code==201
        assert gateway.app.state.collector.flush()
        assert client.get("/api/overview").json()["summary"]["count"]==1
        assert client.get("/api/impact/orders").json()["affected_callers"]==["gateway"]
        assert len(client.get("/api/traces/trace1").json())==1
        assert "reliability_service_calls_total" in client.get("/metrics").text
        assert client.post("/api/spans",json={**span,"duration_ms":-1}).status_code==422
        assert client.post("/api/spans",json={**span,"source":"unknown"}).status_code==422
        assert client.post("/api/spans",json={**span,"target":"gateway"}).status_code==422
        assert client.get("/api/overview?minutes=0").status_code==422
        assert client.post("/api/runs/invalid").status_code==422
        assert client.get("/api/presets").status_code==200

def test_batch_diagnostics_and_export(tmp_path,monkeypatch):
    monkeypatch.setattr(gateway,"store",Store(tmp_path/"batch.sqlite"))
    with TestClient(gateway.app) as client:
        event={"trace_id":"one","source":"gateway","target":"orders","duration_ms":500,"status":503,"operation":"/work","error_kind":"timeout"}
        child={**event,"source":"orders","target":"payments","duration_ms":450}
        assert client.post("/api/spans/batch",json={"events":[event,child]}).json()=={"accepted":2,"rejected":0}
        assert gateway.app.state.collector.flush()
        assert client.get("/api/diagnostics/trace/one").json()["failure_origin"][0]["target"]=="payments"
        assert client.get("/api/diagnostics").json()["incidents"]["failed_root_traces"]==1
        assert client.get("/api/collector").json()["persisted"]==2
        assert 'reliability_telemetry_events_total{state="persisted"} 2.0' in client.get("/metrics").text
        assert "timeout" in client.get("/api/export/telemetry.csv").text
        assert client.post("/api/spans/batch",json={"events":[]}).status_code==422
        assert client.post("/api/spans/batch",json={"events":[{**event,"target":"gateway"}]}).status_code==422

def test_recorded_evidence():
    with TestClient(gateway.app) as client:
        response=client.get("/api/evidence")
        assert response.status_code==200
        d=response.json()
        assert d["comparison"]["verdict"]=="FAIL"
        assert d["smoke_gate"]["verdict"]=="PASS"
        assert d["persistence"]["buffered_vs_sync_ratio"]>1
        assert d["chaos"]["status"]=="passed"
