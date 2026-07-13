"""Manual smoke test against real Yahoo Finance (not run in CI).

Usage: python tests/smoke_yfinance.py [TICKER ...]
Documents what data Yahoo actually provides for UCITS ETFs.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services import yf_client  # noqa: E402

tickers = sys.argv[1:] or ["WEBN.DE", "SPYI.DE"]
for t in tickers:
    print(f"\n=== {t} ===")
    try:
        print("validate:", yf_client.validate_ticker(t))
        print("quote:   ", yf_client.fetch_quote(t))
        hist = yf_client.fetch_history(t, period="1mo")
        print(f"history:  {len(hist)} rows, last: {hist[-1]}")
        funds = yf_client.fetch_funds_data(t)
        print(f"holdings: {len(funds['top_holdings'])} rows")
        for h in funds["top_holdings"][:10]:
            print(f"   {h['symbol']:8s} {h['weight']:6.2f}%  {h['name']}")
        print(f"sectors:  {funds['sectors']}")
    except yf_client.YFError as exc:
        print("ERROR:", exc)
