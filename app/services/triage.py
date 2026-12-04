from app.config import (
    ADVISORY_SCORE_THRESHOLD,
    CRITICAL_SCORE_THRESHOLD,
    CUSUM_ALARM_LEVEL,
    PERSISTENCE_HOURS,
)

NOMINAL = "Nominal"
ADVISORY = "Advisory"
CRITICAL = "Critical"


class TriageTracker:
    """Decides Nominal / Advisory / Critical for ONE astronaut, hour after hour.

    It remembers how many hours in a row the score has been high, so one noisy
    hour never triggers an alert.
    """

    def __init__(self, status: str = NOMINAL,
                 hours_above_advisory: int = 0, hours_above_critical: int = 0):
        self.status = status
        self.hours_above_advisory = hours_above_advisory
        self.hours_above_critical = hours_above_critical

    def update(self, drift_score: float, cusum: float) -> str:
        self.hours_above_advisory = (
            self.hours_above_advisory + 1 if drift_score > ADVISORY_SCORE_THRESHOLD else 0
        )
        self.hours_above_critical = (
            self.hours_above_critical + 1 if drift_score > CRITICAL_SCORE_THRESHOLD else 0
        )

        if self.hours_above_critical >= PERSISTENCE_HOURS:
            self.status = CRITICAL
        elif self.hours_above_advisory >= PERSISTENCE_HOURS or cusum > CUSUM_ALARM_LEVEL:
            self.status = ADVISORY
        elif (drift_score < ADVISORY_SCORE_THRESHOLD / 2
              and cusum < CUSUM_ALARM_LEVEL / 2):
            self.status = NOMINAL
        # otherwise: in between, keep the previous status (prevents flickering)
        return self.status

    def to_dict(self) -> dict:
        return {"status": self.status,
                "hours_above_advisory": self.hours_above_advisory,
                "hours_above_critical": self.hours_above_critical}

    @classmethod
    def from_dict(cls, data: dict) -> "TriageTracker":
        return cls(data["status"], data["hours_above_advisory"], data["hours_above_critical"])