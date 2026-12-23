import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.getenv("RELIABILITY_DATA_DIR", str(ROOT / "data")))
DATABASE = DATA / "telemetry.sqlite"
PORTS = {"gateway": 8000, "users": 8001, "orders": 8002, "inventory": 8003, "payments": 8004}
URLS = {name: os.getenv(f"{name.upper()}_URL", f"http://127.0.0.1:{port}") for name, port in PORTS.items()}
EDGES = [("gateway", "users"), ("gateway", "orders"), ("orders", "inventory"), ("orders", "payments")]
TIMEOUT = float(os.getenv("SERVICE_TIMEOUT", "3"))
