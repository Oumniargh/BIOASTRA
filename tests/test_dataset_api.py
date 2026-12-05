import csv
from datetime import datetime, timedelta, timezone
from io import StringIO

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import app
from app.services.crew_data import clear_crew_snapshot_cache, get_replayed_status_history
from app.services.detector_service import DetectorService
from app.services.dataset_service import _normalize_csv
from app.services.planner_service import PlannerService, get_planner_service
from app.services.simclock import SimClock


@pytest.fixture
def dataset_client(tmp_path, monkeypatch):
    state_dir = tmp_path / "state"
    monkeypatch.setattr(db, "DB_FILE", state_dir / "crew-test.db")
    monkeypatch.setattr(config, "STATE_DIR", state_dir)
    monkeypatch.setattr(config, "ACTIVE_DATASET_FILE", state_dir / "active_biometrics.csv")
    monkeypatch.setattr(config, "ACTIVE_DATASET_META", state_dir / "active_dataset.json")
    monkeypatch.setattr(config, "PASSWORD_HASH_ITERATIONS", 1000)
    clear_crew_snapshot_cache()
    db.init_db()

    detector = DetectorService(state_file=tmp_path / "detector.json")
    detector.history.update(get_replayed_status_history())
    service = PlannerService(detector, SimClock(), state_file=None)
    monkeypatch.setitem(app.dependency_overrides, get_planner_service, lambda: service)

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.pop(get_planner_service, None)
    clear_crew_snapshot_cache()


def admin_headers(client):
    response = client.post("/api/auth/login", json={"username": "admin", "password": config.DEMO_PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


def make_dataset(rows=72):
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "timestamp", "crew_id", "crew_name", "heart_rate_bpm", "hrv_rmssd_ms",
        "bp_systolic_mmhg", "bp_diastolic_mmhg", "spo2_pct", "core_temp_c",
        "sleep_hours_last_24h", "cumulative_rad_msv",
    ])
    start = datetime(2026, 11, 10, tzinfo=timezone.utc)
    for index in range(rows):
        writer.writerow([
            (start + timedelta(hours=index)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "JURY-01", "Cmdr. Demo Pilot", 60 + index / 10, 58, 118, 74,
            98.5, 36.5, 7.5, 1.25 + index / 100,
        ])
    return output.getvalue().encode("utf-8")


def test_uploaded_dataset_drives_roster_and_can_restore_bundled_data(dataset_client):
    headers = admin_headers(dataset_client)
    uploaded = dataset_client.post(
        "/api/datasets/import",
        headers=headers,
        files={"file": ("jury-telemetry.csv", make_dataset(), "text/csv")},
    )

    assert uploaded.status_code == 200
    metadata = uploaded.json()
    assert metadata["source"] == "upload"
    assert metadata["filename"] == "jury-telemetry.csv"
    assert metadata["rows"] == 72
    assert metadata["crew_ids"] == ["JURY-01"]

    crew = dataset_client.get("/api/crew", headers=headers)
    assert crew.status_code == 200
    assert len(crew.json()) == 1
    assert crew.json()[0]["id"] == "JURY-01"
    assert crew.json()[0]["name"] == "Cmdr. Demo Pilot"
    assert crew.json()[0]["vitals"]["hr"] == 67.1

    restored = dataset_client.post("/api/datasets/restore", headers=headers)
    assert restored.status_code == 200
    assert restored.json()["source"] == "bundled"
    assert restored.json()["crew_count"] == 5
    restored_crew = dataset_client.get("/api/crew", headers=headers).json()
    assert [person["id"] for person in restored_crew] == ["AST-01", "AST-02", "AST-03", "AST-04", "AST-05"]


def test_invalid_dataset_is_rejected_without_changing_active_source(dataset_client):
    headers = admin_headers(dataset_client)
    before = dataset_client.get("/api/datasets/active", headers=headers).json()
    response = dataset_client.post(
        "/api/datasets/import",
        headers=headers,
        files={"file": ("missing-columns.csv", b"crew_id,timestamp\nJURY-01,2026-11-10T00:00:00Z\n", "text/csv")},
    )

    assert response.status_code == 422
    assert "Missing required biometrics columns" in response.json()["detail"]
    after = dataset_client.get("/api/datasets/active", headers=headers).json()
    assert after["source"] == before["source"] == "bundled"


def test_mission_day_corrects_mixed_timestamp_formats():
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "timestamp", "mission_day", "crew_id", "heart_rate_bpm", "hrv_rmssd_ms",
        "bp_systolic_mmhg", "spo2_pct", "core_temp_c", "sleep_hours_last_24h",
    ])
    epoch_one_hour_early = int(datetime(2026, 11, 10, tzinfo=timezone.utc).timestamp())
    writer.writerow(["2026-11-10T00:00:00Z", 0, "JURY-01", 60, 55, 118, 98, 36.5, 7])
    writer.writerow([epoch_one_hour_early, 1 / 24, "JURY-01", 61, 54, 119, 98, 36.5, 7])

    normalized = _normalize_csv(output.getvalue().encode("utf-8"))

    assert normalized["ts_utc"].tolist() == [
        "2026-11-10T00:00:00Z",
        "2026-11-10T01:00:00Z",
    ]
