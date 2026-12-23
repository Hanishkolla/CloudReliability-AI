"""Evaluate actual Locust artifacts. Exit 2 on a failing quality gate."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reliability.regression import evaluate,load_run

p=argparse.ArgumentParser()
p.add_argument("candidate",type=Path)
p.add_argument("--baseline",type=Path)
p.add_argument("--max-p95-ms",type=float,default=1000)
p.add_argument("--max-error-pct",type=float,default=1)
p.add_argument("--min-requests",type=int,default=30)
p.add_argument("--output",type=Path)
args=p.parse_args()
result=evaluate(load_run(args.candidate),load_run(args.baseline) if args.baseline else None,
                min_requests=args.min_requests,max_error_pct=args.max_error_pct,max_p95_ms=args.max_p95_ms)
message=json.dumps(result,indent=2)
if args.output:
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(message+"\n")
print(message)
raise SystemExit(0 if result["verdict"]=="PASS" else 2)
