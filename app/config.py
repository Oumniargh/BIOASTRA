"""All shared constants and thresholds. Add new ones below; do not remove existing ones."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]   # BIOASTRA/ (app/config.py -> app -> BIOASTRA)
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"

# --- data cleaning ---
MISSION_START = "2026-11-10T00:00:00Z"
STEP_MIN = 5  # sensor cadence in minutes
