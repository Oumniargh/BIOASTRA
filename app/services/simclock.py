import time
from datetime import datetime, timedelta, timezone
from typing import Callable

import pandas as pd

from app.config import CLOCK_DEFAULT_SPEED, CLOCK_MAX_SPEED, CLOCK_START


def parse_utc(text) -> datetime:
    """Turn an ISO string (or a datetime) into a timezone-aware UTC datetime."""
    timestamp = pd.Timestamp(text)
    timestamp = timestamp.tz_localize("UTC") if timestamp.tzinfo is None else timestamp.tz_convert("UTC")
    return timestamp.to_pydatetime()


def floor_to_hour(moment: datetime) -> datetime:
    return moment.replace(minute=0, second=0, microsecond=0)


class SimClock:
    """The ONE clock of the whole app. Everything (detector feed, DTN delays, planner) reads this.

    Simulated time = start + (real seconds elapsed) x speed. When the speed changes or the clock is
    paused we "re-anchor": remember the simulated time reached so far and start counting again from it,
    so changing the speed never makes time jump.

    `real_time` is injectable so tests can fake the real clock.
    """

    def __init__(self, start=CLOCK_START, speed: float = CLOCK_DEFAULT_SPEED,
                 real_time: Callable[[], float] = time.monotonic):
        self._real_time = real_time
        self._start = parse_utc(start)
        self._initial_speed = self._checked_speed(speed)
        self.reset()

    # ---------------------------------------------------------------- reading time
    def now(self) -> datetime:
        if self._paused:
            return self._sim_at_anchor
        real_elapsed = self._real_time() - self._real_at_anchor
        return self._sim_at_anchor + timedelta(seconds=real_elapsed * self._speed)

    def mission_day(self) -> float:
        return (self.now() - self._start).total_seconds() / 86400

    @property
    def speed(self) -> float:
        return self._speed

    @property
    def paused(self) -> bool:
        return self._paused

    # ---------------------------------------------------------------- controls
    def set_speed(self, factor: float) -> None:
        factor = self._checked_speed(factor)
        self._re_anchor()
        self._speed = factor

    def pause(self) -> None:
        self._re_anchor()
        self._paused = True

    def resume(self) -> None:
        self._real_at_anchor = self._real_time()
        self._paused = False

    def jump_to(self, moment) -> None:
        """Move simulated time to `moment`. Hours skipped over are NOT reported by pop_new_hours()."""
        self._sim_at_anchor = parse_utc(moment)
        self._real_at_anchor = self._real_time()
        self._last_hour_reported = floor_to_hour(self._sim_at_anchor)

    def reset(self) -> None:
        """Back to the start, running, at the initial speed (the demo 'reset' button)."""
        self._sim_at_anchor = self._start
        self._real_at_anchor = self._real_time()
        self._speed = self._initial_speed
        self._paused = False
        self._last_hour_reported = floor_to_hour(self._start)

    # ---------------------------------------------------------------- driving hourly processing
    def pop_new_hours(self) -> list[datetime]:
        """Every whole hour that has been reached since the last call, in order, never skipping one.

        At 3600x a single real second is a whole hour, so a slow caller still gets every hour it missed.
        """
        current_hour = floor_to_hour(self.now())
        reached = []
        while self._last_hour_reported < current_hour:
            self._last_hour_reported += timedelta(hours=1)
            reached.append(self._last_hour_reported)
        return reached

    def real_seconds_for(self, simulated_seconds: float) -> float:
        """How long to wait in real life for `simulated_seconds` to pass (used by link delays)."""
        return simulated_seconds / self._speed

    def snapshot(self) -> dict:
        now = self.now()
        return {"sim_time": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "mission_day": round(self.mission_day(), 3),
                "speed": self._speed, "paused": self._paused}

    # ---------------------------------------------------------------- helpers
    def _re_anchor(self) -> None:
        self._sim_at_anchor = self.now()
        self._real_at_anchor = self._real_time()

    @staticmethod
    def _checked_speed(factor: float) -> float:
        if not (0 < factor <= CLOCK_MAX_SPEED):
            raise ValueError(f"speed must be above 0 and at most {CLOCK_MAX_SPEED:g}x, got {factor}")
        return float(factor)