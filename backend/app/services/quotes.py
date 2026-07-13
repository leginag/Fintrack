"""Fetch and cache latest quotes for all active ETFs."""
import logging

from .. import db
from . import yf_client
from .joblog import record_job

logger = logging.getLogger(__name__)


def refresh_quotes() -> dict:
    """Fetch latest price for each active ETF. Last-good rows survive failures."""
    with record_job("quotes") as messages:
        with db.get_db() as conn:
            etfs = db.rows_to_dicts(
                conn.execute("SELECT id, ticker FROM etfs WHERE active=1")
            )
        ok, failed = 0, []
        for etf in etfs:
            try:
                quote = yf_client.fetch_quote(etf["ticker"])
            except yf_client.YFError as exc:
                logger.warning("quote fetch failed for %s: %s", etf["ticker"], exc)
                failed.append(etf["ticker"])
                continue
            with db.get_db() as conn:
                conn.execute(
                    """INSERT INTO quotes (etf_id, price, prev_close, fetched_at, market_time)
                       VALUES (?, ?, ?, ?, ?)
                       ON CONFLICT(etf_id) DO UPDATE SET
                         price=excluded.price, prev_close=excluded.prev_close,
                         fetched_at=excluded.fetched_at, market_time=excluded.market_time""",
                    (etf["id"], quote["price"], quote["prev_close"], db.now_iso(), quote["market_time"]),
                )
            ok += 1
        messages.append(f"{ok}/{len(etfs)} quotes updated")
        if failed:
            messages.append("failed: " + ", ".join(failed))
        if etfs and ok == 0:
            raise yf_client.YFError("all quote fetches failed: " + ", ".join(failed))
        return {"updated": ok, "failed": failed}


def refresh_quote_for(etf_id: int, ticker: str) -> None:
    """Immediate quote fetch for a newly added ETF (errors propagate)."""
    quote = yf_client.fetch_quote(ticker)
    with db.get_db() as conn:
        conn.execute(
            """INSERT INTO quotes (etf_id, price, prev_close, fetched_at, market_time)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(etf_id) DO UPDATE SET
                 price=excluded.price, prev_close=excluded.prev_close,
                 fetched_at=excluded.fetched_at, market_time=excluded.market_time""",
            (etf_id, quote["price"], quote["prev_close"], db.now_iso(), quote["market_time"]),
        )
