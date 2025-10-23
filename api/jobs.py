from __future__ import annotations
from typing import Dict, Any
from dataclasses import dataclass, field
import time
import uuid


@dataclass
class Job:
    id: str
    status: str = "queued"  # queued|running|succeeded|failed
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    result: Dict[str, Any] | None = None


_jobs: Dict[str, Job] = {}


def create_job() -> Job:
    job = Job(id=str(uuid.uuid4()))
    _jobs[job.id] = job
    return job


def get_job(job_id: str) -> Job | None:
    return _jobs.get(job_id)


def update_job(job_id: str, **kwargs: Any) -> None:
    job = _jobs[job_id]
    for key, value in kwargs.items():
        setattr(job, key, value)
