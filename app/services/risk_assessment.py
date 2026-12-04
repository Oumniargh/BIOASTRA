
import pandas as pd

from app.config import (
    ADVISORY_SCORE_THRESHOLD,
    CRITICAL_SCORE_THRESHOLD,
    PERSISTENCE_HOURS,
    TOP_DRIVERS_COUNT,
)


# Names correspond exactly to forecast_48h.csv
Z_SCORE_COLUMNS = {
    "heart_rate_bpm": "z_heart_rate_bpm",
    "hrv_rmssd_ms": "z_hrv_rmssd_ms",
    "bp_systolic_mmhg": "z_bp_systolic_mmhg",
    "spo2_pct": "z_spo2_pct",
    "core_temp_c": "z_core_temp_c",
    "sleep_hours_last_24h": "z_sleep_hours_last_24h",
}


def longest_consecutive_hours(scores, threshold):
    """Return the longest consecutive period above a threshold."""
    longest = 0
    current = 0

    for score in scores:
        if score > threshold:
            current += 1
            longest = max(longest, current)
        else:
            current = 0

    return longest


def find_top_predicted_drivers(rows):
    """
    Find the strongest positive Z-scores.
    Missing and non-numeric values are ignored.
    """
    drivers = []

    for metric, column in Z_SCORE_COLUMNS.items():
        values = []

        for row in rows:
            value = pd.to_numeric(
                row.get(column),
                errors="coerce"
            )

            if pd.notna(value) and value > 0:
                values.append(float(value))

        if values:
            drivers.append((metric, max(values)))

    drivers.sort(key=lambda item: item[1], reverse=True)

    return [
        {
            "metric": metric,
            "max_z_score": round(score, 2)
        }
        for metric, score in drivers[:TOP_DRIVERS_COUNT]
    ]


def assess_risk(rows):
    """
    Assess the risk using all forecast hours available
    up to the current predicted hour.

    Rows must be ordered chronologically.
    """

    if not rows:
        raise ValueError("Cannot assess an empty forecast period.")

    scores = [
        float(row["drift_score"])
        for row in rows
    ]

    advisory_streak = longest_consecutive_hours(
        scores,
        ADVISORY_SCORE_THRESHOLD
    )

    critical_streak = longest_consecutive_hours(
        scores,
        CRITICAL_SCORE_THRESHOLD
    )

    if critical_streak >= PERSISTENCE_HOURS:
        status = "Critical"

    elif advisory_streak >= PERSISTENCE_HOURS:
        status = "Advisory"

    else:
        status = "Nominal"

    return {
        "status": status,
        "drift_score_mean": round(
            sum(scores) / len(scores), 3
        ),
        "drift_score_max": round(max(scores), 3),
        "drift_score_min": round(min(scores), 3),
        "max_advisory_streak": advisory_streak,
        "max_critical_streak": critical_streak,
        "top_drivers": find_top_predicted_drivers(rows),
    }


def assess_hourly_forecasts(forecast_df):
    """
    Generate one risk assessment for every predicted hour.

    Each forecast generation is assessed independently.
    The assessment for hour N uses forecast hours 1 to N.
    """

    required_columns = [
        "crew_id",
        "forecast_generated_at",
        "hours_ahead",
        "predicted_timestamp",
        "drift_score",
    ]

    missing_columns = [
        column
        for column in required_columns
        if column not in forecast_df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing forecast columns: {missing_columns}"
        )

    forecast_df = forecast_df.copy()

    # Validate drift scores
    forecast_df["drift_score"] = pd.to_numeric(
        forecast_df["drift_score"],
        errors="coerce"
    )

    if forecast_df["drift_score"].isna().any():
        raise ValueError(
            "The forecast contains missing or invalid drift_score values."
        )

    forecast_df["hours_ahead"] = pd.to_numeric(
        forecast_df["hours_ahead"],
        errors="raise"
    )

    forecast_df["predicted_timestamp"] = pd.to_datetime(
        forecast_df["predicted_timestamp"],
        utc=True
    )

    forecast_df["forecast_generated_at"] = pd.to_datetime(
        forecast_df["forecast_generated_at"],
        utc=True
    )

    results = []

    group_columns = [
        "crew_id",
        "forecast_generated_at"
    ]

    for (crew_id, generated_at), group in forecast_df.groupby(
        group_columns
    ):

        group = group.sort_values(
            "hours_ahead"
        ).reset_index(drop=True)

        rows = group.to_dict("records")

        for index, current_row in enumerate(rows):

            # Include all forecast hours up to this hour
            current_rows = rows[:index + 1]

            assessment = assess_risk(current_rows)

            results.append({
                "crew_id": crew_id,
                "forecast_generated_at": generated_at,
                "hours_ahead": current_row["hours_ahead"],
                "predicted_timestamp": current_row[
                    "predicted_timestamp"
                ],
                "risk_status": assessment["status"],
                "drift_score_mean": assessment[
                    "drift_score_mean"
                ],
                "drift_score_max": assessment[
                    "drift_score_max"
                ],
                "drift_score_min": assessment[
                    "drift_score_min"
                ],
                "max_advisory_streak": assessment[
                    "max_advisory_streak"
                ],
                "max_critical_streak": assessment[
                    "max_critical_streak"
                ],
                "top_drivers": assessment["top_drivers"],
            })

    return pd.DataFrame(results)


def generate_risk_assessment(input_path, output_path):
    """Read forecast CSV and generate hourly risk assessment CSV."""

    forecast_df = pd.read_csv(input_path)

    risk_df = assess_hourly_forecasts(forecast_df)

    output_path = pd.io.common.stringify_path(output_path)

    from pathlib import Path
    Path(output_path).parent.mkdir(
        parents=True,
        exist_ok=True
    )

    risk_df.to_csv(output_path, index=False)

    print("Risk assessment successfully generated!")
    print(f"Total assessments: {len(risk_df)}")
    print(f"Output: {output_path}")

    return risk_df
