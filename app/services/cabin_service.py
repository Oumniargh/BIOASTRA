"""Cabin and mission readings for the staff dashboard, read from the cleaned cabin dataset.

The dataset is a recorded mission replayed as if live, so "now" is its newest reading.
Normal ranges are learned from the data itself: the 1st-99th percentile of readings taken outside radiation events.
"""
from functools import lru_cache

import pandas as pd

from app import config

CABIN_FILE = config.CLEAN / "cabin_clean.csv"
# dashboard key -> column in cabin_clean.csv, decimals to show
FIELDS = {"pressure_kpa": ("cabin_pressure_kpa", 2), "co2_ppm": ("co2_ppm", 0),
          "temp_c": ("cabin_temp_c", 1), "radiation_usv_hr": ("ambient_radiation_usv_hr", 1)}


@lru_cache(maxsize=1)
def _load() -> pd.DataFrame:
    if not CABIN_FILE.exists():
        raise FileNotFoundError(f"Cleaned cabin file not found: {CABIN_FILE}. Run scripts/clean_data.py first.")
    frame = pd.read_csv(CABIN_FILE)
    missing = {"mission_day", "mission_hour", "lighting_mode", *(c for c, _ in FIELDS.values())} - set(frame.columns)
    if missing:
        raise ValueError(f"Cleaned cabin file is missing columns: {', '.join(sorted(missing))}")
    if frame.empty:
        raise ValueError("Cleaned cabin file has no rows.")
    return frame.sort_values("mission_day").reset_index(drop=True)


def clear_cache() -> None:
    _load.cache_clear()


def _num(value, digits):
    value = round(float(value), digits)
    return int(value) if digits == 0 else value


def mission_day() -> dict:
    """Day number counted from the start of the log: the newest reading is on day floor(mission_day) + 1."""
    return {"day": int(_load()["mission_day"].iloc[-1] // 1) + 1}


def cabin_overview() -> dict:
    frame = _load()
    last = frame.iloc[-1]
    now = {key: _num(last[col], digits) for key, (col, digits) in FIELDS.items()}
    now["lighting"] = str(last["lighting_mode"])

    calm = frame[~frame["radiation_event"].astype(str).str.lower().isin(["true", "1"])] if "radiation_event" in frame else frame
    calm = calm if len(calm) else frame
    ranges = {}
    for key, (col, digits) in FIELDS.items():
        if key == "radiation_usv_hr":
            ranges[key] = [0, _num(calm[col].quantile(0.99), digits)]
        else:
            ranges[key] = [_num(calm[col].quantile(0.01), digits), _num(calm[col].quantile(0.99), digits)]

    hourly = frame.groupby("mission_hour")[[c for c, _ in FIELDS.values()]].mean().sort_index().tail(24)
    newest = hourly.index.max()
    series = [{"h": int(hour - newest), **{key: _num(row[col], digits) for key, (col, digits) in FIELDS.items()}}
              for hour, row in hourly.iterrows()]
    return {"now": now, "ranges": ranges, "series": series}
