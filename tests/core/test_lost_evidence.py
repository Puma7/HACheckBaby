"""What a missing source, a masked microphone or a paused monitor may not be taken for."""

from __future__ import annotations

import pytest

from custom_components.checkbaby.monitor import BREATHING_PATCHY, BREATHING_UNJUDGED, UNJUDGED_S, Monitor
from custom_components.checkbaby.profiles import AgeProfile
from custom_components.checkbaby.rules import CLIMATE_HOLD_S
from custom_components.checkbaby.settings import Settings
from custom_components.checkbaby.signals import SOOTHING_MAX_S, SOOTHING_TAIL_S
from custom_components.checkbaby.types import AlertKind, ChildState

from .helpers import Night

# -- the room (#119) -------------------------------------------------------


def _room(night: Night, *, temperature: float | None = 20.0, humidity: float | None = 50.0) -> None:
    signals = night.monitor.signals
    signals.temperature, signals.temperature_lost = temperature, temperature is None
    signals.humidity, signals.humidity_lost = humidity, humidity is None


def test_a_hot_room_stays_reported_while_the_sensors_are_gone() -> None:
    night = Night()
    _room(night, temperature=30.0, humidity=80.0)
    night.advance(CLIMATE_HOLD_S + 5)
    before = {kind: night.monitor.alerts.active[kind] for kind in (AlertKind.CLIMATE, AlertKind.HUMIDITY)}
    _room(night, temperature=None, humidity=None)
    night.advance(3600, step=5)
    assert {kind: night.monitor.alerts.active.get(kind) for kind in before} == before
    assert before[AlertKind.CLIMATE].detail == {"temperature": 30.0}
    _room(night)
    night.advance(2)
    assert not before.keys() & night.monitor.alerts.active.keys()


@pytest.mark.parametrize(
    ("gap", "raised"), [(60.0, True), (CLIMATE_HOLD_S + 5, False)], ids=["short gap", "long gap"]
)
def test_a_gap_in_the_room_values_delays_the_alert_only_if_it_is_long(gap: float, raised: bool) -> None:
    night = Night()
    _room(night, temperature=30.0, humidity=80.0)
    night.advance(CLIMATE_HOLD_S / 2)
    _room(night, temperature=None, humidity=None)
    night.advance(gap)
    assert AlertKind.CLIMATE not in night.monitor.alerts.active
    _room(night, temperature=30.0, humidity=80.0)
    night.advance(CLIMATE_HOLD_S / 2)
    assert (AlertKind.CLIMATE in night.monitor.alerts.active) is raised
    assert (AlertKind.HUMIDITY in night.monitor.alerts.active) is raised


# -- movement (#119) -------------------------------------------------------


def test_a_lost_movement_source_is_no_proof_of_sleep() -> None:
    night = Night()
    night.monitor.set_motion(True, night.now)
    night.advance(300)
    assert night.monitor.state is ChildState.AWAKE
    for _ in range(600):
        night.monitor.lose_motion(night.now)
        night.advance(1)
    assert night.monitor.state is ChildState.AWAKE
    assert night.monitor.signals.motion.active is False
    # Back again and still: the calm counts from here on.
    night.monitor.set_motion(False, night.now)
    night.advance(290)
    assert night.monitor.state is ChildState.AWAKE
    night.advance(20)
    assert night.monitor.state is ChildState.ASLEEP


def test_an_unknown_state_does_not_become_sleep_without_the_movement_source() -> None:
    night = Night()
    night.audio_alive = False
    night.advance(90)
    assert night.monitor.state is ChildState.UNKNOWN
    night.monitor.lose_motion(night.now)
    night.audio_alive = True
    night.advance(2)
    assert night.monitor.state is ChildState.AWAKE


# -- the soothing sound (#125) ---------------------------------------------


def _restless_then_soothed(night: Night) -> None:
    night.advance(600)
    assert night.monitor.state is ChildState.ASLEEP
    night.level_db = -20.0
    night.advance(60)
    assert night.monitor.state is ChildState.RESTLESS
    night.monitor.signals.set_soothing(True, night.now)


def test_the_soothing_sound_is_no_proof_of_sleep() -> None:
    night = Night()
    _restless_then_soothed(night)
    night.advance(1800)
    assert night.monitor.state is ChildState.RESTLESS
    # The sound stops and the child is quiet: calm counts from the end of the mask.
    night.monitor.signals.set_soothing(False, night.now)
    night.level_db = -50.0
    night.advance(SOOTHING_TAIL_S + 115)
    assert night.monitor.state is ChildState.RESTLESS
    night.advance(10)
    assert night.monitor.state is ChildState.ASLEEP


def test_a_soothing_sound_never_reported_as_stopped_holds_the_state_for_an_hour_at_most() -> None:
    night = Night()
    _restless_then_soothed(night)
    night.level_db = -50.0
    night.advance(SOOTHING_MAX_S + 100)
    assert night.monitor.state is ChildState.RESTLESS
    night.advance(30)
    assert night.monitor.state is ChildState.ASLEEP


def test_movement_still_decides_while_the_soothing_sound_plays() -> None:
    night = Night()
    night.monitor.set_motion(False, night.now)
    _restless_then_soothed(night)
    night.advance(130)
    assert night.monitor.state is ChildState.ASLEEP
    night.monitor.set_motion(True, night.now)
    night.advance(30)
    assert night.monitor.state is ChildState.RESTLESS


def test_an_unknown_state_does_not_become_sleep_behind_the_soothing_sound() -> None:
    night = Night()
    night.audio_alive = False
    night.advance(90)
    night.monitor.signals.set_soothing(True, night.now)
    night.audio_alive = True
    night.advance(5)
    assert night.monitor.state is ChildState.AWAKE


# -- leaving the bed (#122) ------------------------------------------------


def _left(night: Night) -> bool:
    return AlertKind.LEFT_BED in night.monitor.alerts.active


def _bed(night: Night, occupied: bool | None, *, delay_s: float = 0.0) -> None:
    night.monitor.set_presence(occupied, night.now, delay_s=delay_s)
    night.advance(2)


@pytest.mark.parametrize("pause", ["armed", "privacy"])
def test_leaving_while_nobody_watches_is_not_reported_later(pause: str) -> None:
    night = Night(profile=AgeProfile.TODDLER)
    settings = night.monitor.settings
    _bed(night, True)
    setattr(settings, pause, pause == "privacy")
    _bed(night, True)
    _bed(night, False)
    setattr(settings, pause, pause == "armed")
    night.advance(60)
    assert not _left(night)
    # The next real one is.
    _bed(night, True)
    _bed(night, False)
    assert _left(night)


def test_switching_off_ends_an_exit_and_switching_on_starts_clean() -> None:
    night = Night(profile=AgeProfile.TODDLER)
    _bed(night, True)
    _bed(night, False)
    assert _left(night)
    night.monitor.settings.armed = False
    night.advance(2)
    night.monitor.settings.armed = True
    night.advance(60)
    assert not _left(night)


@pytest.mark.parametrize(("armed_for", "raised"), [(20.0, False), (40.0, True)])
def test_a_late_reading_may_tell_of_a_time_before_the_monitor_was_on(armed_for: float, raised: bool) -> None:
    night = Night(profile=AgeProfile.TODDLER, armed=False)
    _bed(night, True, delay_s=30.0)
    night.monitor.settings.armed = True
    _bed(night, True, delay_s=30.0)
    night.advance(armed_for - 2)
    _bed(night, False, delay_s=30.0)
    assert _left(night) is raised


def test_an_unknown_bed_neither_answers_nor_hides_an_exit() -> None:
    night = Night(profile=AgeProfile.TODDLER)
    _bed(night, True)
    _bed(night, None)
    _bed(night, False)
    assert _left(night)
    _bed(night, None)
    night.advance(60)
    assert _left(night)
    _bed(night, True)
    assert not _left(night)


def test_an_exit_stays_reported_after_a_restart() -> None:
    night = Night(profile=AgeProfile.TODDLER)
    _bed(night, True)
    _bed(night, False)
    assert _left(night)
    stored = night.monitor.to_dict()
    restarted = Night(profile=AgeProfile.TODDLER)
    restarted.monitor = Monitor(Settings(armed=True), night.now + 60)
    restarted.now = night.now + 60
    restarted.monitor.restore(stored)
    restarted.monitor.watchdog.expect("audio_level", max_age_s=60.0, core=True)
    _bed(restarted, False)
    restarted.advance(120)
    assert _left(restarted)
    _bed(restarted, True)
    assert not _left(restarted)


# -- breathing that cannot be judged (#120) --------------------------------


def _vital(night: Night, seconds: int, *, breathing: bool = False, moving: bool = False) -> None:
    for _ in range(seconds):
        night.monitor.signals.set_vital(
            "video", valid=True, breathing=breathing, moving=moving, rate=40.0 if breathing else None, now=night.now
        )
        night.advance(1)


@pytest.mark.parametrize("moving", [True, False], ids=["only large movement", "no breathing seen since"])
def test_a_source_that_cannot_judge_breathing_becomes_a_problem(moving: bool) -> None:
    night = Night(breathing_alert=True)
    _vital(night, 30, breathing=True)
    _vital(night, 5, moving=True)
    _vital(night, int(UNJUDGED_S) - 10, moving=moving)
    assert night.monitor.problems == []
    _vital(night, 20, moving=moving)
    assert night.monitor.state is ChildState.ASLEEP
    assert night.monitor.serious_problems() == [BREATHING_UNJUDGED]
    assert night.pushes(AlertKind.MONITORING_FAILURE)
    _vital(night, 10, breathing=True)
    assert night.monitor.problems == []


def test_an_unjudged_source_is_no_problem_while_nothing_depends_on_it() -> None:
    night = Night(breathing_alert=False)
    _vital(night, int(UNJUDGED_S) + 60, moving=True)
    assert night.monitor.problems == []


def test_a_second_source_that_sees_breathing_is_enough() -> None:
    night = Night(breathing_alert=True)
    for _ in range(int(UNJUDGED_S) + 60):
        night.monitor.signals.set_vital("video", valid=True, breathing=False, moving=False, rate=None, now=night.now)
        night.monitor.signals.set_vital("radar", valid=True, breathing=True, moving=False, rate=38.0, now=night.now)
        night.advance(1)
    assert night.monitor.problems == []


# -- breathing that can be judged only now and then -------------------------


def _patchy(night: Night, minutes: int, *, readable_s: int) -> None:
    """In each minute, breathing is seen for a while and then only movement."""
    for _ in range(minutes):
        _vital(night, readable_s, breathing=True)
        _vital(night, 60 - readable_s, moving=True)


def test_a_source_that_rarely_sees_breathing_is_shown_but_wakes_nobody() -> None:
    night = Night(breathing_alert=True)
    _patchy(night, 28, readable_s=10)
    assert night.monitor.problems == []
    _patchy(night, 4, readable_s=10)
    assert night.monitor.state is ChildState.ASLEEP
    assert night.monitor.problems == [BREATHING_PATCHY]
    assert night.monitor.serious_problems() == []
    assert not night.pushes(AlertKind.MONITORING_FAILURE)
    _vital(night, 600, breathing=True)
    assert night.monitor.problems == [BREATHING_PATCHY]  # a third of the time is still not much
    _vital(night, 300, breathing=True)
    assert night.monitor.problems == []


def test_ordinary_restless_sleep_is_not_reported() -> None:
    night = Night(breathing_alert=True)
    _patchy(night, 60, readable_s=25)
    assert night.monitor.problems == []


def test_total_blindness_is_the_serious_problem_and_not_both() -> None:
    night = Night(breathing_alert=True)
    _vital(night, 2400, moving=True)
    assert night.monitor.problems == [BREATHING_UNJUDGED]


def test_blind_time_counts_after_the_first_readable_moment() -> None:
    night = Night(breathing_alert=True)
    _vital(night, 3600, moving=True)
    _vital(night, 40, breathing=True)
    assert night.monitor.problems == [BREATHING_PATCHY]


@pytest.mark.parametrize("why", ["somebody is there", "alert off", "privacy"])
def test_the_share_starts_anew_when_somebody_was_there_or_nothing_depends_on_it(why: str) -> None:
    night = Night(breathing_alert=True)
    _patchy(night, 32, readable_s=10)
    assert night.monitor.problems == [BREATHING_PATCHY]
    settings, signals = night.monitor.settings, night.monitor.signals

    def switch(on: bool) -> None:
        if why == "somebody is there":
            signals.door_open.set(on, night.now)
        elif why == "alert off":
            settings.breathing_alert = not on
        else:
            settings.privacy = on

    switch(True)
    night.advance(10)
    assert BREATHING_PATCHY not in night.monitor.problems
    switch(False)
    _patchy(night, 20, readable_s=10)
    assert BREATHING_PATCHY not in night.monitor.problems


def test_time_awake_and_a_silent_source_do_not_count() -> None:
    night = Night(breathing_alert=True)
    _patchy(night, 20, readable_s=10)
    night.monitor.signals.motion.set(True, night.now)  # wide awake: movement is all there is to see
    _patchy(night, 40, readable_s=10)
    assert night.monitor.state is ChildState.AWAKE
    assert night.monitor.problems == []
    assert night.monitor.coverage.poor is False

    silent = Night(breathing_alert=True)
    _patchy(silent, 5, readable_s=40)
    silent.advance(3600)  # the lost source is a problem of its own, see the watchdog
    assert silent.monitor.coverage.poor is False
