def _add_etf(client, ticker="WEBN.DE"):
    resp = client.post("/api/etfs", json={"ticker": ticker})
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_add_unknown_ticker_404(client, fake_yf):
    resp = client.post("/api/etfs", json={"ticker": "NOPE.XX"})
    assert resp.status_code == 404
    assert "NOPE.XX" in resp.json()["detail"]


def test_etf_and_lot_crud(client, fake_yf):
    etf = _add_etf(client)
    assert etf["name"] == "Fake WEBN.DE"

    etfs = client.get("/api/etfs").json()
    assert len(etfs) == 1
    assert etfs[0]["price"] == 12.77  # quote fetched on add

    resp = client.post(
        f"/api/etfs/{etf['id']}/lots",
        json={"shares": 100, "purchase_price": 10.0, "purchase_date": "2026-07-07"},
    )
    assert resp.status_code == 201
    lot = resp.json()

    resp = client.put(
        f"/api/lots/{lot['id']}",
        json={"shares": 120, "purchase_price": 10.5, "purchase_date": "2026-07-07"},
    )
    assert resp.status_code == 200
    assert resp.json()["shares"] == 120

    assert client.delete(f"/api/lots/{lot['id']}").status_code == 204
    assert client.get(f"/api/etfs/{etf['id']}/lots").json() == []

    assert client.delete(f"/api/etfs/{etf['id']}").status_code == 204
    assert client.get("/api/etfs").json() == []


def test_lot_validation(client, fake_yf):
    etf = _add_etf(client)
    resp = client.post(
        f"/api/etfs/{etf['id']}/lots",
        json={"shares": -5, "purchase_price": 10.0, "purchase_date": "2026-07-07"},
    )
    assert resp.status_code == 422


def test_portfolio_summary_pnl(client, fake_yf):
    etf = _add_etf(client)
    client.post(
        f"/api/etfs/{etf['id']}/lots",
        json={"shares": 100, "purchase_price": 10.0, "purchase_date": "2026-07-07"},
    )
    client.post(
        f"/api/etfs/{etf['id']}/lots",
        json={"shares": 50, "purchase_price": 12.0, "purchase_date": "2026-07-09"},
    )
    summary = client.get("/api/portfolio/summary").json()
    total = summary["total"]
    # cost = 100*10 + 50*12 = 1600; value = 150*12.77 = 1915.5
    assert total["cost"] == 1600.0
    assert total["value"] == 1915.5
    assert total["pnl"] == 315.5
    assert abs(total["pnl_pct"] - 19.72) < 0.01

    e = summary["etfs"][0]
    assert e["day_change_pct"] is not None
    assert len(e["lots"]) == 2
    assert e["lots"][0]["pnl"] == 277.0  # 100*(12.77-10)


def test_portfolio_value_series(client, fake_yf):
    etf = _add_etf(client)
    client.post(
        f"/api/etfs/{etf['id']}/lots",
        json={"shares": 100, "purchase_price": 12.6, "purchase_date": "2026-07-07"},
    )
    series = client.get("/api/portfolio/value?range=max").json()
    dates = [p["date"] for p in series]
    assert dates[0] == "2026-07-07"  # nothing before first purchase
    assert dates[-1] == "2026-07-10"
    first, last = series[0], series[-1]
    assert first["value"] == 1260.0  # 100 * 12.60
    assert first["cost"] == 1260.0
    assert last["value"] == 1277.0  # 100 * 12.77


def test_allocation_and_overlap(client, fake_yf):
    a = _add_etf(client, "WEBN.DE")
    b = _add_etf(client, "SPYI.DE")
    client.post(
        f"/api/etfs/{a['id']}/lots",
        json={"shares": 100, "purchase_price": 10, "purchase_date": "2026-07-07"},
    )
    client.post(
        f"/api/etfs/{b['id']}/lots",
        json={"shares": 100, "purchase_price": 10, "purchase_date": "2026-07-07"},
    )
    alloc = client.get("/api/portfolio/allocation").json()
    assert len(alloc) == 2
    assert abs(sum(x["weight"] for x in alloc) - 100) < 0.1

    overlap = client.get(f"/api/portfolio/overlap?a={a['id']}&b={b['id']}").json()
    # identical fake holdings: min-sum = 4.4+4.1+3.9
    assert overlap["overlap_score"] == 12.4
    assert len(overlap["shared"]) == 3

    assert client.get(f"/api/portfolio/overlap?a={a['id']}&b={a['id']}").status_code == 422


def test_holdings_endpoint_and_override(client, fake_yf, tmp_path):
    from app import config
    from app.services import fundsdata

    etf = _add_etf(client)
    data = client.get(f"/api/etfs/{etf['id']}/holdings").json()
    assert len(data["top_holdings"]) == 3
    assert data["top_holdings"][0]["symbol"] == "AAPL"
    assert data["geo"] == []  # yfinance gives no geo; needs override

    config.OVERRIDES_PATH.parent.mkdir(parents=True, exist_ok=True)
    config.OVERRIDES_PATH.write_text(
        '{"WEBN.DE": {"geo": {"United States": 62.0, "Japan": 5.0}}}'
    )
    fundsdata.refresh_holdings_for(etf["id"], "WEBN.DE")
    data = client.get(f"/api/etfs/{etf['id']}/holdings").json()
    assert {g["region"]: g["weight"] for g in data["geo"]} == {
        "United States": 62.0,
        "Japan": 5.0,
    }
    assert data["geo"][0]["source"] == "override"
    # yfinance holdings kept alongside the geo override
    assert data["top_holdings"][0]["source"] == "yfinance"


def test_combined_geo(client, fake_yf):
    from app import config
    from app.services import fundsdata

    a = _add_etf(client, "WEBN.DE")
    b = _add_etf(client, "SPYI.DE")
    for etf_id, ticker in ((a["id"], "WEBN.DE"), (b["id"], "SPYI.DE")):
        client.post(
            f"/api/etfs/{etf_id}/lots",
            json={"shares": 100, "purchase_price": 10, "purchase_date": "2026-07-07"},
        )
    config.OVERRIDES_PATH.parent.mkdir(parents=True, exist_ok=True)
    config.OVERRIDES_PATH.write_text(
        '{"WEBN.DE": {"geo": {"United States": 60.0, "Japan": 40.0}},'
        ' "SPYI.DE": {"geo": {"United States": 80.0, "Japan": 20.0}}}'
    )
    fundsdata.refresh_holdings()
    geo = {g["region"]: g["weight"] for g in client.get("/api/portfolio/geo").json()}
    assert set(geo) == {"United States", "Japan"}
    assert 60 < geo["United States"] < 80  # value-weighted blend of 60 and 80
    assert abs(sum(geo.values()) - 100) < 0.1


def test_compare(client, fake_yf):
    a = _add_etf(client, "WEBN.DE")
    resp = client.get(f"/api/compare?base={a['id']}&vs=SPYI.DE&range=max")
    assert resp.status_code == 200
    data = resp.json()
    assert data["base"]["series"][0]["pct"] == 0
    assert data["vs"]["series"][0]["pct"] == 0
    # WEBN 12.50 -> 12.77 = +2.16%
    assert abs(data["base"]["series"][-1]["pct"] - 2.16) < 0.01
    # comparison ticker cached as inactive: not in the tracked list
    assert len(client.get("/api/etfs").json()) == 1


def test_refresh_and_status(client, fake_yf):
    etf = _add_etf(client)
    client.post(
        f"/api/etfs/{etf['id']}/lots",
        json={"shares": 10, "purchase_price": 10, "purchase_date": "2026-07-07"},
    )
    results = client.post("/api/admin/refresh", json={"what": "all"}).json()
    assert {r["job"] for r in results} == {"quotes", "history", "holdings", "snapshot"}
    assert all(r["status"] == "ok" for r in results)

    status = client.get("/api/admin/status").json()
    jobs = {r["job"]: r["status"] for r in status["last_runs"]}
    assert jobs.get("quotes") == "ok"
    assert jobs.get("snapshot") == "ok"


def test_history_backfill_retries_after_failure(client, fake_yf, monkeypatch):
    from app import db
    from app.services import yf_client

    etf = _add_etf(client)
    # Simulate a failed initial backfill: wipe history and clear the flag.
    with db.get_db() as conn:
        conn.execute("DELETE FROM price_history WHERE etf_id=?", (etf["id"],))
        conn.execute("UPDATE etfs SET history_backfilled=0 WHERE id=?", (etf["id"],))

    calls = []
    orig = yf_client.fetch_history

    def spy(symbol, period="5d"):
        calls.append(period)
        return orig(symbol, period)

    monkeypatch.setattr(yf_client, "fetch_history", spy)
    client.post("/api/admin/refresh", json={"what": "history"})
    assert calls == ["max"]  # full backfill retried, not a 5d increment

    hist = client.get(f"/api/etfs/{etf['id']}/history?range=max").json()
    assert len(hist) >= 5

    # Next run is incremental.
    calls.clear()
    client.post("/api/admin/refresh", json={"what": "history"})
    assert calls == ["5d"]


def test_history_includes_todays_quote(client, fake_yf, monkeypatch):
    from app.services import yf_client

    etf = _add_etf(client)

    def fresh_quote(symbol):
        return {"price": 13.05, "prev_close": 12.77, "market_time": "2026-07-13"}

    monkeypatch.setattr(yf_client, "fetch_quote", fresh_quote)
    client.post("/api/admin/refresh", json={"what": "quotes"})

    hist = client.get(f"/api/etfs/{etf['id']}/history?range=max").json()
    assert hist[-1] == {"date": "2026-07-13", "close": 13.05}
    # history table itself still ends 2026-07-10; the live point is appended
    assert hist[-2]["date"] == "2026-07-10"

    client.post(
        f"/api/etfs/{etf['id']}/lots",
        json={"shares": 100, "purchase_price": 10.0, "purchase_date": "2026-07-07"},
    )
    series = client.get("/api/portfolio/value?range=max").json()
    assert series[-1]["date"] == "2026-07-13"
    assert series[-1]["value"] == 1305.0  # 100 x live quote


def test_summary_total_day_change(client, fake_yf):
    etf = _add_etf(client)
    client.post(
        f"/api/etfs/{etf['id']}/lots",
        json={"shares": 100, "purchase_price": 10.0, "purchase_date": "2026-07-07"},
    )
    total = client.get("/api/portfolio/summary").json()["total"]
    # prev_close 12.70 -> price 12.77 on 100 shares
    assert total["day_change"] == 7.0
    assert abs(total["day_change_pct"] - 0.55) < 0.01


def test_overrides_status_in_admin(client, fake_yf):
    from app import config

    status = client.get("/api/admin/status").json()
    assert status["overrides"]["exists"] is False

    config.OVERRIDES_PATH.parent.mkdir(parents=True, exist_ok=True)
    config.OVERRIDES_PATH.write_text('{"WEBN.DE": {"geo": {"United States": 60.0}}}')
    status = client.get("/api/admin/status").json()
    assert status["overrides"]["valid"] is True
    assert status["overrides"]["tickers"] == ["WEBN.DE"]

    config.OVERRIDES_PATH.write_text("{not json")
    status = client.get("/api/admin/status").json()
    assert status["overrides"]["valid"] is False


def test_failed_fetch_keeps_cache(client, fake_yf, monkeypatch):
    from app.services import yf_client

    etf = _add_etf(client)
    before = client.get("/api/etfs").json()[0]
    assert before["price"] == 12.77

    def boom(symbol):
        raise yf_client.YFError("network down")

    monkeypatch.setattr(yf_client, "fetch_quote", boom)
    results = client.post("/api/admin/refresh", json={"what": "quotes"}).json()
    assert results[0]["status"] == "error"

    after = client.get("/api/etfs").json()[0]
    assert after["price"] == 12.77  # last-good cache intact
    assert after["fetched_at"] == before["fetched_at"]


def test_webmanifest_served_with_manifest_mime(client, tmp_path):
    """iOS won't honor display:standalone when the manifest comes back as
    text/plain; app.main registers .webmanifest because slim images and
    Python < 3.13 don't map it."""
    from fastapi import FastAPI
    from fastapi.staticfiles import StaticFiles
    from fastapi.testclient import TestClient

    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "manifest.webmanifest").write_text("{}")
    static_app = FastAPI()
    static_app.mount("/", StaticFiles(directory=static_dir), name="static")
    with TestClient(static_app) as c:
        resp = c.get("/manifest.webmanifest")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/manifest+json")
