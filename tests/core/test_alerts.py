"""Alert lifecycle rules."""

from __future__ import annotations

from custom_components.checkbaby.alerts import AlertManager
from custom_components.checkbaby.types import AlertKind, AlertLevel, Audience, Stage

T0 = 1000.0


def _stages(manager: AlertManager) -> list[Stage]:
    return [note.stage for note in manager.drain()]


def test_warning_goes_to_on_duty_then_escalates_to_all() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0)
    first = manager.drain()
    assert [(note.stage, note.audience) for note in first] == [(Stage.FIRST, Audience.ON_DUTY)]

    manager.tick(T0 + 179)
    assert Stage.ESCALATE not in _stages(manager)
    manager.tick(T0 + 180)
    escalated = [note for note in manager.drain() if note.stage is Stage.ESCALATE]
    assert [note.audience for note in escalated] == [Audience.ALL]
    manager.tick(T0 + 400)
    assert Stage.ESCALATE not in _stages(manager)  # only once


def test_critical_goes_to_all_and_repeats_until_acknowledged() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.SMOKE, AlertLevel.CRITICAL, {}, T0)
    assert [(n.stage, n.audience) for n in manager.drain()] == [(Stage.FIRST, Audience.ALL)]

    manager.tick(T0 + 29)
    assert _stages(manager) == []
    manager.tick(T0 + 30)
    assert _stages(manager) == [Stage.REPEAT]
    manager.tick(T0 + 60)
    assert _stages(manager) == [Stage.REPEAT, Stage.LOCAL]

    assert manager.acknowledge(T0 + 61) == 1
    assert _stages(manager) == [Stage.ACKNOWLEDGED]
    manager.tick(T0 + 500)
    assert _stages(manager) == []
    # Acknowledged is not cleared: the cause is still there.
    assert manager.level is AlertLevel.CRITICAL
    assert not manager.needs_attention()


def test_snooze_holds_warnings_but_never_critical() -> None:
    manager = AlertManager()
    manager.snooze(T0 + 300, T0)

    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0 + 1)
    assert _stages(manager) == []
    manager.raise_alert(AlertKind.SMOKE, AlertLevel.CRITICAL, {}, T0 + 2)
    assert _stages(manager) == [Stage.FIRST]

    manager.tick(T0 + 299)
    assert Stage.FIRST not in _stages(manager)
    manager.tick(T0 + 300)
    assert [n.kind for n in manager.drain() if n.stage is Stage.FIRST] == [AlertKind.CRYING]


def test_warning_that_becomes_critical_breaks_through_snooze() -> None:
    manager = AlertManager()
    manager.snooze(T0 + 300, T0)
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0 + 1)
    manager.drain()

    manager.raise_alert(AlertKind.CRYING, AlertLevel.CRITICAL, {}, T0 + 10)

    assert [(n.stage, n.audience) for n in manager.drain()] == [(Stage.UPGRADE, Audience.ALL)]


def test_snoozing_an_active_warning_silences_it_and_brings_it_back() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0)
    manager.drain()

    manager.snooze(T0 + 300, T0 + 5)
    assert _stages(manager) == [Stage.ACKNOWLEDGED]
    manager.tick(T0 + 200)
    assert _stages(manager) == []
    manager.tick(T0 + 301)
    assert Stage.FIRST in _stages(manager)


def test_acknowledging_twice_or_only_hints_counts_nothing() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.HAZARD, AlertLevel.INFO, {}, T0)
    assert manager.acknowledge(T0 + 1) == 0
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0 + 2)
    assert manager.acknowledge(T0 + 3) == 1
    assert manager.acknowledge(T0 + 4) == 0


def test_snooze_leaves_acknowledged_and_critical_alerts_alone() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0)
    manager.acknowledge(T0 + 1)
    manager.raise_alert(AlertKind.SMOKE, AlertLevel.CRITICAL, {}, T0 + 2)
    manager.drain()

    manager.snooze(T0 + 300, T0 + 3)

    assert manager.drain() == []
    manager.tick(T0 + 32)
    assert _stages(manager) == [Stage.REPEAT]


def test_cooldown_stops_a_flapping_warning_from_pushing_again() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0)
    manager.clear(AlertKind.CRYING, T0 + 10)
    manager.drain()

    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0 + 60)
    assert _stages(manager) == []
    assert manager.level is AlertLevel.WARNING

    manager.clear(AlertKind.CRYING, T0 + 70)
    manager.drain()
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0 + 70 + 121)
    assert _stages(manager) == [Stage.FIRST]


def test_a_hint_that_ends_does_not_swallow_the_next_warning() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.MONITORING_FAILURE, AlertLevel.INFO, {}, T0)
    manager.clear(AlertKind.MONITORING_FAILURE, T0 + 10)

    manager.raise_alert(AlertKind.MONITORING_FAILURE, AlertLevel.WARNING, {}, T0 + 30)

    assert _stages(manager) == [Stage.FIRST]


def test_a_snoozed_warning_that_ends_does_not_start_the_cooldown() -> None:
    manager = AlertManager()
    manager.snooze(T0 + 300, T0)
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0 + 1)  # never reached a phone
    manager.clear(AlertKind.CRYING, T0 + 20)
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0 + 310)
    assert _stages(manager) == [Stage.FIRST]


def test_cooldown_never_applies_to_critical() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.NO_BREATHING, AlertLevel.CRITICAL, {}, T0)
    manager.clear(AlertKind.NO_BREATHING, T0 + 5)
    manager.drain()

    manager.raise_alert(AlertKind.NO_BREATHING, AlertLevel.CRITICAL, {}, T0 + 6)

    assert _stages(manager) == [Stage.FIRST]


def test_acknowledged_alert_speaks_again_when_it_gets_worse() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0)
    manager.acknowledge(T0 + 5)
    manager.drain()

    manager.raise_alert(AlertKind.CRYING, AlertLevel.CRITICAL, {}, T0 + 50)

    assert _stages(manager) == [Stage.UPGRADE]
    assert manager.needs_attention()


def test_shadow_alert_is_recorded_but_silent_and_has_no_level() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.NO_BREATHING, AlertLevel.CRITICAL, {}, T0, shadow=True)
    manager.tick(T0 + 500)

    assert manager.drain() == []
    assert manager.level is AlertLevel.NONE
    assert manager.top is None
    assert AlertKind.NO_BREATHING in manager.active

    manager.clear(AlertKind.NO_BREATHING, T0 + 501)
    assert manager.drain() == []


def test_shadow_alert_switched_live_notifies() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.NO_BREATHING, AlertLevel.CRITICAL, {}, T0, shadow=True)

    manager.raise_alert(AlertKind.NO_BREATHING, AlertLevel.CRITICAL, {}, T0 + 5)

    assert _stages(manager) == [Stage.FIRST]
    assert manager.level is AlertLevel.CRITICAL


def test_info_alert_never_pushes() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.HAZARD, AlertLevel.INFO, {}, T0)
    manager.tick(T0 + 1000)
    manager.clear(AlertKind.HAZARD, T0 + 1001)

    assert manager.drain() == []


def test_local_channel_fires_for_unanswered_crying_but_not_for_climate() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0)
    manager.raise_alert(AlertKind.CLIMATE, AlertLevel.WARNING, {}, T0)
    manager.drain()

    manager.tick(T0 + 60)

    assert [n.kind for n in manager.drain() if n.stage is Stage.LOCAL] == [AlertKind.CRYING]


def test_local_channel_is_wanted_only_while_an_alert_that_reached_it_is_unanswered() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0)
    assert manager.local_wanted() is False
    manager.tick(T0 + 60)
    assert manager.local_wanted() is True

    manager.snooze(T0 + 400, T0 + 70)
    assert manager.local_wanted() is False  # snoozing silences it
    manager.clear(AlertKind.CRYING, T0 + 80)
    assert manager.local_wanted() is False

    manager.raise_alert(AlertKind.SMOKE, AlertLevel.CRITICAL, {}, T0 + 500)
    manager.tick(T0 + 560)
    assert manager.local_wanted() is True
    manager.acknowledge(T0 + 561)
    assert manager.local_wanted() is False


def test_local_channel_stays_on_when_the_alert_gets_worse() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0)
    manager.tick(T0 + 60)
    assert manager.local_wanted() is True

    manager.raise_alert(AlertKind.CRYING, AlertLevel.CRITICAL, {}, T0 + 180)
    manager.tick(T0 + 181)

    assert manager.local_wanted() is True
    assert _stages(manager).count(Stage.LOCAL) == 1  # fired once, not again


def test_local_channel_counts_the_whole_time_without_an_answer() -> None:
    """Found in the lab: the step to critical restarted the minute, so the siren came late."""
    manager = AlertManager()
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0)
    manager.raise_alert(AlertKind.CRYING, AlertLevel.CRITICAL, {}, T0 + 55)
    manager.tick(T0 + 59)
    assert manager.local_wanted() is False
    manager.tick(T0 + 60)
    assert manager.local_wanted() is True


def test_after_an_answer_the_minute_starts_again() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0)
    manager.acknowledge(T0 + 50)
    manager.raise_alert(AlertKind.CRYING, AlertLevel.CRITICAL, {}, T0 + 55)
    manager.tick(T0 + 100)
    assert manager.local_wanted() is False
    manager.tick(T0 + 115)
    assert manager.local_wanted() is True


def test_internet_down_fires_local_channel_at_once() -> None:
    manager = AlertManager()
    manager.local_immediately = True
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0)
    manager.drain()

    manager.tick(T0 + 1)

    assert _stages(manager) == [Stage.LOCAL]


def test_babysitter_mode_sends_warnings_to_everyone() -> None:
    manager = AlertManager()
    manager.everyone = True
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0)

    assert [n.audience for n in manager.drain()] == [Audience.ALL]


def test_test_alert_ends_on_acknowledgement_or_expires() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.TEST, AlertLevel.CRITICAL, {}, T0)
    manager.acknowledge(T0 + 3)
    assert AlertKind.TEST not in manager.active

    manager.raise_alert(AlertKind.TEST, AlertLevel.WARNING, {}, T0 + 10)
    manager.tick(T0 + 10 + 599)
    assert AlertKind.TEST in manager.active
    manager.tick(T0 + 10 + 600)
    assert AlertKind.TEST not in manager.active


def test_clear_tells_the_phones_only_if_they_were_told() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0)
    manager.drain()
    manager.clear(AlertKind.CRYING, T0 + 5)
    assert _stages(manager) == [Stage.CLEARED]


def test_alert_that_drops_to_a_hint_is_taken_off_the_phones() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CLIMATE, AlertLevel.WARNING, {}, T0)
    manager.drain()

    manager.raise_alert(AlertKind.CLIMATE, AlertLevel.INFO, {}, T0 + 5)

    assert _stages(manager) == [Stage.CLEARED]
    assert manager.level is AlertLevel.INFO
    manager.clear(AlertKind.CLIMATE, T0 + 6)
    assert manager.drain() == []  # nothing left to clear


def test_critical_that_drops_to_warning_stays_on_the_phones() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.MONITORING_FAILURE, AlertLevel.CRITICAL, {}, T0)
    shown, = manager.drain()
    manager.raise_alert(AlertKind.MONITORING_FAILURE, AlertLevel.WARNING, {}, T0 + 5)
    assert manager.drain() == []
    assert manager.level is AlertLevel.WARNING
    assert shown.action_id == manager.active[AlertKind.MONITORING_FAILURE].action_id
    manager.raise_alert(AlertKind.MONITORING_FAILURE, AlertLevel.CRITICAL, {}, T0 + 6)
    assert manager.drain()[0].action_id != shown.action_id


def test_restored_escalated_warning_replaces_stale_actions_once() -> None:
    manager = AlertManager()
    kind = AlertKind.PET_IN_BED
    manager.raise_alert(kind, AlertLevel.WARNING, {}, T0)
    manager.tick(T0 + 185)
    stale = manager.active[kind].action_id
    assert manager.active[kind].escalated and manager.local_wanted()
    restored = AlertManager()
    snapshot = manager.to_dict()
    snapshot["active"][0].pop("sent_to_all")  # entries saved by the previous version
    restored.restore(snapshot)
    assert not restored.drain()
    restored.tick(T0 + 190)
    replacement, = restored.drain()
    assert replacement.action_id != stale
    assert restored.active[kind].action_id == replacement.action_id
    assert replacement.audience is Audience.ALL
    assert restored.active[kind].unanswered_since == T0
    assert restored.active[kind].escalated and restored.local_wanted()
    restored.tick(T0 + 500)
    assert not restored.drain()


def test_restored_warning_reissues_to_duty_and_escalates_on_time() -> None:
    manager = AlertManager()
    kind = AlertKind.CLIMATE
    manager.raise_alert(kind, AlertLevel.WARNING, {}, T0)
    restored = AlertManager()
    restored.restore(manager.to_dict())
    restored.reissue_ready = False
    restored.tick(T0 + 150)
    assert not restored.drain()
    restored.reissue_ready = True
    restored.tick(T0 + 179)
    replacement, = restored.drain()
    assert (replacement.stage, replacement.audience) == (Stage.REPEAT, Audience.ON_DUTY)
    restored.tick(T0 + 180)
    assert _stages(restored) == [Stage.ESCALATE]

    overdue = AlertManager()
    overdue.restore(manager.to_dict())
    overdue.tick(T0 + 181)
    assert _stages(overdue) == [Stage.ESCALATE]


def test_restored_critical_keeps_repeat_deadline_and_downgrade_audience() -> None:
    manager = AlertManager()
    kind = AlertKind.MONITORING_FAILURE
    manager.raise_alert(kind, AlertLevel.CRITICAL, {}, T0)
    restored = AlertManager()
    restored.restore(manager.to_dict())
    restored.tick(T0 + 10)
    assert _stages(restored) == [Stage.REPEAT]
    restored.tick(T0 + 30)
    assert _stages(restored) == [Stage.REPEAT]
    restored.tick(T0 + 60)
    assert _stages(restored) == [Stage.REPEAT, Stage.LOCAL]
    restored.raise_alert(kind, AlertLevel.WARNING, {}, T0 + 61)
    again = AlertManager()
    again.restore(restored.to_dict())
    again.tick(T0 + 62)
    replacement, = again.drain()
    assert replacement.audience is Audience.ALL


def test_restoration_only_reissues_unanswered_live_incidents() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0)
    manager.snooze(T0 + 90, T0, only=AlertKind.CRYING)
    manager.raise_alert(AlertKind.CLIMATE, AlertLevel.WARNING, {}, T0)
    manager.raise_alert(AlertKind.AIRWAY_RISK, AlertLevel.CRITICAL, {}, T0, shadow=True)
    manager.raise_alert(AlertKind.TEST, AlertLevel.WARNING, {}, T0)
    restored = AlertManager()
    restored.restore(manager.to_dict())
    restored.clear(AlertKind.CLIMATE, T0 + 3)
    restored.tick(T0 + 5)
    assert _stages(restored) == [Stage.CLEARED]
    restored.tick(T0 + 90)
    assert _stages(restored) == [Stage.FIRST]


def test_live_alert_switched_to_shadow_is_taken_off_the_phones() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.NO_BREATHING, AlertLevel.CRITICAL, {}, T0)
    manager.drain()

    manager.raise_alert(AlertKind.NO_BREATHING, AlertLevel.CRITICAL, {}, T0 + 5, shadow=True)

    assert _stages(manager) == [Stage.CLEARED]
    assert manager.level is AlertLevel.NONE
    assert manager.active[AlertKind.NO_BREATHING].shadow is True
    manager.raise_alert(AlertKind.NO_BREATHING, AlertLevel.CRITICAL, {"sources": ["radar"]}, T0 + 6, shadow=True)
    manager.tick(T0 + 100)
    assert manager.drain() == []


def test_alerts_survive_a_round_trip() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {"seconds": 20}, T0)
    manager.acknowledge(T0 + 4)
    manager.snooze(T0 + 300, T0 + 5)
    manager.drain()

    restored = AlertManager()
    restored.restore(manager.to_dict())

    alert = restored.active[AlertKind.CRYING]
    assert (alert.level, alert.acked, alert.detail) == (AlertLevel.WARNING, True, {"seconds": 20})
    assert restored.snooze_until == T0 + 300
    restored.tick(T0 + 603)
    assert restored.drain() == []  # still acknowledged
    restored.tick(T0 + 604)
    assert _stages(restored) == [Stage.UPGRADE]  # the reminder comes when it was due


def test_acknowledged_alert_of_an_older_version_is_reminded_from_now_on() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.SMOKE, AlertLevel.CRITICAL, {}, T0)
    manager.acknowledge(T0 + 4)
    stored = manager.to_dict()
    del stored["active"][0]["acked_at"]

    restored = AlertManager()
    restored.restore(stored)
    restored.tick(T0 + 5000)
    assert restored.drain() == []
    restored.tick(T0 + 5600)
    assert _stages(restored) == [Stage.UPGRADE]


def test_no_reminder_of_what_seen_really_settles() -> None:
    """Whoever carries the child around or knows of the fault is not told again and again."""
    manager = AlertManager()
    for kind in (AlertKind.LEFT_BED, AlertKind.MONITORING_FAILURE, AlertKind.CLIMATE, AlertKind.AIRWAY_RISK):
        manager.raise_alert(kind, AlertLevel.WARNING, {}, T0)
    manager.acknowledge(T0 + 4)
    manager.drain()
    manager.tick(T0 + 5000)
    assert manager.drain() == []


def test_a_reminder_waits_for_the_end_of_the_snooze() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0)
    manager.acknowledge(T0)
    manager.snooze(T0 + 700, T0 + 500)
    manager.drain()
    manager.tick(T0 + 699)
    assert manager.drain() == []
    manager.tick(T0 + 700)
    assert _stages(manager) == [Stage.UPGRADE]


def test_the_alert_to_show_is_the_one_nobody_has_answered() -> None:
    manager = AlertManager()
    manager.raise_alert(AlertKind.MONITORING_FAILURE, AlertLevel.CRITICAL, {}, T0)
    manager.raise_alert(AlertKind.CLIMATE, AlertLevel.INFO, {}, T0)
    manager.acknowledge(T0 + 1)
    assert manager.top is manager.active[AlertKind.MONITORING_FAILURE]
    manager.raise_alert(AlertKind.CRYING, AlertLevel.WARNING, {}, T0 + 2)
    assert manager.top is manager.active[AlertKind.CRYING]
    assert manager.level is AlertLevel.CRITICAL  # what is active does not change
    manager.acknowledge(T0 + 3)
    assert manager.top is manager.active[AlertKind.MONITORING_FAILURE]


def test_an_unanswered_critical_alert_does_not_use_up_the_daily_messages_of_a_phone() -> None:
    """The push service takes 500 a day per phone and drops the rest, new alerts included."""
    manager = AlertManager()
    manager.raise_alert(AlertKind.MONITORING_FAILURE, AlertLevel.CRITICAL, {}, T0)
    manager.drain()
    at: list[int] = []
    for second in range(2, 86_400, 2):
        manager.tick(T0 + second)
        at += [second for stage in _stages(manager) if stage is Stage.REPEAT]
    assert [second for second in at if second < 600] == list(range(30, 600, 30))
    assert len(at) < 400
    assert max(late - early for early, late in zip(at, at[1:])) <= 300
    assert manager.local_wanted()  # the siren does not pause


def test_a_new_alert_before_the_phones_are_there_is_sent_when_they_are() -> None:
    manager = AlertManager()
    manager.reissue_ready = False
    manager.raise_alert(AlertKind.INTERRUPTION, AlertLevel.WARNING, {}, T0)
    manager.tick(T0 + 10)
    manager.drain()
    manager.reissue_ready = True
    manager.tick(T0 + 12)
    assert _stages(manager) == [Stage.REPEAT]
    manager.tick(T0 + 14)
    assert _stages(manager) == []


def test_restore_drops_malformed_alerts() -> None:
    restored = AlertManager()
    restored.restore({"snooze_until": "x", "active": [{"kind": "nonsense"}, {"kind": "crying", "level": 2}]})
    assert restored.active == {}
    assert restored.snooze_until == 0.0
    restored.restore(None)


def test_pet_in_bed_and_airway_risk_warnings_drive_local_alarm() -> None:
    for kind in (AlertKind.PET_IN_BED, AlertKind.AIRWAY_RISK):
        manager = AlertManager()
        manager.raise_alert(kind, AlertLevel.WARNING, {}, T0)
        manager.tick(T0 + 60)
        assert manager.local_wanted() is True
