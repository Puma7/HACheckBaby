"""The gentle-soothing sound is not the child (#99)."""

from __future__ import annotations

import pytest

from custom_components.checkbaby.signals import SOOTHING_MAX_S, SOOTHING_TAIL_S, Signals
from custom_components.checkbaby.types import AlertKind, ChildState

from .helpers import Night


def _soothe(night: Night, *, with_switch: bool) -> tuple[int, float]:
    """15 minutes of white noise 20 dB above the room over a sleeping child."""
    night.advance(600)
    assert night.monitor.state is ChildState.ASLEEP
    floor = night.monitor.signals.baseline_db
    assert floor is not None
    if with_switch:
        night.monitor.signals.set_soothing(True, night.now)
    night.level_db = -30.0
    night.advance(15 * 60)
    night.level_db = -50.0
    if with_switch:
        night.monitor.signals.set_soothing(False, night.now)
    night.advance(SOOTHING_TAIL_S + 5)
    wakeups = night.monitor.sleep_log.wakeups_between(0.0, night.now)
    return wakeups, floor


def test_white_noise_without_the_switch_wakes_the_child_in_the_log() -> None:
    """The problem: CheckBaby counts its own soothing sound as the child."""
    night = Night(awake_note=True)
    wakeups, floor = _soothe(night, with_switch=False)
    assert wakeups == 1
    assert night.monitor.signals.baseline_db > floor + 5


def test_soothing_sound_is_no_wake_up_no_note_and_no_new_floor() -> None:
    night = Night(awake_note=True)
    wakeups, floor = _soothe(night, with_switch=True)
    assert wakeups == 0
    assert night.monitor.take_awake_note() is False
    assert night.monitor.signals.baseline_db == pytest.approx(floor, abs=0.5)
    assert night.monitor.state is ChildState.ASLEEP
    assert night.monitor.signals.level_db is not None and night.monitor.signals.level_db < -45


def test_crying_during_soothing_is_still_detected() -> None:
    night = Night()
    night.advance(600)
    night.monitor.signals.set_soothing(True, night.now)
    night.level_db = -30.0
    night.advance(60)
    night.cry()
    night.advance(20)
    assert night.monitor.state is ChildState.CRYING
    assert night.pushes(AlertKind.CRYING)


def test_soothing_never_reported_as_stopped_masks_for_an_hour_at_most() -> None:
    signals = Signals()
    signals.set_soothing(True, 0.0)
    signals.set_soothing(True, 10.0)  # repeated on does not restart the hour
    assert signals.soothing(SOOTHING_MAX_S - 1) and signals.sound_masked(SOOTHING_MAX_S - 1)
    assert not signals.soothing(SOOTHING_MAX_S) and not signals.sound_masked(SOOTHING_MAX_S)
    signals.set_soothing(True, SOOTHING_MAX_S + 5)  # a new run after the limit starts a new hour
    assert signals.soothing(SOOTHING_MAX_S + 6)
    signals.set_soothing(False, 2 * SOOTHING_MAX_S)
    signals.set_soothing(False, 2 * SOOTHING_MAX_S + 10)  # a second off keeps the first end
    assert signals.sound_masked(2 * SOOTHING_MAX_S + SOOTHING_TAIL_S - 1)
    assert not signals.sound_masked(2 * SOOTHING_MAX_S + SOOTHING_TAIL_S)
    assert not Signals().sound_masked(0.0)
