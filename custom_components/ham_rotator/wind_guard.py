"""Decides when the wind is strong enough, for long enough, to protect the antenna.

Pure logic without any Home Assistant dependency: feed it readings with
`update()`, call `evaluate()` regularly, and read `active`.

The alarm goes on when either
  * the average over the window rises above the average limit, or
  * one reading rises above the instant limit (a squall arrives too fast to
    wait for an average).
It only goes off again after the average has stayed below a lower limit for
the whole hold time, so a storm hovering around the limit doesn't make the
rotor go back and forth.

Preferably fed with gusts. A station that only reports wind speed gives much
lower numbers for the same weather, so those readings are first converted to
an estimated gust -- on the high side, because turning once too often is
better than leaving the antenna broadside in a storm -- and averaged over
half the window so the alarm also comes sooner.
"""
from __future__ import annotations

from collections import deque

KIND_GUST = "gust"
KIND_SPEED = "speed"

# Gust / wind speed ratios, measured over ten days on a garden weather
# station that reports both: about 2.2 between the 10-minute averages and
# 1.4-1.5 between the peaks. An open site has less turbulence and so lower
# ratios, which makes these err towards an earlier alarm there.
SPEED_TO_AVERAGE_GUST = 2.2
SPEED_TO_PEAK_GUST = 1.5

SPEED_WINDOW_FACTOR = 0.5
AVERAGE_OFF_FACTOR = 0.8


class WindGuard:
    """Wind alarm with averaging, an instant limit and a hold time."""

    def __init__(
        self,
        kind: str,
        average_limit: float,
        instant_limit: float,
        window: float,
        hold: float,
    ) -> None:
        is_speed = kind == KIND_SPEED
        self._average_factor = SPEED_TO_AVERAGE_GUST if is_speed else 1.0
        self._peak_factor = SPEED_TO_PEAK_GUST if is_speed else 1.0
        self._window = window * (SPEED_WINDOW_FACTOR if is_speed else 1.0)
        self._average_limit = average_limit
        self._average_off_limit = average_limit * AVERAGE_OFF_FACTOR
        self._instant_limit = instant_limit
        self._hold = hold
        # (start time, value); a value counts until the next one starts,
        # because sensors only report changes. None = sensor unavailable.
        self._samples: deque[tuple[float, float | None]] = deque()
        self._calm_since: float | None = None
        self.active = False
        self.average: float | None = None

    def update(self, now: float, value: float | None) -> None:
        """Add a reading (None when the sensor has no valid value)."""
        self._samples.append((now, value))
        self.evaluate(now)

    def evaluate(self, now: float) -> None:
        """Recalculate; also call this when no new readings come in."""
        self.average = self._time_weighted_average(now)
        latest = self._samples[-1][1] if self._samples else None

        if latest is not None and latest * self._peak_factor > self._instant_limit:
            self.active = True
            self._calm_since = None
            return
        if self.average is None:
            # Not enough data to say it is calm: never switch off blindly.
            self._calm_since = None
            return
        if self.average > self._average_limit:
            self.active = True
        if self.average >= self._average_off_limit:
            self._calm_since = None
            return
        if self._calm_since is None:
            self._calm_since = now
        if now - self._calm_since >= self._hold:
            self.active = False

    def _time_weighted_average(self, now: float) -> float | None:
        start = now - self._window
        # Keep the last sample from before the window: it still applies at
        # the start of it.
        while len(self._samples) > 1 and self._samples[1][0] <= start:
            self._samples.popleft()
        if not self._samples or self._samples[0][0] > start:
            return None  # not watching for a full window yet
        if self._samples[-1][1] is None:
            return None

        total = known = 0.0
        for index, (began, value) in enumerate(self._samples):
            is_last = index == len(self._samples) - 1
            ended = now if is_last else self._samples[index + 1][0]
            duration = ended - max(began, start)
            if value is not None and duration > 0:
                total += value * duration
                known += duration
        # A long gap in the readings makes the average meaningless.
        if known < self._window / 2:
            return None
        return total / known * self._average_factor
