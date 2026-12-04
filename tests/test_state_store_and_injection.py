# tests/test_state_store_and_injection.py
import numpy as np
import pandas as pd

from app.services.injection import inject_multivariate_drift
from app.services.monitor import FleetMonitor
from app.services.state_store import load_fleet_state, save_fleet_state
from tests.helpers import make_reading


def test_loading_a_missing_file_gives_an_empty_fleet(tmp_path):
    assert load_fleet_state(tmp_path / "nothing.json").monitors == {}


def test_save_and_load_roundtrip(tmp_path):
    random_generator = np.random.default_rng(7)
    fleet = FleetMonitor()
    for hour in range(60):
        fleet.process(make_reading("AST-01", hour, random_generator))
    state_file = tmp_path / "state.json"
    save_fleet_state(fleet, state_file)
    assert load_fleet_state(state_file).to_dict() == fleet.to_dict()


def make_hourly_table():
    timestamps = pd.date_range("2026-11-10", periods=200, freq="1h", tz="UTC")
    rows = []
    for crew_id in ["AST-01", "AST-02"]:
        for timestamp in timestamps:
            rows.append({"crew_id": crew_id, "timestamp": timestamp, "heart_rate_bpm": 60.0,
                         "hrv_rmssd_ms": 65.0, "bp_systolic_mmhg": 115.0, "spo2_pct": 98.0,
                         "core_temp_c": 36.6, "sleep_hours_last_24h": 7.5})
    return pd.DataFrame(rows)


def test_injection_only_touches_the_target_after_the_start():
    hourly = make_hourly_table()
    start = pd.Timestamp("2026-11-12", tz="UTC")
    changed = inject_multivariate_drift(hourly, "AST-02", start, severity=1.0, ramp_hours=48)

    other = changed["crew_id"] == "AST-01"
    assert (changed.loc[other, "heart_rate_bpm"] == 60.0).all()                 # other astronaut untouched
    target_before = (changed["crew_id"] == "AST-02") & (changed["timestamp"] < start)
    assert (changed.loc[target_before, "heart_rate_bpm"] == 60.0).all()         # nothing before the start
    last_row = changed[(changed["crew_id"] == "AST-02")].iloc[-1]
    assert last_row["heart_rate_bpm"] > 70 and last_row["hrv_rmssd_ms"] < 50    # full effect at the end
    assert (hourly["heart_rate_bpm"] == 60.0).all()                             # original table not modified