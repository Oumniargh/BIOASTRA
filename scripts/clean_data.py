"""Run from the BIOASTRA folder:  python scripts/clean_data.py
Reads data/raw/, writes data/clean/ (3 csv + cleaning_report.json)."""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services import cleaning

if __name__ == "__main__":
    print(json.dumps(cleaning.run(), indent=2, default=str))
