"""All shared constants and thresholds. Add new ones below; do not remove existing ones."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]   # BIOASTRA/ (app/config.py -> app -> BIOASTRA)
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"

# --- data cleaning ---
MISSION_START = "2026-11-10T00:00:00Z"
STEP_MIN = 5  # sensor cadence in minutes


# --- anomaly detection: baselines (Rym) ---

# For each metric: which direction of change is "worse" for the astronaut.
# +1 = a rise is bad (e.g. heart rate), -1 = a drop is bad (e.g. HRV).
WORSENING_DIRECTION_BY_METRIC = {
    "heart_rate_bpm": +1,
    "hrv_rmssd_ms": -1,
    "bp_systolic_mmhg": +1,
    "spo2_pct": -1,
    "core_temp_c": +1,
    "sleep_hours_last_24h": -1,
}

BASELINE_ADAPTATION_RATE = 0.01   # how fast the baseline follows new data (small = slow)
BASELINE_WARMUP_HOURS = 48        # hours of data used to build the initial baseline
Z_SCORE_LIMIT = 6.0               # z-scores are clipped to +/- this value


# --- anomaly detection: preprocessing (Rym) ---
EXERCISE_WINDOW_START_HOUR = 14.9   # daily exercise session (hour of the day, UTC)
EXERCISE_WINDOW_END_HOUR = 16.1
GLITCH_NEIGHBOURHOOD_SAMPLES = 25   # about 2 hours of 5-minute readings
GLITCH_DEVIATION_FACTOR = 8.0       # how many "typical deviations" away counts as a glitch