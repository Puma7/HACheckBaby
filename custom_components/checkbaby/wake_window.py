"""How long a child usually stays awake before it gets tired. Pure, no Home Assistant imports.

The ranges are wide guidance for healthy children (Sleep Foundation, "Wake
windows by age"), not a schedule: every child differs. CheckBaby shows when
the usual window begins and, if asked, sends a gentle note. It never raises
an alert from it.
"""

from __future__ import annotations

# Age up to (days, inclusive), and the usual wake window in minutes.
# A month is about 30.4 days: a child stays "4 months" until day 152.
_WINDOWS: tuple[tuple[int, int, int], ...] = (
    (30, 30, 90),  # 0-1 month
    (152, 60, 180),  # 1-4 months
    (210, 90, 270),  # 5-7 months
    (300, 90, 360),  # 7-10 months
    (365, 180, 450),  # 10-12 months
)
# Older than a year.
_TODDLER = (240, 360)


def wake_window_s(age_days: int) -> tuple[float, float]:
    """The usual wake window, from and to, in seconds. A due date counts as a newborn."""
    for upper, low, high in _WINDOWS:
        if age_days <= upper:
            return low * 60.0, high * 60.0
    return _TODDLER[0] * 60.0, _TODDLER[1] * 60.0
