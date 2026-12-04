from app.services.baseline import PersonalBaseline


def test_constant_input_keeps_mean_unchanged():
    baseline = PersonalBaseline(mean=60.0, variance=4.0)
    for _ in range(200):
        baseline.update(60.0)
    assert abs(baseline.mean - 60.0) < 1e-9


def test_baseline_follows_a_slow_rise():
    baseline = PersonalBaseline(mean=60.0, variance=4.0, adaptation_rate=0.05)
    for step in range(500):
        baseline.update(60.0 + step * 0.01)      # slow drift from 60 to 65
    assert 60.0 < baseline.mean <= 65.0          # moved up, but lags behind


def test_z_score_is_signed_and_capped():
    baseline = PersonalBaseline(mean=60.0, variance=4.0)   # standard deviation = 2
    assert baseline.z_score(64.0) == 2.0
    assert baseline.z_score(56.0) == -2.0
    assert baseline.z_score(10_000.0) == 6.0