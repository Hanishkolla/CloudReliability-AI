import asyncio
import json
import time
import httpx
from fastapi.testclient import TestClient
from reliability import runs,gateway
from reliability.emitter import Emitter

def test_stale_run_is_interrupted(tmp_path,monkeypatch):
    monkeypatch.setattr(runs,"DATA",tmp_path)
    monkeypatch.setattr(runs,"active",None)
    d=tmp_path/"runs"/"old";d.mkdir(parents=True)
    (d/"meta.json").write_text(json.dumps({"id":"old","status":"running","started_at":"2026-01-01"}))
    assert runs.read_runs()[0]["status"]=="interrupted"

def test_valid_active_run(tmp_path,monkeypatch):
    monkeypatch.setattr(runs,"DATA",tmp_path)
    monkeypatch.setattr(runs,"active","live")
    d=tmp_path/"runs"/"live";d.mkdir(parents=True)
    (d/"meta.json").write_text(json.dumps({"id":"live","status":"running","started_at":"2026-01-01"}))
    assert runs.read_runs()[0]["status"]=="running"

def test_run_double_start_rejected(monkeypatch):
    monkeypatch.setattr(runs,"active","existing")
    import pytest
    with pytest.raises(RuntimeError):runs.start_run("baseline")

def test_invalid_telemetry_ack():
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r:httpx.Response(200,json=[]))) as c:
            e=await Emitter("http://gateway",client=c,flush_interval=.01).start()
            await e.emit({"value":1})
            state=await e.close()
            assert state["failed"]==1 and state["pending"]==0
    asyncio.run(run())

def test_bool_telemetry_ack_rejected():
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r:httpx.Response(200,json={"accepted":True}))) as c:
            e=await Emitter("http://gateway",client=c,flush_interval=.01).start()
            await e.emit({"value":1})
            state=await e.close()
            assert state["failed"]==1 and state["pending"]==0
    asyncio.run(run())

def test_device_profile_missing(tmp_path,monkeypatch):
    monkeypatch.setattr(gateway,"DATA",tmp_path)
    with TestClient(gateway.app) as c:
        assert c.get("/api/device-profile").json()["available"] is False

def test_device_profile_read(tmp_path,monkeypatch):
    monkeypatch.setattr(gateway,"DATA",tmp_path)
    capture={"device_id":"test","inventory":{"os_family":"Windows","release":"synthetic-unit-test","logical_cpus":4},"samples":[{"system_cpu_pct":10}]}
    (tmp_path/"device-profile.json").write_text(json.dumps({"capture":capture}))
    with TestClient(gateway.app) as c:
        r=c.get("/api/device-profile").json()
        assert r["available"] and r["summary"]["sample_count"]==1
