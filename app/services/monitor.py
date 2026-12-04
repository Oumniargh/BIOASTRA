import math

import numpy as np

from app.config import (
    BASELINE_WARMUP_HOURS,
    LEARNING_METRIC_Z_LIMIT,
    LEARNING_SCORE_LIMIT,
    RECENT_SCORE_HOURS,
    WORSENING_DIRECTION_BY_METRIC,
)
from app.schemas import HourlyHealthStatus, HourlyReading
from app.services.baseline import PersonalBaseline
from app.services.drift import (
    combine_into_drift_score,
    compute_signed_z_scores,
    find_top_drivers,
    update_cusum,
)
from app.services.triage import NOMINAL, TriageTracker

METRIC_NAMES = list(WORSENING_DIRECTION_BY_METRIC)


def extract_available_metrics(reading: HourlyReading) -> dict[str, float]:
    """The metrics that actually have a value this hour (None and NaN are dropped)."""
    available = {}
    for metric in METRIC_NAMES:
        value = getattr(reading, metric)
        if value is not None and not math.isnan(value):
            available[metric] = float(value)
    return available


class AstronautMonitor:
    """Follows ONE astronaut hour after hour. Readings must arrive in time order.

    Life cycle:
      1. warm-up: collect the first hours of data, always Nominal, nothing is scored
      2. monitoring: score every hour, decide the triage level, and let the
         baseline learn only if the hour looks healthy
    """

    def __init__(self, crew_id: str):
        self.crew_id = crew_id
        self.baselines: dict[str, PersonalBaseline] | None = None   # None = still warming up
        self.warmup_readings: list[dict[str, float]] = []
        self.triage = TriageTracker()
        self.cusum = 0.0
        self.last_drift_score = 0.0
        self.recent_scores: list[float] = []   # drift scores of the last few hours (learning gate)

    # ------------------------------------------------------------------ main entry
    def process(self, reading: HourlyReading) -> HourlyHealthStatus:
        metric_values = extract_available_metrics(reading)

        if not metric_values:
            return self._status_for_hour_without_data(reading)
        if self.baselines is None:
            return self._status_during_warmup(reading, metric_values)
        return self._status_during_monitoring(reading, metric_values)

    # ------------------------------------------------------------------ the three cases
    def _status_for_hour_without_data(self, reading: HourlyReading) -> HourlyHealthStatus:
        """No metric this hour (the daily exercise hour). Hold everything as it was."""
        return self._build_status(
            reading, metric_values={}, signed_z_scores={}, drift_score=self.last_drift_score,
            drivers=[], baseline_updated=False,
        )

    def _status_during_warmup(self, reading: HourlyReading,
                              metric_values: dict[str, float]) -> HourlyHealthStatus:
        self.warmup_readings.append(metric_values)
        if len(self.warmup_readings) >= BASELINE_WARMUP_HOURS:
            self.baselines = self._build_baselines_from_warmup()
        return self._build_status(
            reading, metric_values=metric_values, signed_z_scores={}, drift_score=0.0,
            drivers=[], baseline_updated=False,
        )

    def _status_during_monitoring(self, reading: HourlyReading,
                                  metric_values: dict[str, float]) -> HourlyHealthStatus:
        signed_z_scores = compute_signed_z_scores(self.baselines, metric_values)
        drift_score = combine_into_drift_score(signed_z_scores)
        self.cusum = update_cusum(self.cusum, drift_score)
        self.triage.update(drift_score, self.cusum)
        self.last_drift_score = drift_score
        self._remember_score(drift_score)
        drivers = find_top_drivers(signed_z_scores)

        # The status is built BEFORE learning, so it shows the baseline that was used for scoring.
        status = self._build_status(
            reading, metric_values, signed_z_scores, drift_score, drivers,
            baseline_updated=self._hour_is_healthy(),
        )
        if status.baseline_updated:
            self._learn_from_healthy_hour(metric_values, signed_z_scores)
        return status

    # ------------------------------------------------------------------ helpers
    def _remember_score(self, drift_score: float) -> None:
        self.recent_scores.append(drift_score)
        self.recent_scores = self.recent_scores[-RECENT_SCORE_HOURS:]

    def _hour_is_healthy(self) -> bool:
        """Learn only if the astronaut is Nominal AND the last hours have been calm on average.

        Looking at an average (not one hour) keeps the gate from locking up when healthy
        slow drift pushes single scores up a little, while still stopping as soon as a
        real deterioration lifts several hours in a row.
        """
        average_recent_score = sum(self.recent_scores) / len(self.recent_scores)
        return self.triage.status == NOMINAL and average_recent_score < LEARNING_SCORE_LIMIT

    def _learn_from_healthy_hour(self, metric_values: dict[str, float],
                                 signed_z_scores: dict[str, float]) -> None:
        for metric, value in metric_values.items():
            if signed_z_scores[metric] < LEARNING_METRIC_Z_LIMIT:   # skip a metric that looks off
                self.baselines[metric].update(value)

    def _build_baselines_from_warmup(self) -> dict[str, PersonalBaseline]:
        baselines = {}
        for metric in METRIC_NAMES:
            values = [hour[metric] for hour in self.warmup_readings if metric in hour]
            baselines[metric] = PersonalBaseline(mean=float(np.mean(values)),
                                                 variance=float(np.var(values)))
        return baselines

    def _build_status(self, reading, metric_values, signed_z_scores, drift_score,
                      drivers, baseline_updated) -> HourlyHealthStatus:
        baseline_mean, baseline_std = {}, {}
        if self.baselines is not None:
            baseline_mean = {m: round(b.mean, 3) for m, b in self.baselines.items()}
            baseline_std = {m: round(b.standard_deviation, 3) for m, b in self.baselines.items()}
        return HourlyHealthStatus(
            crew_id=self.crew_id,
            timestamp=reading.timestamp,
            status=self.triage.status,
            drift_score=round(drift_score, 3),
            cusum=round(self.cusum, 3),
            metric_z_scores={m: round(z, 3) for m, z in signed_z_scores.items()},
            metric_values={m: round(v, 3) for m, v in metric_values.items()},
            baseline_mean=baseline_mean,
            baseline_std=baseline_std,
            drivers=drivers,
            baseline_updated=baseline_updated,
        )

    # ------------------------------------------------------------------ save / load
    def to_dict(self) -> dict:
        return {
            "crew_id": self.crew_id,
            "baselines": None if self.baselines is None
            else {m: b.to_dict() for m, b in self.baselines.items()},
            "warmup_readings": self.warmup_readings,
            "triage": self.triage.to_dict(),
            "cusum": self.cusum,
            "last_drift_score": self.last_drift_score,
            "recent_scores": self.recent_scores,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AstronautMonitor":
        monitor = cls(data["crew_id"])
        if data["baselines"] is not None:
            monitor.baselines = {m: PersonalBaseline.from_dict(b)
                                 for m, b in data["baselines"].items()}
        monitor.warmup_readings = data["warmup_readings"]
        monitor.triage = TriageTracker.from_dict(data["triage"])
        monitor.cusum = data["cusum"]
        monitor.last_drift_score = data["last_drift_score"]
        monitor.recent_scores = data.get("recent_scores", [])
        return monitor


class FleetMonitor:
    """One AstronautMonitor per crew member, created the first time we see them."""

    def __init__(self):
        self.monitors: dict[str, AstronautMonitor] = {}

    def process(self, reading: HourlyReading) -> HourlyHealthStatus:
        if reading.crew_id not in self.monitors:
            self.monitors[reading.crew_id] = AstronautMonitor(reading.crew_id)
        return self.monitors[reading.crew_id].process(reading)

    def to_dict(self) -> dict:
        return {crew_id: monitor.to_dict() for crew_id, monitor in self.monitors.items()}

    @classmethod
    def from_dict(cls, data: dict) -> "FleetMonitor":
        fleet = cls()
        fleet.monitors = {crew_id: AstronautMonitor.from_dict(d) for crew_id, d in data.items()}
        return fleet