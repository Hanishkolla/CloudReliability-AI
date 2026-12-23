"""Separate bounded asynchronous telemetry transport for backend services.

A background worker batches application events into the collector API.
Queue overflow, HTTP rejection and transport failures are accounted for.
"""
import asyncio
import httpx

class Emitter:
    def __init__(self,gateway,*,mode="buffered",capacity=4096,batch_size=64,flush_interval=.035,client=None):
        if mode not in {"inline","buffered"} or min(capacity,batch_size)<=0 or batch_size>128 or flush_interval<=0:
            raise ValueError("invalid emitter configuration")
        self.gateway=gateway.rstrip("/")
        self.mode=mode
        self.queue=asyncio.Queue(maxsize=capacity)
        self.batch_size=batch_size
        self.flush_interval=flush_interval
        self.accepted=self.sent=self.dropped=self.failed=0
        self.client=client
        self.owns_client=client is None
        self.task=None
        self.closed=False

    async def start(self):
        if self.client is None:
            self.client=httpx.AsyncClient(timeout=3,trust_env=False,limits=httpx.Limits(max_connections=4,max_keepalive_connections=4))
        if self.mode=="buffered":
            self.task=asyncio.create_task(self._work())
        return self

    async def emit(self,span):
        if self.closed:
            self.dropped+=1
            return False
        if self.mode=="inline":
            self.accepted+=1
            try:
                response=await self.client.post(self.gateway+"/api/spans",json=span)
                response.raise_for_status()
                self.sent+=1
                return True
            except httpx.HTTPError:
                self.failed+=1
                return False
        try:
            self.queue.put_nowait(span)
        except asyncio.QueueFull:
            self.dropped+=1
            return False
        self.accepted+=1
        return True

    async def _deliver(self,rows):
        try:
            response=await self.client.post(self.gateway+"/api/spans/batch",json={"events":rows})
            response.raise_for_status()
            payload=response.json()
            accepted=payload["accepted"]
            if type(accepted) is not int or not 0<=accepted<=len(rows):
                raise ValueError("invalid acknowledgement")
            self.sent+=accepted
            self.failed+=len(rows)-accepted
        except asyncio.CancelledError:
            self.failed+=len(rows)
            raise
        except (httpx.HTTPError,ValueError,KeyError,TypeError):
            self.failed+=len(rows)

    async def _work(self):
        while not self.closed or not self.queue.empty():
            try:
                one=await asyncio.wait_for(self.queue.get(),timeout=self.flush_interval)
            except asyncio.TimeoutError:
                continue
            batch=[one]
            delivering=False
            try:
                end=asyncio.get_running_loop().time()+self.flush_interval
                while len(batch)<self.batch_size:
                    remaining=end-asyncio.get_running_loop().time()
                    if remaining<=0:
                        break
                    try: batch.append(await asyncio.wait_for(self.queue.get(),timeout=remaining))
                    except asyncio.TimeoutError: break
                delivering=True
                await self._deliver(batch)
            except asyncio.CancelledError:
                if not delivering: self.failed+=len(batch)
                raise
            finally:
                for _ in batch:self.queue.task_done()

    def snapshot(self):
        return {"mode":self.mode,"accepted":self.accepted,"sent":self.sent,"dropped":self.dropped,"failed":self.failed,
                "pending":self.accepted-self.sent-self.failed,"queue_depth":self.queue.qsize()}

    async def close(self):
        self.closed=True
        if self.task:
            try: await asyncio.wait_for(self.task,timeout=10)
            except asyncio.TimeoutError:
                # Account for queued events left after deadline.
                while not self.queue.empty():
                    self.queue.get_nowait();self.queue.task_done();self.failed+=1
        if self.owns_client and self.client: await self.client.aclose()
        return self.snapshot()
