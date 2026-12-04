
import json
import numpy as np
import pandas as pd


# Number of future hours to predict
FORECAST_HORIZON = 48

# Number of recent observations used to estimate the trend
TREND_WINDOW = 24


def parse_metric_z_scores(value):
    """
    Convert metric_z_scores from a CSV cell into a dictionary.

    The CSV may contain a JSON string or an existing dictionary.
    """
    if isinstance(value, dict):
        return value

    if isinstance(value, str):
        try:
            return json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return {}

    return {}


def prepare_crew_data(df, crew_id):
    """
    Extract and prepare the hourly history of one astronaut.
    """

    crew_data = df[df["crew_id"] == crew_id].copy()

    if crew_data.empty:
        raise ValueError(f"No historical data found for {crew_id}")

    required_columns = ["timestamp", "drift_score", "metric_z_scores"]

    for column in required_columns:
        if column not in crew_data.columns:
            raise ValueError(f"Missing required column: {column}")

    crew_data["timestamp"] = pd.to_datetime(
        crew_data["timestamp"], utc=True, errors="coerce"
    )

    crew_data = crew_data.dropna(subset=["timestamp"])
    crew_data = crew_data.sort_values("timestamp")
    crew_data = crew_data.drop_duplicates(
        subset=["timestamp"], keep="last"
    )

    # Convert drift_score to numeric values
    crew_data["drift_score"] = pd.to_numeric(
        crew_data["drift_score"], errors="coerce"
    )

    # Convert the JSON column into dictionaries
    crew_data["metric_z_scores"] = crew_data[
        "metric_z_scores"
    ].apply(parse_metric_z_scores)

    return crew_data


def persistence_forecast(values, horizon):
    """
    Baseline model:
    predicts that the future value remains equal to the last observation.
    """
    last_value = float(values[-1])
    return np.full(horizon, last_value)


def linear_trend_forecast(values, horizon):
    """
    Estimate a recent linear trend and extrapolate it
    with a damping factor to avoid unlimited growth.
    """

    values = np.asarray(values, dtype=float)

    recent_values = values[-TREND_WINDOW:]
    x = np.arange(len(recent_values))

    # Estimate the linear trend
    slope, intercept = np.polyfit(x, recent_values, 1)

    last_value = recent_values[-1]

    predictions = []
    damping = 0.90

    current_value = last_value
    current_slope = slope

    for _ in range(horizon):
        current_value += current_slope
        predictions.append(current_value)

        # Gradually reduce the estimated trend
        current_slope *= damping

    return np.array(predictions)


def calculate_mae(actual, predicted):
    """Calculate Mean Absolute Error."""
    return float(np.mean(np.abs(actual - predicted)))


def select_best_model(values, horizon=FORECAST_HORIZON):
    """
    Compare persistence and linear trend using the latest
    available historical observations as a validation period.
    """

    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]

    if len(values) < 10:
        return "persistence"

    validation_size = min(horizon, max(1, len(values) // 5))

    training_values = values[:-validation_size]
    actual_values = values[-validation_size:]

    persistence_predictions = persistence_forecast(
        training_values, validation_size
    )

    trend_predictions = linear_trend_forecast(
        training_values, validation_size
    )

    persistence_error = calculate_mae(
        actual_values, persistence_predictions
    )

    trend_error = calculate_mae(
        actual_values, trend_predictions
    )

    if trend_error < persistence_error:
        return "linear_trend"

    return "persistence"


def forecast_one_series(values, horizon=FORECAST_HORIZON):
    """
    Forecast one numerical time series for the next 48 hours.
    """

    values = pd.to_numeric(
        pd.Series(values), errors="coerce"
    ).dropna().to_numpy(dtype=float)

    if len(values) == 0:
        raise ValueError("Cannot forecast an empty time series")

    selected_model = select_best_model(values, horizon)

    if selected_model == "linear_trend":
        predictions = linear_trend_forecast(values, horizon)
    else:
        predictions = persistence_forecast(values, horizon)

    return predictions, selected_model


def forecast_crew(df, crew_id, horizon=FORECAST_HORIZON):
    """
    Generate the next 48 hourly predictions for one astronaut.

    Forecast targets:
      - drift_score
      - every metric in metric_z_scores

    Returns a dictionary ready to be converted into JSON.
    """

    crew_data = prepare_crew_data(df, crew_id)

    # Forecast the general drift score
    drift_predictions, drift_model = forecast_one_series(
        crew_data["drift_score"], horizon
    )

    # Find all available metric names
    metric_names = set()

    for scores in crew_data["metric_z_scores"]:
        metric_names.update(scores.keys())

    # Forecast each metric separately
    metric_predictions = {}

    for metric in sorted(metric_names):
        values = [
            scores.get(metric, np.nan)
            for scores in crew_data["metric_z_scores"]
        ]

        predictions, selected_model = forecast_one_series(
            values, horizon
        )

        metric_predictions[metric] = {
            "values": predictions,
            "model": selected_model
        }

    # Generate future timestamps
    last_timestamp = crew_data["timestamp"].iloc[-1]

    future_timestamps = pd.date_range(
        start=last_timestamp + pd.Timedelta(hours=1),
        periods=horizon,
        freq="h"
    )

    # Build the final prediction records
    predictions = []

    for i in range(horizon):
        predicted_metrics = {
            metric: round(float(data["values"][i]), 3)
            for metric, data in metric_predictions.items()
        }

        predictions.append({
            "timestamp": future_timestamps[i].isoformat(),
            "hours_ahead": i + 1,
            "predicted_drift_score": round(
                float(drift_predictions[i]), 3
            ),
            "predicted_metric_z_scores": predicted_metrics
        })

    return {
        "crew_id": crew_id,
        "horizon_hours": horizon,
        "model_used": {
            "drift_score": drift_model,
            "metric_z_scores": {
                metric: data["model"]
                for metric, data in metric_predictions.items()
            }
        },
        "predictions": predictions
    }
