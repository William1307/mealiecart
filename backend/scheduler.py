"""APScheduler weekly cron trigger.

Reads the cron expression from config at startup and (re)registers a job that
launches the pipeline. ``reschedule`` is called by the settings router after a
config change so schedule edits take effect without a restart.
"""

from __future__ import annotations

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from .config import get_config
from .pipeline import PipelineBusy, pipeline
from .websocket_manager import manager

_scheduler: AsyncIOScheduler | None = None
_JOB_ID = "weekly_run"


async def _scheduled_run() -> None:
    """Job body: start the pipeline, logging if one is already running."""
    try:
        pipeline.start()
        await manager.broadcast_log("INFO", "Scheduled run triggered")
    except PipelineBusy:
        await manager.broadcast_log("WARN", "Scheduled run skipped — pipeline already running")


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is None:
        _scheduler = AsyncIOScheduler()
        _scheduler.start()
    reschedule()


def reschedule() -> None:
    """(Re)register the weekly job from current config. Removes it if disabled."""
    if _scheduler is None:
        return
    if _scheduler.get_job(_JOB_ID):
        _scheduler.remove_job(_JOB_ID)
    cfg = get_config()
    if not cfg.schedule.enabled:
        return
    try:
        trigger = CronTrigger.from_crontab(cfg.schedule.cron)
    except ValueError:
        # Invalid cron string — skip scheduling rather than crash startup.
        return
    _scheduler.add_job(_scheduled_run, trigger=trigger, id=_JOB_ID, replace_existing=True)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
