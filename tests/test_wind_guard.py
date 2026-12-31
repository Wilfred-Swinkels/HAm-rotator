"""The wind alarm's decision logic."""
from custom_components.ham_rotator.wind_guard import KIND_GUST, KIND_SPEED, WindGuard

MIN = 60


def guard(kind=KIND_GUST):
    return WindGuard(kind, 25, 45, 10 * MIN, 30 * MIN)


def blow(g, start, minutes, value):
    """Steady wind: one reading, then only the periodic check."""
    g.update(start, value)
    for t in range(start, start + minutes * MIN + 1, 30):
        g.evaluate(t)
    return start + minutes * MIN


def test_single_gust_is_ignored():
    g = guard()
    t = blow(g, 0, 20, 10)
    g.update(t, 40)
    t = blow(g, t + 60, 20, 10)
    assert not g.active


def test_sustained_wind_triggers_after_a_while():
    g = guard()
    t = blow(g, 0, 20, 10)
    t = blow(g, t, 4, 32)
    assert not g.active
    blow(g, t, 6, 32)
    assert g.active


def test_squall_triggers_at_once_even_without_history():
    g = guard()
    g.update(0, 46)
    assert g.active


def test_hold_time_before_switching_off():
    g = guard()
    t = blow(g, 0, 11, 35)
    assert g.active
    t = blow(g, t, 32, 10)
    assert g.active
    blow(g, t, 10, 10)
    assert not g.active


def test_hovering_between_the_limits_keeps_the_alarm():
    g = guard()
    t = blow(g, 0, 11, 30)
    blow(g, t, 180, 22)
    assert g.active


def test_lost_sensor_never_ends_the_alarm():
    g = guard()
    t = blow(g, 0, 11, 35)
    t = blow(g, t, 300, None)
    assert g.active
    assert g.average is None
    # After the sensor returns, calm must be seen for the full hold time.
    t = blow(g, t, 30, 5)
    assert g.active
    blow(g, t, 15, 5)
    assert not g.active


def test_speed_only_is_more_cautious():
    calm = guard()
    blow(calm, 0, 11, 12)
    speed = guard(KIND_SPEED)
    blow(speed, 0, 6, 12)
    assert not calm.active
    assert speed.active
    peak = guard(KIND_SPEED)
    peak.update(0, 31)
    assert peak.active
