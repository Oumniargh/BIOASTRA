"""All shared constants and thresholds. Add new ones below; do not remove existing ones."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]   # BIOASTRA/ (app/config.py -> app -> BIOASTRA)
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"

# --- data cleaning ---
MISSION_START = "2026-11-10T00:00:00Z"
STEP_MIN = 5  # sensor cadence in minutes


# --- anomaly detection: baselines ---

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


# --- anomaly detection: preprocessing ---
EXERCISE_WINDOW_START_HOUR = 14.9   # daily exercise session (hour of the day, UTC)
EXERCISE_WINDOW_END_HOUR = 16.1
GLITCH_NEIGHBOURHOOD_SAMPLES = 25   # about 2 hours of 5-minute readings
GLITCH_DEVIATION_FACTOR = 8.0       # how many "typical deviations" away counts as a glitch

# --- anomaly detection: drift score and triage ---
ADVISORY_SCORE_THRESHOLD = 1.5    # drift score above this = Advisory level
CRITICAL_SCORE_THRESHOLD = 3.0    # drift score above this = Critical level
PERSISTENCE_HOURS = 6             # hours in a row the score must stay high before escalating
CUSUM_SLACK = 0.5                 # part of the score ignored when accumulating small shifts
CUSUM_ALARM_LEVEL = 8.0           # accumulated shift above this = Advisory
TOP_DRIVERS_COUNT = 3             # how many biomarkers to list as "drivers" of an alert


# --- anomaly detection: learning gate ---
RECENT_SCORE_HOURS = 12           # the learning gate looks at the average score of the last N hours
LEARNING_SCORE_LIMIT = 1.0        # the baseline only learns while that average is below this
LEARNING_METRIC_Z_LIMIT = 2.0     # ...and only for metrics whose own signed z-score is below this


# --- storage ---
STATE_DIR = ROOT / "data" / "state"
STATE_FILE = STATE_DIR / "monitor_state.json"      # saved baselines (API restarts resume here)
PROCESSED = ROOT / "data" / "processed"            # exported results (for the forecast teammate)


# --- drift injection: a fake illness for testing and for the live demo ---
# Size of the change reached at the END of the ramp when severity = 1.0.
# Chosen to look like what AST-02 really goes through in the dataset (start vs end).
INJECTED_DRIFT_FULL_EFFECT = {
    "heart_rate_bpm": +16.0,
    "hrv_rmssd_ms": -22.0,
    "bp_systolic_mmhg": +7.0,
    "spo2_pct": -1.8,
    "core_temp_c": +0.8,
    "sleep_hours_last_24h": -2.0,
}
INJECTED_DRIFT_RAMP_HOURS = 72    # hours the illness takes to reach its full effect

# --- simulated clock ---
CLOCK_DEFAULT_SPEED = 1.0         # simulated seconds per real second when the app starts
CLOCK_MAX_SPEED = 3600.0          # 3600x = one simulated hour per real second
CLOCK_START = MISSION_START       # where the simulated clock starts (ASSUMPTION: mentor to confirm)


# --- countermeasure planner ---
PLANNER_WORSENING_Z = 1.0         # a metric counts as "worsening" when its signed z-score is at least this
RADIATION_TRIGGER_USV_H = 40.0    # ambient radiation above this = storm (data: normal <= 23.5, storm 99-107)
CM05_MIN_WORSENING_METRICS = 4    # CM-05 needs a Critical status and at least this many worsening metrics
CM03_MIN_WORSENING_METRICS = 3
CM01_MAX_WORSENING_METRICS = 2    # sleep debt = sleep is worse and little else is
# Protocols that need a minimum status. Others may be recommended from Advisory upwards.
PROTOCOL_MIN_STATUS = {"CM-05": "Critical"}
# Hours before the same protocol may be recommended again to the same astronaut (None = never repeat).
PROTOCOL_REPEAT_AFTER_HOURS = {"CM-01": 24, "CM-02": 12, "CM-03": 24, "CM-04": 24, "CM-05": 72}
# When several protocols match one astronaut, the first in this list is shown first.
PROTOCOL_PRIORITY = ["CM-04", "CM-05", "CM-03", "CM-02", "CM-01"]
DAY_LIGHTING_FIRST_HOUR = 7       # DAY_BLUE_ENRICHED from 07:00 to 20:59 (read from the cabin file), else night
DAY_LIGHTING_LAST_HOUR = 20
NORMAL_RADIATION_USV_H = 18.5     # used only when no cabin reading has been received yet

# --- countermeasure planner: Earth escalation and saved state ---
# Protocols that, when blocked for lack of supplies, produce a SUPPLY_ESCALATION for Earth (CM-05 is Rym's decision;
# CM-04 added because a radiation storm with no radioprotectant left is just as unsafe. ASSUMPTION: mentor to confirm).
ESCALATE_WHEN_BLOCKED = {"CM-04", "CM-05"}
PLANNER_STATE_FILE = STATE_DIR / "planner_state.json"   # inventory + tasks + usage log (API restarts resume here)

# --- database and authentication ---
DB_FILE = STATE_DIR / "bioastra.db"       # SQLite file (data/state/ is git-ignored)
ACTIVE_DATASET_FILE = STATE_DIR / "active_biometrics.csv"
ACTIVE_DATASET_META = STATE_DIR / "active_dataset.json"
SESSION_HOURS = 12                         # how long a login token stays valid
PASSWORD_HASH_ITERATIONS = 240_000         # PBKDF2 work factor (tests lower it to run fast)
DEMO_PASSWORD = "bioastra"                 # password of the seeded demo accounts - change before any real use
MIN_PASSWORD_LENGTH = 8
