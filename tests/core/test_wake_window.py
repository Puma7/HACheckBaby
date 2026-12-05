"""Wake windows and the gentle notes."""

from __future__ import annotations

import pytest

from custom_components.checkbaby.types import ChildState
from custom_components.checkbaby.wake_window import wake_window_s

from .helpers import Night


@pytest.mark.parametrize(
    ("age_days", "minutes"),
    [(-10, (30, 90)), (30, (30, 90)), (31, (60, 180)), (200, (90, 270)), (300, (90, 360)), (365, (180, 450)),
     (800, (240, 360))],
)  # fmt: skip
def test_wake_window_by_age(age_days: int, minutes: tuple[int, int]) -> None:
    assert wake_window_s(age_days) == (minutes[0] * 60.0, minutes[1] * 60.0)


def _wake(night: Night) -> None:
    night.monitor.set_motion(True, night.now)
    night.advance(200)
    assert night.monitor.state is ChildState.AWAKE


@pytest.mark.parametrize(("switched_on", "expected"), [(True, True), (False, False)])
def test_awake_but_calm_is_noted_once_when_switched_on(switched_on: bool, expected: bool) -> None:
    night = Night(awake_note=switched_on)
    night.advance(600)
    _wake(night)
    assert night.monitor.take_awake_note() is False
    night.advance(60)
    assert night.monitor.take_awake_note() is expected
    night.advance(60)
    assert night.monitor.take_awake_note() is False
    assert night.monitor.snapshot(night.now, 0.0, 0.0).awake_since is not None


def test_crying_after_waking_is_no_calm_note() -> None:
    night = Night(awake_note=True)
    night.advance(600)
    night.monitor.set_motion(True, night.now)
    night.advance(20)
    assert night.monitor.state is ChildState.RESTLESS
    night.cry()
    night.advance(70)
    assert night.monitor.state is ChildState.CRYING
    assert night.monitor.take_awake_note() is False
