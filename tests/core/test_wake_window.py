"""Wake windows and the gentle notes."""

from __future__ import annotations

import pytest

from custom_components.checkbaby.types import ChildState
from custom_components.checkbaby.wake_window import wake_window_s

from .helpers import Night


@pytest.mark.parametrize(
    ("age_days", "minutes"),
    [(-10, (30, 90)), (30, (30, 90)), (31, (60, 180)), (121, (60, 180)), (152, (60, 180)), (153, (90, 270)),
     (200, (90, 270)), (300, (90, 360)), (365, (180, 450)), (800, (240, 360))],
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


def test_crying_not_yet_confirmed_spoils_the_calm_note() -> None:
    night = Night(awake_note=True)
    night.advance(600)
    _wake(night)
    night.advance(50)
    night.cry()
    night.advance(5)
    night.cry(False)
    night.advance(30)
    assert night.monitor.take_awake_note() is False


def _awake_with_window(**settings: object) -> Night:
    night = Night(**settings)
    night.monitor.wake_window = (600.0, 1200.0)
    night.advance(600)
    _wake(night)
    return night


def test_the_tired_note_comes_once_inside_the_window() -> None:
    night = _awake_with_window(tired_note=True)
    snap = night.monitor.snapshot(night.now, 0.0, 0.0)
    assert snap.awake_since is not None
    assert snap.tired_from == snap.awake_since + 600.0
    assert snap.tired_until == snap.awake_since + 1200.0
    assert night.monitor.take_tired_note(night.now) is None
    night.advance(650)
    waited = night.monitor.take_tired_note(night.now)
    assert waited is not None
    assert waited >= 600.0
    assert night.monitor.take_tired_note(night.now) is None
    night.advance(700)
    assert night.monitor.take_tired_note(night.now) is None


def test_a_note_switched_on_late_still_comes_in_the_window() -> None:
    night = _awake_with_window(tired_note=False)
    night.advance(650)
    assert night.monitor.take_tired_note(night.now) is None
    night.monitor.settings.tired_note = True
    assert night.monitor.take_tired_note(night.now) is not None


@pytest.mark.parametrize("change", [{"armed": False}, {"privacy": True}])
def test_no_tired_note_while_unarmed_or_private(change: dict[str, bool]) -> None:
    night = _awake_with_window(tired_note=True)
    night.advance(650)
    for key, value in change.items():
        setattr(night.monitor.settings, key, value)
    assert night.monitor.take_tired_note(night.now) is None


def test_a_told_window_is_not_told_again_after_a_restart() -> None:
    night = _awake_with_window(tired_note=True)
    night.advance(650)
    assert night.monitor.take_tired_note(night.now) is not None
    saved = night.monitor.to_dict()
    assert saved["tired_told"] is not None
    night.monitor._tired_told = None
    night.monitor.restore(saved)
    assert night.monitor.take_tired_note(night.now) is None
    night.monitor.restore({**saved, "tired_told": "garbage"})


def test_no_window_while_the_state_is_unknown() -> None:
    night = _awake_with_window(tired_note=True)
    night.advance(650)
    night.monitor.state = ChildState.UNKNOWN
    assert night.monitor.snapshot(night.now, 0.0, 0.0).tired_from is None
    assert night.monitor.take_tired_note(night.now) is None


def test_no_window_without_an_age() -> None:
    night = Night(tired_note=True)
    night.advance(600)
    _wake(night)
    assert night.monitor.snapshot(night.now, 0.0, 0.0).tired_from is None
