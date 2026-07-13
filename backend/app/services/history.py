"""Daily close history: full backfill on ETF add, incremental daily updates."""
import logging

from .. import db
from . import yf_client
from .joblog import record_job

logger = logging.getLogger(__name__)


def _upsert_closes(etf_id: int, closes: list[tuple[str, float]]) -> int:
    with db.get_db() as conn:
        conn.executemany(
            """INSERT INTO price_history (etf_id, date, close) VALUES (?, ?, ?)
               ON CONFLICT(etf_id, date) DO UPDATE SET close=excluded.close""",
            [(etf_id, d, c) for d, c in closes],
        )
    return len(closes)


def backfill(etf_id: int, ticker: str) -> int:
    """Full history backfill; marks the ETF so it is not repeated once it
    succeeds (errors propagate to caller and the daily job retries)."""
    closes = yf_client.fetch_history(ticker, period="max")
    count = _upsert_closes(etf_id, closes)
    with db.get_db() as conn:
        conn.execute("UPDATE etfs SET history_backfilled=1 WHERE id=?", (etf_id,))
    return count


def refresh_history() -> dict:
    """Incremental update: last few days for every active ETF."""
    with record_job("history") as messages:
        with db.get_db() as conn:
            etfs = db.rows_to_dicts(
                conn.execute("SELECT id, ticker FROM etfs WHERE active=1")
            )
        ok, failed = 0, []
        for etf in etfs:
            try:
                with db.get_db() as conn:
                    done = conn.execute(
                        "SELECT history_backfilled FROM etfs WHERE id=?", (etf["id"],)
                    ).fetchone()["history_backfilled"]
                if done:
                    closes = yf_client.fetch_history(etf["ticker"], period="5d")
                    _upsert_closes(etf["id"], closes)
                else:
                    # Initial full backfill failed earlier (or never ran) — retry
                    # until it succeeds so charts get their complete history.
                    backfill(etf["id"], etf["ticker"])
            except yf_client.YFError as exc:
                logger.warning("history fetch failed for %s: %s", etf["ticker"], exc)
                failed.append(etf["ticker"])
                continue
            ok += 1
        messages.append(f"{ok}/{len(etfs)} histories updated")
        if failed:
            messages.append("failed: " + ", ".join(failed))
        if etfs and ok == 0:
            raise yf_client.YFError("all history fetches failed: " + ", ".join(failed))
        return {"updated": ok, "failed": failed}


def ensure_benchmark_history(ticker: str) -> int:
    """Cache history for an arbitrary comparison ticker under an inactive ETF row.

    Returns the etf row id. Fetches max history on first use, incremental after.
    """
    ticker = ticker.strip().upper()
    with db.get_db() as conn:
        row = conn.execute("SELECT id FROM etfs WHERE ticker=?", (ticker,)).fetchone()
    if row:
        etf_id = row["id"]
        with db.get_db() as conn:
            last = conn.execute(
                "SELECT MAX(date) AS d FROM price_history WHERE etf_id=?", (etf_id,)
            ).fetchone()["d"]
        today = db.now_iso()[:10]
        if last and last < today:
            try:
                closes = yf_client.fetch_history(ticker, period="1mo")
                _upsert_closes(etf_id, closes)
            except yf_client.YFError:
                pass  # stale cache is still usable
        return etf_id
    info = yf_client.validate_ticker(ticker)
    with db.get_db() as conn:
        cur = conn.execute(
            "INSERT INTO etfs (ticker, name, currency, added_at, active) VALUES (?, ?, ?, ?, 0)",
            (ticker, info["name"], info["currency"], db.now_iso()),
        )
        etf_id = cur.lastrowid
    backfill(etf_id, ticker)
    return etf_id
