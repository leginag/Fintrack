"""Holdings, sector and geographic data per ETF.

Primary source: yfinance funds_data (top holdings + sectors). Yahoo rarely has
geographic weights for UCITS ETFs, so a manual override file on the data volume
(/data/overrides/holdings.json) can supply or correct any section per ticker:

{
  "WEBN.DE": {
    "top_holdings": [{"symbol": "AAPL", "name": "Apple Inc", "weight": 4.4}],
    "geo": {"United States": 62.1, "Japan": 5.2},
    "sectors": {"Technology": 25.0}
  }
}

An override section, when present, wins over yfinance for that section.
"""
import json
import logging

from .. import config, db
from . import yf_client
from .joblog import record_job

logger = logging.getLogger(__name__)


def load_overrides() -> dict:
    try:
        if config.OVERRIDES_PATH.exists():
            return json.loads(config.OVERRIDES_PATH.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("could not read overrides file: %s", exc)
    return {}


def overrides_status() -> dict:
    """State of the overrides file, surfaced in Settings so it is clear where
    geographic data comes from and whether the file parses."""
    status = {
        "path": str(config.OVERRIDES_PATH),
        "exists": config.OVERRIDES_PATH.exists(),
        "valid": None,
        "error": None,
        "tickers": [],
    }
    if not status["exists"]:
        return status
    try:
        data = json.loads(config.OVERRIDES_PATH.read_text())
        status["valid"] = True
        status["tickers"] = [k for k in data if not k.startswith("_")]
    except (OSError, json.JSONDecodeError) as exc:
        status["valid"] = False
        status["error"] = str(exc)
    return status


def _store_holdings(etf_id: int, holdings: list[dict], source: str) -> None:
    now = db.now_iso()
    with db.get_db() as conn:
        conn.execute("DELETE FROM holdings WHERE etf_id=?", (etf_id,))
        conn.executemany(
            """INSERT INTO holdings (etf_id, symbol, name, weight, rank, source, fetched_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [
                (etf_id, h["symbol"], h.get("name", ""), h["weight"], i + 1, source, now)
                for i, h in enumerate(holdings)
            ],
        )


def _store_weights(table: str, key_col: str, etf_id: int, weights: dict, source: str) -> None:
    now = db.now_iso()
    with db.get_db() as conn:
        conn.execute(f"DELETE FROM {table} WHERE etf_id=?", (etf_id,))
        conn.executemany(
            f"""INSERT INTO {table} (etf_id, {key_col}, weight, source, fetched_at)
                VALUES (?, ?, ?, ?, ?)""",
            [(etf_id, k, v, source, now) for k, v in weights.items()],
        )


def refresh_holdings_for(etf_id: int, ticker: str, overrides: dict | None = None) -> None:
    """Update holdings/sectors/geo for one ETF. Cached data survives failures."""
    if overrides is None:
        overrides = load_overrides()
    override = overrides.get(ticker, {})

    fetched = {"top_holdings": [], "sectors": {}}
    if not ("top_holdings" in override and "sectors" in override):
        try:
            fetched = yf_client.fetch_funds_data(ticker)
        except yf_client.YFError as exc:
            logger.warning("funds_data failed for %s: %s", ticker, exc)

    if override.get("top_holdings"):
        _store_holdings(etf_id, override["top_holdings"], "override")
    elif fetched["top_holdings"]:
        _store_holdings(etf_id, fetched["top_holdings"][:15], "yfinance")

    if override.get("sectors"):
        _store_weights("sector_weights", "sector", etf_id, override["sectors"], "override")
    elif fetched["sectors"]:
        _store_weights("sector_weights", "sector", etf_id, fetched["sectors"], "yfinance")

    if override.get("geo"):
        _store_weights("geo_weights", "region", etf_id, override["geo"], "override")
    # yfinance has no reliable geographic weights for UCITS ETFs; without an
    # override the existing (possibly empty) geo rows are left untouched.


def refresh_holdings() -> dict:
    """Weekly job: refresh holdings data for all active ETFs."""
    with record_job("holdings") as messages:
        overrides = load_overrides()
        with db.get_db() as conn:
            etfs = db.rows_to_dicts(
                conn.execute("SELECT id, ticker FROM etfs WHERE active=1")
            )
        for etf in etfs:
            refresh_holdings_for(etf["id"], etf["ticker"], overrides)
        messages.append(f"{len(etfs)} ETFs processed")
        return {"processed": len(etfs)}


def get_holdings(etf_id: int) -> dict:
    with db.get_db() as conn:
        holdings = db.rows_to_dicts(
            conn.execute(
                "SELECT symbol, name, weight, rank, source, fetched_at FROM holdings "
                "WHERE etf_id=? ORDER BY rank",
                (etf_id,),
            )
        )
        geo = db.rows_to_dicts(
            conn.execute(
                "SELECT region, weight, source, fetched_at FROM geo_weights "
                "WHERE etf_id=? ORDER BY weight DESC",
                (etf_id,),
            )
        )
        sectors = db.rows_to_dicts(
            conn.execute(
                "SELECT sector, weight, source, fetched_at FROM sector_weights "
                "WHERE etf_id=? ORDER BY weight DESC",
                (etf_id,),
            )
        )
    return {"top_holdings": holdings, "geo": geo, "sectors": sectors}
