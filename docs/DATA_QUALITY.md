# Data quality findings (what we found, what we did)

| # | Finding | Evidence | Action |
|---|---------|----------|--------|
| 1 | 3 timestamp formats mixed (ISO `Z` 73%, `YYYY-MM-DD HH:MM` 23%, Unix epoch 4%) | `cleaning_report.json` | Parse all; rebuild `ts_utc` from `mission_day` on a 5-min grid |
| 2 | **Epoch rows are exactly 60 min early** (mean error -60.0 min, std 0.4) vs `mission_day` | Other formats: mean error 0.0 | +3600 s correction. *Assumption: generator wrote local time (UTC+1) as UTC. Confirm with organisers if possible.* |
| 3 | 444 HRV values missing (1.5%), spread across all crew/days | | Linear fill (max 1h), flagged in `hrv_imputed` |
| 4 | No duplicates, no out-of-range vitals, no BP inconsistencies | | Range checks **flag**, never delete |
| 5 | Short HR spikes (>110 bpm in 577 rows, all crew; >150 in 110 rows). `exercise_min_last_24h` is 60 on almost every row, so spikes cannot be tied to exercise from data | | Keep; hourly **median** smooths them |
| 6 | Same hour-of-day bump in all 5 crew (HR/HRV/BP) | | Per-hour-of-day baseline (circadian-aware) |
| 7 | Radiation event: days 14.0-15.2, up to 107 uSv/h (baseline 18.6) | | `radiation_event` flag in `cabin_clean.csv` |
| 8 | **AST-02 develops multivariate drift from ~day 16** (HR up, HRV down, sleep down, temp up; each alone "normal") | | Core demo case |
| 9 | DTN log: 25 packets still `QUEUED`, all after 2026-11-29; 0 duplicate ids; all 90 CRITICAL acknowledged | | Treat as in-flight at mission end |
| 10 | `cumulative_rad_msv` is identical for all 5 crew | | Fine for v0; per-person dose is a possible extension |
