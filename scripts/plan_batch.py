"""Replay the detector on the cleaned data and print the countermeasure plan at the first Critical hour.

Run from the repo root:   python -m scripts.plan_batch
Optional: --radiation 107 simulates a storm in the cabin at that moment.
"""
import argparse

from app.config import CLEAN
from app.services.countermeasures import (
    DEFAULT_CATALOG, CabinContext, Inventory, TaskLedger, lighting_for, plan_for_crew,
)
from app.services.monitor import FleetMonitor
from app.services.preprocessing import prepare_hourly_data
from app.services.replay import dataframe_row_to_reading
from app.services.simclock import parse_utc


def main() -> None:
    parser = argparse.ArgumentParser(description="Print the countermeasure plan at the first Critical hour.")
    parser.add_argument("--csv", default=str(CLEAN / "biometrics_clean.csv"))
    parser.add_argument("--radiation", type=float, default=18.5)
    arguments = parser.parse_args()

    hourly = prepare_hourly_data(arguments.csv).sort_values(["timestamp", "crew_id"])
    fleet, latest, pattern = FleetMonitor(), {}, {}
    for row in hourly.itertuples(index=False):
        status = fleet.process(dataframe_row_to_reading(row))
        latest[status.crew_id] = status
        if status.metric_z_scores:
            pattern[status.crew_id] = status.metric_z_scores
        if status.status == "Critical":
            moment = parse_utc(status.timestamp)
            inventory = Inventory()
            plan = plan_for_crew(list(latest.values()), pattern,
                                 CabinContext(arguments.radiation, lighting_for(moment)),
                                 DEFAULT_CATALOG, inventory, TaskLedger(DEFAULT_CATALOG, inventory), moment)
            print(f"First Critical hour: {status.crew_id} at {status.timestamp}\n")
            for crew_id, entry in plan["crew"].items():
                print(f"{crew_id} [{entry['status']}, rank {entry['rank']}, drift {entry['drift_score']}]")
                for r in entry["recommendations"]:
                    flag = "OK " if r["available"] else "BLOCKED"
                    print(f"   {flag} {r['protocol']} {r['label']}: {r['fits_reason']}")
                if not entry["recommendations"]:
                    print("   no protocol needed")
            return
    print("Nobody reached Critical.")


if __name__ == "__main__":
    main()