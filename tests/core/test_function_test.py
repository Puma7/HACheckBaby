"""The guided function test and its reminder."""

from __future__ import annotations

from custom_components.checkbaby.function_test import DAY_S, DURATION_S, FunctionTest
from custom_components.checkbaby.texts import function_test_text
from custom_components.checkbaby.types import AlertKind, AlertLevel

from .helpers import Night


def _update(test: FunctionTest, now: float, *, level: float | None, crying: float | None, problems: bool = False,
            sound: bool = True) -> dict[str, object] | None:  # fmt: skip
    return test.update(now, sound_expected=sound, level_changed=level, crying_since=crying, problems=problems)


def test_passes_as_soon_as_all_steps_are_seen() -> None:
    test = FunctionTest(created=0.0)
    assert _update(test, 10.0, level=5.0, crying=None) is None
    test.start(100.0)
    assert test.running
    # A level and crying from before the start prove nothing.
    assert _update(test, 101.0, level=99.0, crying=50.0) is None
    assert test.steps["sound"] is False
    assert test.steps["crying"] is False
    assert _update(test, 102.0, level=102.0, crying=101.5, problems=True) is None
    test.seen()
    result = _update(test, 103.0, level=103.0, crying=None)
    assert result == {
        "passed": True,
        "steps": {"sound": True, "crying": True, "push_seen": True, "no_problems": True},
        "seconds": 3,
    }
    assert not test.running
    assert test.last_passed == 103.0
    assert test.last_steps == result["steps"]


def test_fails_when_time_is_up_and_reports_what_was_missing() -> None:
    test = FunctionTest(created=0.0)
    test.seen()  # nothing running: ignored
    test.start(0.0)
    assert _update(test, DURATION_S - 1, level=None, crying=None, problems=True, sound=False) is None
    result = _update(test, DURATION_S, level=None, crying=None, problems=True, sound=False)
    assert result is not None
    assert result["passed"] is False
    # Without any sound level source, the sound step does not apply.
    assert result["steps"] == {"sound": None, "crying": False, "push_seen": False, "no_problems": False}
    assert test.last_passed is None
    assert test.last_run == DURATION_S
    lines = function_test_text("en", "Mia", result).splitlines()
    assert lines[0] == "Mia: function test NOT passed. Check the steps marked ✗."
    assert lines[1:] == [
        "– Sound reaches CheckBaby",
        "✗ Crying is detected",
        "✗ Test alert answered with “Seen”",
        "✗ No monitoring problem",
    ]
    assert function_test_text("de", "Mia", {"passed": True, "steps": {"crying": True}}) == (
        "Mia: Funktionstest bestanden.\n✓ Weinen wird erkannt"
    )


def test_reminder_counts_from_setup_then_from_the_last_pass() -> None:
    test = FunctionTest(created=0.0)
    assert not test.due(29 * DAY_S, 30)
    assert test.due(30 * DAY_S, 30)
    assert not test.due(1000 * DAY_S, 0)
    test.last_passed = 30 * DAY_S
    assert not test.due(59 * DAY_S, 30)
    assert test.due(60 * DAY_S, 30)


def test_restore() -> None:
    test = FunctionTest(created=5.0, last_run=7.0, last_passed=6.0, last_steps={"sound": None, "crying": True})
    test.start(8.0)
    copy = FunctionTest(created=100.0)
    copy.restore(test.to_dict())
    assert (copy.created, copy.last_run, copy.last_passed) == (5.0, 7.0, 6.0)
    assert copy.last_steps == {"sound": None, "crying": True}
    # A test running at the restart is not continued.
    assert not copy.running
    broken = FunctionTest(created=1.0)
    broken.restore({"created": "x", "last_run": True, "last_steps": {"crying": 1, "bogus": True}})
    assert (broken.created, broken.last_run, broken.last_steps) == (1.0, None, {"crying": True})
    for raw in (None, "nonsense", {"last_steps": []}):
        broken.restore(raw)  # type: ignore[arg-type]


def test_a_configured_sound_source_that_stays_silent_fails_the_sound_step() -> None:
    test = FunctionTest(created=0.0)
    test.start(0.0)
    result = _update(test, DURATION_S, level=None, crying=None)
    assert result is not None
    assert result["steps"]["sound"] is False  # type: ignore[index]


def test_monitor_runs_the_test_through_the_alert_chain() -> None:
    night = Night()
    night.cry()  # crying already on before the start does not count
    night.advance(1)
    night.monitor.start_function_test(night.now)
    test = night.monitor.alerts.active[AlertKind.TEST]
    assert test.level is AlertLevel.CRITICAL
    night.advance(2)
    assert night.monitor.function_test.steps["crying"] is False
    night.cry(False)
    night.advance(1)
    night.cry()
    night.advance(2)
    assert night.monitor.take_function_test_result() is None
    # The acknowledge button is no answer from a phone.
    night.monitor.acknowledge(night.now)
    assert night.monitor.function_test.steps["push_seen"] is False
    night.monitor.start_function_test(night.now)
    night.advance(1)
    night.cry(False)
    night.advance(1)
    night.cry()
    night.advance(1)
    night.monitor.acknowledge(night.now, from_push=True)
    night.cry(False)
    night.advance(1)
    result = night.monitor.take_function_test_result()
    assert result is not None
    assert result["passed"] is True
    assert night.monitor.take_function_test_result() is None

    restored = Night()
    restored.monitor.restore(night.monitor.to_dict())
    assert restored.monitor.function_test.last_passed == night.monitor.function_test.last_passed


def test_a_test_alert_does_not_outlive_a_restart() -> None:
    night = Night()
    night.monitor.start_function_test(night.now)
    night.advance(1)
    restored = Night()
    restored.monitor.restore(night.monitor.to_dict())
    assert AlertKind.TEST not in restored.monitor.alerts.active


def test_radar_only_function_test_skips_sound_and_crying() -> None:
    test = FunctionTest(created=0.0)
    test.start(10.0)
    assert test.update(11.0, sound_expected=False, crying_expected=False, level_changed=None, crying_since=None, problems=False) is None
    assert test.steps["sound"] is None
    assert test.steps["crying"] is None
    test.seen()
    result = test.update(12.0, sound_expected=False, crying_expected=False, level_changed=None, crying_since=None, problems=False)
    assert result == {
        "passed": True,
        "steps": {"sound": None, "crying": None, "push_seen": True, "no_problems": True},
        "seconds": 2,
    }


def test_a_new_sleep_place_has_to_be_heard_itself() -> None:
    """Sound and crying from the old camera say nothing about the new one."""
    test = FunctionTest(created=0.0)
    test.change_place()
    assert test.steps == {}
    test.start(10.0)
    heard = {"sound_expected": True, "problems": False}
    assert test.update(12.0, level_changed=11.0, crying_since=11.0, **heard) is None
    test.change_place()
    test.seen()
    assert test.update(20.0, level_changed=None, crying_since=None, **heard) is None
    result = test.update(30.0, level_changed=25.0, crying_since=26.0, **heard)
    assert result is not None and result["passed"] is True


def test_the_monitor_starts_listening_again_after_a_change_of_place() -> None:
    night = Night()
    night.monitor.start_function_test(night.now)
    night.advance(1)
    night.cry()
    night.advance(1)
    assert night.monitor.function_test.steps["crying"] is True
    night.monitor.change_place(night.now)
    night.advance(1)
    assert night.monitor.function_test.steps["crying"] is False
