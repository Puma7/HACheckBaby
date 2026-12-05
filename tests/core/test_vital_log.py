"""The per-source record of usable readings during sleep, and how the night report shows it."""

from __future__ import annotations

from custom_components.checkbaby.report import night_report, night_report_text
from custom_components.checkbaby.sleep_log import SleepLog
from custom_components.checkbaby.types import ChildState
from custom_components.checkbaby.vital_log import VitalLog

from .helpers import Night


def test_gaps_only_count_while_asleep() -> None:
    log = VitalLog()
    log.update(False, {"radar": False}, 0.0)
    log.update(True, {"radar": True}, 100.0)
    log.update(True, {"radar": False}, 200.0)
    log.update(True, {"radar": False}, 230.0)
    log.update(True, {"radar": True}, 260.0)
    log.update(True, {"radar": False}, 400.0)
    # Waking up ends the open gap and the watched stretch.
    log.update(False, {"radar": False}, 460.0)
    log.update(False, {"radar": False}, 5000.0)

    summary = log.summary(0.0, 6000.0)
    assert summary["sources"] == {
        "radar": {"watched_seconds": 360, "usable_percent": 67, "dropouts": 2, "longest_dropout_seconds": 60}
    }
    assert summary["breathing_hints"] == 0
    # A window that only cuts into the sleep counts only its part.
    assert log.summary(250.0, 300.0)["sources"]["radar"]["watched_seconds"] == 50
    assert log.summary(5000.0, 6000.0)["sources"] == {}


def test_a_source_that_goes_away_stops_being_watched() -> None:
    log = VitalLog()
    log.update(True, {"radar": True, "video": False}, 0.0)
    log.update(True, {"radar": True}, 100.0)
    log.update(True, {"radar": True}, 200.0)
    summary = log.summary(0.0, 200.0)["sources"]
    assert summary["video"] == {
        "watched_seconds": 100,
        "usable_percent": 0,
        "dropouts": 1,
        "longest_dropout_seconds": 100,
    }
    assert summary["radar"]["usable_percent"] == 100


def test_hints_and_restore() -> None:
    log = VitalLog()
    log.update(True, {"radar": True}, 0.0)
    log.update(True, {"radar": False}, 50.0)
    log.hint(60.0, shadow=True)
    log.hint(70.0, shadow=False)

    copy = VitalLog()
    copy.restore(log.to_dict())
    assert copy.summary(0.0, 100.0) == log.summary(0.0, 100.0)
    assert copy.summary(0.0, 100.0)["breathing_hints"] == 2
    assert copy.summary(0.0, 100.0)["breathing_hints_shadow"] == 1
    assert copy.summary(65.0, 100.0)["breathing_hints"] == 1

    broken = VitalLog()
    broken.restore(
        {"sources": {"radar": {"gaps": [[1.0], ["x", None]], "watched": [[0.0, 10.0]]}, "engine": "nonsense"},
         "hints": [[1.0], ["x", True], [5.0, True]]}
    )
    assert broken.summary(0.0, 10.0)["sources"]["radar"]["dropouts"] == 0
    assert broken.summary(0.0, 10.0)["breathing_hints"] == 1
    for raw in (
        None, {}, {"sources": []}, "nonsense", {"hints": None},
        {"sources": {"radar": {"gaps": None, "watched": 5}}, "last": "x"},
    ):  # fmt: skip
        VitalLog().restore(raw)  # type: ignore[arg-type]


def test_downtime_after_a_usable_reading_is_a_gap() -> None:
    log = VitalLog()
    log.update(True, {"radar": True}, 0.0)
    log.update(True, {"radar": True}, 100.0)
    # Home Assistant is down for an hour; afterwards the radar is fine at once.
    copy = VitalLog()
    copy.restore(log.to_dict())
    copy.update(True, {"radar": True}, 3700.0)
    copy.update(True, {"radar": True}, 3800.0)
    radar = copy.summary(0.0, 3800.0)["sources"]["radar"]
    assert (radar["dropouts"], radar["longest_dropout_seconds"]) == (1, 3600)


def test_an_unknown_state_keeps_the_stretch_open() -> None:
    log = VitalLog()
    log.update(True, {"radar": True}, 0.0)
    # Just after a restart the state is not known yet: nothing is closed, gaps still follow.
    log.update(None, {"radar": False}, 100.0)
    log.update(None, {"radar": True}, 160.0)
    log.update(True, {"radar": True}, 200.0)
    radar = log.summary(0.0, 200.0)["sources"]["radar"]
    assert (radar["watched_seconds"], radar["dropouts"], radar["longest_dropout_seconds"]) == (200, 1, 60)
    # A source nobody watched is not started by an unknown state.
    log.update(None, {"video": False}, 210.0)
    assert "video" not in log.summary(0.0, 300.0)["sources"]


def test_a_configured_source_counts_before_its_first_reading() -> None:
    night = Night(breathing_alert=False)
    night.monitor.expected_vitals = {"video"}
    start = night.now
    night.advance(100)
    video = night.monitor.vital_log.summary(start, night.now)["sources"]["video"]
    assert video["usable_percent"] == 0
    assert video["dropouts"] == 1


def test_monitor_records_a_dropout_and_a_shadow_hint() -> None:
    night = Night(breathing_alert=False)
    assert night.monitor.state is ChildState.ASLEEP

    def radar(seconds: int, *, valid: bool, breathing: bool) -> None:
        for _ in range(seconds):
            night.monitor.signals.set_vital(
                "radar", valid=valid, breathing=breathing, moving=False, rate=40.0 if breathing else None, now=night.now
            )
            night.advance(1)

    start = night.now
    radar(30, valid=True, breathing=True)
    radar(60, valid=False, breathing=False)
    radar(30, valid=True, breathing=True)
    radar(40, valid=True, breathing=False)

    summary = night.monitor.vital_log.summary(start, night.now)
    radar_numbers = summary["sources"]["radar"]
    assert radar_numbers["dropouts"] == 1
    # An invalid reading is unusable at once: the dropout is the full 60 s.
    assert radar_numbers["longest_dropout_seconds"] == 60
    assert summary["breathing_hints"] == 1
    assert summary["breathing_hints_shadow"] == 1

    restored = Night()
    restored.monitor.restore(night.monitor.to_dict())
    assert restored.monitor.vital_log.summary(start, night.now)["breathing_hints"] == 1


def test_night_report_names_each_source() -> None:
    sleep = SleepLog()
    sleep.on_state(ChildState.AWAKE, ChildState.ASLEEP, 0.0, mode="night", place=None)
    vitals = VitalLog()
    vitals.update(True, {"radar": True, "video": True, "other": True}, 0.0)
    vitals.update(True, {"radar": False, "video": True, "other": True}, 3000.0)
    vitals.update(True, {"radar": True, "video": True, "other": True}, 3300.0)
    vitals.hint(3100.0, shadow=True)

    report = night_report(sleep, 0.0, 3600.0, vitals)
    assert report["vital_sources"]["sources"]["radar"]["usable_percent"] == 92
    assert night_report_text("en", "Mia", report) == (
        "Mia: slept 1 h 0 min since the evening, woke 0 time(s), cried 0 min, longest stretch 60 min."
        " other: usable reading for 100 % of the sleep, 0 dropout(s), longest 0 min."
        " Radar: usable reading for 92 % of the sleep, 1 dropout(s), longest 5 min."
        " Vital engine: usable reading for 100 % of the sleep, 0 dropout(s), longest 0 min."
        " Breathing-movement hints: 1, of them 1 only recorded (shadow mode)."
    )
    assert "Vital-Engine: brauchbarer Messwert während 100 %" in night_report_text("de", "Mia", report)
    # Without vital sources the report stays as it was.
    assert "Radar" not in night_report_text("en", "Mia", night_report(sleep, 0.0, 3600.0))
