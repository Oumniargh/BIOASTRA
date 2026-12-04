import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import app
from app.services.detector_service import DetectorService, get_detector_service
from app.services.planner_service import PlannerService, get_planner_service
from app.services.simclock import SimClock
from tests.test_countermeasures import status


@pytest.fixture
def client():
    detector = DetectorService()
    detector.history["AST-02"].append(status())
    # a 15:00-style gap row after it: status held, no z-scores
    gap = status().model_copy(update={"metric_z_scores": {}, "metric_values": {}, "timestamp": "2026-11-27T11:00:00Z"})
    detector.history["AST-02"].append(gap)
    service = PlannerService(detector, SimClock("2026-11-27T10:00:00Z"), state_file=None)
    app.dependency_overrides[auth.current_user] = lambda: {
        "username": "admin", "name": "Test Admin", "role": "admin", "astronaut_id": None,
    }
    app.dependency_overrides[get_planner_service] = lambda: service
    app.dependency_overrides[get_detector_service] = lambda: detector
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_gap_row_does_not_hide_the_pattern(client):
    recs = client.get("/countermeasures/AST-02").json()["recommendations"]
    assert [r["protocol"] for r in recs][0] == "CM-05"


def test_send_then_done_flow_and_inventory(client):
    task = client.post("/countermeasures/AST-02/send", json={"protocol": "CM-05"}).json()
    assert client.get("/inventory").json()[2]["remaining"] == 1
    done = client.post(f"/tasks/{task['task_id']}/complete", json={}).json()
    assert next(i for i in done["inventory"] if i["item"] == "antimicrobial_courses")["stock"] == 1
    # the wait before a repeat only hides the suggestion; a surgeon may still send it, but not twice at once
    assert client.post("/countermeasures/AST-02/send", json={"protocol": "CM-05"}).status_code == 200
    assert client.post("/countermeasures/AST-02/send", json={"protocol": "CM-05"}).status_code == 409


def test_unknown_astronaut_and_protocol(client):
    assert client.get("/countermeasures/AST-99").status_code == 404
    assert client.post("/countermeasures/AST-02/send", json={"protocol": "CM-99"}).status_code == 404


def test_clock_endpoints(client):
    assert client.get("/clock").json()["speed"] == 1
    assert client.post("/clock/speed", json={"factor": 60}).json()["speed"] == 60
    assert client.post("/clock/speed", json={"factor": 0}).status_code == 422
    assert client.post("/clock/pause").json()["paused"] is True
    assert client.post("/clock/resume").json()["paused"] is False


def test_cabin_radiation_triggers_cm04_and_reset_restores_everything(client):
    client.post("/cabin", json={"radiation_usv_h": 107})
    assert "CM-04" in [r["protocol"] for r in client.get("/countermeasures/AST-02").json()["recommendations"]]
    client.post("/countermeasures/AST-02/send", json={"protocol": "CM-04"})
    client.post("/clock/reset")
    assert all(i["remaining"] == i["initial"] for i in client.get("/inventory").json())
    assert client.get("/countermeasures").json()["cabin_radiation_usv_h"] == 18.5
