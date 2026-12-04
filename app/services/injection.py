import pandas as pd

from app.config import INJECTED_DRIFT_FULL_EFFECT, INJECTED_DRIFT_RAMP_HOURS


def inject_multivariate_drift(hourly: pd.DataFrame, crew_id: str, start_timestamp,
                              severity: float = 1.0,
                              ramp_hours: float = INJECTED_DRIFT_RAMP_HOURS) -> pd.DataFrame:
    """Return a COPY of the hourly data where one astronaut slowly 'falls ill'.

    All six metrics move together (HR up, HRV down, sleep down, temperature up, SpO2 down,
    blood pressure up), growing linearly from 0 at `start_timestamp` to
    `severity` x INJECTED_DRIFT_FULL_EFFECT after `ramp_hours`. Missing values stay missing.
    """
    injected = hourly.copy()
    start_timestamp = pd.Timestamp(start_timestamp)
    if start_timestamp.tzinfo is None:
        start_timestamp = start_timestamp.tz_localize("UTC")

    is_target = injected["crew_id"] == crew_id
    hours_since_start = (injected["timestamp"] - start_timestamp).dt.total_seconds() / 3600
    ramp = (hours_since_start / ramp_hours).clip(lower=0.0, upper=1.0)   # 0 before start, 1 at the end

    for metric, full_effect in INJECTED_DRIFT_FULL_EFFECT.items():
        injected.loc[is_target, metric] = (
            injected.loc[is_target, metric] + severity * full_effect * ramp[is_target]
        )
    if "spo2_pct" in injected:
        injected["spo2_pct"] = injected["spo2_pct"].clip(upper=100.0)
    return injected