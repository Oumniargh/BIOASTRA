import pandas as pd

from app.schemas import HourlyHealthStatus
from app.services.preprocessing import METRIC_COLUMNS


def statuses_to_dataframe(statuses: list[HourlyHealthStatus]) -> pd.DataFrame:
    """Flatten the status records into one table row per astronaut per hour.

    Column names (METRIC = one of the six metric names):
      crew_id, timestamp, status, drift_score, cusum, baseline_updated, drivers,
      z_METRIC, value_METRIC, baseline_mean_METRIC, baseline_std_METRIC
    `drivers` is text like "hrv_rmssd_ms:2.8;heart_rate_bpm:2.1".
    """
    rows = []
    for status in statuses:
        row = {
            "crew_id": status.crew_id,
            "timestamp": status.timestamp,
            "status": status.status,
            "drift_score": status.drift_score,
            "cusum": status.cusum,
            "baseline_updated": status.baseline_updated,
            "drivers": ";".join(f"{metric}:{z}" for metric, z in status.drivers),
        }
        for metric in METRIC_COLUMNS:
            row[f"z_{metric}"] = status.metric_z_scores.get(metric)
            row[f"value_{metric}"] = status.metric_values.get(metric)
            row[f"baseline_mean_{metric}"] = status.baseline_mean.get(metric)
            row[f"baseline_std_{metric}"] = status.baseline_std.get(metric)
        rows.append(row)
    return pd.DataFrame(rows)