"""Portfolio math: P&L, value-over-time reconstruction, allocation, overlap."""
from bisect import bisect_right
from datetime import date, timedelta

from .. import db

RANGE_DAYS = {"1w": 8, "1m": 31, "6m": 183, "1y": 366}


def range_cutoff(range_key: str) -> str | None:
    days = RANGE_DAYS.get(range_key)
    if days is None:
        return None  # "max"
    return (date.today() - timedelta(days=days)).isoformat()


def _load_lots(conn, owner_id: int | None) -> list[dict]:
    """Lots of tracked ETFs; all of them, or one person's when owner_id is given."""
    return db.rows_to_dicts(
        conn.execute(
            """SELECT l.*, o.name AS owner_name
               FROM lots l JOIN etfs e ON e.id = l.etf_id
               LEFT JOIN owners o ON o.id = l.owner_id
               WHERE e.active=1 AND (? IS NULL OR l.owner_id = ?)
               ORDER BY l.purchase_date, l.id""",
            (owner_id, owner_id),
        )
    )


def portfolio_summary(owner_id: int | None = None) -> dict:
    """Cost, value and P&L per lot, per ETF and total, from last-good quotes.

    With owner_id, only that person's lots count. ETFs they do not hold are
    still listed (with zero shares). `unassigned` always covers the household,
    so a per-person view can say what it is leaving out.
    """
    with db.get_db() as conn:
        etfs = db.rows_to_dicts(
            conn.execute(
                """SELECT e.id, e.ticker, e.name, e.currency,
                          q.price, q.prev_close, q.fetched_at, q.market_time
                   FROM etfs e LEFT JOIN quotes q ON q.etf_id = e.id
                   WHERE e.active=1 ORDER BY e.ticker"""
            )
        )
        lots = _load_lots(conn, owner_id)
        unassigned = db.rows_to_dicts(
            conn.execute(
                """SELECT e.id AS etf_id, e.ticker, COUNT(*) AS lots
                   FROM lots l JOIN etfs e ON e.id = l.etf_id
                   WHERE e.active=1 AND l.owner_id IS NULL
                   GROUP BY e.id ORDER BY e.ticker"""
            )
        )
    lots_by_etf: dict[int, list[dict]] = {}
    for lot in lots:
        lots_by_etf.setdefault(lot["etf_id"], []).append(lot)

    out_etfs = []
    total_cost = total_value = 0.0
    total_day_change = 0.0
    total_prev_value = 0.0
    any_price = False
    for etf in etfs:
        price = etf["price"]
        etf_lots = []
        cost = value = shares = 0.0
        for lot in lots_by_etf.get(etf["id"], []):
            lot_cost = lot["shares"] * lot["purchase_price"]
            lot_value = lot["shares"] * price if price is not None else None
            etf_lots.append(
                {
                    "id": lot["id"],
                    "shares": lot["shares"],
                    "purchase_price": lot["purchase_price"],
                    "purchase_date": lot["purchase_date"],
                    "note": lot["note"],
                    "owner_id": lot["owner_id"],
                    "owner_name": lot["owner_name"],
                    "cost": round(lot_cost, 2),
                    "value": round(lot_value, 2) if lot_value is not None else None,
                    "pnl": round(lot_value - lot_cost, 2) if lot_value is not None else None,
                    "pnl_pct": round((lot_value - lot_cost) / lot_cost * 100, 2)
                    if lot_value is not None and lot_cost
                    else None,
                }
            )
            cost += lot_cost
            shares += lot["shares"]
            if price is not None:
                value += lot["shares"] * price
        day_change = None
        if price is not None and etf["prev_close"]:
            day_change = (price - etf["prev_close"]) / etf["prev_close"] * 100
            total_day_change += shares * (price - etf["prev_close"])
            total_prev_value += shares * etf["prev_close"]
        if price is not None:
            any_price = True
        total_cost += cost
        total_value += value if price is not None else 0.0
        out_etfs.append(
            {
                "id": etf["id"],
                "ticker": etf["ticker"],
                "name": etf["name"],
                "currency": etf["currency"],
                "price": price,
                "prev_close": etf["prev_close"],
                "day_change_pct": round(day_change, 2) if day_change is not None else None,
                "as_of": etf["fetched_at"],
                "shares": shares,
                "cost": round(cost, 2),
                "value": round(value, 2) if price is not None else None,
                "pnl": round(value - cost, 2) if price is not None else None,
                "pnl_pct": round((value - cost) / cost * 100, 2) if price is not None and cost else None,
                "lots": etf_lots,
            }
        )
    return {
        "etfs": out_etfs,
        "unassigned": unassigned,
        "total": {
            "cost": round(total_cost, 2),
            "value": round(total_value, 2) if any_price else None,
            "pnl": round(total_value - total_cost, 2) if any_price else None,
            "pnl_pct": round((total_value - total_cost) / total_cost * 100, 2)
            if any_price and total_cost
            else None,
            "day_change": round(total_day_change, 2) if any_price else None,
            "day_change_pct": round(total_day_change / total_prev_value * 100, 2)
            if any_price and total_prev_value
            else None,
        },
    }


def _held_shares_and_cost(lots: list[dict], on_date: str) -> tuple[float, float]:
    shares = cost = 0.0
    for lot in lots:
        if lot["purchase_date"] <= on_date:
            shares += lot["shares"]
            cost += lot["shares"] * lot["purchase_price"]
    return shares, cost


def portfolio_value_series(range_key: str = "max", owner_id: int | None = None) -> list[dict]:
    """Reconstruct daily portfolio value and cost basis from price history.

    Value on day D = sum over ETFs of (shares purchased on or before D) x
    (last close on or before D). Retroactively correct for any purchase dates.
    """
    with db.get_db() as conn:
        etf_ids = [
            r["id"] for r in conn.execute("SELECT id FROM etfs WHERE active=1")
        ]
        lots = _load_lots(conn, owner_id)
        if not lots:
            return []
        first_purchase = min(lot["purchase_date"] for lot in lots)
        cutoff = range_cutoff(range_key)
        start = max(cutoff, first_purchase) if cutoff else first_purchase
        history: dict[int, tuple[list[str], list[float]]] = {}
        all_dates: set[str] = set()
        for etf_id in etf_ids:
            rows = conn.execute(
                # fetch a little before the window so forward-fill has a seed
                "SELECT date, close FROM price_history WHERE etf_id=? AND date>=? ORDER BY date",
                (etf_id, (date.fromisoformat(start) - timedelta(days=14)).isoformat()),
            ).fetchall()
            dates = [r["date"] for r in rows]
            closes = [r["close"] for r in rows]
            history[etf_id] = (dates, closes)
            all_dates.update(d for d in dates if d >= start)

    lots_by_etf: dict[int, list[dict]] = {}
    for lot in lots:
        lots_by_etf.setdefault(lot["etf_id"], []).append(lot)

    series = []
    for d in sorted(all_dates):
        if d < first_purchase:
            continue
        value = cost = 0.0
        for etf_id in etf_ids:
            shares, lot_cost = _held_shares_and_cost(lots_by_etf.get(etf_id, []), d)
            if shares == 0:
                continue
            dates, closes = history[etf_id]
            idx = bisect_right(dates, d) - 1
            if idx >= 0:
                value += shares * closes[idx]
            cost += lot_cost
        series.append({"date": d, "value": round(value, 2), "cost": round(cost, 2)})

    _append_live_point(series, owner_id)
    return series


def _append_live_point(series: list[dict], owner_id: int | None) -> None:
    """Extend the series with the current cached quotes when they are fresher
    than the last daily close, so "today" is always on the chart."""
    if not series:
        return
    with db.get_db() as conn:
        quotes = db.rows_to_dicts(
            conn.execute(
                """SELECT q.market_time, q.fetched_at FROM quotes q
                   JOIN etfs e ON e.id = q.etf_id WHERE e.active=1"""
            )
        )
    if not quotes:
        return
    quote_date = max((q["market_time"] or q["fetched_at"] or "")[:10] for q in quotes)
    if not quote_date or quote_date <= series[-1]["date"]:
        return
    total = portfolio_summary(owner_id)["total"]
    if total["value"] is None:
        return
    series.append({"date": quote_date, "value": total["value"], "cost": total["cost"]})


def allocation(owner_id: int | None = None) -> list[dict]:
    """Current portfolio weight per ETF (donut data)."""
    summary = portfolio_summary(owner_id)
    total = sum(e["value"] or 0 for e in summary["etfs"])
    out = []
    for e in summary["etfs"]:
        if not e["value"]:
            continue
        out.append(
            {
                "ticker": e["ticker"],
                "name": e["name"],
                "value": e["value"],
                "weight": round(e["value"] / total * 100, 2) if total else 0,
            }
        )
    return out


def combined_geo(owner_id: int | None = None) -> list[dict]:
    """Whole-portfolio geographic exposure: sum of etf_weight x region_weight."""
    alloc = {a["ticker"]: a["weight"] for a in allocation(owner_id)}
    with db.get_db() as conn:
        rows = db.rows_to_dicts(
            conn.execute(
                """SELECT e.ticker, g.region, g.weight FROM geo_weights g
                   JOIN etfs e ON e.id = g.etf_id WHERE e.active=1"""
            )
        )
    per_etf: dict[str, dict[str, float]] = {}
    for r in rows:
        per_etf.setdefault(r["ticker"], {})[r["region"]] = r["weight"]
    combined: dict[str, float] = {}
    covered_weight = 0.0
    for ticker, regions in per_etf.items():
        etf_w = alloc.get(ticker)
        if not etf_w:
            continue
        covered_weight += etf_w
        region_total = sum(regions.values()) or 100.0
        for region, w in regions.items():
            combined[region] = combined.get(region, 0) + etf_w * (w / region_total)
    result = [
        {"region": region, "weight": round(w / covered_weight * 100, 2)}
        for region, w in combined.items()
    ] if covered_weight else []
    result.sort(key=lambda x: -x["weight"])
    return result


def overlap(etf_a: int, etf_b: int) -> dict:
    """Shared top holdings between two ETFs and a sum-of-min overlap score."""
    with db.get_db() as conn:
        rows_a = db.rows_to_dicts(
            conn.execute("SELECT symbol, name, weight FROM holdings WHERE etf_id=?", (etf_a,))
        )
        rows_b = db.rows_to_dicts(
            conn.execute("SELECT symbol, name, weight FROM holdings WHERE etf_id=?", (etf_b,))
        )
    map_a = {r["symbol"]: r for r in rows_a}
    map_b = {r["symbol"]: r for r in rows_b}
    shared = []
    score = 0.0
    for sym in map_a.keys() & map_b.keys():
        wa, wb = map_a[sym]["weight"], map_b[sym]["weight"]
        score += min(wa, wb)
        shared.append(
            {
                "symbol": sym,
                "name": map_a[sym]["name"] or map_b[sym]["name"],
                "weight_a": wa,
                "weight_b": wb,
            }
        )
    shared.sort(key=lambda x: -(x["weight_a"] + x["weight_b"]))
    return {
        "shared": shared,
        "overlap_score": round(score, 2),
        "count_a": len(rows_a),
        "count_b": len(rows_b),
        "note": "Overlap of tracked top holdings only, not full portfolios.",
    }


def compare_series(etf_id_base: int, etf_id_vs: int, range_key: str) -> dict:
    """Normalized % return series for two tickers over a range."""
    cutoff = range_cutoff(range_key)
    out = {}
    with db.get_db() as conn:
        for label, etf_id in (("base", etf_id_base), ("vs", etf_id_vs)):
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
            if not rows:
                out[label] = []
                continue
            base_close = rows[0]["close"]
            out[label] = [
                {"date": r["date"], "pct": round((r["close"] / base_close - 1) * 100, 3)}
                for r in rows
            ]
    return out
