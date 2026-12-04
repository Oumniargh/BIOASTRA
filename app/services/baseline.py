import numpy as np

from app.config import BASELINE_ADAPTATION_RATE, Z_SCORE_LIMIT


class PersonalBaseline:
    """The personal 'normal' of one metric for one astronaut."""

    def __init__(self, mean: float, variance: float,
                 adaptation_rate: float = BASELINE_ADAPTATION_RATE):
        self.mean = mean
        self.variance = max(variance, 1e-6)   # avoid dividing by zero later
        self.adaptation_rate = adaptation_rate

    def z_score(self, value: float) -> float:
        """How many standard deviations `value` is from the normal (clipped)."""
        standard_deviation = np.sqrt(self.variance)
        raw_z_score = (value - self.mean) / standard_deviation
        return float(np.clip(raw_z_score, -Z_SCORE_LIMIT, Z_SCORE_LIMIT))

    def update(self, value: float) -> None:
        """Move the baseline slightly toward `value`. Only use healthy readings."""
        deviation = value - self.mean
        self.mean += self.adaptation_rate * deviation
        self.variance = (1 - self.adaptation_rate) * (
            self.variance + self.adaptation_rate * deviation * deviation
        )

    @property
    def standard_deviation(self) -> float:
        return float(np.sqrt(self.variance))

    # Used to save and reload baselines
    def to_dict(self) -> dict:
        return {"mean": self.mean, "variance": self.variance,
                "adaptation_rate": self.adaptation_rate}

    @classmethod
    def from_dict(cls, data: dict) -> "PersonalBaseline":
        return cls(data["mean"], data["variance"], data["adaptation_rate"])