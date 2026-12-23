"""Isolated repeatable experiment harness for this repository's five local services.

Each mode uses its own fresh SQLite DB. Workload arguments are fixed for both
conditions. Service processes are always terminated. Results are raw Locust CSVs.
"""
import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import httpx

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from reliability.regression import evaluate,load_run

def run_iteration(mode, output, users, rate, duration, architecture):
    output=output.resolve()
    output.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="reliability-v2-") as data:
        env={**os.environ,"RELIABILITY_DATA_DIR":data,"TELEMETRY_MODE":mode,"CIRCUIT_BREAKER_ENABLED":"false",
            "SERVICE_TELEMETRY_MODE":("inline" if mode=="sync" or architecture=="collector-only" else "buffered"),
            "TEST_SCENARIO":"baseline","NO_PROXY":"localhost,127.0.0.1","no_proxy":"localhost,127.0.0.1"}
        processes=[]
        handles=[]
        client=httpx.Client(base_url="http://127.0.0.1:8000",trust_env=False,timeout=10)
        try:
            for name,port in [("gateway",8000),("users",8001),("orders",8002),("inventory",8003),("payments",8004)]:
                module="reliability.gateway:app" if name=="gateway" else "reliability.services:app"
                log=(output/f"{name}.log").open("w")
                handles.append(log)
                processes.append(subprocess.Popen([sys.executable,"-m","uvicorn",module,"--host","127.0.0.1","--port",str(port),"--no-access-log"],
                   env={**env,"SERVICE_NAME":name},cwd=ROOT,stdout=log,stderr=subprocess.STDOUT))
            deadline=time.monotonic()+30
            while time.monotonic()<deadline:
                if any(p.poll() is not None for p in processes):
                    raise RuntimeError("Service exited; check logs. Stop any existing local lab before running.")
                try:
                    if all(httpx.get(f"http://127.0.0.1:{port}/health",timeout=.8,trust_env=False).is_success for port in range(8000,8005)):
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(.2)
            else:
                raise RuntimeError("Services did not become ready")
            # Warm up the identical paths before measuring.
            for _ in range(3):
                client.get("/api/users").raise_for_status()
                client.get("/api/orders").raise_for_status()
            cmd=[sys.executable,"-m","locust","-f",str(ROOT/"locustfile.py"),"--headless","--host","http://127.0.0.1:8000",
                 "-u",str(users),"-r",str(rate),"-t",f"{duration}s","--csv",str(output/"results"),"--only-summary"]
            with (output/"locust.log").open("w") as log:
                result=subprocess.run(cmd,env=env,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,timeout=duration+45)
            if result.returncode not in (0,1) or not (output/"results_stats.csv").exists():
                raise RuntimeError("Locust execution failed")
            emitter=None
            collector=None
            deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                try:
                    service_status=httpx.get("http://127.0.0.1:8002/resilience",timeout=3,trust_env=False)
                    service_status.raise_for_status()
                    emitter=service_status.json()["telemetry_emitter"]
                    response=client.get("/api/collector")
                    response.raise_for_status()
                    collector=response.json()
                    if collector["pending"]==0 and emitter["pending"]==0:
                        break
                except (httpx.HTTPError,KeyError,ValueError):
                    pass
                time.sleep(.2)
            meta={"mode":mode,"users":users,"spawn_rate":rate,"duration_s":duration,"workload":"mixed-users-orders-30-70",
                  "collector":collector,"emitter":emitter,"architecture":architecture,"breaker_enabled":False,"exit_code":result.returncode,
                  "python":platform.python_version(),"platform":platform.system(),"cpu_count":os.cpu_count()}
            (output/"experiment.json").write_text(json.dumps(meta,indent=2)+"\n")
            try:
                response=client.get("/api/diagnostics")
                response.raise_for_status()
                (output/"diagnostics.json").write_text(json.dumps(response.json(),indent=2)+"\n")
            except httpx.HTTPError as error:
                (output/"diagnostics.json").write_text(json.dumps({"status":"unavailable","error":str(error)})+"\n")
        finally:
            client.close()
            for process in processes:
                if process.poll() is None: process.terminate()
            for process in processes:
                try: process.wait(timeout=8)
                except subprocess.TimeoutExpired: process.kill();process.wait()
            for handle in handles: handle.close()
    return load_run(output)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--users",type=int,default=50,choices=range(1,201),metavar="1..200")
    p.add_argument("--rate",type=int,default=10)
    p.add_argument("--seconds",type=int,default=20)
    p.add_argument("--mode",choices=["both","sync","buffered"],default="both")
    p.add_argument("--architecture",choices=["end-to-end","collector-only"],default="end-to-end")
    args=p.parse_args()
    if not 1<=args.rate<=100 or not 5<=args.seconds<=300:
        p.error("rate must be 1..100; seconds 5..300")
    selected=["sync","buffered"] if args.mode=="both" else [args.mode]
    args.output.mkdir(parents=True,exist_ok=True)
    runs={}
    for mode in selected:
        print("Running",mode,flush=True)
        runs[mode]=run_iteration(mode,args.output/mode,args.users,args.rate,args.seconds,args.architecture)
        print(json.dumps(runs[mode]["metrics"],indent=2),flush=True)
    if len(runs)==2:
        report=evaluate(runs["buffered"],runs["sync"])
        (args.output/"comparison.json").write_text(json.dumps(report,indent=2)+"\n")
        print("Engineering quality-gate verdict:",report["verdict"],flush=True)

if __name__=="__main__":
    main()
