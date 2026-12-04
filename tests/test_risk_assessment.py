
from app.services.risk_assessment import (
    assess_risk,
    longest_consecutive_hours,
    find_top_predicted_drivers,
)


def make_rows(scores):
    return [
        {
            "drift_score": score,
            "z_heart_rate_bpm": "2.5",
            "z_hrv_rmssd_ms": "1.2",
            "z_bp_systolic_mmhg": "0.5",
            "z_spo2_pct": "-0.3",
            "z_core_temp_c": "0.8",
            "z_sleep_hours_last_24h": "1.7",
        }
        for score in scores
    ]


def test_nominal_risk():
    rows = make_rows([0.5, 0.8, 1.0, 1.2, 0.9, 1.1])
    result = assess_risk(rows)

    assert result["status"] == "Nominal"


def test_advisory_requires_six_consecutive_hours():
    rows = make_rows([1.8] * 6)
    result = assess_risk(rows)

    assert result["status"] == "Advisory"
    assert result["max_advisory_streak"] == 6


def test_critical_requires_six_consecutive_hours():
    rows = make_rows([3.2] * 6)
    result = assess_risk(rows)

    assert result["status"] == "Critical"
    assert result["max_critical_streak"] == 6


def test_non_consecutive_hours_do_not_count():
    rows = make_rows([1.8, 1.8, 0.5, 1.8, 1.8, 1.8, 1.8])
    result = assess_risk(rows)

    assert result["status"] == "Nominal"
    assert result["max_advisory_streak"] == 4


def test_critical_has_priority_over_advisory():
    rows = make_rows([1.8] * 6 + [3.5] * 6)
    result = assess_risk(rows)

    assert result["status"] == "Critical"


def test_top_drivers():
    rows = make_rows([2.0])
    drivers = find_top_predicted_drivers(rows)

    assert len(drivers) == 3
    assert drivers[0]["metric"] == "heart_rate_bpm"


def test_empty_period():
    try:
        assess_risk([])
        assert False, "Expected ValueError"
    except ValueError:
        pass
