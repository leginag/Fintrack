"""APScheduler wiring. Jobs are plain functions; the scheduler just calls them.

Manual refresh (POST /api/admin/refresh) invokes the same functions. A per-job
lock prevents overlapping runs.
"""
import logging
import threading

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from .. import config, db
from . import fundsdata, history, quotes, snapshots

logger = logging.getLogger(__name__)

_locks: dict[str, threading.Lock] = {
    name: threading.Lock() for name in ("quotes", "history", "holdings", "snapshot")
}

JOBS = {
    "quotes": quotes.refresh_quotes,
    "history": history.refresh_history,
    "holdings": fundsdata.refresh_holdings,
    "snapshot": snapshots.take_snapshot,
}


def run_job(name: str) -> dict:
    """Run a job now, skipping if it is already running."""
    lock = _locks[name]
    if not lock.acquire(blocking=False):
        return {"job": name, "status": "skipped", "message": "already running"}
    try:
        result = JOBS[name]()
        return {"job": name, "status": "ok", "result": result}
    except Exception as exc:  # noqa: BLE001 - recorded in fetch_log by the job
        logger.warning("job %s failed: %s", name, exc)
        return {"job": name, "status": "error", "message": str(exc)}
    finally:
        lock.release()


def _catch_up() -> None:
    """On startup, refresh anything stale so the UI is never empty for long."""
    with db.get_db() as conn:
        has_etfs = conn.execute("SELECT 1 FROM etfs WHERE active=1 LIMIT 1").fetchone()
        stale_quote = conn.execute(
            "SELECT 1 FROM etfs e LEFT JOIN quotes q ON q.etf_id=e.id "
            "WHERE e.active=1 AND (q.fetched_at IS NULL OR q.fetched_at < datetime('now', '-4 hours')) LIMIT 1"
        ).fetchone()
    if has_etfs and stale_quote:
        run_job("quotes")
        run_job("history")
        run_job("snapshot")


def create_scheduler() -> BackgroundScheduler:
    sched = BackgroundScheduler(timezone=config.TIMEZONE)
    open_h, close_h = config.MARKET_OPEN_HOUR, config.MARKET_CLOSE_HOUR
    sched.add_job(
        lambda: run_job("quotes"),
        CronTrigger(
            day_of_week="mon-fri",
            hour=f"{open_h}-{close_h}/{config.QUOTES_INTERVAL_HOURS}",
            minute=5,
        ),
        id="quotes",
        name="quotes",
    )
    sched.add_job(
        lambda: run_job("history"),
        CronTrigger(day_of_week="mon-fri", hour=close_h, minute=30),
        id="history",
        name="history",
    )
    sched.add_job(
        lambda: run_job("snapshot"),
        CronTrigger(day_of_week="mon-fri", hour=close_h, minute=45),
        id="snapshot",
        name="snapshot",
    )
    sched.add_job(
        lambda: run_job("holdings"),
        CronTrigger(day_of_week="sun", hour=8, minute=0),
        id="holdings",
        name="holdings",
    )
    sched.add_job(_catch_up, id="catch_up", name="catch_up")  # once, at startup
    return sched


def job_status(sched: BackgroundScheduler | None) -> dict:
    next_runs = {}
    if sched:
        for job in sched.get_jobs():
            nrt = getattr(job, "next_run_time", None)
            next_runs[job.id] = nrt.isoformat() if nrt else None
    with db.get_db() as conn:
        last_runs = db.rows_to_dicts(
            conn.execute(
                """SELECT job, status, message, started_at, finished_at FROM fetch_log
                   WHERE id IN (SELECT MAX(id) FROM fetch_log GROUP BY job)
                   ORDER BY job"""
            )
        )
    return {"last_runs": last_runs, "next_runs": next_runs}
