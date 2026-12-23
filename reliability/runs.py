"""One bounded Locust run at a time, with interruption and stale-run recovery."""
import csv
import json
import math
import os
import subprocess
import sys
import threading
from datetime import datetime, timezone
from uuid import uuid4
from .config import DATA, ROOT
from .regression import read_stats, METRIC_KEYS
from .jsonio import load_json, atomic_json

PRESETS={
 "baseline":{"users":10,"rate":5,"duration":30},
 "load":{"users":50,"rate":10,"duration":60},
 "stress":{"users":100,"rate":15,"duration":90},
 "spike":{"users":100,"rate":40,"duration":60},
 "endurance":{"users":30,"rate":10,"duration":300},
}
lock=threading.Lock()
active=None
process=None
worker_thread=None
stop_requested=False

def now():
    return datetime.now(timezone.utc).isoformat()

def write_meta(path,meta):
    atomic_json(path,meta)

def read_runs():
    runs=[]
    with lock:
        for file in (DATA/"runs").glob("*/meta.json"):
            try:
                meta=load_json(file)
                if not isinstance(meta,dict) or not isinstance(meta["started_at"],str):
                    continue
                # No active process owns the old "running" record after restart.
                if meta.get("status")=="running" and meta.get("id")!=active:
                    meta["status"]="interrupted"
                    meta["note"]="No active run owns this record; previous process may have stopped unexpectedly."
                stats_file=file.parent/"results_stats.csv"
                if meta["status"]!="running":
                    try:
                        raw=read_stats(stats_file)
                        if raw["requests"]<=0:
                            raise ValueError("No completed requests")
                        meta["metrics"]={"Request Count":raw["requests"],"Failure Count":raw["failures"],
                            "Requests/s":raw["rps"],"Average Response Time":raw["mean_ms"],"95%":raw["p95_ms"],"99%":raw["p99_ms"]}
                    except (OSError,ValueError,KeyError,TypeError) as error:
                        meta.pop("metrics",None)
                        if meta["status"]=="completed":
                            meta["status"]="error"
                            meta["note"]="Invalid or missing Locust result artifact: "+str(error)[:150]
                runs.append(meta)
            except (OSError,ValueError,KeyError,TypeError):
                continue
    return sorted(runs,key=lambda x:x["started_at"],reverse=True)

def start_run(mode):
    global active,worker_thread,stop_requested
    if mode not in PRESETS: raise ValueError("unknown test mode")
    with lock:
        if active: raise RuntimeError("A test is already running")
        run_id=uuid4().hex[:12]
        directory=DATA/"runs"/run_id
        directory.mkdir(parents=True)
        meta={"id":run_id,"scenario":mode,"status":"running","started_at":now(),**PRESETS[mode]}
        path=directory/"meta.json"
        write_meta(path,meta)
        active=run_id
        stop_requested=False
        def worker():
            global active,process
            local=None
            try:
                env={**os.environ,"TEST_SCENARIO":mode,"NO_PROXY":"localhost,127.0.0.1","no_proxy":"localhost,127.0.0.1"}
                cmd=[sys.executable,"-m","locust","-f",str(ROOT/"locustfile.py"),"--headless","--host","http://127.0.0.1:8000",
                     "-u",str(meta["users"]),"-r",str(meta["rate"]),"-t",f'{meta["duration"]}s',"--csv",str(directory/"results"),"--only-summary"]
                with (directory/"locust.log").open("w",encoding="utf-8") as log:
                    local=subprocess.Popen(cmd,env=env,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
                    with lock:
                        process=local
                        if stop_requested: local.terminate()
                    try: code=local.wait(timeout=meta["duration"]+45)
                    except subprocess.TimeoutExpired:
                        local.kill()
                        local.wait()
                        raise RuntimeError("Locust exceeded the time limit")
                meta["exit_code"]=code
                with lock:
                    stopped=stop_requested
                meta["status"]="interrupted" if stopped else "error"
                if not stopped and code in (0,1):
                    stats=read_stats(directory/"results_stats.csv")
                    if stats["requests"]<=0:
                        raise ValueError("Locust completed no requests")
                    meta["status"]="completed"
                meta["note"]="Nonzero exit may indicate request failures; inspect CSV and log."
            except Exception as exc:
                meta["status"]="error"
                meta["note"]=str(exc)[:300]
            finally:
                meta["finished_at"]=now()
                with lock:
                    try: write_meta(path,meta)
                    finally:
                        active=None
                        process=None
        worker_thread=threading.Thread(target=worker,daemon=True,name="locust-run")
        try: worker_thread.start()
        except Exception:
            active=None
            meta["status"]="error"
            write_meta(path,meta)
            raise
        return dict(meta)

def shutdown_runs():
    global stop_requested
    with lock:
        stop_requested=True
        if process and process.poll() is None:
            try: process.terminate()
            except OSError: pass
        thread=worker_thread
    if thread and thread.is_alive():
        thread.join(timeout=5)
        with lock:
            if process and process.poll() is None:
                try: process.kill()
                except OSError: pass
        thread.join(timeout=3)
