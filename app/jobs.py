"""File de tâches asynchrone générique (OCR, Office, traduction, compression...)."""
import asyncio
import inspect
import shutil
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional

from .config import settings


@dataclass
class Job:
    id: str
    tool: str
    workdir: str
    status: str = "queued"          # queued | processing | completed | failed
    progress: int = 0
    message: str = "En file d'attente"
    result: Optional[str] = None
    error: Optional[str] = None
    created: float = field(default_factory=time.time)
    updated: float = field(default_factory=time.time)

    def public(self) -> dict:
        return {"job_id": self.id, "tool": self.tool, "status": self.status,
                "progress": self.progress, "message": self.message, "error": self.error}


class JobManager:
    def __init__(self):
        self.jobs: Dict[str, Job] = {}
        self._sem: Optional[asyncio.Semaphore] = None
        self._tasks = set()

    def start(self):
        self._sem = asyncio.Semaphore(settings.JOB_CONCURRENCY)

    def create(self, tool: str, workdir: str) -> Job:
        job = Job(id=uuid.uuid4().hex, tool=tool, workdir=workdir)
        self.jobs[job.id] = job
        return job

    def launch(self, job: Job, runner: Callable):
        task = asyncio.create_task(self._run(job, runner))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _ticker(self, job: Job):
        """Fait avancer la barre de progression de façon fluide jusqu'à 90 %."""
        while job.status == "processing":
            job.progress = min(90, job.progress + max(1, int((90 - job.progress) * 0.1)))
            await asyncio.sleep(0.8)

    async def _run(self, job: Job, runner: Callable):
        assert self._sem is not None, "JobManager.start() non appelé"
        async with self._sem:
            job.status, job.progress, job.message = "processing", 5, "Traitement en cours"
            ticker = asyncio.create_task(self._ticker(job))
            try:
                if inspect.iscoroutinefunction(runner):
                    result = await runner()
                else:
                    result = await asyncio.to_thread(runner)
                if not result:
                    raise RuntimeError("Le traitement n'a produit aucun fichier.")
                job.result, job.status, job.progress, job.message = result, "completed", 100, "Terminé"
            except Exception as e:  # noqa: BLE001
                job.status, job.error, job.message = "failed", str(e)[:300], "Échec"
            finally:
                job.updated = time.time()
                ticker.cancel()

    def get(self, job_id: str) -> Optional[Job]:
        return self.jobs.get(job_id)

    def remove(self, job_id: str):
        job = self.jobs.pop(job_id, None)
        if job:
            shutil.rmtree(job.workdir, ignore_errors=True)

    def purge_expired(self) -> int:
        now, n = time.time(), 0
        for jid in [j for j, job in self.jobs.items() if now - job.updated > settings.JOB_TTL_SECONDS
                    and job.status in ("completed", "failed")]:
            self.remove(jid)
            n += 1
        return n


job_manager = JobManager()
