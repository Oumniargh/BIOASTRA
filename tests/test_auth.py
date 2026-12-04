# tests/test_auth.py
import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "test.db")      # never touch the real database
    monkeypatch.setattr(config, "PASSWORD_HASH_ITERATIONS", 1000)  # fast hashing for tests
    db.init_db()
    return TestClient(app)


def login(client, username="surgeon1", password="bioastra"):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def headers(client, username="surgeon1"):
    return {"Authorization": f"Bearer {login(client, username).json()['token']}"}


def query(sql, *args):
    conn = db.connect()
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


# ---------- seeding ----------

def test_seed_creates_the_crew_the_supplies_and_the_demo_accounts(client):
    assert [r["id"] for r in query("SELECT id FROM astronauts ORDER BY id")] == [f"AST-0{i}" for i in range(1, 6)]
    assert {r["username"] for r in query("SELECT username FROM users")} == {"surgeon1", "surgeon2", "admin", "ast01", "ast02", "ast03", "ast04", "ast05"}
    inventory = {r["item"]: (r["remaining"], r["linked"]) for r in query("SELECT * FROM inventory")}
    assert inventory["electrolyte_packs"] == (14, 1)
    assert inventory["iv_hydration_kits"] == (3, 0)      # no protocol uses it
    assert len(query("SELECT 1 FROM countermeasures")) == 5


def test_seed_runs_twice_without_duplicates(client):
    db.init_db()
    assert len(query("SELECT 1 FROM users")) == 8
    assert len(query("SELECT 1 FROM astronauts")) == 5


def test_passwords_and_tokens_are_not_stored_in_clear(client):
    token = login(client).json()["token"]
    assert "bioastra" not in query("SELECT password_hash FROM users WHERE username='surgeon1'")[0][0]
    assert query("SELECT password_hash FROM users WHERE username='surgeon1'")[0][0].startswith("pbkdf2_sha256$")
    assert token not in [r["token_hash"] for r in query("SELECT token_hash FROM sessions")]


# ---------- login ----------

def test_login_returns_token_and_user_without_secrets(client):
    r = login(client)
    assert r.status_code == 200
    body = r.json()
    assert body["user"] == {"username": "surgeon1", "name": "Flight Surgeon 1", "role": "medical", "astronaut_id": None}
    assert body["token"] and "password" not in str(body)


def test_astronaut_login_carries_the_astronaut_id(client):
    assert login(client, "ast02").json()["user"]["astronaut_id"] == "AST-02"


def test_username_is_case_and_space_insensitive(client):
    assert login(client, "  Surgeon1 ").status_code == 200


def test_wrong_password_and_unknown_user_get_the_same_answer(client):
    wrong, unknown = login(client, password="nope"), login(client, "nobody")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "Wrong username or password."}


def test_deactivated_account_cannot_log_in(client):
    admin = headers(client, "admin")
    client.post("/api/admin/users/surgeon2/toggle", headers=admin)
    assert login(client, "surgeon2").status_code == 401


# ---------- sessions ----------

def test_me_needs_a_valid_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    assert client.get("/api/auth/me", headers=headers(client)).json()["username"] == "surgeon1"


def test_logout_invalidates_the_token(client):
    h = headers(client)
    assert client.post("/api/auth/logout", headers=h).status_code == 200
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_expired_session_is_rejected(client):
    h = headers(client)
    conn = db.connect(); conn.execute("UPDATE sessions SET expires_at = '2000-01-01T00:00:00Z'"); conn.commit(); conn.close()
    assert client.get("/api/auth/me", headers=h).status_code == 401


# ---------- roles ----------

def test_only_admin_can_use_the_admin_endpoints(client):
    assert client.get("/api/admin/users").status_code == 401
    assert client.get("/api/admin/users", headers=headers(client, "surgeon1")).status_code == 403
    assert client.get("/api/admin/users", headers=headers(client, "ast02")).status_code == 403
    r = client.get("/api/admin/users", headers=headers(client, "admin"))
    assert r.status_code == 200 and len(r.json()) == 8
    assert "password" not in str(r.json()) and "hash" not in str(r.json())


def test_astronaut_can_read_only_their_own_data():
    from fastapi import HTTPException
    from app.auth import ensure_can_read_astronaut
    me = {"role": "astronaut", "astronaut_id": "AST-02"}
    ensure_can_read_astronaut(me, "AST-02")
    ensure_can_read_astronaut({"role": "medical", "astronaut_id": None}, "AST-05")
    with pytest.raises(HTTPException) as e:
        ensure_can_read_astronaut(me, "AST-05")
    assert e.value.status_code == 403


# ---------- account management ----------

NEW = {"username": "surgeon3", "name": "Flight Surgeon 3", "role": "medical", "password": "orbit-2026"}


def test_admin_creates_an_account_that_can_log_in(client):
    admin = headers(client, "admin")
    r = client.post("/api/admin/users", json=NEW, headers=admin)
    assert r.status_code == 200 and "surgeon3" in [u["username"] for u in r.json()]
    assert login(client, "surgeon3", "orbit-2026").status_code == 200


def test_duplicate_username_and_bad_input_give_readable_errors(client):
    admin = headers(client, "admin")
    assert client.post("/api/admin/users", json={**NEW, "username": "surgeon1"}, headers=admin).json() == {"detail": "That username is taken."}
    short = client.post("/api/admin/users", json={**NEW, "password": "abc"}, headers=admin)
    assert short.status_code == 422 and isinstance(short.json()["detail"], str) and "password" in short.json()["detail"]
    assert client.post("/api/admin/users", json={**NEW, "role": "astronaut"}, headers=admin).status_code == 422
    assert client.post("/api/admin/users", json={**NEW, "username": "a b"}, headers=admin).status_code == 422


def test_deactivating_a_user_ends_their_session_at_once(client):
    victim = headers(client, "surgeon2")
    client.post("/api/admin/users/surgeon2/toggle", headers=headers(client, "admin"))
    assert client.get("/api/auth/me", headers=victim).status_code == 401


def test_admin_cannot_deactivate_themselves_or_unknown_users(client):
    admin = headers(client, "admin")
    assert client.post("/api/admin/users/admin/toggle", headers=admin).status_code == 400
    assert client.post("/api/admin/users/ghost/toggle", headers=admin).status_code == 404


def test_toggle_twice_reactivates(client):
    admin = headers(client, "admin")
    client.post("/api/admin/users/surgeon2/toggle", headers=admin)
    users = client.post("/api/admin/users/surgeon2/toggle", headers=admin).json()
    assert next(u for u in users if u["username"] == "surgeon2")["active"] is True
    assert login(client, "surgeon2").status_code == 200
