"""Independent real-process release QA; default shortens only 3 preset durations.

Run with --full for the complete 5-minute endurance and all default durations.
Intentional stress errors are recorded, never treated as successful SLO results.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import httpx
from scripts.start import SERVICES,ports_available,wait_ready,cleanup
from reliability.jsonio import atomic_json

def verify(output,full=False):
    output=output.resolve()
    output.mkdir(parents=True,exist_ok=False)
    ports_available()
    results={"mode":"full" if full else "abbreviated load/stress/endurance; full baseline and spike","checks":[],"runs":[]}
    processes=[];logs=[]
    def check(label,condition):
        if not condition: raise RuntimeError(f"QA check failed: {label}")
        results["checks"].append({"check":label,"passed":True})
    with tempfile.TemporaryDirectory(prefix="reliability-release-qa-") as temp:
        data=Path(temp)
        env={**os.environ,"RELIABILITY_DATA_DIR":str(data),"TELEMETRY_MODE":"buffered","SERVICE_TELEMETRY_MODE":"buffered",
             "CIRCUIT_BREAKER_ENABLED":"true","NO_PROXY":"localhost,127.0.0.1","no_proxy":"localhost,127.0.0.1"}
        try:
            for name,port in SERVICES:
                log=(output/f"{name}.log").open("w",encoding="utf-8");logs.append(log)
                module="reliability.gateway:app" if name=="gateway" else "reliability.services:app"
                if name=="gateway" and not full:
                    # Isolated QA process only. No application source/default preset changes.
                    code="from reliability.runs import PRESETS; [PRESETS[k].update(duration=12) for k in ('load','stress','endurance')]; import uvicorn; uvicorn.run('reliability.gateway:app',host='127.0.0.1',port=8000,access_log=False)"
                    args=[sys.executable,"-c",code]
                else:
                    args=[sys.executable,"-m","uvicorn",module,"--host","127.0.0.1","--port",str(port),"--no-access-log"]
                processes.append((name,subprocess.Popen(args,cwd=ROOT,env={**env,"SERVICE_NAME":name},stdout=log,stderr=subprocess.STDOUT)))
            wait_ready(processes);check("all five service health checks",True)
            print("Services ready",flush=True)
            with (output/"smoke.log").open("w",encoding="utf-8") as log:
                subprocess.run([sys.executable,"scripts/smoke.py"],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=40,check=True)
            check("live smoke, correlated traces, graph and fault recovery",True)
            with (output/"chaos.log").open("w",encoding="utf-8") as log:
                subprocess.run([sys.executable,"scripts/chaos.py","--output",str(output/"chaos.json")],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=40,check=True)
            check("live circuit breaker chaos drill",True)
            subprocess.run([sys.executable,"scripts/device_profile.py","--seconds","3","--interval","0.5","--windows-events","--device-id","release-check","--output",str(data/"device-profile.json")],cwd=ROOT,env=env,check=True,timeout=50)
            shutil.copy2(data/"device-profile.json",output/"device-profile.json")
            with httpx.Client(base_url="http://127.0.0.1:8000",timeout=15,trust_env=False) as c:
                for path in ("/","/static/app.js","/api/overview","/api/diagnostics","/api/resilience","/api/collector","/api/evidence","/metrics","/api/export/telemetry.csv"):
                    check("GET "+path,c.get(path).is_success)
                check("actual device profile",c.get("/api/device-profile").json()["available"] is True)
                content='{"trace_id":"invalid","source":"gateway","target":"orders","duration_ms":NaN,"status":200,"operation":"/work"}'
                check("non-finite telemetry rejected",c.post("/api/spans",content=content,headers={"Content-Type":"application/json"}).status_code==422)
                for mode in ("baseline","load","stress","spike","endurance"):
                    response=c.post("/api/runs/"+mode,json={});response.raise_for_status()
                    run=response.json();rid=run["id"]
                    check(mode+" duplicate rejected",c.post("/api/runs/"+mode,json={}).status_code==409)
                    print(f"Testing {mode}: actual target {run['users']} users, configured duration {run['duration']} s",flush=True)
                    deadline=time.monotonic()+run["duration"]+50
                    while time.monotonic()<deadline:
                        rows=c.get("/api/runs").json()
                        record=next((r for r in rows if r["id"]==rid),None)
                        if record and record["status"]!="running":
                            check(mode+" completed with valid results",record["status"]=="completed" and record["metrics"]["Request Count"]>0)
                            results["runs"].append(record)
                            shutil.copytree(data/"runs"/rid,output/"locust"/mode)
                            m=record["metrics"]
                            print(f"{mode}: {m['Request Count']} requests / {m['Failure Count']} failures, P95={m['95%']} ms",flush=True)
                            atomic_json(output/"summary.json",results)
                            break
                        time.sleep(1)
                    else:raise RuntimeError(f"{mode} timed out")
                    # Let circuit-breaker cooldown and queues settle between scenarios.
                    time.sleep(6)
            results["functional_verdict"]="PASS"
        except Exception as error:
            results["functional_verdict"]="FAIL"
            results["error"]=str(error)
            raise
        finally:
            cleanup(processes)
            for log in logs:log.close()
            atomic_json(output/"summary.json",results)
    return results

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);p.add_argument("--full",action="store_true")
    args=p.parse_args()
    verify(args.output,args.full)
