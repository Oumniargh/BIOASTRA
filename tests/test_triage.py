# tests/test_triage.py
from app.config import PERSISTENCE_HOURS
from app.services.triage import ADVISORY, CRITICAL, NOMINAL, TriageTracker


def test_one_noisy_hour_does_not_raise_an_alert():
    tracker = TriageTracker()
    assert tracker.update(drift_score=5.0, cusum=0.0) == NOMINAL


def test_advisory_needs_the_score_to_persist():
    tracker = TriageTracker()
    for _ in range(PERSISTENCE_HOURS - 1):
        assert tracker.update(2.0, 0.0) == NOMINAL
    assert tracker.update(2.0, 0.0) == ADVISORY


def test_critical_needs_a_persistent_high_score():
    tracker = TriageTracker()
    for _ in range(PERSISTENCE_HOURS):
        tracker.update(4.0, 0.0)
    assert tracker.status == CRITICAL


def test_big_cusum_alone_gives_advisory():
    tracker = TriageTracker()
    assert tracker.update(0.4, 9.0) == ADVISORY


def test_recovers_to_nominal_and_keeps_status_in_between():
    tracker = TriageTracker()
    for _ in range(PERSISTENCE_HOURS):
        tracker.update(2.0, 0.0)
    assert tracker.status == ADVISORY
    assert tracker.update(1.0, 0.0) == ADVISORY     # in between: keep the old status
    assert tracker.update(0.2, 0.0) == NOMINAL      # clearly calm: back to normal


def test_state_can_be_saved_and_restored():
    tracker = TriageTracker()
    for _ in range(3):
        tracker.update(2.0, 0.0)
    restored = TriageTracker.from_dict(tracker.to_dict())
    assert restored.to_dict() == tracker.to_dict()