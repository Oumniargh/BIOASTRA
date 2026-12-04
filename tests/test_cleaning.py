import sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services import cleaning

def test_epoch_is_corrected_to_utc():
    s = pd.Series(['1794267300', '2026-11-10T00:00:00Z', '2026-11-10 00:10'])
    out = cleaning.parse_ts(s)
    assert out.notna().all()
    assert str(out.iloc[0]) == '2026-11-10 00:35:00+00:00'  # raw epoch is 23:35Z; +60 min correction

def test_pipeline_is_complete_and_clean():
    rep = cleaning.run(write=False)
    assert rep['bio_rows_out'] == 30240 and rep['hrv_still_missing_after_fill'] == 0
    assert rep['bio_max_parsed_vs_grid_error_min'] < 1.0       # all four timestamp formats agree after fixing epoch
    assert set(rep['bio_rows_per_crew'].values()) == {rep['bio_expected_rows_per_crew']}
    assert rep['dtn_duplicate_packet_ids'] == 0
