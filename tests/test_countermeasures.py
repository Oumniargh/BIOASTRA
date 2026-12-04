"""Countermeasure planner: rules, scarcity, send -> Done -> stock, saved state, and the frontend routes."""
from datetime import datetime, timezone
import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import auth, db
from app.routes import planner as planner_routes
from app.routes import supplies as supplies_routes
from app.schemas import HourlyHealthStatus
from app.services.countermeasures import DEFAULT_CATALOG, DEFAULT_STOCK, InsufficientSupply, Inventory, TaskLedger
from app.services.planner_service import PlannerService, get_planner_service
from app.services.simclock import SimClock

NOON = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)
MEAN = {"heart_rate_bpm": 62, "hrv_rmssd_ms": 55, "bp_systolic_mmhg": 118, "spo2_pct": 97.5, "core_temp_c": 36.7,
        "sleep_hours_last_24h": 7.2}


def status(crew_id="AST-02", level="Critical", drift=4.0, z=None):
    z = CRITICAL_Z if z is None else z
    values = {m: MEAN[m] for m in MEAN}
    return HourlyHealthStatus(crew_id=crew_id, timestamp="2026-11-20T12:00:00Z", status=level, drift_score=drift, cusum=0,
                              metric_z_scores=z, metric_values=values, baseline_mean=dict(MEAN),
                              baseline_std={m: 1.0 for m in MEAN}, drivers=[], baseline_updated=False)


CRITICAL_Z = {"heart_rate_bpm": 3, "hrv_rmssd_ms": 3.5, "bp_systolic_mmhg": 1.5, "spo2_pct": 1.2, "core_temp_c": 2,
              "sleep_hours_last_24h": 2.5}
FLUID_Z = {"heart_rate_bpm": 2, "hrv_rmssd_ms": 2.2}
SLEEP_Z = {"sleep_hours_last_24h": 2.4}


class FakeDetector:
    def __init__(self, statuses):
        self.statuses = statuses

    def latest_status_of_everyone(self):
        return self.statuses

    def history_of(self, crew_id, limit):
        return [s for s in self.statuses if s.crew_id == crew_id]


def make(statuses, tmp_path=None):
    return PlannerService(FakeDetector(statuses), SimClock(), state_file=(tmp_path / "planner.json") if tmp_path else None)


def protocols(plan, crew_id):
    return [r["protocol"] for r in plan["crew"][crew_id]["recommendations"]]


def test_rules_pick_the_right_protocol():
    service = make([status("A", "Critical", 4, CRITICAL_Z), status("B", "Advisory", 2, FLUID_Z),
                    status("C", "Advisory", 1.8, SLEEP_Z), status("D", "Nominal", 0.2, {})])
    plan = service.plan()
    assert protocols(plan, "A") == ["CM-05", "CM-03"]
    assert protocols(plan, "B") == ["CM-02"]
    assert protocols(plan, "C") == ["CM-01"]
    assert "Cabin lighting is now NIGHT_RED_DIM" in plan["crew"]["C"]["recommendations"][0]["fits_reason"]   # sim clock starts at 00:00
    assert protocols(plan, "D") == []


def test_radiation_storm_recommends_shelter_for_everyone():
    service = make([status("A", "Nominal", 0.1, {}), status("B", "Nominal", 0.1, {})])
    service.set_cabin(100.0)
    plan = service.plan()
    assert protocols(plan, "A") == ["CM-04"] and protocols(plan, "B") == ["CM-04"]


def test_scarcity_serves_the_most_critical_first_and_escalates_the_rest():
    crew = [status(f"A{i}", "Critical", 5 - i, CRITICAL_Z) for i in range(3)]       # 2 courses on board, 3 astronauts
    plan = make(crew).plan()
    assert [plan["crew"][f"A{i}"]["recommendations"][0]["available"] for i in range(3)] == [True, True, False]
    assert plan["crew"]["A2"]["recommendations"][0]["escalate_to_earth"] is True
    assert [e["crew_id"] for e in plan["earth_escalations"]] == ["A2"]
    assert plan["earth_escalations"][0]["key"] == "ESC-A2-CM-05"
    assert plan["crew"]["A2"]["recommendations"][0]["alternative"]                    # CM-03 needs no supplies


def test_send_reserves_and_done_deducts_only_what_was_used(tmp_path):
    service = make([status("B", "Advisory", 2, FLUID_Z)])
    task = service.send("B", "CM-02", "Dr. Surgeon", "before sleep")
    assert task["note"] == "before sleep" and task["supplies"] == [{"item": "electrolyte_packs", "needed": 2}]
    inv = {i["item"]: i for i in service.inventory.snapshot()}["electrolyte_packs"]
    assert (inv["stock"], inv["reserved"], inv["remaining"], inv["free"], inv["total"]) == (14, 2, 12, 12, 14)
    assert protocols(service.plan(), "B") == []                                       # waiting: not recommended again
    out = service.complete(task["id"], [{"item": "electrolyte_packs", "qty": 1}])
    assert out["removed"] == [{"item": "electrolyte_packs", "qty": 1}]
    inv = {i["item"]: i for i in out["inventory"]}["electrolyte_packs"]
    assert (inv["stock"], inv["reserved"]) == (13, 0)
    assert service.ledger.usage[0]["qty"] == 1 and service.ledger.usage[0]["task_id"] == task["id"]
    assert protocols(service.plan(), "B") == []                                       # cooling down for 12 h


def test_send_is_refused_when_it_does_not_fit_or_is_exhausted():
    service = make([status("B", "Advisory", 2, FLUID_Z), status("N", "Nominal", 0, {})])
    with pytest.raises(ValueError, match="does not fit"):
        service.send("B", "CM-05")                                                    # not Critical
    with pytest.raises(ValueError, match="does not fit"):
        service.send("N", "CM-02")
    with pytest.raises(KeyError):
        service.send("GHOST", "CM-02")
    service.send("B", "CM-02")
    with pytest.raises(ValueError, match="already"):
        service.send("B", "CM-02")


def test_complete_is_all_or_nothing_and_rejects_above_stock():
    service = make([status("B", "Advisory", 2, FLUID_Z)])
    task = service.send("B", "CM-02")
    with pytest.raises(InsufficientSupply):
        service.complete(task["id"], [{"item": "electrolyte_packs", "qty": 1}, {"item": "radioprotectant_doses", "qty": 99}])
    snap = {i["item"]: i for i in service.inventory.snapshot()}
    assert snap["electrolyte_packs"]["stock"] == 14 and snap["electrolyte_packs"]["reserved"] == 2     # nothing changed
    assert service.ledger.tasks[task["id"]].status == "open"
    from app.services.countermeasures import UnknownSupply
    with pytest.raises(UnknownSupply):
        service.complete(task["id"], [{"item": "unobtainium", "qty": 1}])


def test_custom_recommendation_uses_the_same_path():
    service = make([status("B", "Advisory", 2, FLUID_Z)])
    with pytest.raises(ValueError):
        service.send_custom("B", " ", "x", [])
    with pytest.raises(InsufficientSupply):
        service.send_custom("B", "Rest", "Sleep", [{"item": "electrolyte_packs", "needed": 99}])
    task = service.send_custom("B", "Extra fluids", "Drink more.", [{"item": "electrolyte_packs", "needed": 3}], "Dr. S")
    assert task["protocol"] == "custom" and task["label"] == "Extra fluids"
    assert service.ledger.attending("B")["name"] == "Dr. S"
    service.complete(task["id"], [{"item": "electrolyte_packs", "qty": 3}])
    assert service.ledger.attending("B") is None


def test_log_use_without_a_task():
    service = make([status("B", "Nominal", 0, {})])
    out = service.log_use("B", [{"item": "electrolyte_packs", "qty": 2}])
    assert out["removed"] == [{"item": "electrolyte_packs", "qty": 2}]
    assert service.ledger.usage[0]["task_id"] is None


def test_state_survives_a_restart(tmp_path):
    first = make([status("B", "Advisory", 2, FLUID_Z)], tmp_path)
    open_task = first.send("B", "CM-02", "Dr. S")
    done = first.send_custom("B", "Rest", "Sleep.", [{"item": "electrolyte_packs", "needed": 1}], "Dr. S")
    first.complete(done["id"])
    second = make([status("B", "Advisory", 2, FLUID_Z)], tmp_path)
    assert [t["id"] for t in second.ledger.tasks_for("B")] == [open_task["id"], done["id"]]
    snap = {i["item"]: i for i in second.inventory.snapshot()}["electrolyte_packs"]
    assert (snap["stock"], snap["reserved"]) == (13, 2)
    assert second.ledger.usage[0]["qty"] == 1
    assert second.send_custom("B", "Again", "x", [], "Dr. S")["id"] == "T-3"          # counter continues


def test_reset_restores_everything(tmp_path):
    service = make([status("B", "Advisory", 2, FLUID_Z)], tmp_path)
    service.complete(service.send("B", "CM-02")["id"])
    service.reset()
    assert service.ledger.tasks == {} and service.ledger.usage == []
    assert {i["item"]: i["stock"] for i in service.inventory.snapshot()} == DEFAULT_STOCK


# ---------------------------------------------------------------- the HTTP routes the frontend calls
@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "planner-api.db")
    db.init_db()
    service = make([status("B", "Advisory", 2, FLUID_Z), status("A", "Critical", 4, CRITICAL_Z)], tmp_path)
    test_app = FastAPI()
    test_app.include_router(planner_routes.frontend_router)
    test_app.include_router(supplies_routes.router)
    test_app.dependency_overrides[auth.current_user] = lambda: {
        "username": "surgeon1", "name": "Dr. S", "role": "medical", "astronaut_id": None,
    }
    test_app.dependency_overrides[get_planner_service] = lambda: service
    with TestClient(test_app) as test_client:
        yield test_client
    test_app.dependency_overrides.clear()


def test_frontend_flow_over_http(client):
    recs = client.get("/api/crew/B/countermeasures").json()
    assert [r["protocol"] for r in recs] == ["CM-02"]
    assert {"protocol", "label", "fits_reason", "supplies", "available", "blocked_reason", "alternative"} <= set(recs[0])
    assert client.get("/api/crew/NOPE/countermeasures").status_code == 404

    sent = client.post("/api/crew/B/countermeasures/apply", json={"protocol": "CM-02", "note": "hi", "assigned_by": "Dr. S"})
    assert sent.status_code == 200 and sent.json()["assigned_by"] == "Dr. S"
    assert client.post("/api/crew/B/countermeasures/apply", json={"protocol": "CM-02"}).status_code == 409
    assert client.post("/api/crew/B/countermeasures/apply", json={"protocol": "CM-05"}).status_code == 409
    assert client.post("/api/crew/B/countermeasures/apply", json={"protocol": "CM-99"}).status_code == 404

    tasks = client.get("/api/crew/B/tasks").json()
    assert tasks[0]["status"] == "open" and tasks[0]["supplies"] == [{"item": "electrolyte_packs", "needed": 2}]
    assert client.get("/api/crew/B/attending").json()["name"] == "Dr. S"

    too_many = client.post(f"/api/tasks/{tasks[0]['id']}/complete", json={"used": [{"item": "electrolyte_packs", "qty": 99}]})
    assert too_many.status_code == 409 and "left" in too_many.json()["detail"]
    done = client.post(f"/api/tasks/{tasks[0]['id']}/complete", json={"used": [{"item": "electrolyte_packs", "qty": 2}]})
    assert done.status_code == 200 and done.json()["removed"] == [{"item": "electrolyte_packs", "qty": 2}]
    assert client.post(f"/api/tasks/{tasks[0]['id']}/complete", json={}).status_code == 409       # already done
    usage = client.get("/api/supplies/usage").json()
    assert usage[0]["item"] == "electrolyte_packs" and usage[0]["task_id"] == tasks[0]["id"]
    inv = {i["item"]: i for i in client.get("/api/inventory").json()}
    assert inv["electrolyte_packs"]["remaining"] == 12 and inv["electrolyte_packs"]["total"] == 14
    assert inv["iv_hydration_kits"]["linked"] is False

    assert client.post("/api/supplies/use", json={"astronaut_id": "B", "used": [{"item": "electrolyte_packs", "qty": 1}]}).status_code == 200
    assert client.post("/api/supplies/use", json={"astronaut_id": "B", "used": [{"item": "nope", "qty": 1}]}).status_code == 422
    custom = client.post("/api/crew/B/recommendations", json={"title": "Rest", "text": "Sleep.", "supplies": [{"item": "electrolyte_packs", "needed": 1}]})
    assert custom.status_code == 200 and custom.json()["protocol"] == "custom"
    assert client.post("/api/crew/B/recommendations", json={"title": "", "text": "x"}).status_code == 422


def test_automatic_task_sync_accepts_sqlite_row_auth(client):
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    user = connection.execute(
        "SELECT 'astro-b' AS username, 'Crew B' AS name, 'astronaut' AS role, 'B' AS astronaut_id"
    ).fetchone()
    client.app.dependency_overrides[auth.current_user] = lambda: user

    response = client.get("/api/crew/B/tasks")

    assert response.status_code == 200
    assert any(task["is_recommendation"] for task in response.json())
    connection.close()


def test_astronaut_auto_task_can_be_marked_not_done_without_using_stock(client):
    client.app.dependency_overrides[auth.current_user] = lambda: {
        "username": "astro-b", "name": "Crew B", "role": "astronaut", "astronaut_id": "B",
    }
    tasks = client.get("/api/crew/B/tasks").json()
    recommendation = next(task for task in tasks if task["is_recommendation"])
    before = {item["item"]: item for item in client.get("/api/inventory").json()}["electrolyte_packs"]

    assert recommendation["status"] == "open"
    assert client.get("/api/crew/B/tasks").json()[0]["id"] == recommendation["id"]
    response = client.post(f"/api/tasks/{recommendation['id']}/not-done", json={})

    assert response.status_code == 200 and response.json()["status"] == "not_done"
    after = {item["item"]: item for item in client.get("/api/inventory").json()}["electrolyte_packs"]
    assert after["stock"] == before["stock"] and after["reserved"] == 0
    assert client.get("/api/supplies/usage").json() == []
    assert len(client.get("/api/crew/B/tasks").json()) == 1


def test_auto_task_completion_logs_actual_supply_use(client):
    client.app.dependency_overrides[auth.current_user] = lambda: {
        "username": "astro-b", "name": "Crew B", "role": "astronaut", "astronaut_id": "B",
    }
    task = next(task for task in client.get("/api/crew/B/tasks").json() if task["is_recommendation"])
    response = client.post(
        f"/api/tasks/{task['id']}/complete",
        json={"used": [{"item": "electrolyte_packs", "qty": 1}]},
    )

    assert response.status_code == 200
    assert response.json()["removed"] == [{"item": "electrolyte_packs", "qty": 1}]
    inventory = {item["item"]: item for item in client.get("/api/inventory").json()}
    assert inventory["electrolyte_packs"]["stock"] == 13
    usage = client.get("/api/supplies/usage").json()
    assert usage[0]["qty"] == 1 and usage[0]["task_id"] == task["id"]


def test_surgeon_may_resend_during_the_repeat_wait_but_not_twice_at_once():
    service = make([status("A", "Critical", 4, CRITICAL_Z)])
    first = service.send("A", "CM-05")
    with pytest.raises(ValueError, match="already"):
        service.send("A", "CM-05")
    service.complete(first["id"])
    assert "CM-05" not in protocols(service.plan(), "A")                  # hidden while cooling down
    assert service.send("A", "CM-05")["protocol"] == "CM-05"             # but the surgeon may still send it
