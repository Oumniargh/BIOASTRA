
import pandas as pd
from pathlib import Path


# Project paths
PROJECT_ROOT = Path(__file__).resolve().parents[2]

INPUT_FILE = PROJECT_ROOT / "data" / "processed" / "hourly_status.csv"


# Variables used by the forecasting model
FORECAST_COLUMNS = [
    "drift_score",
    "z_heart_rate_bpm",
    "z_hrv_rmssd_ms",
    "z_bp_systolic_mmhg",
    "z_spo2_pct",
    "z_core_temp_c",
    "z_sleep_hours_last_24h",
]

Z_SCORE_COLUMNS = FORECAST_COLUMNS[1:]

# Baseline columns help identify the initial warm-up period
BASELINE_COLUMNS = [
    "baseline_mean_heart_rate_bpm",
    "baseline_mean_hrv_rmssd_ms",
    "baseline_mean_bp_systolic_mmhg",
    "baseline_mean_spo2_pct",
    "baseline_mean_core_temp_c",
    "baseline_mean_sleep_hours_last_24h",
]


def load_forecast_data():
    """
    Load and prepare the real hourly health data produced by the detector.
    Returns one cleaned time series per crew member.
    """

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Detector CSV not found: {INPUT_FILE}"
        )

    df = pd.read_csv(INPUT_FILE)

    # Check required columns
    required_columns = [
        "crew_id",
        "timestamp",
        *FORECAST_COLUMNS,
        *BASELINE_COLUMNS,
    ]

    missing_columns = [
        column for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing columns in detector CSV: {missing_columns}"
        )

    # Keep only the information needed for forecasting
    df = df[["crew_id", "timestamp", *FORECAST_COLUMNS,
             *BASELINE_COLUMNS]].copy()

    # Convert timestamps and numerical values
    df["timestamp"] = pd.to_datetime(
        df["timestamp"], utc=True, errors="coerce"
    )

    for column in FORECAST_COLUMNS + BASELINE_COLUMNS:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    # Remove invalid timestamps and sort chronologically
    df = df.dropna(subset=["crew_id", "timestamp"])
    df = df.sort_values(["crew_id", "timestamp"])

    # Remove duplicate hourly records, if any
    df = df.drop_duplicates(
        subset=["crew_id", "timestamp"],
        keep="last"
    )

    prepared_crews = []

    for crew_id, crew_df in df.groupby("crew_id"):

        crew_df = crew_df.copy()

        # Identify initial warm-up rows:
        # no z-scores AND no baseline means available
        warmup_mask = (
            crew_df[Z_SCORE_COLUMNS].isna().all(axis=1)
            & crew_df[BASELINE_COLUMNS].isna().all(axis=1)
        )

        crew_df = crew_df.loc[~warmup_mask].copy()

        if crew_df.empty:
            print(f"Warning: no usable data for {crew_id}")
            continue

        # Fill missing hourly z-scores, such as the 15:00 UTC gap.
        # Interpolate internal gaps and carry the last value forward
        # only when interpolation is not possible.
        for column in Z_SCORE_COLUMNS:
            crew_df[column] = (
                crew_df[column]
                .interpolate(method="linear", limit_area="inside")
                .ffill()
            )

        # Keep only rows with usable forecasting values
        crew_df = crew_df.dropna(subset=FORECAST_COLUMNS)

        if not crew_df.empty:
            prepared_crews.append(crew_df[
                ["crew_id", "timestamp", *FORECAST_COLUMNS]
            ])

    if not prepared_crews:
        raise ValueError("No usable forecasting data found.")

    result = pd.concat(prepared_crews, ignore_index=True)

    return result.sort_values(
        ["crew_id", "timestamp"]
    ).reset_index(drop=True)


if __name__ == "__main__":

    data = load_forecast_data()

    print("Forecast input data successfully prepared!")
    print("Shape:", data.shape)

    print("\nCrew members:")
    print(data["crew_id"].value_counts())

    print("\nPrepared columns:")
    print(data.columns.tolist())

    print("\nFirst 10 rows:")
    print(data.head(10).to_string(index=False))

    print("\nMissing values:")
    print(data[FORECAST_COLUMNS].isna().sum())
