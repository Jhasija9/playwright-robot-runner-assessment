from __future__ import annotations
import os
import traceback
from typing import List, Optional

from fastapi import FastAPI, BackgroundTasks, HTTPException, Header
from pydantic import BaseModel, Field

from api.jobs import create_job, get_job, update_job
from api.runner import run_scenario_job, run_ai_job

API_KEY = os.environ.get("API_KEY", "")

app = FastAPI(title="Playwright Robot API")


class ScenarioReq(BaseModel):
    scenario_path: str
    headed: bool = False
    timeout_ms: int = 15000


class AiReq(BaseModel):
    goal: str
    start_url: Optional[str] = None
    model: str = "gemini:gemini-2.5-flash"
    max_steps: int = 20
    allowed_hosts: List[str] = Field(default_factory=list)
    headed: bool = False


@app.post("/run/scenario")
async def run_scenario(req: ScenarioReq, background: BackgroundTasks, x_api_key: str = Header("")):
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")
    job = create_job()

    def task():
        update_job(job.id, status="running")
        try:
            result = run_scenario_job(req.scenario_path, req.headed, req.timeout_ms)
            update_job(job.id, status="succeeded", exit_code=0, result=result)
        except Exception:
            update_job(job.id, status="failed", exit_code=1, stderr=traceback.format_exc())

    background.add_task(task)
    return {"job_id": job.id}


@app.post("/run/ai")
async def run_ai(req: AiReq, background: BackgroundTasks, x_api_key: str = Header("")):
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")
    job = create_job()

    def task():
        update_job(job.id, status="running")
        try:
            result = run_ai_job(req.goal, req.start_url, req.model, req.max_steps, req.allowed_hosts, req.headed)
            update_job(job.id, status="succeeded", exit_code=0, result=result)
        except Exception:
            update_job(job.id, status="failed", exit_code=1, stderr=traceback.format_exc())

    background.add_task(task)
    return {"job_id": job.id}


@app.get("/jobs/{job_id}")
async def get_status(job_id: str, x_api_key: str = Header("")):
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Not found")
    return job.__dict__
