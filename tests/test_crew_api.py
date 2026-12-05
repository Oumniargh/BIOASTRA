import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import app
from app.services.crew_data import clear_crew_snapshot_cache


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "crew-test.db")
    monkeypatch.setattr(config, "PASSWORD_HASH_ITERATIONS", 1000)
    clear_crew_snapshot_cache()
    db.init_db()
    with TestClient(app) as test_client:
        yield test_client
    clear_crew_snapshot_cache()


def token(client, username="surgeon1"):
    response = client.post("/api/auth/login", json={"username": username, "password": "bioastra"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_crew_roster_requires_authentication(client):
    assert client.get("/api/crew").status_code == 401


def test_crew_roster_matches_frontend_contract(client):
    response = client.get("/api/crew", headers=token(client))
    assert response.status_code == 200
    rows = response.json()
    assert [row["id"] for row in rows] == ["AST-01", "AST-02", "AST-03", "AST-04", "AST-05"]

    row = rows[0]
    assert set(row) == {
        "id", "name", "role", "status", "drift", "vitals", "updated_at",
        "unacked_critical", "trend", "attending", "baseline",
    }
    assert row["status"] in {"nominal", "advisory", "critical"}
    assert isinstance(row["drift"], (int, float))
    assert set(row["vitals"]) == {"hr", "hrv", "spo2", "temp", "sys", "dia", "sleep", "dose"}
    assert len(row["trend"]) <= 12


def test_real_dataset_marks_only_ast02_as_critical(client):
    rows = client.get("/api/crew", headers=token(client)).json()
    by_id = {row["id"]: row for row in rows}
    assert by_id["AST-02"]["status"] == "critical"
    assert all(by_id[cid]["status"] == "nominal" for cid in ["AST-01", "AST-03", "AST-04", "AST-05"])


def test_astronaut_sees_only_their_own_roster_row(client):
    rows = client.get("/api/crew", headers=token(client, "ast02")).json()
    assert [row["id"] for row in rows] == ["AST-02"]

