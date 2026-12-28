import sqlite3


def _etf(client, ticker="WEBN.DE"):
    return client.post("/api/etfs", json={"ticker": ticker}).json()["id"]


def _owner(client, name):
    resp = client.post("/api/owners", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _lot(client, etf_id, shares, day="2026-07-07", price=10.0, **extra):
    resp = client.post(
        f"/api/etfs/{etf_id}/lots",
        json={"shares": shares, "purchase_price": price, "purchase_date": day, **extra},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_owner_crud(client):
    anna = _owner(client, "  Anna   Lee ")
    assert client.get("/api/owners").json() == [{"id": anna, "name": "Anna Lee"}]
    assert client.post("/api/owners", json={"name": "anna lee"}).status_code == 409
    assert client.post("/api/owners", json={"name": "   "}).status_code == 422
    assert client.put(f"/api/owners/{anna}", json={"name": "Anna"}).json()["name"] == "Anna"
    ben = _owner(client, "Ben")
    assert client.put(f"/api/owners/{ben}", json={"name": "Anna"}).status_code == 409
    assert client.put("/api/owners/999", json={"name": "X"}).status_code == 404
    assert client.delete(f"/api/owners/{ben}").status_code == 204
    assert client.delete(f"/api/owners/{ben}").status_code == 404


def test_same_etf_split_between_people(client, fake_yf):
    webn, spyi = _etf(client), _etf(client, "SPYI.DE")
    anna, ben = _owner(client, "Anna"), _owner(client, "Ben")
    _lot(client, webn, 100, owner_id=anna)
    _lot(client, webn, 50, day="2026-07-09", owner_id=ben)
    _lot(client, spyi, 10, day="2026-07-09", owner_id=ben)
    _lot(client, webn, 1)  # unassigned

    def summary(q=""):
        return client.get(f"/api/portfolio/summary{q}").json()

    everyone, a, b = summary(), summary(f"?owner={anna}"), summary(f"?owner={ben}")
    assert a["total"]["value"] == 1277.0
    assert b["total"]["value"] == 752.2  # 50*12.77 + 10*11.37
    assert a["total"]["day_change"] == 7.0
    # people plus the unassigned lot add up to the household
    assert everyone["total"]["value"] == round(1277.0 + 752.2 + 12.77, 2)
    # both ETFs stay listed for Anna, with a zero position in the one she lacks
    assert {e["ticker"]: e["shares"] for e in a["etfs"]} == {"SPYI.DE": 0, "WEBN.DE": 100}
    assert [lot["owner_name"] for e in everyone["etfs"] for lot in e["lots"]] == [
        "Ben", "Anna", None, "Ben",
    ]
    for s in (everyone, a, b):
        assert s["unassigned"] == [{"etf_id": webn, "ticker": "WEBN.DE", "lots": 1}]

    series_a = client.get(f"/api/portfolio/value?owner={anna}").json()
    series_b = client.get(f"/api/portfolio/value?owner={ben}").json()
    assert (series_a[0]["date"], series_a[-1]["value"]) == ("2026-07-07", 1277.0)
    assert (series_b[0]["date"], series_b[-1]["value"]) == ("2026-07-09", 752.2)

    assert [x["ticker"] for x in client.get(f"/api/portfolio/allocation?owner={anna}").json()] == [
        "WEBN.DE"
    ]


def test_live_point_and_geo_use_owner(client, fake_yf, monkeypatch):
    from app import config
    from app.services import fundsdata, yf_client

    webn, spyi = _etf(client), _etf(client, "SPYI.DE")
    anna, ben = _owner(client, "Anna"), _owner(client, "Ben")
    _lot(client, webn, 100, owner_id=anna)
    _lot(client, spyi, 100, owner_id=ben)
    config.OVERRIDES_PATH.parent.mkdir(parents=True, exist_ok=True)
    config.OVERRIDES_PATH.write_text(
        '{"WEBN.DE": {"geo": {"Japan": 100.0}}, "SPYI.DE": {"geo": {"France": 100.0}}}'
    )
    fundsdata.refresh_holdings()
    assert client.get(f"/api/portfolio/geo?owner={anna}").json() == [
        {"region": "Japan", "weight": 100.0}
    ]

    monkeypatch.setattr(
        yf_client,
        "fetch_quote",
        lambda s: {"price": 20.0, "prev_close": 12.0, "market_time": "2026-07-13"},
    )
    client.post("/api/admin/refresh", json={"what": "quotes"})
    last = client.get(f"/api/portfolio/value?owner={anna}").json()[-1]
    assert last == {"date": "2026-07-13", "value": 2000.0, "cost": 1000.0}


def test_unknown_owner_is_rejected(client, fake_yf):
    etf = _etf(client)
    for path in ("summary", "value", "allocation", "geo"):
        assert client.get(f"/api/portfolio/{path}?owner=99").status_code == 404
    body = {"shares": 1, "purchase_price": 1, "purchase_date": "2026-07-07", "owner_id": 99}
    assert client.post(f"/api/etfs/{etf}/lots", json=body).status_code == 422
    lot = _lot(client, etf, 5)
    assert client.put(f"/api/lots/{lot['id']}", json=body).status_code == 422
    # the rejected update is rolled back as a whole
    assert client.get(f"/api/etfs/{etf}/lots").json()[0]["shares"] == 5


def test_update_keeps_owner_unless_sent(client, fake_yf):
    etf = _etf(client)
    anna, ben = _owner(client, "Anna"), _owner(client, "Ben")
    lot = _lot(client, etf, 5, owner_id=anna)
    body = {"shares": 6, "purchase_price": 10, "purchase_date": "2026-07-07"}
    url = f"/api/lots/{lot['id']}"
    assert client.put(url, json=body).json()["owner_id"] == anna
    assert client.put(url, json={**body, "owner_id": ben}).json()["owner_id"] == ben


def test_owner_with_lots_cannot_be_removed(client, fake_yf):
    etf, anna = _etf(client), _owner(client, "Anna")
    lot = _lot(client, etf, 5, owner_id=anna)
    resp = client.delete(f"/api/owners/{anna}")
    assert resp.status_code == 409
    assert "WEBN.DE" in resp.json()["detail"]
    client.delete(f"/api/lots/{lot['id']}")
    assert client.delete(f"/api/owners/{anna}").status_code == 204


def test_etf_removal_protects_other_peoples_lots(client, fake_yf):
    etf = _etf(client)
    anna, ben = _owner(client, "Anna"), _owner(client, "Ben")
    _lot(client, etf, 5, owner_id=anna)
    for q in ("", f"?owner={ben}"):
        resp = client.delete(f"/api/etfs/{etf}{q}")
        assert resp.status_code == 409
        assert "Anna" in resp.json()["detail"]
    assert client.delete(f"/api/etfs/{etf}?owner={anna}").status_code == 204
    # lots of an untracked ETF no longer produce a flat zero chart
    assert client.get("/api/portfolio/value").json() == []


def test_migrates_database_without_owners(tmp_path, monkeypatch):
    from app import config, db

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "old.db")
    old = sqlite3.connect(config.DB_PATH)
    old.executescript(
        """CREATE TABLE etfs (id INTEGER PRIMARY KEY AUTOINCREMENT, ticker TEXT NOT NULL UNIQUE,
             name TEXT NOT NULL DEFAULT '', currency TEXT NOT NULL DEFAULT 'EUR',
             added_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
             history_backfilled INTEGER NOT NULL DEFAULT 0);
           CREATE TABLE lots (id INTEGER PRIMARY KEY AUTOINCREMENT,
             etf_id INTEGER NOT NULL REFERENCES etfs(id), shares REAL NOT NULL,
             purchase_price REAL NOT NULL, purchase_date TEXT NOT NULL,
             note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
           INSERT INTO etfs (ticker, added_at) VALUES ('WEBN.DE', 'x');
           INSERT INTO lots (etf_id, shares, purchase_price, purchase_date, note, created_at)
             VALUES (1, 100, 10, '2026-07-07', 'keep me', 'x');"""
    )
    old.close()
    db.init_db()
    db.init_db()  # idempotent
    with db.get_db() as conn:
        lot = dict(conn.execute("SELECT * FROM lots").fetchone())
    assert (lot["shares"], lot["note"], lot["owner_id"]) == (100, "keep me", None)
