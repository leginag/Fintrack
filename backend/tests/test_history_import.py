import pytest

YAHOO_CSV = """Date,Open,High,Low,Close,Adj Close,Volume
2024-06-03,10.00,10.10,9.95,10.05,10.05,120000
2024-06-04,10.05,10.20,10.00,10.18,10.18,98000
2024-06-05,10.18,10.25,10.10,null,null,0
2024-06-06,10.18,10.30,10.12,10.29,10.29,101000
"""

GERMAN_CSV = """Datum;Erster;Hoch;Tief;Schlusskurs;Volumen
03.06.2024;10,00;10,10;9,95;10,05;120.000
04.06.2024;10,05;10,20;10,00;10,18;98.000
"""

BARE_CSV = """2024-06-03,10.05
2024-06-04,10.18
"""


def test_parse_yahoo_format():
    from app.services.history_import import parse_history_csv

    rows = parse_history_csv(YAHOO_CSV)
    assert rows == [
        ("2024-06-03", 10.05),
        ("2024-06-04", 10.18),
        ("2024-06-06", 10.29),  # null close row skipped
    ]


def test_parse_german_format():
    from app.services.history_import import parse_history_csv

    rows = parse_history_csv(GERMAN_CSV)
    assert rows == [("2024-06-03", 10.05), ("2024-06-04", 10.18)]


def test_parse_headerless():
    from app.services.history_import import parse_history_csv

    assert len(parse_history_csv(BARE_CSV)) == 2


def test_parse_garbage_raises():
    from app.services.history_import import CsvParseError, parse_history_csv

    with pytest.raises(CsvParseError):
        parse_history_csv("hello world\nthis is not a csv\n")


def test_import_endpoint(client, fake_yf, monkeypatch):
    from app import db
    from app.services import yf_client

    etf = client.post("/api/etfs", json={"ticker": "WEBN.DE"}).json()
    # Simulate the situation the import exists for: automatic backfill failed.
    with db.get_db() as conn:
        conn.execute("UPDATE etfs SET history_backfilled=0 WHERE id=?", (etf["id"],))

    resp = client.post(f"/api/etfs/{etf['id']}/history/import", json={"csv": YAHOO_CSV})
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"imported": 3, "from": "2024-06-03", "to": "2024-06-06"}

    hist = client.get(f"/api/etfs/{etf['id']}/history?range=max").json()
    dates = [p["date"] for p in hist]
    assert "2024-06-03" in dates  # imported rows present
    assert "2026-07-10" in dates  # existing fetched rows kept

    # Import marks history as backfilled: the next refresh is incremental.
    calls = []
    orig = yf_client.fetch_history

    def spy(symbol, period="5d"):
        calls.append(period)
        return orig(symbol, period)

    monkeypatch.setattr(yf_client, "fetch_history", spy)
    client.post("/api/admin/refresh", json={"what": "history"})
    assert calls == ["5d"]

    # Unparseable upload -> helpful 422, nothing changed
    resp = client.post(f"/api/etfs/{etf['id']}/history/import", json={"csv": "nope"})
    assert resp.status_code == 422
    assert client.get("/api/etfs/9999/lots").status_code == 404
