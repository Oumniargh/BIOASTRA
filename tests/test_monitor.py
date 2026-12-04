# tests/test_monitor.py
import numpy as np

from app.config import BASELINE_WARMUP_HOURS
from app.schemas import HourlyReading
from app.services.monitor import AstronautMonitor, FleetMonitor
from app.services.triage import CRITICAL, NOMINAL
from tests.helpers import make_reading


def run_healthy_hours(monitor, how_many, random_generator, start_hour=0):
    statuses = []
    for hour in range(start_hour, start_hour + how_many):
        statuses.append(monitor.process(make_reading("AST-01", hour, random_generator)))
    return statuses


def test_warmup_is_always_nominal_and_builds_the_baseline():
    random_generator = np.random.default_rng(1)
    monitor = AstronautMonitor("AST-01")
    statuses = run_healthy_hours(monitor, BASELINE_WARMUP_HOURS - 1, random_generator)
    assert all(s.status == NOMINAL and s.drift_score == 0.0 for s in statuses)
    assert monitor.baselines is None
    run_healthy_hours(monitor, 1, random_generator, start_hour=BASELINE_WARMUP_HOURS)
    assert monitor.baselines is not None


def test_a_healthy_astronaut_is_never_flagged():
    random_generator = np.random.default_rng(2)
    monitor = AstronautMonitor("AST-01")
    statuses = run_healthy_hours(monitor, 500, random_generator)
    assert all(s.status == NOMINAL for s in statuses)


def test_an_illness_is_detected_and_not_learned_as_normal():
    random_generator = np.random.default_rng(3)
    monitor = AstronautMonitor("AST-01")
    run_healthy_hours(monitor, 100, random_generator)
    heart_rate_baseline_before = monitor.baselines["heart_rate_bpm"].mean

    sick_statuses = [monitor.process(make_reading("AST-01", 100 + i, random_generator,
                                                  sick_shift_fraction=1.0)) for i in range(48)]
    assert sick_statuses[-1].status == CRITICAL
    # the baseline must NOT have followed the illness (+14 bpm); a tiny move is fine
    assert abs(monitor.baselines["heart_rate_bpm"].mean - heart_rate_baseline_before) < 2.0
    assert sick_statuses[-1].baseline_updated is False
    assert sick_statuses[-1].drivers, "an alert must name its drivers"


def test_an_hour_without_data_holds_the_state():
    random_generator = np.random.default_rng(4)
    monitor = AstronautMonitor("AST-01")
    run_healthy_hours(monitor, 100, random_generator)
    cusum_before = monitor.cusum
    empty_hour = monitor.process(HourlyReading(crew_id="AST-01", timestamp="2026-11-14T15:00:00Z"))
    assert empty_hour.metric_values == {} and empty_hour.metric_z_scores == {}
    assert empty_hour.status == monitor.triage.status
    assert monitor.cusum == cusum_before


def test_saved_and_restored_monitor_behaves_identically():
    random_generator = np.random.default_rng(5)
    monitor = AstronautMonitor("AST-01")
    run_healthy_hours(monitor, 80, random_generator)
    restored = AstronautMonitor.from_dict(monitor.to_dict())
    next_reading = make_reading("AST-01", 80, np.random.default_rng(99), sick_shift_fraction=0.3)
    assert monitor.process(next_reading) == restored.process(next_reading)


def test_fleet_keeps_astronauts_separate():
    random_generator = np.random.default_rng(6)
    fleet = FleetMonitor()
    for hour in range(100):
        fleet.process(make_reading("AST-01", hour, random_generator))
        fleet.process(make_reading("AST-02", hour, random_generator, sick_shift_fraction=1.0 if hour > 70 else 0.0))
    assert fleet.monitors["AST-01"].triage.status == NOMINAL
    assert fleet.monitors["AST-02"].triage.status != NOMINAL