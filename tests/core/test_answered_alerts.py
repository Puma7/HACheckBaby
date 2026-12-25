"""What somebody has answered, snoozed or confirmed stays that way while the cause flaps or changes level."""

from __future__ import annotations

from typing import Any

import pytest

from custom_components.checkbaby.ai_schema import Assessment, parse_assessment
from custom_components.checkbaby.alerts import AlertManager
from custom_components.checkbaby.climate import climate_level
from custom_components.checkbaby.monitor import Monitor
from custom_components.checkbaby.profiles import AgeProfile
from custom_components.checkbaby.report import night_report
from custom_components.checkbaby.settings import Settings
from custom_components.checkbaby.signals import AMBIENT_AFTER_S
from custom_components.checkbaby.sleep_log import SleepLog
from custom_components.checkbaby.types import AlertKind, AlertLevel, Audience, ChildState, Stage
from custom_components.checkbaby.vox import VoxAction

from .helpers import AUDIO, T0, Night
from .test_parts import GOOD

INFO, WARNING, CRITICAL = AlertLevel.INFO, AlertLevel.WARNING, AlertLevel.CRITICAL


def sent(manager: AlertManager) -> list[tuple[Stage, Audience]]:
    return [(note.stage, note.audience) for note in manager.drain()]


def run(manager: AlertManager, start: float, end: float) -> list[tuple[float, Stage, Audience]]:
    """Tick once a second; return what was sent, with the second it was sent in."""
    out = []
    for second in range(int(start), int(end) + 1):
        manager.tick(T0 + second)
        out += [(second, note.stage, note.audience) for note in manager.drain()]
    return out


# -- a pause is an answer, and the warning starts over after it (#184) --------


@pytest.mark.parametrize("paused_at", [10, 190])
def test_after_a_pause_the_parent_on_duty_is_asked_first_again(paused_at: int) -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.LEFT_BED, WARNING, {}, T0)
    run(manager, 0, paused_at)
    manager.snooze(T0 + paused_at + 300, T0 + paused_at)
    manager.drain()
    back = paused_at + 300
    assert run(manager, paused_at, back + 200) == [
        (back, Stage.FIRST, Audience.ON_DUTY), (back + 60, Stage.LOCAL, Audience.ALL),
        (back + 180, Stage.ESCALATE, Audience.ALL),
    ]


def test_a_warning_raised_during_a_pause_gets_its_full_time_afterwards() -> None:
    manager = AlertManager()
    manager.snooze(T0 + 300, T0)
    manager.raise_alert(AlertKind.PET_IN_BED, WARNING, {}, T0 + 1)
    assert run(manager, 1, 485) == [
        (300, Stage.FIRST, Audience.ON_DUTY), (360, Stage.LOCAL, Audience.ALL), (480, Stage.ESCALATE, Audience.ALL),
    ]


# -- the local alarm waits anew after an answer (#185) ------------------------


def test_answered_local_alarm_does_not_start_at_once_when_it_gets_worse() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.AIRWAY_RISK, WARNING, {}, T0)
    run(manager, 0, 60)
    assert manager.local_wanted()
    manager.acknowledge(T0 + 65)
    manager.raise_alert(AlertKind.AIRWAY_RISK, CRITICAL, {}, T0 + 70)
    assert not manager.local_wanted()
    manager.drain()
    assert (130, Stage.LOCAL, Audience.ALL) in run(manager, 71, 130)


def test_causes_nobody_answered_take_their_local_alarm_with_them() -> None:
    manager = AlertManager()
    kind = AlertKind.MONITORING_FAILURE
    manager.raise_alert(kind, WARNING, {"problems": ["radar"]}, T0)
    manager.acknowledge(T0 + 1)
    both: dict[str, Any] = {"problems": ["frigate", "radar"]}
    assert manager.track_causes(kind, WARNING, both, both["problems"], frozenset({"frigate"}), False, T0 + 2)
    manager.raise_alert(kind, CRITICAL, both, T0 + 3)
    run(manager, 3, 70)
    assert manager.local_wanted()
    assert manager.track_causes(kind, WARNING, {"problems": ["radar"]}, ["radar"], frozenset(), True, T0 + 71)
    alert = manager.active[kind]
    assert alert.acked and not alert.local_fired and not alert.escalated


# -- a hint in between is no new incident (#220) ------------------------------


def test_a_warning_that_was_only_a_hint_for_a_moment_waits_for_the_cooldown() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CLIMATE, WARNING, {}, T0)
    manager.acknowledge(T0 + 1)
    manager.raise_alert(AlertKind.CLIMATE, INFO, {}, T0 + 10)
    manager.drain()
    manager.raise_alert(AlertKind.CLIMATE, WARNING, {}, T0 + 20)
    assert run(manager, 20, 140) == [(130, Stage.FIRST, Audience.ON_DUTY)]


def test_critical_after_a_hint_is_told_at_once() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.MONITORING_FAILURE, WARNING, {}, T0)
    manager.raise_alert(AlertKind.MONITORING_FAILURE, INFO, {}, T0 + 10)
    manager.drain()
    manager.raise_alert(AlertKind.MONITORING_FAILURE, CRITICAL, {}, T0 + 11)
    assert sent(manager) == [(Stage.UPGRADE, Audience.ALL)]


def test_a_first_hint_does_not_delay_the_warning() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CLIMATE, INFO, {}, T0)
    manager.raise_alert(AlertKind.CLIMATE, WARNING, {}, T0 + 1)
    assert sent(manager) == [(Stage.UPGRADE, Audience.ON_DUTY)]


def test_pause_of_one_alert_outlives_a_hint() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CLIMATE, WARNING, {}, T0)
    manager.snooze(T0 + 300, T0 + 1, only=AlertKind.CLIMATE)
    manager.raise_alert(AlertKind.CLIMATE, INFO, {}, T0 + 10)
    manager.drain()
    manager.raise_alert(AlertKind.CLIMATE, WARNING, {}, T0 + 150)
    assert run(manager, 150, 310) == [(300, Stage.FIRST, Audience.ON_DUTY)]


def test_room_warning_has_a_hysteresis() -> None:
    assert climate_level(25.0, 16.0, 22.0) is INFO
    assert climate_level(25.1, 16.0, 22.0) is WARNING
    assert climate_level(24.6, 16.0, 22.0, warned=True) is WARNING
    assert climate_level(24.5, 16.0, 22.0, warned=True) is INFO
    assert climate_level(13.4, 16.0, 22.0, warned=True) is WARNING
    assert climate_level(22.0, 16.0, 22.0, warned=True) is AlertLevel.NONE


def test_a_thermometer_that_toggles_at_the_limit_warns_once() -> None:
    night = Night(temp_min=16.0, temp_max=22.0)
    night.monitor.signals.temperature = 25.1
    night.advance(700)
    night.monitor.acknowledge(night.now)
    for turn in range(20):
        night.monitor.signals.temperature = 25.0 if turn % 2 else 25.1
        night.advance(120)
    assert len(night.pushes(AlertKind.CLIMATE)) == 1


def test_a_flapping_source_is_no_louder_beside_a_minor_problem() -> None:
    def flapping(minor: bool) -> int:
        night = Night()
        night.monitor.watchdog.expect("camera", minor=True)
        night.monitor.watchdog.set_healthy("camera", not minor, night.now)
        for _ in range(30):
            night.monitor.watchdog.set_healthy("vital_sensor", True, night.now)
            night.monitor.watchdog.expect("frigate")
            night.monitor.watchdog.set_healthy("frigate", False, night.now)
            night.advance(10)
            if night.monitor.alerts.needs_attention():
                night.monitor.acknowledge(night.now)
            night.monitor.watchdog.set_healthy("frigate", True, night.now)
            night.advance(50)
        return len(night.pushes(AlertKind.MONITORING_FAILURE))

    assert flapping(minor=True) <= flapping(minor=False)


# -- a confirmed danger stays confirmed (#169) --------------------------------


def look(at: float, **fields: object) -> Assessment:
    answer = parse_assessment({**GOOD, "hazards": "", "confidence": 0.9, **fields}, at)
    assert answer is not None
    return answer


@pytest.mark.parametrize(
    ("kind", "danger"),
    [(AlertKind.AIRWAY_RISK, {"airway_risk": "likely"}), (AlertKind.PRONE_POSITION, {"position": "prone"})],
)
def test_routine_checks_do_not_restart_an_answered_critical_alert(kind: AlertKind, danger: dict[str, object]) -> None:
    night = Night(ai_enabled=True, ai_interval_min=10.0)
    monitor = night.monitor
    monitor.apply_assessment(look(night.now, **danger), night.now, night.profile, "routine")
    night.advance(16)
    assert monitor.take_ai_request(night.now) == "recheck"
    monitor.apply_assessment(look(night.now, **danger), night.now, night.profile, "recheck")
    alert = monitor.alerts.active[kind]
    assert alert.level is CRITICAL
    monitor.acknowledge(night.now)
    night.advance(1)
    before = len(night.pushes(kind))
    reasons = []
    for _ in range(3000):
        night.advance(1)
        if reason := monitor.take_ai_request(night.now):
            reasons.append(reason)
            monitor.apply_assessment(look(night.now, **danger), night.now, night.profile, reason)
        assert alert.level is CRITICAL and alert.acked
    # Neither another alarm nor another look out of the priority reserve.
    assert len(night.pushes(kind)) == before and set(reasons) == {"routine"}
    monitor.apply_assessment(look(night.now, face_visible=True), night.now, night.profile, "routine")
    assert kind not in monitor.alerts.active


# -- crying that nobody can hear any more (#170, #171, #172) ------------------


def lose_sound(night: Night) -> None:
    night.audio_alive = False
    night.monitor.signals.crying.lose(night.now)
    night.monitor.watchdog.set_healthy(AUDIO, False, night.now)


def sound_back(night: Night) -> None:
    night.audio_alive = True
    night.monitor.watchdog.set_healthy(AUDIO, True, night.now)


def test_a_restart_too_short_to_notice_does_not_end_unanswered_crying() -> None:
    """Frigate is back before the monitor has looked: the state goes on as "crying" without a report."""
    night = Night()
    night.level_db = -18.0
    night.cry()
    night.advance(240)
    night.monitor.signals.crying.lose(night.now)
    night.advance(300)
    assert night.monitor.alerts.active[AlertKind.CRYING].level is CRITICAL
    night.level_db = -50.0
    night.advance(65)
    assert AlertKind.CRYING not in night.monitor.alerts.active


@pytest.mark.parametrize("restart", [False, True])
def test_lost_crying_is_not_learned_as_the_sound_of_the_room(restart: bool) -> None:
    night = Night()
    night.level_db = -18.0
    night.cry()
    night.advance(240)
    floor = night.monitor.signals.baseline_db
    assert floor is not None and floor < -40
    if restart:
        stored = night.monitor.to_dict()
        night.monitor = Monitor(night.monitor.settings, night.now)
        night.monitor.watchdog.expect(AUDIO, max_age_s=60.0, core=True)
        night.monitor.restore(stored)
    else:
        night.monitor.signals.crying.lose(night.now)
    night.advance(AMBIENT_AFTER_S + 1200)
    assert night.monitor.signals.baseline_db == pytest.approx(floor, abs=0.5)
    assert AlertKind.CRYING in night.monitor.alerts.active
    # Once somebody has answered, the noise that stays is the room again.
    night.monitor.acknowledge(night.now)
    night.advance(AMBIENT_AFTER_S + 1800)
    assert night.monitor.signals.baseline_db is not None and night.monitor.signals.baseline_db > -25


def test_a_minor_source_that_waits_does_not_hide_the_child() -> None:
    night = Night()
    night.monitor.watchdog.set_healthy("vital_sensor", True, night.now, pending=True)
    night.advance(10)
    assert night.monitor.state is ChildState.ASLEEP
    assert night.monitor.watchdog.waiting(night.now) == ["vital_sensor"]


def test_a_source_lost_during_the_last_minute_of_quiet_does_not_confirm_it() -> None:
    night = Night()
    night.cry()
    night.advance(240)
    night.cry(False)
    night.advance(10)
    assert night.monitor.state is ChildState.CRYING
    lose_sound(night)
    night.advance(30)
    assert night.monitor.state is ChildState.UNKNOWN
    assert night.monitor.alerts.active[AlertKind.CRYING].level is CRITICAL
    sound_back(night)
    night.advance(50)
    assert AlertKind.CRYING in night.monitor.alerts.active
    night.advance(15)
    assert AlertKind.CRYING not in night.monitor.alerts.active


# -- another bed is another incident (#173) -----------------------------------


def test_what_was_seen_for_one_bed_does_not_cover_the_next() -> None:
    night = Night()
    dog = night.monitor.watchdog
    dog.expect("frigate")
    dog.set_healthy("frigate", False, night.now)
    night.monitor.signals.internet = False
    night.monitor.signals.smoke.set(True, night.now)
    night.advance(10)
    night.monitor.acknowledge(night.now)
    night.monitor.change_place(night.now)
    assert set(night.monitor.alerts.active) == {AlertKind.SMOKE, AlertKind.INTERNET_DOWN}
    dog.set_healthy("frigate", False, night.now)
    before = len(night.pushes(AlertKind.MONITORING_FAILURE))
    night.advance(2)
    assert len(night.pushes(AlertKind.MONITORING_FAILURE)) == before + 1


# -- small ones (#210, #225) ---------------------------------------------------


def test_the_audio_relay_follows_a_scream() -> None:
    night = Night(vox_enabled=True)
    night.monitor.signals.scream.set(True, night.now)
    night.advance(30)
    assert night.monitor.take_vox_action() is VoxAction.START
    night.advance(300)
    assert night.monitor.take_vox_action() is None
    night.monitor.signals.scream.set(False, night.now)
    night.advance(120)
    assert night.monitor.take_vox_action() is VoxAction.STOP


@pytest.mark.parametrize("off", [{"armed": False}, {"privacy": True}])
def test_lost_crying_ends_with_the_monitoring(off: dict[str, bool]) -> None:
    night = Night()
    night.cry()
    night.advance(60)
    lose_sound(night)
    night.advance(2)
    for key, value in off.items():
        setattr(night.monitor.settings, key, value)
    sound_back(night)
    night.level_db = -18.0
    night.advance(60)
    night.monitor.settings.armed, night.monitor.settings.privacy = True, False
    night.advance(60)
    assert AlertKind.CRYING not in night.monitor.alerts.active


def test_the_most_pressing_look_comes_first_and_none_is_lost() -> None:
    night = Night(ai_enabled=True)
    monitor = night.monitor
    monitor.apply_assessment(look(night.now, airway_risk="likely"), night.now, night.profile, "routine")
    night.advance(16)
    assert monitor.peek_ai_request() == "recheck"
    monitor.force_state(ChildState.AWAKE, night.now)
    assert monitor.peek_ai_request() == "recheck"
    # The reserve is used up: the change of state is still worth a look.
    monitor.discard_ai_request(night.now)
    assert monitor.peek_ai_request() == "state_change"
    monitor.discard_ai_request(night.now)
    assert monitor.peek_ai_request() is None
    monitor.discard_ai_request(night.now)
    monitor.force_state(ChildState.CRYING, night.now)
    monitor.settings.ai_enabled = False
    night.advance(1)
    assert monitor.take_ai_request(night.now) is None


# -- time awake is no sleep (#221) ---------------------------------------------


def broken_night() -> SleepLog:
    log = SleepLog()
    state = ChildState
    for minute, before, after in (
        (0, state.AWAKE, state.ASLEEP), (60, state.ASLEEP, state.CRYING), (79, state.CRYING, state.ASLEEP),
        (139, state.ASLEEP, state.AWAKE), (149, state.AWAKE, state.ASLEEP), (239, state.ASLEEP, state.AWAKE),
    ):
        log.on_state(before, after, T0 + minute * 60, mode="night", place="crib")
    return log


def test_a_short_wake_up_continues_the_phase_but_is_not_sleep() -> None:
    log = broken_night()
    stored = SleepLog()
    stored.restore(log.to_dict())
    for source in (log, stored):
        report = night_report(source, T0, T0 + 240 * 60)
        assert report["slept_seconds"] == 210 * 60 and report["cried_seconds"] == 19 * 60
        assert report["sleep_phases"] == 1 and report["longest_stretch_seconds"] == 90 * 60
        assert source.last_session_seconds() == 210 * 60
    # The window begins within the crying, and ends within the second sleep.
    assert log.slept_between(T0 + 70 * 60, T0 + 100 * 60) == 21 * 60


def test_sleep_from_an_older_version_and_broken_gaps() -> None:
    log = SleepLog()
    log.restore({"sessions": [
        {"start": 0.0, "end": 100.0}, {"start": 200.0, "end": 300.0, "gaps": [[1.0]]},
        {"start": 400.0, "end": 500.0, "gaps": [[450.0, 460.0]]},
    ]})
    assert [session.start for session in log.sessions] == [0.0, 400.0]
    assert log.slept_between(0.0, 1000.0) == 190.0
    # A session cut short by an interruption does not count what came after it.
    log.sessions[-1].end = 440.0
    assert log.slept_between(400.0, 1000.0) == 40.0


def test_profile_is_what_makes_prone_critical() -> None:
    monitor = Monitor(Settings(armed=True), T0)
    for at in (T0, T0 + 16):
        monitor.apply_assessment(look(at, position="prone"), at, AgeProfile.INFANT, "routine")
    assert monitor.alerts.active[AlertKind.PRONE_POSITION].level is WARNING
