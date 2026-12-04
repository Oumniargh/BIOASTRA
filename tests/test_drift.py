# tests/test_drift.py
from app.services.baseline import PersonalBaseline
from app.services.drift import (
    combine_into_drift_score,
    compute_signed_z_scores,
    find_top_drivers,
    update_cusum,
)


def make_baselines():
    return {
        "heart_rate_bpm": PersonalBaseline(60.0, 4.0),     # standard deviation 2
        "hrv_rmssd_ms": PersonalBaseline(50.0, 25.0),      # standard deviation 5
        "bp_systolic_mmhg": PersonalBaseline(115.0, 4.0),
        "spo2_pct": PersonalBaseline(98.0, 0.25),
        "core_temp_c": PersonalBaseline(36.6, 0.01),
        "sleep_hours_last_24h": PersonalBaseline(7.5, 0.04),
    }


def test_falling_hrv_gives_a_positive_score():
    z_scores = compute_signed_z_scores(make_baselines(), {"hrv_rmssd_ms": 40.0})   # 2 std below
    assert z_scores["hrv_rmssd_ms"] == 2.0          # drop is bad, so the sign is flipped


def test_rising_heart_rate_gives_a_positive_score():
    z_scores = compute_signed_z_scores(make_baselines(), {"heart_rate_bpm": 64.0})
    assert z_scores["heart_rate_bpm"] == 2.0


def test_missing_metric_is_skipped():
    z_scores = compute_signed_z_scores(make_baselines(), {"heart_rate_bpm": 60.0, "spo2_pct": float("nan")})
    assert set(z_scores) == {"heart_rate_bpm"}


def test_drift_score_is_the_average_and_empty_is_zero():
    assert combine_into_drift_score({"a": 2.0, "b": 4.0}) == 3.0
    assert combine_into_drift_score({}) == 0.0


def test_cusum_accumulates_and_never_goes_negative():
    cusum = 0.0
    for _ in range(4):
        cusum = update_cusum(cusum, 1.5)             # each hour adds 1.5 - 0.5 = 1.0
    assert cusum == 4.0
    assert update_cusum(0.0, -3.0) == 0.0


def test_top_drivers_are_sorted_and_only_worsening():
    drivers = find_top_drivers({"a": 1.0, "b": 3.0, "c": -2.0, "d": 2.0, "e": 0.5}, how_many=3)
    assert drivers == [("b", 3.0), ("d", 2.0), ("a", 1.0)]