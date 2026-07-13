"""fetch_log helpers: every scheduled/manual job records an outcome row."""
from contextlib import contextmanager

from .. import db


@contextmanager
def record_job(job: str):
    """Insert a fetch_log row around a job run. Errors are recorded, then re-raised."""
    started = db.now_iso()
    with db.get_db() as conn:
        cur = conn.execute(
            "INSERT INTO fetch_log (job, status, message, started_at) VALUES (?, 'running', '', ?)",
            (job, started),
        )
        log_id = cur.lastrowid
    try:
        messages: list[str] = []
        yield messages
    except Exception as exc:
        with db.get_db() as conn:
            conn.execute(
                "UPDATE fetch_log SET status='error', message=?, finished_at=? WHERE id=?",
                (str(exc)[:500], db.now_iso(), log_id),
            )
        raise
    else:
        with db.get_db() as conn:
            conn.execute(
                "UPDATE fetch_log SET status='ok', message=?, finished_at=? WHERE id=?",
                ("; ".join(messages)[:500], db.now_iso(), log_id),
            )
