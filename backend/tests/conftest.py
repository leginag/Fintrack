import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """TestClient on a fresh temp database, scheduler disabled, no auth."""
    monkeypatch.setenv("FINTRACK_NO_SCHEDULER", "1")
    monkeypatch.delenv("FINTRACK_PASSWORD", raising=False)

    from app import config

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "OVERRIDES_PATH", tmp_path / "overrides" / "holdings.json")
    monkeypatch.setattr(config, "PASSWORD", "")

    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def fake_yf(monkeypatch):
    """Replace all yfinance calls with deterministic fakes."""
    from app.services import yf_client

    prices = {"WEBN.DE": 12.77, "SPYI.DE": 11.37}
    history = {
        "WEBN.DE": [
            ("2026-07-06", 12.50),
            ("2026-07-07", 12.60),
            ("2026-07-08", 12.55),
            ("2026-07-09", 12.70),
            ("2026-07-10", 12.77),
        ],
        "SPYI.DE": [
            ("2026-07-06", 11.10),
            ("2026-07-07", 11.20),
            ("2026-07-08", 11.15),
            ("2026-07-09", 11.30),
            ("2026-07-10", 11.37),
        ],
    }

    def validate_ticker(symbol):
        if symbol not in prices:
            raise yf_client.TickerNotFound(f"No price data for ticker '{symbol}'")
        return {"ticker": symbol, "name": f"Fake {symbol}", "currency": "EUR"}

    def fetch_quote(symbol):
        if symbol not in prices:
            raise yf_client.TickerNotFound(f"No price data for ticker '{symbol}'")
        closes = history[symbol]
        return {
            "price": prices[symbol],
            "prev_close": closes[-2][1],
            "market_time": closes[-1][0],
        }

    def fetch_history(symbol, period="5d"):
        if symbol not in history:
            raise yf_client.TickerNotFound(f"No history for ticker '{symbol}'")
        return list(history[symbol])

    def fetch_funds_data(symbol):
        return {
            "top_holdings": [
                {"symbol": "AAPL", "name": "Apple Inc", "weight": 4.4},
                {"symbol": "MSFT", "name": "Microsoft", "weight": 4.1},
                {"symbol": "NVDA", "name": "NVIDIA", "weight": 3.9},
            ],
            "sectors": {"Technology": 25.0, "Financial Services": 15.0},
        }

    monkeypatch.setattr(yf_client, "validate_ticker", validate_ticker)
    monkeypatch.setattr(yf_client, "fetch_quote", fetch_quote)
    monkeypatch.setattr(yf_client, "fetch_history", fetch_history)
    monkeypatch.setattr(yf_client, "fetch_funds_data", fetch_funds_data)
    return {"prices": prices, "history": history}
