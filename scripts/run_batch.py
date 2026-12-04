"""Run the detector on the whole cleaned file and print who was flagged and when.

Run from the repo root:   python -m scripts.run_batch
"""
import argparse

from app.config import CLEAN, PROCESSED
from app.services.export import statuses_to_dataframe
from app.services.preprocessing import prepare_hourly_data
from app.services.replay import first_alert_days, replay_hourly_data


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay the cleaned biometrics through the detector.")
    parser.add_argument("--csv", default=str(CLEAN / "biometrics_clean.csv"))
    parser.add_argument("--out", default=str(PROCESSED / "hourly_status.csv"))
    arguments = parser.parse_args()

    hourly = prepare_hourly_data(arguments.csv)
    statuses = replay_hourly_data(hourly)

    print(first_alert_days(statuses).to_string(index=False))

    PROCESSED.mkdir(parents=True, exist_ok=True)
    statuses_to_dataframe(statuses).to_csv(arguments.out, index=False)
    print(f"\nSaved {len(statuses)} rows to {arguments.out}")


if __name__ == "__main__":
    main()