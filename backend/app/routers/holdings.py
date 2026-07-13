"""Per-ETF holdings, sector and geographic data."""
from fastapi import APIRouter, HTTPException

from .. import db
from ..services import fundsdata

router = APIRouter()


@router.get("/etfs/{etf_id}/holdings")
def etf_holdings(etf_id: int):
    with db.get_db() as conn:
        if not conn.execute("SELECT 1 FROM etfs WHERE id=?", (etf_id,)).fetchone():
            raise HTTPException(404, "ETF not found")
    return fundsdata.get_holdings(etf_id)
