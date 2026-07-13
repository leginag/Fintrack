import pytest


@pytest.fixture()
def auth_client(tmp_path, monkeypatch):
    monkeypatch.setenv("FINTRACK_NO_SCHEDULER", "1")

    from app import config

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "PASSWORD", "family-secret")

    import app.auth as auth_module

    monkeypatch.setattr(auth_module, "_signer", None)

    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


def test_api_requires_login(auth_client):
    assert auth_client.get("/api/etfs").status_code == 401
    assert auth_client.get("/api/health").status_code == 200  # public

    status = auth_client.get("/api/auth/status").json()
    assert status == {"auth_required": True, "logged_in": False}


def test_wrong_then_right_password(auth_client):
    assert (
        auth_client.post("/api/auth/login", json={"password": "nope"}).status_code == 401
    )
    resp = auth_client.post("/api/auth/login", json={"password": "family-secret"})
    assert resp.status_code == 200
    assert auth_client.get("/api/etfs").status_code == 200

    auth_client.post("/api/auth/logout")
    assert auth_client.get("/api/etfs").status_code == 401
