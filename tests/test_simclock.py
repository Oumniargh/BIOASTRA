from datetime import timedelta

import pytest

from app.services.simclock import SimClock, parse_utc


class FakeReal:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t


def make(speed=1.0):
    real = FakeReal()
    return SimClock("2026-11-10T00:00:00Z", speed, real_time=real), real


def test_runs_at_the_chosen_speed():
    clock, real = make(60)
    real.t += 10
    assert clock.now() == parse_utc("2026-11-10T00:10:00Z")


def test_changing_speed_never_makes_time_jump():
    clock, real = make(1)
    real.t += 100
    before = clock.now()
    clock.set_speed(3600)
    assert clock.now() == before
    real.t += 1
    assert clock.now() == before + timedelta(hours=1)


def test_pause_freezes_and_resume_continues_from_there():
    clock, real = make(60)
    real.t += 5
    clock.pause()
    frozen = clock.now()
    real.t += 999
    assert clock.now() == frozen
    clock.resume()
    real.t += 1
    assert clock.now() == frozen + timedelta(seconds=60)


def test_pop_new_hours_never_skips_an_hour_even_when_polled_slowly():
    clock, real = make(3600)
    real.t += 5.5                      # 5.5 simulated hours pass before the first poll
    hours = clock.pop_new_hours()
    assert [h.hour for h in hours] == [1, 2, 3, 4, 5]
    assert clock.pop_new_hours() == []
    real.t += 0.6
    assert [h.hour for h in clock.pop_new_hours()] == [6]


def test_reset_goes_back_to_start_and_initial_speed():
    clock, real = make(1)
    clock.set_speed(600); real.t += 50; clock.pause()
    clock.reset()
    assert clock.now() == parse_utc("2026-11-10T00:00:00Z") and clock.speed == 1 and not clock.paused


def test_bad_speed_is_rejected():
    clock, _ = make()
    for bad in (0, -5, 10**6):
        with pytest.raises(ValueError):
            clock.set_speed(bad)


def test_link_delay_shrinks_with_speed():
    clock, _ = make(60)
    assert clock.real_seconds_for(1320) == 22        # 22 simulated minutes = 22 real seconds at 60x


def test_jump_to_moves_time_and_skips_hours():
    clock, real = make(1)
    clock.jump_to("2026-11-20T05:30:00Z")
    assert clock.now() == parse_utc("2026-11-20T05:30:00Z")
    assert clock.pop_new_hours() == []