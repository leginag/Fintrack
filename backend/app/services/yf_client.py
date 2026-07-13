"""All yfinance access goes through this module.

Every function either returns clean data or raises YFError. Callers must treat
YFError as "keep the cached data"; nothing here mutates the database.
"""
import logging
import time

logger = logging.getLogger(__name__)

RETRIES = 2
BACKOFF_SECONDS = 2


class YFError(Exception):
    pass


class TickerNotFound(YFError):
    pass


def _with_retries(fn, *args, **kwargs):
    last_exc = None
    for attempt in range(RETRIES + 1):
        try:
            return fn(*args, **kwargs)
        except TickerNotFound:
            raise
        except Exception as exc:  # noqa: BLE001 - yfinance raises many types
            last_exc = exc
            if attempt < RETRIES:
                time.sleep(BACKOFF_SECONDS * (attempt + 1))
    raise YFError(str(last_exc)) from last_exc


def _ticker(symbol: str):
    import yfinance as yf

    return yf.Ticker(symbol)


def validate_ticker(symbol: str) -> dict:
    """Check the ticker exists and return its name/currency."""

    def _do():
        t = _ticker(symbol)
        hist = t.history(period="5d")
        if hist is None or hist.empty:
            raise TickerNotFound(f"No price data for ticker '{symbol}'")
        name, currency = "", ""
        try:
            info = t.get_info()
            name = info.get("longName") or info.get("shortName") or ""
            currency = info.get("currency") or ""
        except Exception:  # noqa: BLE001 - info endpoint is flaky; price is enough
            pass
        if not currency:
            try:
                currency = t.fast_info["currency"] or ""
            except Exception:  # noqa: BLE001
                currency = ""
        return {"ticker": symbol, "name": name, "currency": currency or "EUR"}

    return _with_retries(_do)


def fetch_quote(symbol: str) -> dict:
    """Latest price with previous close."""

    def _do():
        t = _ticker(symbol)
        price = prev_close = market_time = None
        try:
            fi = t.fast_info
            price = fi["last_price"]
            prev_close = fi["previous_close"]
        except Exception:  # noqa: BLE001
            pass
        if price is None:
            hist = t.history(period="5d")
            if hist is None or hist.empty:
                raise TickerNotFound(f"No price data for ticker '{symbol}'")
            closes = hist["Close"].dropna()
            price = float(closes.iloc[-1])
            prev_close = float(closes.iloc[-2]) if len(closes) > 1 else None
            market_time = closes.index[-1].date().isoformat()
        return {
            "price": float(price),
            "prev_close": float(prev_close) if prev_close is not None else None,
            "market_time": market_time,
        }

    return _with_retries(_do)


def fetch_history(symbol: str, period: str = "5d") -> list[tuple[str, float]]:
    """Daily closes as (ISO date, close) pairs."""

    def _do():
        hist = _ticker(symbol).history(period=period, interval="1d")
        if hist is None or hist.empty:
            raise TickerNotFound(f"No history for ticker '{symbol}'")
        out = []
        for ts, close in hist["Close"].dropna().items():
            out.append((ts.date().isoformat(), float(close)))
        return out

    return _with_retries(_do)


def fetch_funds_data(symbol: str) -> dict:
    """Top holdings and sector weightings from Yahoo's fund data.

    Returns {"top_holdings": [{symbol, name, weight}], "sectors": {label: pct}}.
    Either part may be empty — UCITS ETF coverage on Yahoo is patchy; manual
    overrides in /data/overrides/holdings.json fill the gaps.
    """

    def _do():
        fd = _ticker(symbol).funds_data
        top = []
        try:
            df = fd.top_holdings
            if df is not None and not df.empty:
                for sym, row in df.iterrows():
                    weight = row.get("Holding Percent")
                    if weight is None:
                        continue
                    top.append(
                        {
                            "symbol": str(sym),
                            "name": str(row.get("Name", "")),
                            "weight": round(float(weight) * 100, 4),
                        }
                    )
        except Exception as exc:  # noqa: BLE001
            logger.info("no top_holdings for %s: %s", symbol, exc)
        sectors = {}
        try:
            raw = fd.sector_weightings or {}
            sectors = {
                _pretty_sector(k): round(float(v) * 100, 4)
                for k, v in raw.items()
                if v
            }
        except Exception as exc:  # noqa: BLE001
            logger.info("no sector_weightings for %s: %s", symbol, exc)
        return {"top_holdings": top, "sectors": sectors}

    return _with_retries(_do)


def _pretty_sector(key: str) -> str:
    return key.replace("_", " ").title()
