# app/services/detector_service.py
from collections import defaultdict
from pathlib import Path

from app.config import STATE_FILE
from app.schemas import HourlyHealthStatus, HourlyReading
from app.services.state_store import load_fleet_state, save_fleet_state


class DetectorService:
    """What the API talks to: the detector, its saved state, and the recent results.

    - the baselines are saved to disk after every reading, so a restart continues where it stopped
    - the history of results is kept in memory only (it is lost on restart)
    """

    def __init__(self, state_file: Path = STATE_FILE):
        self.state_file = Path(state_file)
        self.fleet = load_fleet_state(self.state_file)
        self.history: dict[str, list[HourlyHealthStatus]] = defaultdict(list)

    def process_reading(self, reading: HourlyReading) -> HourlyHealthStatus:
        status = self.fleet.process(reading)
        self.history[reading.crew_id].append(status)
        save_fleet_state(self.fleet, self.state_file)
        return status

    def latest_status_of_everyone(self) -> list[HourlyHealthStatus]:
        return [statuses[-1] for _, statuses in sorted(self.history.items())]

    def history_of(self, crew_id: str, limit: int) -> list[HourlyHealthStatus] | None:
        if crew_id not in self.history:
            return None
        return self.history[crew_id][-limit:]


_service: DetectorService | None = None


def get_detector_service() -> DetectorService:
    """One shared detector seeded with the same replay history shown on crew profiles."""
    global _service
    if _service is None:
        _service = DetectorService()
        try:
            from app.services.crew_data import get_replayed_status_history
            _service.history.update(get_replayed_status_history())
        except (FileNotFoundError, ValueError):
            # Keep live-reading endpoints available when cleaned telemetry is not installed.
            pass
    return _service
