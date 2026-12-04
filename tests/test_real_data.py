# tests/test_real_data.py
"""The acceptance test of the detector: the real dataset must behave as the brief implies."""
import pandas as pd
import pytest

from app.config import CLEAN
from app.services.preprocessing import prepare_hourly_data
from app.services.replay import first_alert_days, replay_hourly_data

CLEAN_FILE = CLEAN / "biometrics_clean.csv"


@pytest.mark.skipif(not CLEAN_FILE.exists(), reason="cleaned data file not present")
def test_ast02_is_flagged_around_day_17_and_the_others_never():
    alerts = first_alert_days(replay_hourly_data(prepare_hourly_data(CLEAN_FILE))).set_index("crew_id")
    assert 16.5 <= alerts.loc["AST-02", "first_alert_day"] <= 18.5
    assert pd.notna(alerts.loc["AST-02", "first_critical_day"])
    for healthy in ["AST-01", "AST-03", "AST-04", "AST-05"]:
        assert alerts.loc[healthy, "hours_not_nominal"] == 0, f"false alarm on {healthy}"