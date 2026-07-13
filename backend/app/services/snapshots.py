"""Daily portfolio snapshot (convenience cache; the value series is reconstructed)."""
import json
from datetime import date

from .. import db
from . import analytics
from .joblog import record_job


def take_snapshot() -> dict:
    with record_job("snapshot") as messages:
        summary = analytics.portfolio_summary()
        total = summary["total"]
        if total["value"] is None:
            messages.append("no quotes yet; snapshot skipped")
            return {"skipped": True}
        detail = {
            e["ticker"]: {"value": e["value"], "cost": e["cost"]}
            for e in summary["etfs"]
        }
        today = date.today().isoformat()
        with db.get_db() as conn:
            conn.execute(
                """INSERT INTO portfolio_snapshots (date, total_value, total_cost, detail_json)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(date) DO UPDATE SET
                     total_value=excluded.total_value, total_cost=excluded.total_cost,
                     detail_json=excluded.detail_json""",
                (today, total["value"], total["cost"], json.dumps(detail)),
            )
        messages.append(f"snapshot {today}: value={total['value']}")
        return {"date": today, "value": total["value"], "cost": total["cost"]}
