"""
A small in-process job queue.

Scans take tens of seconds on CPU, so POST /scan returns a job id right away
and the work happens on a single background thread. One thread means one
scan at a time, which keeps memory predictable on a small Render instance;
extra uploads wait in line.

Jobs live in memory, so they're lost on restart and aren't shared between
processes. That's fine with the single uvicorn worker this image runs. If you
later scale to several instances, move the job store to Redis or Postgres.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from .config import JOB_TTL_SECONDS, MAX_JOBS
from .pipeline import InvalidImageError, ScanPipeline
from .schemas import JobStatus, ScanJob

log = logging.getLogger("shelfie.jobs")


class QueueFullError(RuntimeError):
    pass


class JobManager:
    def __init__(self, pipeline: ScanPipeline):
        self._pipeline = pipeline
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="scan")
        self._jobs: dict[str, ScanJob] = {}
        self._finished_at: dict[str, float] = {}
        self._lock = threading.Lock()

    def submit(self, image_bytes: bytes) -> ScanJob:
        with self._lock:
            self._evict_expired()
            if len(self._jobs) >= MAX_JOBS:
                raise QueueFullError("Too many scans in progress, try again shortly")

            job = ScanJob(
                job_id=uuid.uuid4().hex,
                status=JobStatus.queued,
                created_at=datetime.now(timezone.utc),
            )
            self._jobs[job.job_id] = job

        self._executor.submit(self._run, job.job_id, image_bytes)
        return self.get(job.job_id)

    def get(self, job_id: str) -> ScanJob | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            snapshot = job.model_copy()
            if job.status == JobStatus.queued:
                snapshot.queue_position = sum(
                    1
                    for other in self._jobs.values()
                    if other.status in (JobStatus.queued, JobStatus.running)
                    and other.created_at < job.created_at
                )
            return snapshot

    def shutdown(self):
        self._executor.shutdown(wait=False, cancel_futures=True)

    # -------------------- internals --------------------

    def _run(self, job_id: str, image_bytes: bytes):
        self._set(job_id, status=JobStatus.running)
        try:
            result = self._pipeline.scan(image_bytes)
            self._set(job_id, status=JobStatus.done, result=result)
            log.info(
                "Job %s done: %d spines, %d matched, %.1fs",
                job_id, result.spines_detected, result.spines_matched, result.processing_seconds,
            )
        except InvalidImageError as exc:
            self._set(job_id, status=JobStatus.failed, error=str(exc))
        except Exception:
            log.exception("Job %s failed", job_id)
            self._set(job_id, status=JobStatus.failed, error="Scan failed unexpectedly")

    def _set(self, job_id: str, **fields):
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            for key, value in fields.items():
                setattr(job, key, value)
            if job.status in (JobStatus.done, JobStatus.failed):
                self._finished_at[job_id] = time.monotonic()

    def _evict_expired(self):
        cutoff = time.monotonic() - JOB_TTL_SECONDS
        for job_id, finished in list(self._finished_at.items()):
            if finished < cutoff:
                self._jobs.pop(job_id, None)
                self._finished_at.pop(job_id, None)
