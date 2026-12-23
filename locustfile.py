"""Locust user journeys for the local synthetic services."""
import os
from locust import HttpUser, task, between, LoadTestShape

class ReliabilityUser(HttpUser):
    wait_time=between(.2,1.0)
    @task(3)
    def users(self):
        self.client.get("/api/users",name="/api/users")
    @task(7)
    def orders(self):
        self.client.get("/api/orders",name="/api/orders")

# A distinct arrival profile for spike tests. CLI --run-time remains a safety cap.
if os.getenv("TEST_SCENARIO")=="spike":
    class SpikeShape(LoadTestShape):
        use_common_options=True
        def tick(self):
            elapsed=self.get_run_time()
            if elapsed<12: return (10,5)
            if elapsed<30: return (100,40)
            if elapsed<48: return (10,40)
            return None
