import json
import os
from pathlib import Path

from app.config import STATE_FILE
from app.services.monitor import FleetMonitor


def save_fleet_state(fleet: FleetMonitor, path: Path = STATE_FILE) -> None:
    """Write every baseline and tracker to a JSON file.

    We write to a temporary file first and then swap it in, so a crash in the middle
    of saving can never leave a half-written (corrupt) state file behind.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(".tmp")
    temporary_path.write_text(json.dumps(fleet.to_dict()), encoding="utf-8")
    os.replace(temporary_path, path)


def load_fleet_state(path: Path = STATE_FILE) -> FleetMonitor:
    """Load saved state, or return a brand new FleetMonitor if nothing was saved yet."""
    path = Path(path)
    if not path.exists():
        return FleetMonitor()
    return FleetMonitor.from_dict(json.loads(path.read_text(encoding="utf-8")))