"""Collect system telemetry; optional read-only Windows System event aggregates."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from device_fundamentals.sampler import sample_device
from device_fundamentals.analysis import summarize_device,summarize_fleet
from device_fundamentals.windows_events import event_query
from reliability.jsonio import load_json, atomic_json

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--seconds",type=float,default=10)
    parser.add_argument("--interval",type=float,default=1)
    parser.add_argument("--device-id",default="local-lab")
    parser.add_argument("--windows-events",action="store_true")
    parser.add_argument("--fleet",nargs="+",type=Path,help="Analyze separate captures, with unique pseudonymous device IDs")
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.fleet:
        if len(args.fleet)>100: parser.error("maximum 100 captures")
        captures=[]
        for path in args.fleet:
            if path.stat().st_size>5_000_000: parser.error("capture exceeds 5 MB")
            value=load_json(path)
            captures.append(value.get("capture",value))
        result=summarize_fleet(captures)
    else:
        capture=sample_device(args.seconds,args.interval,args.device_id)
        result={"capture":capture,"summary":summarize_device(capture)}
        if args.windows_events:
            result["windows_events"]=event_query()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    atomic_json(args.output,result)
    print(f"Saved {args.output}")

if __name__=="__main__": main()
