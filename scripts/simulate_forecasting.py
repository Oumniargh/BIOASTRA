
from pathlib import Path
import sys
import pandas as pd

# ==========================================
# PATHS AND CONFIGURATION
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.services.forecasting import run_forecast

INPUT_FILE = PROJECT_ROOT / "data" / "processed" / "hourly_status.csv"

OUTPUT_DIR = PROJECT_ROOT / "data" / "predicted"

DETAILED_OUTPUT = OUTPUT_DIR / "forecast_48h.csv"
SUMMARY_OUTPUT = OUTPUT_DIR / "forecast_48h_summary.csv"

MISSION_START = pd.Timestamp("2026-11-10T00:00:00Z")


# ==========================================
# LOAD MISSION DATA
# ==========================================

def load_mission_data():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Input file not found: {INPUT_FILE}"
        )

    df = pd.read_csv(INPUT_FILE)

    df["timestamp"] = pd.to_datetime(
        df["timestamp"],
        utc=True,
        errors="coerce"
    )

    df = df.dropna(subset=["crew_id", "timestamp"])

    df = df.sort_values(
        ["crew_id", "timestamp"]
    ).reset_index(drop=True)

    if df.empty:
        raise ValueError("No valid mission data found.")

    return df


# ==========================================
# PROGRESSIVE FORECAST SIMULATION
# ==========================================

def simulate_forecasting():

    print("\n======================================")
    print(" BIOASTRA - PROGRESSIVE FORECAST TEST")
    print("======================================\n")

    # Load complete mission dataset
    complete_data = load_mission_data()

    # Detect mission duration dynamically
    available_days = (
        (complete_data["timestamp"] - MISSION_START).dt.days + 1
    )

    days_to_simulate = int(available_days.max())

    print(f"Available mission days: {days_to_simulate}")

    # Store results from every simulation day
    all_detailed_forecasts = []
    all_daily_summaries = []

    # ======================================
    # SIMULATE EACH DAY
    # ======================================

    for current_day in range(1, days_to_simulate + 1):

        print("\n--------------------------------------")
        print(f" SIMULATION: END OF DAY {current_day}")
        print("--------------------------------------")

        # Data available until the end of current day
        cutoff = MISSION_START + pd.Timedelta(days=current_day)

        available_data = complete_data[
            complete_data["timestamp"] < cutoff
        ].copy()

        print(f"Available observations: {len(available_data)}")

        if available_data.empty:
            print("No observations available. Skipping.")
            continue

        # Generate the next 48 hours forecast
        # Do not save intermediate CSV files
        detailed, summary = run_forecast(
            history_df=available_data,
            save_outputs=False
        )

        # Identify the simulation day
        detailed["simulation_day"] = current_day
        summary["simulation_day"] = current_day

        # Accumulate results
        all_detailed_forecasts.append(detailed)
        all_daily_summaries.append(summary)

        print(f"Detailed forecast rows: {len(detailed)}")
        print(f"Daily summary rows: {len(summary)}")

        if not detailed.empty:
            print(
                "Forecast starts at:",
                detailed["predicted_timestamp"].min()
            )
            print(
                "Forecast ends at:",
                detailed["predicted_timestamp"].max()
            )

    # ======================================
    # SAVE ALL RESULTS
    # ======================================

    if not all_detailed_forecasts:
        raise ValueError("No forecasts were generated.")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    final_detailed = pd.concat(
        all_detailed_forecasts,
        ignore_index=True
    )

    final_summary = pd.concat(
        all_daily_summaries,
        ignore_index=True
    )

    # Save cumulative results only once
    final_detailed.to_csv(
        DETAILED_OUTPUT,
        index=False
    )

    final_summary.to_csv(
        SUMMARY_OUTPUT,
        index=False
    )

    # ======================================
    # FINAL REPORT
    # ======================================

    print("\n======================================")
    print(" SIMULATION COMPLETED")
    print("======================================")

    print(f"\nSimulation days processed: {len(all_detailed_forecasts)}")

    print(f"\nTotal detailed forecast rows: {len(final_detailed)}")
    print(f"Total daily summary rows: {len(final_summary)}")

    print("\nGenerated files:")
    print(f"1. {DETAILED_OUTPUT}")
    print(f"2. {SUMMARY_OUTPUT}")

    print("\n======================================")


# ==========================================
# MAIN
# ==========================================

if __name__ == "__main__":
    simulate_forecasting()
