from typing import Dict, List, Optional, Tuple

from pydantic import BaseModel


class HourlyReading(BaseModel):
    """One hour of aggregated measurements for one astronaut (input of the detector)."""
    crew_id: str
    timestamp: str                       # ISO format, UTC, e.g. 2026-11-27T10:00:00Z
    heart_rate_bpm: Optional[float] = None
    hrv_rmssd_ms: Optional[float] = None
    bp_systolic_mmhg: Optional[float] = None
    spo2_pct: Optional[float] = None
    core_temp_c: Optional[float] = None
    sleep_hours_last_24h: Optional[float] = None


class HourlyHealthStatus(BaseModel):
    """What the anomaly detector produces for one astronaut at one hour (the shared contract)."""
    crew_id: str
    timestamp: str
    status: str                                 # "Nominal" | "Advisory" | "Critical"
    drift_score: float                          # 0 = normal, higher = worse
    cusum: float
    metric_z_scores: Dict[str, float]           # signed: positive = worse
    metric_values: Dict[str, float]
    baseline_mean: Dict[str, float]
    baseline_std: Dict[str, float]
    drivers: List[Tuple[str, float]]
    baseline_updated: bool