import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.main import app


@pytest.fixture()
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def login(client, user, pw="Demo@123"):
    return client.post("/api/auth/login", json={"username": user, "password": pw})


def test_login_ok_and_me(client):
    r = login(client, "admin")
    assert r.status_code == 200 and r.json()["user"]["role"] == "admin"
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.status_code == 200 and me.json()["username"] == "admin"


def test_wrong_password_and_no_token(client):
    assert login(client, "admin", "nope").status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_all_five_roles_can_login(client):
    for u in ["salesman_a", "admin", "production", "accountant", "owner"]:
        assert login(client, u).status_code == 200
