import math

from app.config import CUSUM_SLACK, TOP_DRIVERS_COUNT, WORSENING_DIRECTION_BY_METRIC
from app.services.baseline import PersonalBaseline


def compute_signed_z_scores(baselines: dict[str, PersonalBaseline],
                            metric_values: dict[str, float]) -> dict[str, float]:
    """One z-score per available metric, signed so that positive always means 'worse'."""
    signed_z_scores = {}
    for metric, worsening_direction in WORSENING_DIRECTION_BY_METRIC.items():
        value = metric_values.get(metric)
        if value is None or math.isnan(value):
            continue                                  # metric missing this hour: skip it
        plain_z_score = baselines[metric].z_score(value)
        signed_z_scores[metric] = plain_z_score * worsening_direction
    return signed_z_scores


def combine_into_drift_score(signed_z_scores: dict[str, float]) -> float:
    """Average of the signed z-scores: 0 = normal, higher = worse."""
    if not signed_z_scores:
        return 0.0
    return sum(signed_z_scores.values()) / len(signed_z_scores)


def update_cusum(previous_cusum: float, drift_score: float) -> float:
    """Accumulate small persistent shifts. Never goes below 0."""
    return max(0.0, previous_cusum + drift_score - CUSUM_SLACK)


def find_top_drivers(signed_z_scores: dict[str, float],
                     how_many: int = TOP_DRIVERS_COUNT) -> list[tuple[str, float]]:
    """The metrics pushing the score up the most, biggest first (only worsening ones)."""
    worsening = [(metric, z) for metric, z in signed_z_scores.items() if z > 0]
    worsening.sort(key=lambda pair: pair[1], reverse=True)
    return [(metric, round(z, 2)) for metric, z in worsening[:how_many]]