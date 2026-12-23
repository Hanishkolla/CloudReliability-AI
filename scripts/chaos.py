"""Repeatable failure/recovery drill on the already-running local lab."""
import argparse
import json
import time
from pathlib import Path
import httpx

def main(output):
    observations=[]
    client=httpx.Client(base_url="http://127.0.0.1:8000",trust_env=False,timeout=10)
    try:
        client.post("/api/fault/payments",json={"fail":False,"latency_ms":0}).raise_for_status()
        deadline=time.monotonic()+9
        while time.monotonic()<deadline:
            if client.get("/api/orders").status_code==200: break
            time.sleep(.2)
        else: raise AssertionError("Payments did not recover before drill")
        client.post("/api/fault/payments",json={"fail":True,"latency_ms":150}).raise_for_status()
        failure_start=time.monotonic()
        for i in range(5):
            t=time.perf_counter()
            response=client.get("/api/orders")
            observations.append({"phase":"fault","status":response.status_code,"elapsed_ms":round((time.perf_counter()-t)*1000,2),
                                 "trace_id":response.json()["detail"]["trace_id"]})
            assert response.status_code==503
        state=client.get("/api/resilience").json()
        assert state["dependencies"]["payments"]["state"]=="open",state
        assert state["dependencies"]["payments"]["rejected"]>=1
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            diagnosis=client.get("/api/diagnostics/trace/"+observations[-1]["trace_id"]).json()
            if any(lead["target"]=="payments" and lead["error_kind"]=="circuit_open" for lead in diagnosis["failure_origin"]): break
            time.sleep(.05)
        assert any(lead["target"]=="payments" and lead["error_kind"]=="circuit_open" for lead in diagnosis["failure_origin"]),diagnosis
        client.post("/api/fault/payments",json={"fail":False,"latency_ms":0}).raise_for_status()
        reset=time.monotonic()
        while time.monotonic()-reset<9:
            response=client.get("/api/orders")
            if response.status_code==200:
                break
            time.sleep(.2)
        else:
            raise AssertionError("No successful recovery within timeout")
        recovered=time.monotonic()
        final=client.get("/api/resilience").json()
        assert final["dependencies"]["payments"]["state"]=="closed"
        result={"status":"passed","fault_elapsed_s":round(reset-failure_start,3),
                "observed_recovery_after_reset_s":round(recovered-reset,3),"failed_probes":observations,
                "open_state":state,"failure_trace":diagnosis,"recovered_state":final}
        output.parent.mkdir(parents=True,exist_ok=True)
        output.write_text(json.dumps(result,indent=2)+"\n")
        print(json.dumps(result,indent=2))
    finally:
        client.post("/api/fault/payments",json={"fail":False,"latency_ms":0})
        client.close()

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,default=Path("data/chaos.json"))
    args=parser.parse_args()
    main(args.output)
