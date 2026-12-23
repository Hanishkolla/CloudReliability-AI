"""Start the five local services; report readiness, failures and cleanup."""
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
import httpx

ROOT=Path(__file__).resolve().parents[1]
SERVICES=(("gateway",8000),("users",8001),("orders",8002),("inventory",8003),("payments",8004))

def ports_available():
    """Fail before starting anything if the required local ports are occupied."""
    for _,port in SERVICES:
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
            if os.name!="nt": sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            try:
                sock.bind(("127.0.0.1",port))
            except OSError:
                raise RuntimeError(f"Port {port} is unavailable. Stop the existing local process or stack first.") from None

def wait_ready(processes,timeout=30):
    deadline=time.monotonic()+timeout
    with httpx.Client(timeout=.75,trust_env=False) as client:
        while time.monotonic()<deadline:
            for name,process in processes:
                if process.poll() is not None:
                    raise RuntimeError(f"{name} exited during startup (code {process.returncode}).")
            try:
                ready=True
                for name,port in SERVICES:
                    response=client.get(f"http://127.0.0.1:{port}/health")
                    response.raise_for_status()
                    payload=response.json()
                    if name=="gateway":
                        ready=ready and payload.get("status")=="ok"
                    else:
                        ready=ready and payload.get("status")=="available" and payload.get("service")==name
                if ready:
                    return
            except (httpx.HTTPError,ValueError,AttributeError):
                pass
            time.sleep(.2)
    raise RuntimeError("Services did not become ready within 30 seconds; inspect startup logs.")

def cleanup(processes):
    # Stop backend emitters first, collector last.
    for _,proc in reversed(processes):
        if proc.poll() is None:
            try: proc.terminate()
            except OSError: pass
        try: proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            try: proc.kill()
            except OSError: pass
            proc.wait()

def main():
    processes=[]
    def stop(signum,frame):
        raise KeyboardInterrupt
    if os.name!="nt":
        signal.signal(signal.SIGTERM,stop)
    try:
        ports_available()
        for name,port in SERVICES:
            module="reliability.gateway:app" if name=="gateway" else "reliability.services:app"
            env={**os.environ,"SERVICE_NAME":name}
            processes.append((name,subprocess.Popen([sys.executable,"-m","uvicorn",module,"--host","127.0.0.1","--port",str(port),"--no-access-log"],
                                                    cwd=ROOT,env=env)))
        wait_ready(processes)
        print("Ready: http://127.0.0.1:8000  |  Ctrl+C to stop",flush=True)
        while True:
            for name,proc in processes:
                if proc.poll() is not None:
                    raise RuntimeError(f"{name} stopped unexpectedly (code {proc.returncode}).")
            time.sleep(.5)
    except KeyboardInterrupt:
        print("Stopping services...",flush=True)
        return 0
    except (RuntimeError,OSError) as error:
        print(f"Startup/runtime failure: {error}",file=sys.stderr,flush=True)
        return 1
    finally:
        cleanup(processes)

if __name__=="__main__":
    raise SystemExit(main())
