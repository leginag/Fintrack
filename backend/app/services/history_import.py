"""Manual price-history import from a CSV file.

Accepts the common export formats without configuration:
- Yahoo Finance "Historical Data" download (Date,Open,High,Low,Close,Adj Close,Volume)
- German portals like ariva.de / boerse-frankfurt.de (semicolon delimiter,
  DD.MM.YYYY dates, decimal commas)
- Minimal two-column date,close files with or without a header
"""
import csv
import io
from datetime import datetime

from .. import db

MAX_ROWS = 50000

DATE_HEADERS = ("date", "datum", "zeit", "time")
CLOSE_HEADERS = ("close", "schlusskurs", "schluss", "schluß", "price", "kurs", "letzter")
DATE_FORMATS = ("%Y-%m-%d", "%d.%m.%Y", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d")


class CsvParseError(ValueError):
    pass


def _detect_delimiter(line: str) -> str:
    if line.count(";") >= max(line.count(","), 1):
        return ";"
    if "\t" in line and line.count("\t") > line.count(","):
        return "\t"
    return ","


def _parse_date(raw: str) -> str | None:
    raw = raw.strip().strip('"')
    # ISO timestamps ("2024-06-03 00:00:00" / "...T00:00:00+02:00")
    if len(raw) > 10 and raw[4] == "-":
        raw = raw[:10]
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _parse_close(raw: str) -> float | None:
    s = raw.strip().strip('"').replace(" ", "").replace("€", "").replace("EUR", "").strip()
    if not s or s.lower() in ("null", "nan", "-", "n/a"):
        return None
    if "," in s and "." in s:
        # Whichever separator comes last is the decimal one.
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        value = float(s)
    except ValueError:
        return None
    return value if value > 0 else None


def _find_column(header: list[str], candidates: tuple[str, ...], forbid: str = "") -> int | None:
    for i, cell in enumerate(header):
        if forbid and forbid in cell:
            continue
        if any(cell == c or c in cell for c in candidates):
            return i
    return None


def parse_history_csv(text: str) -> list[tuple[str, float]]:
    """Return (ISO date, close) pairs. Raises CsvParseError with a reason."""
    text = text.lstrip("﻿")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise CsvParseError("The file is empty.")
    if len(lines) > MAX_ROWS:
        raise CsvParseError(f"Too many rows (max {MAX_ROWS}).")

    delim = _detect_delimiter(lines[0])
    rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=delim))

    header = [c.strip().lower() for c in rows[0]]
    date_idx = _find_column(header, DATE_HEADERS)
    if date_idx is not None:
        close_idx = _find_column(header, CLOSE_HEADERS, forbid="adj")
        if close_idx is None:
            close_idx = _find_column(header, CLOSE_HEADERS)
        if close_idx is None:
            raise CsvParseError(
                "Found no close-price column. Expected a header like "
                "'Close', 'Schlusskurs' or 'Price'."
            )
        data_rows = rows[1:]
    else:
        # No recognizable header: assume date in the first column, close in the second.
        date_idx, close_idx = 0, 1
        data_rows = rows

    out: dict[str, float] = {}
    for row in data_rows:
        if len(row) <= max(date_idx, close_idx):
            continue
        date = _parse_date(row[date_idx])
        close = _parse_close(row[close_idx])
        if date and close is not None:
            out[date] = close
    if not out:
        raise CsvParseError(
            "No usable rows found. Expected columns with a date "
            "(e.g. 2024-06-03 or 03.06.2024) and a close price."
        )
    return sorted(out.items())


def import_history(etf_id: int, text: str) -> dict:
    """Upsert parsed closes and mark the ETF as backfilled."""
    closes = parse_history_csv(text)
    with db.get_db() as conn:
        conn.executemany(
            """INSERT INTO price_history (etf_id, date, close) VALUES (?, ?, ?)
               ON CONFLICT(etf_id, date) DO UPDATE SET close=excluded.close""",
            [(etf_id, d, c) for d, c in closes],
        )
        # Imported history counts as the full backfill; the daily job now only
        # needs incremental updates.
        conn.execute("UPDATE etfs SET history_backfilled=1 WHERE id=?", (etf_id,))
    return {"imported": len(closes), "from": closes[0][0], "to": closes[-1][0]}
