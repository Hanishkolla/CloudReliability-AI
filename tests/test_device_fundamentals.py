from types import SimpleNamespace
import json
import math
import subprocess
import pytest
from device_fundamentals import sampler,analysis,windows_events
from scripts.device_workload import reference,optimized,experiment

@pytest.mark.parametrize("before,after,seconds,expected",[
    ((100,200),(300,500),2,{"read_bytes_per_s":100,"write_bytes_per_s":150}),
    ((100,20),(50,30),1,{"read_bytes_per_s":None,"write_bytes_per_s":10}),
    (None,(10,20),1,{"read_bytes_per_s":None,"write_bytes_per_s":None}),
    ((1,2),(3,4),0,{"read_bytes_per_s":None,"write_bytes_per_s":None}),
])
def test_disk_delta(before,after,seconds,expected):
    assert sampler.disk_delta(before,after,seconds)==expected

def test_battery_unavailable(monkeypatch):
    monkeypatch.setattr(sampler.psutil,"sensors_battery",lambda:None,raising=False)
    assert sampler.battery_status()=={"available":False,"percent":None,"plugged_in":None}

def test_battery_available(monkeypatch):
    monkeypatch.setattr(sampler.psutil,"sensors_battery",lambda:SimpleNamespace(percent=75,power_plugged=False),raising=False)
    assert sampler.battery_status()=={"available":True,"percent":75.0,"plugged_in":False}

def test_invalid_battery_counter(monkeypatch):
    monkeypatch.setattr(sampler.psutil,"sensors_battery",lambda:SimpleNamespace(percent=float("nan"),power_plugged=True),raising=False)
    assert sampler.battery_status()["available"] is False

@pytest.mark.parametrize("seconds,interval,device",[(0,1,"lab"),(301,1,"lab"),(2,0,"lab"),(2,1,"../x"),(float("nan"),1,"lab")])
def test_validate_sample(seconds,interval,device):
    with pytest.raises(ValueError):sampler.sample_device(seconds,interval,device)

def test_real_short_sample():
    d=sampler.sample_device(.25,.1,"test-lab")
    assert d["inventory"]["logical_cpus"]>=1
    assert d["samples"]
    for row in d["samples"]:
        assert 0<=row["system_cpu_pct"]<=100
        assert row["collector_process_rss_bytes"]>0
    json.dumps(d,allow_nan=False)

def make_capture(name="device-a",cpu=20,battery=False):
    return {"device_id":name,"inventory":{"os_family":"Windows"},"samples":[
        {"system_cpu_pct":cpu,"memory_used_pct":40,"battery":{"available":battery,"percent":80,"plugged_in":True}},
        {"system_cpu_pct":cpu,"memory_used_pct":50,"battery":{"available":battery,"percent":79,"plugged_in":False}},
    ]}

def test_describe_missing():
    assert analysis.describe([None,float("nan"),True])["mean"] is None

def test_summarize_no_battery():
    d=analysis.summarize_device(make_capture())
    assert d["metrics"]["system_cpu_pct"]["mean"]==20
    assert d["battery"]["observed_charge_change_percentage_points"] is None

def test_summarize_battery():
    d=analysis.summarize_device(make_capture(battery=True))
    assert d["battery"]["observed_charge_change_percentage_points"]==-1
    assert d["battery"]["power_source_changed"] is True

def test_fleet_equal_weight():
    d=analysis.summarize_fleet([make_capture("a",10),make_capture("b",30)])
    assert d["device_count"]==2 and d["os_groups"][0]["cpu_device_mean"]["mean"]==20

def test_duplicate_device():
    with pytest.raises(ValueError):analysis.summarize_fleet([make_capture(),make_capture()])

def test_non_windows_events(monkeypatch):
    monkeypatch.setattr(windows_events.platform,"system",lambda:"Linux")
    assert not windows_events.event_query()["available"]

def test_windows_event_result_mocked(monkeypatch):
    monkeypatch.setattr(windows_events.platform,"system",lambda:"Windows")
    monkeypatch.setattr(windows_events.shutil,"which",lambda _: "powershell.exe")
    def fake_run(cmd,**kwargs):
        assert kwargs["timeout"]==30
        assert "Get-WinEvent" in cmd[-1]
        return SimpleNamespace(stdout=json.dumps({"sampled":2,"groups":[{"provider":"Mock","event_id":4,"level":2,"count":2}]}))
    monkeypatch.setattr(windows_events.subprocess,"run",fake_run)
    d=windows_events.event_query()
    assert d["available"] and d["groups"][0]["event_id"]==4 and d["sampled"]==2

def test_windows_event_denied(monkeypatch):
    monkeypatch.setattr(windows_events.platform,"system",lambda:"Windows")
    monkeypatch.setattr(windows_events.shutil,"which",lambda _: "powershell.exe")
    def deny(*args,**kwargs):raise subprocess.CalledProcessError(1,"powershell")
    monkeypatch.setattr(windows_events.subprocess,"run",deny)
    assert not windows_events.event_query()["available"]

def test_event_count_inconsistent(monkeypatch):
    monkeypatch.setattr(windows_events.platform,"system",lambda:"Windows")
    monkeypatch.setattr(windows_events.shutil,"which",lambda _: "powershell.exe")
    monkeypatch.setattr(windows_events.subprocess,"run",lambda *a,**kw:SimpleNamespace(stdout='{"sampled":2,"groups":[]}'))
    assert not windows_events.event_query()["available"]

@pytest.mark.parametrize("hours,limit",[(0,50),(169,1),(1,1001),(1,0),(True,50)])
def test_event_limits(hours,limit):
    with pytest.raises(ValueError):windows_events.event_query(hours,limit)

def test_workload_equivalence():
    rows=[("a",7),("a",10),("b",12)]
    assert reference(rows,["a","b"])==optimized(rows,["a","b"])=={"a":17,"b":12}

def test_workload_real_measurement():
    d=experiment(1000,10,1)
    assert d["same_output"] and len(d["trials"])==2
    assert all(t["wall_ms"]>=0 and t["rss_after_bytes"]>0 for t in d["trials"])
