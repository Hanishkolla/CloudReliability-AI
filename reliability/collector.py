"""Bounded telemetry queue with a single batch writer and explicit loss accounting.

The request path never waits for SQLite in buffered mode. Acknowledged events are
in-memory until committed. The queue is deliberately bounded, so overload is measurable.
"""
import queue
import threading
import time

class Collector:
    def __init__(self, store, *, mode="buffered", capacity=8192, batch_size=128, flush_interval=.05):
        if mode not in {"sync","buffered"} or min(capacity,batch_size)<=0 or flush_interval<=0:
            raise ValueError("invalid collector configuration")
        self.store=store
        self.mode=mode
        self.batch_size=batch_size
        self.flush_interval=flush_interval
        self.queue=queue.Queue(maxsize=capacity)
        self.lock=threading.Lock()
        self.stop=threading.Event()
        self.accepted=self.persisted=self.dropped=self.write_failed=0
        self.last_error=None
        self.thread=None
        if mode=="buffered":
            self.thread=threading.Thread(target=self._work,name="telemetry-writer",daemon=True)
            self.thread.start()

    def submit(self, span):
        row={**span,"ts":span.get("ts",time.time())}
        with self.lock:
            if self.stop.is_set():
                self.dropped+=1
                return False
            if self.mode=="buffered":
                try:
                    self.queue.put_nowait(row)
                except queue.Full:
                    self.dropped+=1
                    return False
                self.accepted+=1
                return True
            self.accepted+=1
        return self._write([row])

    def _write(self, rows):
        try:
            self.store.add_many(rows)
        except Exception as error:
            with self.lock:
                self.write_failed+=len(rows)
                self.last_error=str(error)[:200]
            return False
        with self.lock:
            self.persisted+=len(rows)
        return True

    def _work(self):
        while not self.stop.is_set() or not self.queue.empty():
            try:
                one=self.queue.get(timeout=self.flush_interval)
            except queue.Empty:
                continue
            batch=[one]
            deadline=time.monotonic()+self.flush_interval
            while len(batch)<self.batch_size:
                remaining=deadline-time.monotonic()
                if remaining<=0:
                    break
                try:
                    batch.append(self.queue.get(timeout=remaining))
                except queue.Empty:
                    break
            self._write(batch)
            for _ in batch:
                self.queue.task_done()

    def snapshot(self):
        with self.lock:
            return {"mode":self.mode,"accepted":self.accepted,"persisted":self.persisted,
                    "dropped":self.dropped,"write_failed":self.write_failed,
                    "pending":self.accepted-self.persisted-self.write_failed,
                    "queue_depth":self.queue.qsize(),"capacity":self.queue.maxsize,
                    "last_error":self.last_error}

    def flush(self, timeout=5):
        deadline=time.monotonic()+timeout
        while self.snapshot()["pending"] and time.monotonic()<deadline:
            time.sleep(.005)
        return self.snapshot()["pending"]==0

    def close(self):
        with self.lock:
            self.stop.set()
        if self.thread:
            self.thread.join(timeout=10)
        return self.snapshot()
