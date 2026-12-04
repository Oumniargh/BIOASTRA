import numpy as np
import pandas as pd

from app.config import (
    EXERCISE_WINDOW_END_HOUR,
    EXERCISE_WINDOW_START_HOUR,
    GLITCH_DEVIATION_FACTOR,
    GLITCH_NEIGHBOURHOOD_SAMPLES,
    WORSENING_DIRECTION_BY_METRIC,
)

METRIC_COLUMNS = list(WORSENING_DIRECTION_BY_METRIC)


def load_clean_biometrics(csv_path: str) -> pd.DataFrame:
    """Read the teammate's cleaned file and keep only what the detector needs."""
    readings = pd.read_csv(csv_path)
    readings["timestamp"] = pd.to_datetime(readings["ts_utc"], utc=True)
    columns_to_keep = ["crew_id", "timestamp"] + METRIC_COLUMNS
    readings = readings[columns_to_keep]
    return readings.sort_values(["crew_id", "timestamp"]).reset_index(drop=True)


def flag_exercise_window(readings: pd.DataFrame) -> pd.DataFrame:
    """Mark readings taken during the daily exercise session."""
    hour_of_day = readings["timestamp"].dt.hour + readings["timestamp"].dt.minute / 60
    readings["is_exercise_window"] = (
        (hour_of_day >= EXERCISE_WINDOW_START_HOUR)
        & (hour_of_day < EXERCISE_WINDOW_END_HOUR)
    )
    return readings


def remove_sensor_glitches(readings: pd.DataFrame) -> pd.DataFrame:
    """Blank (set to NaN) isolated readings that are far from their neighbours."""
    window = GLITCH_NEIGHBOURHOOD_SAMPLES

    for metric in METRIC_COLUMNS:
        per_astronaut = readings.groupby("crew_id")[metric]

        local_median = per_astronaut.transform(
            lambda series: series.rolling(window, center=True, min_periods=5).median()
        )
        distance_to_median = (readings[metric] - local_median).abs()
        typical_distance = distance_to_median.groupby(readings["crew_id"]).transform(
            lambda series: series.rolling(window, center=True, min_periods=5).median()
        )

        # 1.4826 turns a median-based spread into a standard-deviation-like value
        glitch_limit = GLITCH_DEVIATION_FACTOR * (typical_distance * 1.4826 + 1e-6)
        readings.loc[distance_to_median > glitch_limit, metric] = np.nan

    return readings


def to_hourly_medians(readings: pd.DataFrame) -> pd.DataFrame:
    """One row per astronaut per hour, ignoring the exercise window."""
    outside_exercise = readings[~readings["is_exercise_window"]].set_index("timestamp")
    hourly = (
        outside_exercise.groupby("crew_id")[METRIC_COLUMNS]
        .resample("1h")
        .median()
    )
    return hourly.reset_index()


def prepare_hourly_data(csv_path: str) -> pd.DataFrame:
    """Full pipeline: cleaned CSV file -> hourly data ready for the detector."""
    readings = load_clean_biometrics(csv_path)
    readings = flag_exercise_window(readings)
    readings = remove_sensor_glitches(readings)
    return to_hourly_medians(readings)