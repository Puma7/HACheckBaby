"""An incident does not end, restart or fall silent because a source or Home Assistant went away."""

from __future__ import annotations

from typing import Any

import pytest

from custom_components.checkbaby.alerts import Alert
from custom_components.checkbaby.monitor import Monitor
from custom_components.checkbaby.rules import Durations
from custom_components.checkbaby.types import AlertKind, AlertLevel, ChildState, Stage

from .helpers import AUDIO, Night

CRYING = AlertKind.CRYING
FAILURE = AlertKind.MONITORING_FAILURE
PUSHES = (Stage.FIRST, Stage.UPGRADE, Stage.REPEAT, Stage.ESCALATE)


def alert(night: Night, kind: AlertKind) -> Alert:
    return night.monitor.alerts.active[kind]


def lose_sound(night: Night) -> None:
    """Broker or Frigate gone: the coordinator drops the live crying and marks the source down."""
    night.audio_alive = False
    night.monitor.signals.crying.lose(night.now)
    night.monitor.signals.scream.lose(night.now)
    night.monitor.watchdog.set_healthy(AUDIO, False, night.now)


def sound_back(night: Night) -> None:
    night.monitor.watchdog.set_healthy(AUDIO, True, night.now)
    night.audio_alive = True


def crying_night(seconds: float = 240) -> Night:
    night = Night()
    night.cry()
    night.advance(seconds)
    return night


# -- crying outlives its source (#116) ---------------------------------------


def test_short_outage_keeps_the_unanswered_crying_alert_while_the_room_is_loud() -> None:
    night = crying_night()
    assert alert(night, CRYING).level is AlertLevel.CRITICAL and night.monitor.alerts.local_wanted()
    before = len(night.sent)
    lose_sound(night)
    night.advance(4)
    # The breathing-movement hint is not vetoed by an ON nobody confirms (#96).
    assert not night.monitor.signals.crying.active
    sound_back(night)
    night.level_db = -18.0
    night.advance(120)
    assert alert(night, CRYING).level is AlertLevel.CRITICAL
    assert night.monitor.alerts.local_wanted()
    assert night.monitor.state is ChildState.AWAKE
    assert Stage.CLEARED not in [note.stage for note in night.sent[before:] if note.kind is CRYING]
    # The text keeps saying how long it had been, not "0 s".
    assert alert(night, CRYING).detail["seconds"] >= 230


def test_confirmed_quiet_after_an_outage_ends_the_crying_alert() -> None:
    night = crying_night()
    lose_sound(night)
    night.advance(30)
    sound_back(night)
    night.advance(58)
    assert CRYING in night.monitor.alerts.active
    night.advance(5)
    assert CRYING not in night.monitor.alerts.active
    # A new bout is a new incident, not a leftover of the old one.
    night.cry()
    night.advance(60)
    night.cry(False)
    night.advance(62)
    assert CRYING not in night.monitor.alerts.active


def test_warning_still_becomes_critical_during_the_outage() -> None:
    night = crying_night(60)
    assert alert(night, CRYING).level is AlertLevel.WARNING
    lose_sound(night)
    night.advance(200)
    assert alert(night, CRYING).level is AlertLevel.CRITICAL


def test_reported_off_after_the_outage_counts_calm_from_the_report() -> None:
    night = crying_night()
    lose_sound(night)
    night.advance(300)
    sound_back(night)
    # A detector that says "off" outweighs a loud room.
    night.level_db = -18.0
    night.cry(False)
    night.advance(55)
    assert CRYING in night.monitor.alerts.active
    night.advance(10)
    assert CRYING not in night.monitor.alerts.active


def test_crying_reported_again_continues_the_same_incident() -> None:
    night = crying_night()
    raised = alert(night, CRYING).raised_at
    lose_sound(night)
    night.advance(4)
    sound_back(night)
    night.cry()
    night.advance(30)
    assert alert(night, CRYING).raised_at == raised
    assert alert(night, CRYING).level is AlertLevel.CRITICAL
    assert night.monitor.state is ChildState.CRYING
    night.cry(False)
    night.advance(62)
    assert CRYING not in night.monitor.alerts.active


@pytest.mark.parametrize("answer", ["seen", "caregiver"])
def test_an_answer_ends_the_held_crying_alert(answer: str) -> None:
    night = crying_night()
    lose_sound(night)
    night.advance(4)
    if answer == "seen":
        night.monitor.acknowledge(night.now)
        night.advance(2)
    else:
        sound_back(night)
        night.advance(2)
        night.monitor.signals.person.set(True, night.now)
        night.advance(2)
    assert CRYING not in night.monitor.alerts.active
    assert not night.monitor.signals.distress_lost()


def test_soothing_sound_is_no_proof_of_quiet_after_an_outage() -> None:
    night = crying_night()
    lose_sound(night)
    night.advance(4)
    sound_back(night)
    night.monitor.signals.set_soothing(True, night.now)
    night.advance(120)
    assert CRYING in night.monitor.alerts.active


@pytest.mark.parametrize("loud", [True, False])
def test_source_lost_before_the_alert_was_due(loud: bool) -> None:
    night = Night()
    night.level_db = -18.0
    night.cry()
    night.advance(8)
    lose_sound(night)
    night.advance(4)
    assert CRYING not in night.monitor.alerts.active
    sound_back(night)
    if loud:
        night.advance(10)
        assert alert(night, CRYING).detail["seconds"] >= 15
    else:
        night.level_db = -50.0
        night.advance(70)
        assert CRYING not in night.monitor.alerts.active
        assert not night.monitor.signals.distress_lost()


@pytest.mark.parametrize("detector", ["crying", "scream"])
def test_a_reported_end_settles_crying_that_was_not_due_yet(detector: str) -> None:
    night = Night()
    night.level_db = -18.0
    flag = getattr(night.monitor.signals, detector)
    flag.set(True, night.now)
    night.advance(8)
    lose_sound(night)
    night.advance(4)
    sound_back(night)
    flag.set(False, night.now)
    night.advance(120)
    assert not night.pushes(CRYING)


# -- a further failure after an acknowledgement (#117) -------------------------


def failing_night(*names: str) -> Night:
    night = Night()
    for name in ("radar", "frigate", "mqtt", "camera"):
        night.monitor.watchdog.expect(name, minor=name == "camera")
        night.monitor.watchdog.set_healthy(name, name not in names, night.now)
    return night


def health(night: Night, name: str, ok: bool) -> None:
    night.monitor.watchdog.set_healthy(name, ok, night.now)


def acked_critical() -> Night:
    night = failing_night("radar")
    night.advance(305)
    assert alert(night, FAILURE).level is AlertLevel.CRITICAL
    night.monitor.acknowledge(night.now)
    night.advance(2)
    night.sent.clear()
    return night


def test_further_failure_notifies_again_and_becomes_critical_on_its_own() -> None:
    night = acked_critical()
    health(night, "frigate", False)
    night.advance(2)
    current = alert(night, FAILURE)
    assert (current.level, current.acked) == (AlertLevel.WARNING, False)
    assert night.pushes(FAILURE)[0].detail["problems"] == ["frigate", "radar"]
    assert night.monitor.alerts.needs_attention()
    night.advance(300)
    assert alert(night, FAILURE).level is AlertLevel.CRITICAL
    night.advance(62)
    assert night.monitor.alerts.local_wanted()


def test_failure_that_goes_away_leaves_the_rest_acknowledged_and_may_flap() -> None:
    night = acked_critical()
    health(night, "frigate", False)
    night.advance(4)
    health(night, "frigate", True)
    night.advance(2)
    current = alert(night, FAILURE)
    assert (current.level, current.acked) == (AlertLevel.CRITICAL, True)
    assert night.stages(FAILURE) == [Stage.UPGRADE, Stage.ACKNOWLEDGED]
    # Back within the cooldown: quiet at first, but not forever.
    health(night, "frigate", False)
    night.advance(60)
    assert len(night.pushes(FAILURE)) == 1
    night.advance(62)
    assert len(night.pushes(FAILURE)) == 2


def test_acknowledged_failure_flaps_quietly_but_is_new_after_a_long_recovery() -> None:
    night = acked_critical()
    health(night, "frigate", False)
    night.advance(4)
    night.monitor.acknowledge(night.now)
    night.sent.clear()
    for ok in (True, False, True):
        health(night, "frigate", ok)
        night.advance(60)
    assert not night.pushes(FAILURE)
    assert (alert(night, FAILURE).level, alert(night, FAILURE).acked) == (AlertLevel.CRITICAL, True)
    night.advance(120)
    health(night, "frigate", False)
    night.advance(2)
    assert len(night.pushes(FAILURE)) == 1


def test_a_failure_that_is_new_again_is_told_once_what_hid_it_is_over() -> None:
    night = acked_critical()
    health(night, "frigate", False)
    night.advance(302)
    night.monitor.acknowledge(night.now)
    health(night, "frigate", True)
    night.advance(130)
    health(night, "mqtt", False)
    night.advance(4)
    night.monitor.acknowledge(night.now)
    night.advance(2)
    night.sent.clear()
    # Without the broker Frigate cannot be seen either: nothing new for now.
    health(night, "frigate", False)
    night.advance(60)
    health(night, "mqtt", True)
    night.advance(100)
    assert not night.pushes(FAILURE)
    night.advance(30)
    assert len(night.pushes(FAILURE)) == 1
    assert alert(night, FAILURE).level is AlertLevel.WARNING


def test_further_failure_acknowledged_as_a_warning_speaks_up_when_critical() -> None:
    night = acked_critical()
    health(night, "frigate", False)
    night.advance(4)
    night.monitor.acknowledge(night.now)
    night.sent.clear()
    night.advance(290)
    assert not night.pushes(FAILURE)
    night.advance(10)
    assert alert(night, FAILURE).level is AlertLevel.CRITICAL and not alert(night, FAILURE).acked
    assert night.pushes(FAILURE)


def test_known_warning_that_became_critical_and_ended_leaves_the_rest_acknowledged() -> None:
    night = acked_critical()
    health(night, "frigate", False)
    night.advance(4)
    night.monitor.acknowledge(night.now)
    night.advance(400)
    assert alert(night, FAILURE).level is AlertLevel.CRITICAL and night.monitor.alerts.local_wanted()
    health(night, "frigate", True)
    night.advance(2)
    assert alert(night, FAILURE).acked and not night.monitor.alerts.local_wanted()
    night.sent.clear()
    night.advance(300)
    assert not night.pushes(FAILURE)


def test_minor_problem_and_known_consequence_do_not_reopen() -> None:
    night = failing_night("frigate")
    night.advance(302)
    night.monitor.acknowledge(night.now)
    night.audio_alive = False
    health(night, "camera", False)
    night.sent.clear()
    night.advance(200)
    assert AUDIO in night.monitor.problems and "camera" in night.monitor.problems
    assert not night.pushes(FAILURE)
    # Frigate is back, the sound is not: after a while that is news.
    health(night, "frigate", True)
    night.advance(100)
    assert not night.pushes(FAILURE)
    night.advance(30)
    assert len(night.pushes(FAILURE)) == 1


def test_acknowledged_warning_still_rises_to_critical() -> None:
    night = failing_night("radar")
    night.advance(10)
    night.monitor.acknowledge(night.now)
    health(night, "frigate", False)
    night.advance(2)
    assert not alert(night, FAILURE).acked
    night.advance(300)
    assert alert(night, FAILURE).level is AlertLevel.CRITICAL
    # What was acknowledged was a warning; losing the second cause does not settle a critical one.
    health(night, "frigate", True)
    night.advance(2)
    assert not alert(night, FAILURE).acked


def test_only_minor_problems_left_forgets_what_was_acknowledged() -> None:
    night = acked_critical()
    health(night, "camera", False)
    health(night, "radar", True)
    night.advance(2)
    assert alert(night, FAILURE).level is AlertLevel.INFO
    assert not alert(night, FAILURE).covered


# -- restarts (#126) -----------------------------------------------------------


def restart(night: Night, off_s: float, *names: str) -> Night:
    """A new monitor from the stored state; its sources have not reported yet."""
    stored = night.monitor.to_dict()
    night.now += off_s
    monitor = Monitor(night.monitor.settings, night.now)
    monitor.restore(stored)
    for name in names:
        monitor.watchdog.expect(name)
    monitor.watchdog.expect(AUDIO, max_age_s=60.0, core=True)
    night.monitor = monitor
    night.sent.clear()
    return night


@pytest.mark.parametrize("off_s", [2.0, 3600.0])
def test_acknowledged_critical_failure_survives_a_restart(off_s: float) -> None:
    night = restart(acked_critical(), off_s, "radar")
    # The source has not reported yet: neither over nor worse.
    night.advance(20)
    assert (alert(night, FAILURE).level, alert(night, FAILURE).acked) == (AlertLevel.CRITICAL, True)
    health(night, "radar", False)
    night.advance(400)
    assert (alert(night, FAILURE).level, alert(night, FAILURE).acked) == (AlertLevel.CRITICAL, True)
    assert not night.pushes(FAILURE)


def test_unanswered_failure_keeps_its_age_but_not_the_time_nobody_watched() -> None:
    night = failing_night("radar")
    night.advance(240)
    restart(night, 3600, "radar")
    health(night, "radar", False)
    night.advance(50)
    assert alert(night, FAILURE).level is AlertLevel.WARNING
    night.advance(20)
    assert alert(night, FAILURE).level is AlertLevel.CRITICAL


def test_failure_that_ended_during_the_restart_is_cleared() -> None:
    night = restart(acked_critical(), 10, "radar")
    night.advance(20)
    health(night, "radar", True)
    night.advance(2)
    assert FAILURE not in night.monitor.alerts.active


def test_restored_failure_of_a_source_that_is_no_longer_configured_ends() -> None:
    night = restart(acked_critical(), 10)
    night.advance(20)
    assert FAILURE not in night.monitor.alerts.active


def test_unanswered_crying_outlives_a_restart_until_the_room_is_quiet() -> None:
    night = crying_night()
    restart(night, 20)
    night.level_db = -18.0
    night.advance(120)
    assert CRYING in night.monitor.alerts.active
    night.level_db = -50.0
    night.advance(62)
    assert CRYING not in night.monitor.alerts.active


@pytest.mark.parametrize("raw", [None, [], {"failure": "x"}, {"failure": float("nan")}])
def test_malformed_durations_are_ignored(raw: Any) -> None:
    durations = Durations()
    durations.restore(raw, 0.0, 100.0)
    assert durations.to_dict() == {}


def test_stored_time_from_the_future_is_capped() -> None:
    durations = Durations()
    durations.restore({"failure": 500.0}, 0.0, 100.0)
    assert durations.held("failure", True, 100.0) == 0.0
