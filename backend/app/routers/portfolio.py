"""ETF and lot CRUD."""
import logging

from fastapi import APIRouter, Depends, HTTPException

from .. import db
from ..models import EtfCreate, LotIn
from ..services import fundsdata, history, quotes, yf_client
from .owners import owner_exists, owner_filter

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/etfs")
def list_etfs():
    with db.get_db() as conn:
        rows = db.rows_to_dicts(
            conn.execute(
                """SELECT e.id, e.ticker, e.name, e.currency, e.added_at,
                          q.price, q.prev_close, q.fetched_at
                   FROM etfs e LEFT JOIN quotes q ON q.etf_id = e.id
                   WHERE e.active=1 ORDER BY e.ticker"""
            )
        )
    return rows


@router.post("/etfs", status_code=201)
def add_etf(body: EtfCreate):
    with db.get_db() as conn:
        existing = conn.execute(
            "SELECT id, active FROM etfs WHERE ticker=?", (body.ticker,)
        ).fetchone()
    try:
        info = yf_client.validate_ticker(body.ticker)
    except yf_client.TickerNotFound:
        raise HTTPException(
            404,
            f"Ticker '{body.ticker}' not found on Yahoo Finance. "
            "For European listings include the exchange suffix, e.g. WEBN.DE or SPYI.DE.",
        )
    except yf_client.YFError as exc:
        raise HTTPException(502, f"Could not reach Yahoo Finance: {exc}")

    if existing:
        etf_id = existing["id"]
        with db.get_db() as conn:
            conn.execute(
                "UPDATE etfs SET active=1, name=?, currency=? WHERE id=?",
                (info["name"], info["currency"], etf_id),
            )
    else:
        with db.get_db() as conn:
            cur = conn.execute(
                "INSERT INTO etfs (ticker, name, currency, added_at, active) VALUES (?, ?, ?, ?, 1)",
                (body.ticker, info["name"], info["currency"], db.now_iso()),
            )
            etf_id = cur.lastrowid

    # Best effort initial data; scheduler retries later if any of this fails.
    for step in (
        lambda: quotes.refresh_quote_for(etf_id, body.ticker),
        lambda: history.backfill(etf_id, body.ticker),
        lambda: fundsdata.refresh_holdings_for(etf_id, body.ticker),
    ):
        try:
            step()
        except Exception as exc:  # noqa: BLE001
            logger.warning("initial fetch step failed for %s: %s", body.ticker, exc)

    with db.get_db() as conn:
        row = dict(conn.execute("SELECT * FROM etfs WHERE id=?", (etf_id,)).fetchone())
    return row


@router.delete("/etfs/{etf_id}", status_code=204)
def remove_etf(etf_id: int, owner: int | None = Depends(owner_filter)):
    """Stop tracking an ETF, unless that would hide another person's lots.

    `owner` is the person currently selected in the UI; without one, any owned
    lot blocks removal because we cannot tell whose holding would disappear.
    """
    with db.get_db() as conn:
        _require_etf(conn, etf_id)
        holders = [
            r["name"]
            for r in conn.execute(
                """SELECT DISTINCT o.name FROM lots l JOIN owners o ON o.id = l.owner_id
                   WHERE l.etf_id=? AND o.id IS NOT ? ORDER BY o.name""",
                (etf_id, owner),
            )
        ]
        if holders:
            names = " and ".join(holders)
            hint = (
                f"Select {names} at the top of the page to remove it."
                if owner is None and len(holders) == 1
                else "Those lots must be deleted before it can be removed."
            )
            raise HTTPException(409, f"This ETF is still held by {names}. {hint}")
        conn.execute("UPDATE etfs SET active=0 WHERE id=?", (etf_id,))


@router.get("/etfs/{etf_id}/lots")
def list_lots(etf_id: int):
    with db.get_db() as conn:
        _require_etf(conn, etf_id)
        return db.rows_to_dicts(
            conn.execute(
                "SELECT * FROM lots WHERE etf_id=? ORDER BY purchase_date, id", (etf_id,)
            )
        )


@router.post("/etfs/{etf_id}/lots", status_code=201)
def add_lot(etf_id: int, body: LotIn):
    with db.get_db() as conn:
        _require_etf(conn, etf_id)
        _require_owner(conn, body.owner_id)
        cur = conn.execute(
            """INSERT INTO lots
                 (etf_id, shares, purchase_price, purchase_date, note, created_at, owner_id)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                etf_id,
                body.shares,
                body.purchase_price,
                body.purchase_date.isoformat(),
                body.note,
                db.now_iso(),
                body.owner_id,
            ),
        )
        return dict(conn.execute("SELECT * FROM lots WHERE id=?", (cur.lastrowid,)).fetchone())


@router.put("/lots/{lot_id}")
def update_lot(lot_id: int, body: LotIn):
    with db.get_db() as conn:
        cur = conn.execute(
            "UPDATE lots SET shares=?, purchase_price=?, purchase_date=?, note=? WHERE id=?",
            (body.shares, body.purchase_price, body.purchase_date.isoformat(), body.note, lot_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(404, "Lot not found")
        # A client that does not send owner_id must not silently unassign the lot.
        if "owner_id" in body.model_fields_set:
            _require_owner(conn, body.owner_id)
            conn.execute("UPDATE lots SET owner_id=? WHERE id=?", (body.owner_id, lot_id))
        return dict(conn.execute("SELECT * FROM lots WHERE id=?", (lot_id,)).fetchone())


@router.delete("/lots/{lot_id}", status_code=204)
def delete_lot(lot_id: int):
    with db.get_db() as conn:
        cur = conn.execute("DELETE FROM lots WHERE id=?", (lot_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Lot not found")


def _require_owner(conn, owner_id: int | None) -> None:
    if owner_id is not None and not owner_exists(conn, owner_id):
        raise HTTPException(422, "Person not found")


def _require_etf(conn, etf_id: int) -> None:
    if not conn.execute("SELECT 1 FROM etfs WHERE id=? AND active=1", (etf_id,)).fetchone():
        raise HTTPException(404, "ETF not found")
