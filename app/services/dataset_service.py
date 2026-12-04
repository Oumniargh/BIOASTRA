"""Validate, normalize, and select uploaded biometrics CSVs for the mission replay."""
from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import re

import numpy as np
import pandas as pd

from app import config

MAX_DATASET_BYTES = 50 * 1024 * 1024
MAX_DATASET_ROWS = 500_000
REQUIRED_METRICS = (
    "heart_rate_bpm",
    "hrv_rmssd_ms",
    "bp_systolic_mmhg",
    "spo2_pct",
    "core_temp_c",
    "sleep_hours_last_24h",
)
ROLE_BY_TITLE = {
    "Cmdr.": "Commander",
    "Dr.": "Mission Physician",
    "Eng.": "Engineer",
    "Spec.": "Mission Specialist",
    "Bio.": "Biologist",
}


def active_biometrics_path() -> Path:
    """Use the persisted jury upload when selected, otherwise replay the bundled clean file."""
    if config.ACTIVE_DATASET_FILE.exists() and config.ACTIVE_DATASET_META.exists():
        try:
            metadata = json.loads(config.ACTIVE_DATASET_META.read_text(encoding="utf-8"))
            if metadata.get("source") == "upload":
                return config.ACTIVE_DATASET_FILE
        except (OSError, ValueError):
            pass
    return config.CLEAN / "biometrics_clean.csv"


def _summary(frame: pd.DataFrame, source: str, filename: str, imported_at: str | None = None) -> dict:
    timestamps = pd.to_datetime(frame["ts_utc"], utc=True, errors="coerce").dropna()
    people = frame[["crew_id", "crew_name"]].drop_duplicates("crew_id").sort_values("crew_id")
    return {
        "source": source,
        "filename": filename,
        "rows": int(len(frame)),
        "crew_count": int(len(people)),
        "crew_ids": people["crew_id"].astype(str).tolist(),
        "crew_members": [
            {
                "id": str(row.crew_id),
                "name": str(row.crew_name),
                "role": ROLE_BY_TITLE.get(str(row.crew_name).split()[0], "Crew member"),
            }
            for row in people.itertuples(index=False)
        ],
        "start": timestamps.min().isoformat().replace("+00:00", "Z") if not timestamps.empty else None,
        "end": timestamps.max().isoformat().replace("+00:00", "Z") if not timestamps.empty else None,
        "imported_at": imported_at,
    }


def get_active_dataset_info() -> dict:
    """Describe the currently selected data source without exposing filesystem paths."""
    if active_biometrics_path() == config.ACTIVE_DATASET_FILE:
        return json.loads(config.ACTIVE_DATASET_META.read_text(encoding="utf-8"))

    source = active_biometrics_path()
    if not source.exists():
        return {
            "source": "bundled",
            "filename": source.name,
            "rows": 0,
            "crew_count": 0,
            "crew_ids": [],
            "crew_members": [],
            "start": None,
            "end": None,
            "imported_at": None,
        }
    frame = pd.read_csv(source, usecols=lambda column: column in {"crew_id", "crew_name", "ts_utc"})
    if "crew_name" not in frame:
        frame["crew_name"] = frame["crew_id"]
    return _summary(frame, "bundled", source.name)


def _normalize_csv(content: bytes) -> pd.DataFrame:
    try:
        frame = pd.read_csv(BytesIO(content))
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError, ValueError) as exc:
        raise ValueError("Could not read this CSV. Export a UTF-8 comma-separated biometrics file and try again.") from exc

    if frame.empty:
        raise ValueError("The CSV has a header but no telemetry rows.")
    if len(frame) > MAX_DATASET_ROWS:
        raise ValueError(f"The dataset exceeds the {MAX_DATASET_ROWS:,}-row limit.")
    if frame.columns.duplicated().any():
        raise ValueError("The CSV contains duplicate column names.")

    if "ts_utc" not in frame.columns:
        if "timestamp" in frame.columns:
            frame["ts_utc"] = frame["timestamp"]
        else:
            raise ValueError("Add a timestamp or ts_utc column to the CSV.")
    if "crew_id" not in frame.columns:
        raise ValueError("Add a crew_id column to the CSV.")

    missing = [column for column in REQUIRED_METRICS if column not in frame.columns]
    if missing:
        raise ValueError("Missing required biometrics columns: " + ", ".join(missing))

    frame["crew_id"] = frame["crew_id"].fillna("").astype(str).str.strip()
    if frame["crew_id"].str.len().gt(80).any():
        raise ValueError("Crew identifiers must be 80 characters or fewer.")
    timestamp_text = frame["ts_utc"].astype(str).str.strip()
    epoch_rows = timestamp_text.str.fullmatch(r"\d{9,11}(?:\.0+)?")
    timestamps = pd.Series(pd.NaT, index=frame.index, dtype="datetime64[ns, UTC]")
    if epoch_rows.any():
        epoch_seconds = pd.to_numeric(timestamp_text[epoch_rows], errors="coerce").astype("Int64")
        timestamps.loc[epoch_rows] = pd.to_datetime(epoch_seconds, unit="s", utc=True, errors="coerce")
    if (~epoch_rows).any():
        timestamps.loc[~epoch_rows] = pd.to_datetime(
            timestamp_text[~epoch_rows], utc=True, format="mixed", errors="coerce"
        )
    if "mission_day" in frame:
        mission_days = pd.to_numeric(frame["mission_day"], errors="coerce")
        valid_days = mission_days.notna() & np.isfinite(mission_days)
        mission_steps = np.rint(mission_days * 24 * 60 / config.STEP_MIN)
        anchors = timestamps.notna() & ~epoch_rows & valid_days
        if anchors.any():
            mission_start = (
                timestamps.loc[anchors]
                - pd.to_timedelta(mission_steps.loc[anchors] * config.STEP_MIN, unit="min")
            ).median()
            timestamps.loc[valid_days] = mission_start + pd.to_timedelta(
                mission_steps.loc[valid_days] * config.STEP_MIN, unit="min"
            )
    frame["ts_utc"] = timestamps
    frame = frame[(frame["crew_id"] != "") & frame["ts_utc"].notna()].copy()
    if frame.empty:
        raise ValueError("No rows have both a valid crew_id and timestamp.")

    for column in REQUIRED_METRICS:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
        frame[column] = frame[column].where(np.isfinite(frame[column]), np.nan)
        if frame[column].notna().sum() == 0:
            raise ValueError(f"The {column} column has no numeric readings.")

    for column in ("bp_diastolic_mmhg", "cumulative_rad_msv"):
        if column in frame:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
        else:
            frame[column] = np.nan if column == "bp_diastolic_mmhg" else 0.0

    if "crew_name" not in frame:
        frame["crew_name"] = frame["crew_id"]
    frame["crew_name"] = frame["crew_name"].fillna("").astype(str).str.strip()
    frame.loc[frame["crew_name"] == "", "crew_name"] = frame.loc[frame["crew_name"] == "", "crew_id"]

    frame["mission_day"] = (
        frame["ts_utc"] - frame["ts_utc"].min()
    ).dt.total_seconds() / 86400
    frame["ts_utc"] = frame["ts_utc"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    columns = [
        "crew_id", "crew_name", "ts_utc", "mission_day", *REQUIRED_METRICS,
        "bp_diastolic_mmhg", "cumulative_rad_msv",
    ]
    return (
        frame[columns]
        .drop_duplicates(["crew_id", "ts_utc"], keep="last")
        .sort_values(["ts_utc", "crew_id"])
        .reset_index(drop=True)
    )


def import_biometrics_csv(content: bytes, filename: str) -> dict:
    """Normalize a submitted biometrics CSV and atomically make it the active dataset."""
    if not content:
        raise ValueError("Choose a CSV file before importing.")
    if len(content) > MAX_DATASET_BYTES:
        raise ValueError("The CSV exceeds the 50 MB upload limit.")
    if Path(filename or "").suffix.lower() != ".csv":
        raise ValueError("Upload a .csv biometrics file.")

    frame = _normalize_csv(content)
    config.STATE_DIR.mkdir(parents=True, exist_ok=True)
    safe_filename = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)[:120] or "crew-data.csv"
    imported_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    metadata = _summary(frame, "upload", safe_filename, imported_at)

    temporary_data = config.ACTIVE_DATASET_FILE.with_suffix(".csv.tmp")
    temporary_meta = config.ACTIVE_DATASET_META.with_suffix(".json.tmp")
    frame.to_csv(temporary_data, index=False)
    temporary_meta.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    os.replace(temporary_data, config.ACTIVE_DATASET_FILE)
    os.replace(temporary_meta, config.ACTIVE_DATASET_META)
    return metadata


def restore_bundled_dataset() -> dict:
    """Select the checked-in cleaned challenge dataset again."""
    config.ACTIVE_DATASET_FILE.unlink(missing_ok=True)
    config.ACTIVE_DATASET_META.unlink(missing_ok=True)
    return get_active_dataset_info()
