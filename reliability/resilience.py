"""Thread-safe, clock-injectable circuit breaker.

Closed allows requests, open short-circuits, half-open permits a single probe.
Generation tokens prevent stale concurrent results from resetting an open breaker.
"""
from threading import Lock
from time import monotonic

class CircuitBreaker:
    def __init__(self, failure_threshold=3, cooldown=5, clock=monotonic):
        if failure_threshold<1 or cooldown<=0:
            raise ValueError("invalid breaker configuration")
        self.failure_threshold=failure_threshold
        self.cooldown=cooldown
        self.clock=clock
        self.lock=Lock()
        self.state="closed"
        self.failures=0
        self.opened_at=None
        self.generation=0
        self.rejected=0

    def acquire(self):
        with self.lock:
            if self.state=="open":
                if self.clock()-self.opened_at<self.cooldown:
                    self.rejected+=1
                    return None
                self.state="half_open"
                return self.generation
            if self.state=="half_open":
                self.rejected+=1
                return None
            return self.generation

    def complete(self, token, ok):
        with self.lock:
            if token is None or token!=self.generation or self.state=="open":
                return
            if ok:
                self.state="closed"
                self.failures=0
                self.opened_at=None
            else:
                self.failures+=1
                if self.state=="half_open" or self.failures>=self.failure_threshold:
                    self.state="open"
                    self.opened_at=self.clock()
                    self.generation+=1

    def snapshot(self):
        with self.lock:
            return {"state":self.state,"consecutive_failures":self.failures,"rejected":self.rejected,
                    "cooldown_remaining_s":round(max(0,self.cooldown-(self.clock()-self.opened_at)),2) if self.state=="open" else 0}
