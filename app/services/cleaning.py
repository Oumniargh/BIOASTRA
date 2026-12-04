"""Data cleaning. Every fix is logged to a report so the team (and judges) can see what changed and why."""
import json
import numpy as np, pandas as pd
from app.config import RAW, CLEAN, MISSION_START, STEP_MIN

EPOCH_SHIFT_S = 3600  # epoch-format rows are exactly 60 min early vs mission_day (see docs/DATA_QUALITY.md)
RANGES = {'heart_rate_bpm': (30, 200), 'hrv_rmssd_ms': (5, 150), 'bp_systolic_mmhg': (80, 200),
          'bp_diastolic_mmhg': (40, 130), 'spo2_pct': (85, 100), 'core_temp_c': (35, 40.5),
          'sleep_hours_last_24h': (0, 12), 'exercise_min_last_24h': (0, 300)}


def ts_format(s: pd.Series) -> pd.Series:
    s = s.astype(str)
    return pd.Series(np.select([s.str.fullmatch(r'\d{9,11}'), s.str.endswith('Z'), s.str.contains('T'), s.str.contains(' ')],
                               ['epoch', 'iso_z', 'iso_no_z', 'space_minute'], 'unknown'), index=s.index)


def parse_ts(s: pd.Series) -> pd.Series:
    """Mixed ISO / 'YYYY-MM-DD HH:MM' / Unix-epoch strings -> UTC datetimes (epoch rows corrected by +60 min)."""
    s = s.astype(str); num = s.str.fullmatch(r'\d{9,11}')
    out = pd.Series(pd.NaT, index=s.index, dtype='datetime64[ns, UTC]')
    out[num] = pd.to_datetime(s[num].astype('int64') + EPOCH_SHIFT_S, unit='s', utc=True)
    out[~num] = pd.to_datetime(s[~num], format='mixed', utc=True)
    return out


def _canonical_clock(df: pd.DataFrame) -> pd.DataFrame:
    """mission_day is the backbone clock: snap to the 5-min grid and rebuild ts_utc from it."""
    df['step'] = np.rint(df.mission_day * 24 * 60 / STEP_MIN).astype(int)
    df['ts_utc'] = pd.Timestamp(MISSION_START) + pd.to_timedelta(df.step * STEP_MIN, unit='min')
    df['mission_hour'] = (df.step * STEP_MIN // 60).astype(int)
    return df


def clean_biometrics(report: dict) -> pd.DataFrame:
    df = pd.read_csv(RAW / 'crew_biometrics_30240.csv'); report['bio_rows_in'] = len(df)
    report['bio_timestamp_formats'] = ts_format(df.timestamp).value_counts().to_dict()
    df['ts_parsed'] = parse_ts(df.timestamp)
    df = _canonical_clock(df)
    report['bio_max_parsed_vs_grid_error_min'] = round(float(((df.ts_parsed - df.ts_utc).abs().dt.total_seconds() / 60).max()), 2)
    n0 = len(df); df = df.drop_duplicates(['crew_id', 'step']).sort_values(['crew_id', 'step']); report['bio_duplicates_dropped'] = n0 - len(df)
    # range checks: flag, never delete (a real emergency can look like an outlier)
    df['out_of_range'] = False
    for c, (lo, hi) in RANGES.items():
        bad = (df[c] < lo) | (df[c] > hi); df['out_of_range'] |= bad.fillna(False); report[f'range_violations_{c}'] = int(bad.sum())
    df['bp_inconsistent'] = df.bp_diastolic_mmhg >= df.bp_systolic_mmhg; report['bp_inconsistent'] = int(df.bp_inconsistent.sum())
    # missing HRV: short gaps interpolated per astronaut, always flagged so the model knows it is imputed
    df['hrv_rmssd_ms_raw'] = df.hrv_rmssd_ms  # untouched original (NaN where missing)
    df['hrv_imputed'] = df.hrv_rmssd_ms.isna(); report['hrv_missing'] = int(df.hrv_imputed.sum())
    df['hrv_rmssd_ms'] = df.groupby('crew_id').hrv_rmssd_ms.transform(lambda x: x.interpolate(limit=12, limit_direction='both'))
    report['hrv_still_missing_after_fill'] = int(df.hrv_rmssd_ms.isna().sum())
    # completeness per astronaut
    exp = df.step.max() + 1; report['bio_rows_per_crew'] = df.groupby('crew_id').size().to_dict(); report['bio_expected_rows_per_crew'] = int(exp)
    report['bio_rows_out'] = len(df)
    return df.rename(columns={'timestamp': 'timestamp_raw'}).drop(columns=['ts_parsed']).reset_index(drop=True)


def clean_cabin(report: dict) -> pd.DataFrame:
    df = pd.read_csv(RAW / 'cabin_environment_6048.csv'); report['cabin_rows_in'] = len(df)
    report['cabin_timestamp_formats'] = ts_format(df.timestamp).value_counts().to_dict()
    df = _canonical_clock(df).drop_duplicates('step').sort_values('step')
    base = df.ambient_radiation_usv_hr.median(); df['radiation_event'] = df.ambient_radiation_usv_hr > 3 * base
    report['radiation_baseline_usv_hr'] = round(float(base), 2); report['radiation_event_samples'] = int(df.radiation_event.sum())
    if df.radiation_event.any():
        report['radiation_event_window_days'] = [round(float(df[df.radiation_event].mission_day.min()), 3), round(float(df[df.radiation_event].mission_day.max()), 3)]
    report['cabin_rows_out'] = len(df)
    return df.rename(columns={'timestamp': 'timestamp_raw'}).reset_index(drop=True)


def clean_packets(report: dict) -> pd.DataFrame:
    df = pd.read_csv(RAW / 'dtn_historical_packet_log_5500.csv'); report['dtn_rows_in'] = len(df)
    df['created_ts'] = parse_ts(df.created_utc); df['t_s'] = (df.created_ts - df.created_ts.min()).dt.total_seconds()
    report['dtn_duplicate_packet_ids'] = int(df.packet_id.duplicated().sum())
    report['dtn_priority_counts'] = df.priority.value_counts().to_dict(); report['dtn_status_counts'] = df.status.value_counts().to_dict()
    report['dtn_critical_not_acked'] = int(((df.priority == 'CRITICAL') & (df.status != 'ACKNOWLEDGED')).sum())
    return df.rename(columns={'created_utc': 'created_utc_raw'}).reset_index(drop=True)


def run(write=True) -> dict:
    report: dict = {}
    bio, cab, pk = clean_biometrics(report), clean_cabin(report), clean_packets(report)
    if write:
        CLEAN.mkdir(parents=True, exist_ok=True)
        bio.to_csv(CLEAN / 'biometrics_clean.csv', index=False); cab.to_csv(CLEAN / 'cabin_clean.csv', index=False)
        pk.to_csv(CLEAN / 'packets_clean.csv', index=False)
        (CLEAN / 'cleaning_report.json').write_text(json.dumps(report, indent=2, default=str))
    return report
