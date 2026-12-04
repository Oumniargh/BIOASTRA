import pandas as pd

from app.schemas import HourlyHealthStatus, HourlyReading
from app.services.monitor import FleetMonitor
from app.services.preprocessing import METRIC_COLUMNS
from app.services.triage import ADVISORY, CRITICAL


def dataframe_row_to_reading(row) -> HourlyReading:
    """Turn one row of the hourly table into the HourlyReading the detector expects."""
    metric_values = {
        metric: None if pd.isna(getattr(row, metric)) else float(getattr(row, metric))
        for metric in METRIC_COLUMNS
    }
    return HourlyReading(
        crew_id=row.crew_id,
        timestamp=row.timestamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
        **metric_values,
    )


def replay_hourly_data(hourly: pd.DataFrame,
                       fleet: FleetMonitor | None = None) -> list[HourlyHealthStatus]:
    """Feed the hourly table to the detector in time order, like a live stream."""
    fleet = fleet or FleetMonitor()
    ordered = hourly.sort_values(["timestamp", "crew_id"])
    return [fleet.process(dataframe_row_to_reading(row))
            for row in ordered.itertuples(index=False)]


def first_alert_days(statuses: list[HourlyHealthStatus]) -> pd.DataFrame:
    """For each astronaut: the mission day of the first alert and the first Critical."""
    table = pd.DataFrame([s.model_dump() for s in statuses])
    table["timestamp"] = pd.to_datetime(table["timestamp"], utc=True)
    mission_start = table["timestamp"].min()
    table["mission_day"] = (table["timestamp"] - mission_start).dt.total_seconds() / 86400

    rows = []
    for crew_id, group in table.groupby("crew_id"):
        critical = group.loc[group["status"] == CRITICAL, "mission_day"].min()
        first_any = group.loc[group["status"] != "Nominal", "mission_day"].min()
        rows.append({"crew_id": crew_id,
                     "first_alert_day": None if pd.isna(first_any) else round(first_any, 2),
                     "first_critical_day": None if pd.isna(critical) else round(critical, 2),
                     "hours_not_nominal": int((group["status"] != "Nominal").sum())})
    return pd.DataFrame(rows)