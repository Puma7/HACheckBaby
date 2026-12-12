"""Replay interrupted and overlapping reporting windows, without a wall clock."""

from custom_components.checkbaby.monitor import Monitor
from custom_components.checkbaby.profiles import AgeProfile
from custom_components.checkbaby.report import night_report
from custom_components.checkbaby.settings import Settings
from custom_components.checkbaby.types import AlertKind, AlertLevel
from custom_components.checkbaby.vital_log import VitalLog


def _monitor(now: int) -> Monitor:
    m = Monitor(Settings(armed=True), now)
    m.expected_vitals = {"radar"}
    return m


def _observe(m: Monitor, first: int, last: int) -> None:
    for t in range(first, last + 1, 2):
        m.signals.set_vital("radar", valid=True, breathing=True, moving=False, rate=42.0, now=t)
        m.watchdog.set_healthy("vital_sensor", True, t)
        m.tick(t, AgeProfile.NEWBORN)


def test_rollback_does_not_count_sleep_twice_or_move_alarm_deadlines() -> None:
    before = _monitor(1000)
    _observe(before, 1000, 1200)
    before.alerts.raise_alert(AlertKind.NO_BREATHING, AlertLevel.CRITICAL, {}, 1190)
    after = _monitor(1100)
    after.restore(before.to_dict())
    alarm = after.alerts.active[AlertKind.NO_BREATHING]
    assert alarm.raised_at == alarm.last_push == alarm.unanswered_since == 1090
    _observe(after, 1100, 1300)
    report = night_report(after.sleep_log, 1000, 1300, after.vital_log)
    assert report["slept_seconds"] == 300
    assert report["sleep_phases"] == 2
    assert report["longest_stretch_seconds"] == 200
    assert report["vital_sources"]["sources"]["radar"]["watched_seconds"] == 300
    assert after.vital_log.to_dict()["sources"]["radar"]["gaps"] == []


def test_restart_during_sensor_failure_is_one_continuous_outage() -> None:
    before = VitalLog()
    before.update(True, {"radar": True}, 0)
    before.update(True, {"radar": False}, 10)
    before.update(True, {"radar": False}, 20)
    after = VitalLog()
    after.restore(before.to_dict(), resumed_at=50)
    after.update(True, {"radar": False}, 50)
    after.update(True, {"radar": True}, 60)
    source = after.summary(0, 70)["sources"]["radar"]
    assert source["watched_seconds"] == 40
    assert source["offline_seconds"] == 30
    assert source["usable_percent"] == 50
    assert source["dropouts"] == 1
    assert source["longest_dropout_seconds"] == 50
    assert after.summary(60, 70)["sources"]["radar"]["dropouts"] == 0


def test_restart_separates_offline_time_from_observed_sleep_across_midnight() -> None:
    before = _monitor(86360)
    _observe(before, 86360, 86380)
    after = _monitor(86480)
    after.restore(before.to_dict())
    _observe(after, 86480, 86500)
    # A second restart keeps the split even if the night is still open.
    again = _monitor(86500)
    again.restore(after.to_dict())
    for since, slept, offline in ((86360, 40, 100), (86400, 20, 80)):
        report = night_report(again.sleep_log, since, 86500, again.vital_log)
        assert report["slept_seconds"] == slept
        assert report["vital_sources"]["sources"]["radar"] == {
            "watched_seconds": slept,
            "usable_percent": 100,
            "dropouts": 1,
            "longest_dropout_seconds": offline,
            "offline_seconds": offline,
        }


def test_rollback_does_not_replay_future_events_when_time_catches_up() -> None:
    m = _monitor(500)
    m.restore({
        "last_observation": 600,
        "sleep_log": {"wakeups": [490, 500, 530], "coughs": [495, 540]},
        "vital_log": {"hints": [[492, True], [500, False], [530, True], ["nan", False]]},
    })
    assert m.sleep_log.wakeups_between(480, 500) == 2
    assert m.sleep_log.coughs_between(480, 500) == 1
    assert m.vital_log.summary(480, 500)["breathing_hints"] == 2
    assert m.sleep_log.wakeups_between(501, 600) == 0
    assert m.sleep_log.coughs_between(501, 600) == 0
    assert m.vital_log.summary(501, 600)["breathing_hints"] == 0


def test_old_overlaps_and_unbounded_history_do_not_create_sleep() -> None:
    m = _monitor(500)
    m.restore({
        "sleep_log": {
            "sessions": [{"start": 10, "end": 100}, {"start": 80, "end": 120},
                         {"start": 200}, {"start": 600, "end": 700}],
            "crying": [[100, 200], [180, 300], [400, 550]],
        },
        "vital_log": {"sources": {"radar": {
            "watched": [[10, 100], [80, 120], [200, None], [600, 700]],
            "gaps": [[100, 50], [120, None]],
        }}},
    })
    report = night_report(m.sleep_log, 0, 1000, m.vital_log)
    assert report["slept_seconds"] == 110
    assert report["cried_seconds"] == 300
    assert report["vital_sources"]["sources"]["radar"]["watched_seconds"] == 110
    assert m.vital_log.to_dict()["sources"]["radar"]["gaps"] == []


def test_rollback_discards_unpartitioned_sums_but_preserves_closed_nights() -> None:
    m = _monitor(1200)
    history = m.night_history
    history.close(-86400, coughs=1, slept_s=3000, wakeups=0)
    for t in range(600, 1201):
        history.sample(0, t, 42, 110)
    assert history.means(0) == (42, 110)
    normal = _monitor(1300)
    normal.restore(m.to_dict())
    assert normal.night_history.means(0) == (42, 110)
    rolled_back = _monitor(1100)
    rolled_back.restore(m.to_dict())
    assert rolled_back.night_history.nights == history.nights
    assert rolled_back.night_history.means(0) == (None, None)
