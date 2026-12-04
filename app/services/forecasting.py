
from pathlib import Path

import numpy as np
import pandas as pd


# ============================================================
# CONFIGURATION
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

INPUT_FILE = PROJECT_ROOT / "data" / "processed" / "hourly_status.csv"

OUTPUT_DIR = PROJECT_ROOT / "data" / "predicted"

DETAILED_OUTPUT = OUTPUT_DIR / "forecast_48h.csv"
SUMMARY_OUTPUT = OUTPUT_DIR / "forecast_48h_summary.csv"

MISSION_START = pd.Timestamp("2026-11-10T00:00:00Z")

HORIZON = 48

DAMPING = 0.8

METRIC_COLUMNS = [
    "drift_score",
    "z_heart_rate_bpm",
    "z_hrv_rmssd_ms",
    "z_bp_systolic_mmhg",
    "z_spo2_pct",
    "z_core_temp_c",
    "z_sleep_hours_last_24h",
]


# ============================================================
# 1. LOAD AND PREPARE DATA
# ============================================================

def load_forecast_data(history_df=None, as_of_day=None):
    """
    Load the detector history.

    Parameters
    ----------
    history_df:
        Optional DataFrame supplied by a higher-level program.
        If provided, it is used instead of reading the CSV.

    as_of_day:
        Optional mission day (1-based).
        Example: as_of_day=1 means only Day 1 data is available.
        as_of_day=2 means Day 1 + Day 2 data are available.

    Returns
    -------
    DataFrame containing only observations available at that point.
    """

    if history_df is not None:
        df = history_df.copy()
    else:
        if not INPUT_FILE.exists():
            raise FileNotFoundError(
                f"Detector file not found: {INPUT_FILE}"
            )

        df = pd.read_csv(INPUT_FILE)

    required_columns = ["crew_id", "timestamp", "drift_score"]

    missing = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing required columns: {missing}"
        )

    df["timestamp"] = pd.to_datetime(
        df["timestamp"],
        utc=True,
        errors="coerce"
    )

    df = df.dropna(subset=["crew_id", "timestamp"])

    # Convert available prediction variables to numeric values.
    for column in METRIC_COLUMNS:
        if column not in df.columns:
            df[column] = np.nan

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    df = df.sort_values(
        ["crew_id", "timestamp"]
    )

    df = df.drop_duplicates(
        subset=["crew_id", "timestamp"],
        keep="last"
    )

    # Keep only the observations available up to the requested day.
    if as_of_day is not None:

        if as_of_day < 1:
            raise ValueError("as_of_day must be >= 1")

        cutoff = (
            MISSION_START
            + pd.Timedelta(days=as_of_day)
        )

        df = df[
            (df["timestamp"] >= MISSION_START)
            & (df["timestamp"] < cutoff)
        ]

    return df.reset_index(drop=True)


# ============================================================
# 2. FORECASTING MODELS
# ============================================================

def persistence_forecast(history, horizon):
    """
    Repeat the last observed value.
    """

    last_value = history[-1]

    return np.full(horizon, last_value, dtype=float)


def linear_trend_forecast(history, horizon):
    """
    Extrapolate the recent linear trend.

    Uses at most the last 6 observations.
    """

    recent = np.asarray(history[-6:], dtype=float)

    if len(recent) < 2:
        return persistence_forecast(history, horizon)

    differences = np.diff(recent)

    trend = np.mean(differences)

    predictions = []

    for step in range(1, horizon + 1):

        value = recent[-1] + trend * step

        predictions.append(value)

    return np.array(predictions, dtype=float)


def damped_moving_average_forecast(history, horizon):
    """
    Estimate the recent average change and gradually
    reduce its influence over the forecast horizon.
    """

    recent = np.asarray(history[-12:], dtype=float)

    if len(recent) < 2:
        return persistence_forecast(history, horizon)

    differences = np.diff(recent)

    trend = np.mean(differences)

    predictions = []

    for step in range(1, horizon + 1):

        damped_trend = trend * (DAMPING ** step)

        value = recent[-1] + (
            trend * (1 - DAMPING ** step)
            / (1 - DAMPING)
        )

        predictions.append(value)

    return np.array(predictions, dtype=float)


MODELS = {
    "persistence": persistence_forecast,
    "linear_trend": linear_trend_forecast,
    "damped_moving_average": damped_moving_average_forecast,
}


# ============================================================
# 3. MODEL EVALUATION
# ============================================================

def calculate_mae(actual, predicted):
    """
    Calculate Mean Absolute Error.
    """

    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)

    return float(np.mean(np.abs(actual - predicted)))


def evaluate_model(history, model_function):
    """
    Evaluate a model using chronological validation.

    Only past observations are used to predict future values.
    """

    history = np.asarray(history, dtype=float)

    if len(history) < 30:
        return float("inf")

    errors = []

    horizon = min(HORIZON, 12)

    # Rolling validation origins.
    for origin in range(24, len(history) - horizon + 1, 6):

        train = history[:origin]

        actual = history[origin:origin + horizon]

        predicted = model_function(train, horizon)

        errors.append(
            calculate_mae(actual, predicted)
        )

    if not errors:
        return float("inf")

    return float(np.mean(errors))


def select_best_model(history):
    """
    Select the model with the lowest validation MAE.
    """

    # Not enough history to compare models reliably.
    if len(history) < 30:
        return "persistence"

    scores = {}

    for model_name, model_function in MODELS.items():

        scores[model_name] = evaluate_model(
            history,
            model_function
        )

    valid_scores = {
        name: score
        for name, score in scores.items()
        if np.isfinite(score)
    }

    if not valid_scores:
        return "persistence"

    return min(
        valid_scores,
        key=valid_scores.get
    )


# ============================================================
# 4. FORECAST ONE CREW MEMBER
# ============================================================

def forecast_one_crew(crew_df):
    """
    Generate 48 hourly predictions for one astronaut.
    """

    crew_df = crew_df.sort_values("timestamp")

    crew_id = crew_df["crew_id"].iloc[0]

    last_observed_timestamp = crew_df["timestamp"].max()

    forecast_generated_at = last_observed_timestamp

    predictions = []

    # Forecast each variable independently.
    for column in METRIC_COLUMNS:

        history = crew_df[column].dropna().to_numpy(dtype=float)

        if len(history) == 0:
            # Do not invent values when the detector has no history.
            model_name = "unavailable"
            predicted_values = np.full(HORIZON, np.nan)

        else:
            model_name = select_best_model(history)

            model_function = MODELS[model_name]

            predicted_values = model_function(
                history,
                HORIZON
            )

            # Z-scores are clipped by the detector to [-6, 6].
            # Drift score is NOT clipped because it can be negative.
            if column != "drift_score":
                predicted_values = np.clip(
                    predicted_values,
                    -6.0,
                    6.0
                )

        for hour in range(1, HORIZON + 1):

            predicted_timestamp = (
                last_observed_timestamp
                + pd.Timedelta(hours=hour)
            )

            predictions.append({
                "crew_id": crew_id,
                "forecast_generated_at": forecast_generated_at,
                "hours_ahead": hour,
                "predicted_timestamp": predicted_timestamp,
                "predicted_day_number": (
                    (predicted_timestamp - MISSION_START).days + 1
                ),
                "variable": column,
                "predicted_value": predicted_values[hour - 1],
                "selected_model": model_name,
            })

    # Convert the variable-based results into one row per hour.
    long_df = pd.DataFrame(predictions)

    wide_df = long_df.pivot(
        index=[
            "crew_id",
            "forecast_generated_at",
            "hours_ahead",
            "predicted_timestamp",
            "predicted_day_number",
        ],
        columns="variable",
        values="predicted_value",
    ).reset_index()

    wide_df.columns.name = None

    # Add the selected model for each variable.
    model_info = (
        long_df.drop_duplicates("variable")
        .set_index("variable")["selected_model"]
        .to_dict()
    )

    for variable, model_name in model_info.items():
        wide_df[f"model_{variable}"] = model_name

    return wide_df


# ============================================================
# 5. FORECAST ALL CREW MEMBERS
# ============================================================

def forecast_all_crew(history_df):
    """
    Generate 48-hour forecasts for every astronaut.
    """

    all_forecasts = []

    for crew_id, crew_df in history_df.groupby("crew_id"):

        if crew_df.empty:
            continue

        crew_forecast = forecast_one_crew(crew_df)

        all_forecasts.append(crew_forecast)

    if not all_forecasts:
        raise ValueError("No crew data available for forecasting.")

    return pd.concat(
        all_forecasts,
        ignore_index=True
    )


# ============================================================
# 6. GENERATE DAILY SUMMARY
# ============================================================

def generate_daily_summary(forecast_df):
    """
    Aggregate the 48 hourly predictions into daily summaries.

    One row = one astronaut + one predicted mission day.
    """

    summary_rows = []

    grouped = forecast_df.groupby(
        ["crew_id", "forecast_generated_at", "predicted_day_number"]
    )

    for (crew_id, generated_at, day_number), group in grouped:

        row = {
            "crew_id": crew_id,
            "forecast_generated_at": generated_at,
            "history_through_timestamp": generated_at,
            "predicted_day_number": day_number,
            "predicted_date": group["predicted_timestamp"].dt.date.iloc[0],
        }

        for column in METRIC_COLUMNS:

            values = group[column].dropna()

            if len(values) > 0:
                row[f"{column}_mean"] = values.mean()
                row[f"{column}_max"] = values.max()
                row[f"{column}_min"] = values.min()
            else:
                row[f"{column}_mean"] = np.nan
                row[f"{column}_max"] = np.nan
                row[f"{column}_min"] = np.nan

        summary_rows.append(row)

    return pd.DataFrame(summary_rows)


# ============================================================
# 7. MAIN FORECAST FUNCTION
# ============================================================

def run_forecast(history_df=None, as_of_day=None,save_outputs=True):
    """
    Run one progressive forecasting step.

    Examples
    --------
    run_forecast(as_of_day=1)
        Uses only Day 1 observations.

    run_forecast(as_of_day=2)
        Uses Day 1 + Day 2 observations.

    run_forecast(history_df=my_dataframe)
        Uses the DataFrame supplied by a higher-level program.

    Returns
    -------
    detailed_forecast, daily_summary
    """

    print("\n========== BIOASTRA FORECAST ==========")

    # 1. Load only the available history.
    history = load_forecast_data(
        history_df=history_df,
        as_of_day=as_of_day
    )

    if history.empty:
        raise ValueError(
            "No observations available for this forecasting step."
        )

    latest_timestamp = history["timestamp"].max()

    print(f"Available observations through: {latest_timestamp}")
    print(f"Number of observations: {len(history)}")

    # 2. Forecast the next 48 hours for all astronauts.
    detailed_forecast = forecast_all_crew(history)

    # 3. Generate daily summaries.
    daily_summary = generate_daily_summary(
        detailed_forecast
    )

    # 4. Save results.
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    if save_outputs:
        detailed_forecast.to_csv(
            DETAILED_OUTPUT,
            index=False
        )

    daily_summary.to_csv(
        SUMMARY_OUTPUT,
        index=False
    )

    print("\nForecast successfully generated.")

    print(f"Detailed predictions: {DETAILED_OUTPUT}")
    print(f"Daily summary: {SUMMARY_OUTPUT}")

    print("\nDetailed forecast rows:", len(detailed_forecast))
    print("Daily summary rows:", len(daily_summary))

    print("\n=======================================\n")

    return detailed_forecast, daily_summary


# ============================================================
# 8. INDEPENDENT TEST
# ============================================================

if __name__ == "__main__":

    # Test the progressive simulation with Day 1 only.
    run_forecast(as_of_day=1)
