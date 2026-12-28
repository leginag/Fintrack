"""People who own purchase lots, and the ?owner= filter shared by other routers."""
import sqlite3

from fastapi import APIRouter, HTTPException, Query

from .. import db
from ..models import OwnerIn

router = APIRouter()


def owner_filter(owner: int | None = Query(None)) -> int | None:
    """Dependency for ?owner=<id>. Omitted means everyone's lots."""
    if owner is not None:
        with db.get_db() as conn:
            if not owner_exists(conn, owner):
                raise HTTPException(404, "Person not found")
    return owner


def owner_exists(conn, owner_id: int) -> bool:
    return bool(conn.execute("SELECT 1 FROM owners WHERE id=?", (owner_id,)).fetchone())


@router.get("/owners")
def list_owners():
    with db.get_db() as conn:
        return db.rows_to_dicts(conn.execute("SELECT id, name FROM owners ORDER BY id"))


@router.post("/owners", status_code=201)
def add_owner(body: OwnerIn):
    try:
        with db.get_db() as conn:
            cur = conn.execute(
                "INSERT INTO owners (name, created_at) VALUES (?, ?)", (body.name, db.now_iso())
            )
            return {"id": cur.lastrowid, "name": body.name}
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"'{body.name}' already exists")


@router.put("/owners/{owner_id}")
def rename_owner(owner_id: int, body: OwnerIn):
    try:
        with db.get_db() as conn:
            cur = conn.execute("UPDATE owners SET name=? WHERE id=?", (body.name, owner_id))
            if cur.rowcount == 0:
                raise HTTPException(404, "Person not found")
            return {"id": owner_id, "name": body.name}
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"'{body.name}' already exists")


@router.delete("/owners/{owner_id}", status_code=204)
def remove_owner(owner_id: int):
    with db.get_db() as conn:
        owner = conn.execute("SELECT name FROM owners WHERE id=?", (owner_id,)).fetchone()
        if not owner:
            raise HTTPException(404, "Person not found")
        # Includes lots of ETFs no longer tracked: those lots are kept too.
        tickers = [
            r["ticker"]
            for r in conn.execute(
                """SELECT DISTINCT e.ticker FROM lots l JOIN etfs e ON e.id = l.etf_id
                   WHERE l.owner_id=? ORDER BY e.ticker""",
                (owner_id,),
            )
        ]
        if tickers:
            raise HTTPException(
                409,
                f"{owner['name']} still owns lots in {', '.join(tickers)}. "
                "Reassign or delete them first.",
            )
        conn.execute("DELETE FROM owners WHERE id=?", (owner_id,))
