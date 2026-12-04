"""Fake an illness on one astronaut and see whether the detector notices.

Example (from the repo root):
    python -m scripts.inject_drift --crew AST-04 --start-day 10 --severity 1.0
"""
import argparse

import pandas as pd

from app.config import CLEAN, MISSION_START
from app.services.injection import inject_multivariate_drift
from app.services.preprocessing import prepare_hourly_data
from app.services.replay import first_alert_days, replay_hourly_data


def main() -> None:
    parser = argparse.ArgumentParser(description="Inject a multivariate drift and replay the detector.")
    parser.add_argument("--csv", default=str(CLEAN / "biometrics_clean.csv"))
    parser.add_argument("--crew", default="AST-04")
    parser.add_argument("--start-day", type=float, default=10.0, help="mission day when the illness begins")
    parser.add_argument("--severity", type=float, default=1.0, help="1.0 = as strong as AST-02's illness")
    parser.add_argument("--ramp-hours", type=float, default=72.0)
    arguments = parser.parse_args()

    hourly = prepare_hourly_data(arguments.csv)
    start = pd.Timestamp(MISSION_START) + pd.Timedelta(days=arguments.start_day)
    modified = inject_multivariate_drift(hourly, arguments.crew, start,
                                         arguments.severity, arguments.ramp_hours)

    alerts = first_alert_days(replay_hourly_data(modified))
    print(f"Injected into {arguments.crew} from day {arguments.start_day} "
          f"(severity {arguments.severity}, ramp {arguments.ramp_hours} h)\n")
    print(alerts.to_string(index=False))

    target = alerts[alerts["crew_id"] == arguments.crew].iloc[0]
    if pd.notna(target["first_alert_day"]):
        delay_hours = (target["first_alert_day"] - arguments.start_day) * 24
        print(f"\n{arguments.crew}: first alert {delay_hours:.0f} hours after the illness began.")
    else:
        print(f"\n{arguments.crew}: NOT detected. Try a higher severity or check the thresholds.")


if __name__ == "__main__":
    main()