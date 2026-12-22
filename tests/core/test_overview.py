"""The parents' view never looks better than things are."""

from __future__ import annotations

from typing import Any

import pytest

from custom_components.checkbaby import coordinator, monitor
from custom_components.checkbaby.function_test import FunctionTest
from custom_components.checkbaby.overview import ViewInput, overview, stopped_overview, view_labels
from custom_components.checkbaby.texts import _EN, duration_text, problem_fix, text
from custom_components.checkbaby.types import AlertKind, AlertLevel, AutoArmMode, ChildState

from .helpers import AUDIO, Night


def view(night: Night, language: str = "en", **changes: Any) -> dict[str, Any]:
    """What a parent sees right now; everything is set up unless a test says otherwise."""
    tested = FunctionTest(created=night.now)
    tested.last_passed = night.now
    inputs: dict[str, Any] = {
        "snapshot": night.monitor.snapshot(night.now, night.now - 3600, night.now - 3600),
        "settings": night.monitor.settings,
        "now": night.now,
        "serious": night.monitor.serious_problems(),
        "waiting": night.monitor.watchdog.waiting(night.now),
        "has_phone": True,
        "low_phones": [],
        "low_sensors": [],
        "watches_breathing": False,
        "bed_known": True,
        "in_window": False,
        "function_test": tested,
    }
    return overview(language, "Mia", ViewInput(**{**inputs, **changes}))


def asleep(minutes: float = 40, **settings: object) -> Night:
    night = Night(**settings)  # type: ignore[arg-type]
    night.monitor.force_state(ChildState.ASLEEP, night.now)
    night.advance(minutes * 60, step=10)
    return night


def test_a_quiet_night_is_one_sentence() -> None:
    night = asleep()
    shown = view(night, "de")
    assert (shown["tone"], shown["headline"], shown["detail"]) == (
        "ok", "Mia schläft seit 40 Minuten", "Alle Sensoren melden sich.",
    )
    assert shown["answer"] is shown["can_wait"] is False
    assert shown["faults"] == shown["todo"] == []
    assert shown["test"] is None
    assert [fact["value"] for fact in shown["facts"] if fact["key"] == "slept"] == ["40 Minuten"]
    assert "kein Medizinprodukt" in shown["note"]


@pytest.mark.parametrize(
    ("state", "tone", "headline"),
    [
        (ChildState.ASLEEP, "ok", "Mia has just fallen asleep"),
        (ChildState.AWAKE, "ok", "Mia has just woken up"),
        (ChildState.EMPTY, "ok", "Mia is not in bed"),
        (ChildState.ATTENDED, "ok", "Someone is with Mia"),
        (ChildState.RESTLESS, "ok", "Mia is asleep but restless"),
        # Crying that has not raised an alert yet is not a green tick, nor is not knowing.
        (ChildState.CRYING, "notice", "Mia is crying"),
        (ChildState.UNKNOWN, "wait", "I cannot tell at the moment how Mia is"),
    ],
)
def test_every_state_has_a_sentence(state: ChildState, tone: str, headline: str) -> None:
    night = Night()
    night.monitor.force_state(ChildState.EMPTY, night.now)
    night.monitor.force_state(state, night.now)
    shown = view(night)
    assert (shown["tone"], shown["headline"]) == (tone, headline)


def test_an_alert_goes_first_until_it_is_over() -> None:
    night = asleep(2)
    night.cry()
    night.advance(20)
    # Without a phone and a function test there is something to do, but not now.
    shown = view(night, has_phone=False)
    assert (shown["tone"], shown["headline"], shown["detail"]) == ("warning", "Mia is crying", "")
    assert shown["answer"] is shown["can_wait"] is True
    assert shown["todo"] == []

    night.advance(200)
    shown = view(night)
    assert (shown["tone"], shown["detail"]) == ("critical", "For several minutes, and nobody has responded.")
    # A critical alarm cannot be put off, only answered.
    assert (shown["answer"], shown["can_wait"]) == (True, False)

    night.monitor.acknowledge(night.now)
    night.cry(False)
    night.advance(2)
    shown = view(night)
    assert (shown["answer"], shown["headline"]) == (False, "Mia was crying a moment ago")
    assert shown["detail"].startswith("You have seen this alert.")


def test_an_alert_is_shown_even_while_monitoring_is_off() -> None:
    night = Night(armed=False)
    night.monitor.test_alert(night.now)
    night.monitor.alerts.raise_alert(AlertKind.SMOKE, monitor.AlertLevel.CRITICAL, {}, night.now)
    shown = view(night)
    assert (shown["tone"], shown["headline"], shown["detail"]) == (
        "critical", "Test alert. Tap “Seen” to end it.", "1 more alert(s) are active.",
    )


def test_a_fault_is_named_with_what_to_do() -> None:
    night = asleep()
    night.monitor.watchdog.set_healthy("vital_sensor", False, night.now)
    night.advance(1)
    shown = view(night)
    assert (shown["tone"], shown["detail"]) == ("notice", "Not everything works: radar sensor unavailable.")
    assert shown["faults"] == [
        {"name": "radar sensor unavailable", "fix": problem_fix("en", "vital_sensor")}
    ]
    # Serious ones are named alone: they decide whether anybody can rely on it.
    shown = view(night, serious=["vital_sensor"])
    assert (shown["tone"], shown["detail"]) == (
        "warning", "Do not rely on CheckBaby now: radar sensor unavailable.",
    )


def test_a_stale_crying_detection_is_not_called_a_detail() -> None:
    night = asleep()
    night.monitor.watchdog.expect("crying_stale", minor=True)
    night.monitor.watchdog.set_healthy("crying_stale", False, night.now)
    night.advance(1)
    assert night.monitor.serious_problems() == []
    assert view(night)["tone"] == "warning"


def test_a_source_that_has_not_reported_yet_is_never_all_fine() -> None:
    night = asleep(1)
    night.monitor.watchdog.expect("camera", minor=True)
    night.monitor.watchdog.expect("door_sensor", minor=True)
    shown = view(night)
    assert (shown["tone"], shown["detail"]) == (
        "wait", "Still waiting for the first report: picture of the camera, door.",
    )
    night.monitor.watchdog.set_healthy("camera", True, night.now)
    night.monitor.watchdog.set_healthy("door_sensor", True, night.now, pending=True)
    assert view(night)["detail"] == "Still waiting for the first report: door."
    night.monitor.watchdog.set_healthy("door_sensor", True, night.now)
    assert view(night)["tone"] == "ok"


def test_hints_and_quiet_warnings_are_said() -> None:
    night = asleep()
    night.monitor.snooze(300, night.now)
    shown = view(night)
    assert (shown["tone"], shown["detail"]) == (
        "notice", "Warnings are quiet for another 5 min. Critical alarms still sound.",
    )
    night.monitor.alerts.raise_alert(AlertKind.HUMIDITY, monitor.AlertLevel.INFO, {"humidity": 70}, night.now)
    shown = view(night)
    assert (shown["tone"], shown["answer"]) == ("notice", False)
    assert shown["detail"].startswith("The humidity in the room is 70 %")


@pytest.mark.parametrize(
    ("mode", "changes", "detail", "tip"),
    [
        (AutoArmMode.OFF, {}, "Nobody is told when Mia cries.", True),
        (AutoArmMode.SCHEDULE, {}, "It switches on by itself at 19:05.", False),
        (AutoArmMode.SCHEDULE, {"in_window": True}, "It was switched off by hand.", False),
        (AutoArmMode.IN_BED, {}, "It switches on by itself as soon as Mia is in bed.", False),
        # Without a sensor for the bed nothing would ever switch it on.
        (AutoArmMode.IN_BED, {"bed_known": False}, "Nobody is told when Mia cries.", False),
    ],
)
def test_monitoring_that_is_off_says_so(mode: AutoArmMode, changes: dict[str, Any], detail: str, tip: bool) -> None:
    night = Night(armed=False, auto_arm=mode, auto_arm_from=19 * 60 + 5.0)
    shown = view(night, **changes)
    assert (shown["tone"], shown["headline"], shown["monitoring"]) == ("off", "Monitoring is off", False)
    assert detail in shown["detail"]
    assert [todo["key"] for todo in shown["todo"]] == (["auto_arm"] if tip else [])


def test_privacy_mode_goes_before_monitoring() -> None:
    shown = view(asleep(1, privacy=True))
    assert (shown["tone"], shown["headline"], shown["privacy"]) == ("off", "Privacy mode is on", True)


def test_the_setup_is_finished_step_by_step() -> None:
    night = asleep(1)
    test = FunctionTest(created=night.now)
    shown = view(night, has_phone=False, function_test=test)
    assert [todo["title"] for todo in shown["todo"]] == ["Choose a phone", "Do the function test"]

    test.start(night.now)
    test.seen()
    shown = view(night, function_test=test)
    assert shown["todo"] == []
    assert shown["test"]["title"] == "Function test: 5 min left"
    assert [step["done"] for step in shown["test"]["steps"]] == [True, False, False]

    # A step that does not apply is not asked for.
    test.update(night.now, sound_expected=False, level_changed=None, crying_since=None, problems=False)
    assert len(view(night, function_test=test)["test"]["steps"]) == 2

    test.update(night.now + 301, sound_expected=True, level_changed=None, crying_since=None, problems=False)
    shown = view(night, function_test=test)
    assert shown["test"] is None
    assert shown["todo"][0]["text"] == "The last test did not pass: Crying is detected."

    passed = FunctionTest(created=night.now)
    passed.last_passed = night.now - 31 * 86400
    assert view(night, function_test=passed)["todo"][0]["title"] == "Repeat the function test"


def test_facts_are_written_the_local_way() -> None:
    night = asleep(1)
    night.monitor.signals.temperature, night.monitor.signals.humidity = 19.5, 45.4
    assert [fact["value"] for fact in view(night, "de")["facts"]][:2] == ["19,5 °C", "45 %"]
    assert view(night)["facts"][0] == {"key": "temperature", "label": "Room", "value": "19.5 °C"}
    night.monitor.force_state(ChildState.AWAKE, night.now)
    assert view(night)["facts"][-1]["value"] == "1×"


def test_the_note_never_lets_breathing_look_watched() -> None:
    night = asleep(1)
    assert "does not watch breathing" in view(night)["note"]
    assert "alert is off" in view(night, watches_breathing=True)["note"]
    night.monitor.settings.breathing_alert = True
    assert "Do not rely on it" in view(night, watches_breathing=True)["note"]


def test_a_stopped_child_is_not_hidden() -> None:
    shown = stopped_overview("de", "Mia")
    assert (shown["tone"], shown["headline"]) == ("warning", "CheckBaby läuft für Mia nicht")
    # The card relies on the same fields whether or not the child is monitored.
    assert shown.keys() == view(Night()).keys()


def test_every_source_has_a_name_and_every_fault_a_way_out() -> None:
    sources = {*coordinator._SOURCES, "notify"}
    assert {f"source_{name}" for name in sources} <= _EN.keys()
    assert {f"fix_{name}" for name in (*sources, monitor.MICROPHONE, monitor.BREATHING_UNJUDGED)} <= _EN.keys()
    assert problem_fix("en", "something new") == text("en", "fix_other")


def test_durations_and_labels() -> None:
    spans = [duration_text("en", seconds) for seconds in (-5, 59, 60, 150, 3600, 7500)]
    assert spans == ["0 minutes", "0 minutes", "1 minute", "2 minutes", "1 h 0 min", "2 h 5 min"]
    labels = view_labels("de")
    assert labels["seen"] == "Gesehen"
    assert "auf dem Handy" in labels["seen_off"]
    assert labels["old_picture"].replace("{seconds}", "20") == "Das Bild ist 20 s alt"


def test_the_quiet_microphone_is_a_fault() -> None:
    night = asleep(1)
    night.audio_alive = False
    night.advance(90)
    shown = view(night)
    assert AUDIO in night.monitor.problems
    assert shown["tone"] in ("warning", "critical")
    assert shown["faults"]


def test_a_new_warning_is_shown_although_a_worse_one_has_been_seen() -> None:
    night = asleep()
    now = night.now
    night.monitor.alerts.raise_alert(AlertKind.SMOKE, AlertLevel.CRITICAL, {}, now)
    night.monitor.alerts.acknowledge(now)
    night.monitor.alerts.raise_alert(AlertKind.PET_IN_BED, AlertLevel.WARNING, {}, now)
    shown = view(night)
    assert (shown["tone"], shown["answer"], shown["can_wait"]) == ("warning", True, True)
    assert "pet" in shown["headline"].lower()
    assert "1" in shown["detail"]  # the smoke is still mentioned


def test_batteries_that_run_out_are_named_with_what_to_do() -> None:
    night = asleep()
    shown = view(night, low_phones=[("Pixel 8", 14)], low_sensors=["Door contact", "Thermometer"])
    assert [(item["key"], item["text"]) for item in shown["todo"]][:2] == [
        ("charge", "Pixel 8 has 14 % left. Once it is empty, no alert reaches it."),
        ("batteries", "Almost empty: Door contact, Thermometer."),
    ]
    assert shown["tone"] == "ok"  # nothing is broken yet
