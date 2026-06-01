"""Runs router — start/continue/cancel the pipeline and read run history."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .. import database as db
from ..pipeline import PipelineBusy, pipeline

router = APIRouter(prefix="/api", tags=["runs"])


@router.post("/run")
async def start_run() -> dict:
    """Start the pipeline. Returns 409 if a run is already in progress."""
    try:
        pipeline.start()
    except PipelineBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"status": pipeline.state.status, "run_id": pipeline.state.run_id}


@router.post("/run/continue")
async def continue_run() -> dict:
    """Resume a run paused at AWAITING_REVIEW."""
    if not pipeline.continue_review():
        raise HTTPException(status_code=409, detail="No run is awaiting review")
    return {"status": pipeline.state.status}


@router.post("/run/cancel")
async def cancel_run() -> dict:
    """Cancel the active run."""
    if not pipeline.cancel():
        raise HTTPException(status_code=409, detail="No active run to cancel")
    return {"status": "CANCELLING"}


@router.get("/run/status")
async def run_status() -> dict:
    """Return a live snapshot of the current/most-recent run state."""
    return pipeline.state.snapshot()


@router.get("/runs")
async def list_runs(limit: int = 50) -> list[dict]:
    """Return recent run history, newest first."""
    return await db.list_runs(limit)


@router.get("/runs/{run_id}")
async def get_run(run_id: int) -> dict:
    """Return a single run with its full log lines."""
    run = await db.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    return run
