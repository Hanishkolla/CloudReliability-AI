"""Strict JSON reading and atomic file publication for local evidence files."""
import json
import os
import tempfile
from pathlib import Path

def load_json(path):
    def reject_constant(value):
        raise ValueError(f"Non-finite JSON constant: {value}")
    # parse_float is needed too: 1e999 is otherwise parsed as +Infinity.
    import math
    def finite_float(value):
        number=float(value)
        if not math.isfinite(number):
            raise ValueError("Non-finite JSON number")
        return number
    return json.loads(Path(path).read_text(encoding="utf-8"),parse_constant=reject_constant,parse_float=finite_float)

def atomic_json(path,value):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,suffix=".tmp",delete=False) as f:
            tmp=Path(f.name)
            json.dump(value,f,indent=2,allow_nan=False)
            f.write("\n")
        os.replace(tmp,path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
