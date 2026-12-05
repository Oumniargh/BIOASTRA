# tests/test_api.py
import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import app
from app.services.detector_service import DetectorService, get_detector_service


@pytest.fixture
def client(tmp_path):
    service = DetectorService(state_file=tmp_path / "state.json")
    app.dependency_overrides[auth.current_user] = lambda: {
        "username": "admin", "name": "Test Admin", "role": "admin", "astronaut_id": None,
    }
    app.dependency_overrides[get_detector_service] = lambda: service
    yield TestClient(app)
    app.dependency_overrides.clear()


def reading(hour: int, crew_id: str = "AST-01") -> dict:
    return {"crew_id": crew_id, "timestamp": f"2026-11-10T{hour:02d}:00:00Z", "heart_rate_bpm": 60.0,
            "hrv_rmssd_ms": 65.0, "bp_systolic_mmhg": 115.0, "spo2_pct": 98.0,
            "core_temp_c": 36.6, "sleep_hours_last_24h": 7.5}


def test_health(client):
    assert client.get("/health").json() == {"ok": True}


def test_post_reading_returns_the_agreed_contract(client):
    answer = client.post("/readings", json=reading(0)).json()
    expected_fields = {"crew_id", "timestamp", "status", "drift_score", "cusum", "metric_z_scores",
                       "metric_values", "baseline_mean", "baseline_std", "drivers", "baseline_updated"}
    assert set(answer) == expected_fields
    assert answer["status"] == "Nominal"


def test_status_and_history(client):
    client.post("/readings", json=reading(0))
    client.post("/readings", json=reading(1))
    client.post("/readings", json=reading(2, crew_id="AST-02"))
    assert {s["crew_id"] for s in client.get("/status").json()} == {"AST-01", "AST-02"}
    assert client.get("/status/AST-01").json()["timestamp"] == "2026-11-10T01:00:00Z"
    assert len(client.get("/history/AST-01").json()) == 2


def test_unknown_astronaut_is_404_and_bad_input_is_422(client):
    assert client.get("/status/AST-99").status_code == 404
    assert client.post("/readings", json={"crew_id": "AST-01"}).status_code == 422
