"""Single event-loop owner for bounded, profile-isolated pi subprocesses."""
import asyncio
import json
import subprocess
from contextlib import asynccontextmanager, suppress
from database.paths import RESOLVER, ROOT
from tools.agent.hooks import Requests
from tools.agent.runtime import runtime


class StartupError(Exception):
    pass


class Worker:
    def __init__(self, proc, config):
        self.proc = proc
        self.config = config
        self.expiry = None
        self.revision = None

    async def send(self, **data):
        self.proc.stdin.write(json.dumps(data,ensure_ascii=False).encode()+b"\n")
        await self.proc.stdin.drain()

    async def read(self):
        raw = await self.proc.stdout.readline()
        if not raw:
            raise ConnectionError("worker exited")
        return json.loads(raw)

    async def close(self):
        if self.expiry:
            self.expiry.cancel()
        if self.proc.returncode is None:
            with suppress(ConnectionError,OSError):
                await self.send(type="cancel")
                self.proc.stdin.close()
            try:
                await asyncio.wait_for(self.proc.wait(),runtime.sdk_shutdown_seconds)
            except TimeoutError:
                with suppress(ProcessLookupError):
                    self.proc.kill()
                await self.proc.wait()


class Pool:
    def __init__(self, capacity=runtime.max_concurrent_sessions, ttl=runtime.sdk_idle_seconds):
        self.capacity = capacity
        self.ttl = ttl
        self.workers = {}
        self.active = {}
        self.requests = Requests()
        self.closing = set()

    def retire(self,key):
        worker = self.workers.pop(key,None)
        if worker:
            if worker.expiry:
                worker.expiry.cancel()
            task = asyncio.create_task(worker.close())
            self.closing.add(task)
            task.add_done_callback(self.closing.discard)

    async def shutdown(self):
        for task in list(self.active.values()):
            task.cancel()
        await asyncio.gather(*list(self.active.values()),return_exceptions=True)
        for key in list(self.workers):
            self.retire(key)
        await asyncio.gather(*list(self.closing))

    @asynccontextmanager
    async def acquire(self,record,env,metrics):
        key = (record.profile.path,record.session)
        config = {k:v for k,v in env.items() if k!="LEADER_INTERACTIVE" and k.startswith(("LEADER_","SILICONFLOW_","PI_"))}
        revision = record.revision()
        worker = self.workers.get(key)
        if worker and (worker.config!=config or worker.revision!=revision or worker.proc.returncode is not None):
            self.retire(key)
            worker = None
        metrics.update(backend="sdk",reused=bool(worker),restored=False)
        try:
            if not worker:
                if len(self.workers)>=self.capacity:
                    self.retire(next(k for k in self.workers if k not in self.active))
                try:
                    proc = await asyncio.create_subprocess_exec("node","--import",RESOLVER,"tools/agent/session-worker.mjs",cwd=ROOT,env=env,
                        stdin=subprocess.PIPE,stdout=subprocess.PIPE,limit=64*1024*1024,
                        stderr=None if env.get("LEADER_SDK_DEBUG")=="1" else subprocess.DEVNULL,
                        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                    worker = self.workers[key] = Worker(proc,config)
                    entries = record.checkpoint(revision)
                    metrics["restored"] = bool(entries)
                    async with asyncio.timeout(runtime.sdk_startup_seconds):
                        await worker.send(type="init",entries=entries)
                        if (await worker.read()).get("type")!="ready":
                            raise StartupError()
                except (OSError,ValueError,TimeoutError) as exc:
                    raise StartupError() from exc
            elif worker.expiry:
                worker.expiry.cancel()
            yield worker
        finally:
            if worker and worker.revision==record.key:
                worker.expiry = asyncio.get_running_loop().call_later(self.ttl,self.retire,key)
            else:
                self.retire(key)
