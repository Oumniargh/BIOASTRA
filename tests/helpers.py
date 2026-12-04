# tests/helpers.py
import numpy as np

from app.schemas import HourlyReading

HEALTHY_AVERAGES = {
    "heart_rate_bpm": 60.0, "hrv_rmssd_ms": 65.0, "bp_systolic_mmhg": 115.0,
    "spo2_pct": 98.0, "core_temp_c": 36.6, "sleep_hours_last_24h": 7.5,
}
HEALTHY_NOISE = {
    "heart_rate_bpm": 2.0, "hrv_rmssd_ms": 3.0, "bp_systolic_mmhg": 2.0,
    "spo2_pct": 0.2, "core_temp_c": 0.1, "sleep_hours_last_24h": 0.05,
}


def make_reading(crew_id: str, hour: int, random_generator: np.random.Generator,
                 sick_shift_fraction: float = 0.0) -> HourlyReading:
    """A synthetic hourly reading. `sick_shift_fraction` = 1.0 means a strong multivariate illness."""
    shifts = {"heart_rate_bpm": +14, "hrv_rmssd_ms": -20, "bp_systolic_mmhg": +7,
              "spo2_pct": -1.8, "core_temp_c": +0.8, "sleep_hours_last_24h": -2.0}
    values = {metric: float(HEALTHY_AVERAGES[metric] + shifts[metric] * sick_shift_fraction
                            + random_generator.normal(0, HEALTHY_NOISE[metric]))
              for metric in HEALTHY_AVERAGES}
    timestamp = f"2026-11-10T{hour % 24:02d}:00:00Z"
    return HourlyReading(crew_id=crew_id, timestamp=timestamp, **values)