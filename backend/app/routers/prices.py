"""Quotes, history, portfolio value, allocation, geo, overlap, compare."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .. import db
from ..services import analytics, history, history_import, yf_client
from .owners import owner_filter

router = APIRouter()

RANGES = {"1w", "1m", "6m", "1y", "max"}


def _check_range(range_key: str) -> str:
    if range_key not in RANGES:
        raise HTTPException(422, f"range must be one of {sorted(RANGES)}")
    return range_key


@router.get("/portfolio/summary")
def portfolio_summary(owner: int | None = Depends(owner_filter)):
    return analytics.portfolio_summary(owner)


@router.get("/portfolio/value")
def portfolio_value(range: str = Query("max"), owner: int | None = Depends(owner_filter)):
    return analytics.portfolio_value_series(_check_range(range), owner)


@router.get("/portfolio/allocation")
def portfolio_allocation(owner: int | None = Depends(owner_filter)):
    return analytics.allocation(owner)


@router.get("/portfolio/geo")
def portfolio_geo(owner: int | None = Depends(owner_filter)):
    return analytics.combined_geo(owner)


@router.get("/portfolio/overlap")
def portfolio_overlap(a: int, b: int):
    if a == b:
        raise HTTPException(422, "pick two different ETFs")
    return analytics.overlap(a, b)


@router.get("/etfs/{etf_id}/history")
def etf_history(etf_id: int, range: str = Query("1y")):
    cutoff = analytics.range_cutoff(_check_range(range))
    with db.get_db() as conn:
        if cutoff:
            rows = conn.execute(
                "SELECT date, close FROM price_history WHERE etf_id=? AND date>=? ORDER BY date",
                (etf_id, cutoff),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT date, close FROM price_history WHERE etf_id=? ORDER BY date",
                (etf_id,),
            ).fetchall()
        quote = conn.execute(
            "SELECT price, market_time, fetched_at FROM quotes WHERE etf_id=?", (etf_id,)
        ).fetchone()
    out = db.rows_to_dicts(rows)
    # Extend with the latest cached quote so "today" is always on the chart.
    if quote:
        quote_date = (quote["market_time"] or quote["fetched_at"] or "")[:10]
        if quote_date and (not out or quote_date > out[-1]["date"]):
            out.append({"date": quote_date, "close": quote["price"]})
    return out


class HistoryImportIn(BaseModel):
    csv: str = Field(min_length=1, max_length=5_000_000)


@router.post("/etfs/{etf_id}/history/import")
def import_etf_history(etf_id: int, body: HistoryImportIn):
    """Upload a CSV of daily closes (e.g. the Yahoo 'Historical Data' download)
    to fill history that automatic backfill could not fetch."""
    with db.get_db() as conn:
        if not conn.execute("SELECT 1 FROM etfs WHERE id=?", (etf_id,)).fetchone():
            raise HTTPException(404, "ETF not found")
    try:
        return history_import.import_history(etf_id, body.csv)
    except history_import.CsvParseError as exc:
        raise HTTPException(422, str(exc))


@router.get("/compare")
def compare(base: int, vs: str, range: str = Query("1y")):
    """Compare a tracked ETF (by id) against any yfinance ticker (cached)."""
    _check_range(range)
    with db.get_db() as conn:
        base_row = conn.execute("SELECT id, ticker FROM etfs WHERE id=?", (base,)).fetchone()
    if not base_row:
        raise HTTPException(404, "Base ETF not found")
    try:
        vs_id = history.ensure_benchmark_history(vs)
    except yf_client.TickerNotFound:
        raise HTTPException(404, f"Comparison ticker '{vs}' not found on Yahoo Finance")
    except yf_client.YFError as exc:
        raise HTTPException(502, f"Could not fetch comparison ticker: {exc}")
    series = analytics.compare_series(base, vs_id, range)
    with db.get_db() as conn:
        vs_row = conn.execute("SELECT ticker, name FROM etfs WHERE id=?", (vs_id,)).fetchone()
    return {
        "base": {"ticker": base_row["ticker"], "series": series["base"]},
        "vs": {"ticker": vs_row["ticker"], "name": vs_row["name"], "series": series["vs"]},
    }
