"""The guided function test and its reminder."""

from __future__ import annotations

from custom_components.checkbaby.function_test import DAY_S, DURATION_S, FunctionTest
from custom_components.checkbaby.texts import function_test_text
from custom_components.checkbaby.types import AlertKind

from .helpers import Night


def test_passes_as_soon_as_all_steps_are_seen() -> None:
    test = FunctionTest(created=0.0)
    assert test.update(10.0, level_updated=5.0, crying=False, problems=False) is None
    test.start(100.0)
    assert test.running
    # A level from before the start proves nothing.
    assert test.update(101.0, level_updated=99.0, crying=False, problems=False) is None
    assert test.update(102.0, level_updated=102.0, crying=True, problems=True) is None
    test.seen()
    result = test.update(103.0, level_updated=103.0, crying=False, problems=False)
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
    assert test.update(DURATION_S - 1, level_updated=None, crying=False, problems=True) is None
    result = test.update(DURATION_S, level_updated=None, crying=False, problems=True)
    assert result is not None
    assert result["passed"] is False
    # Without any level source, the sound step does not apply.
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


def test_monitor_runs_the_test_through_the_alert_chain() -> None:
    night = Night()
    night.monitor.start_function_test(night.now)
    assert AlertKind.TEST in night.monitor.alerts.active
    night.advance(2)
    night.cry()
    night.advance(2)
    assert night.monitor.take_function_test_result() is None
    night.monitor.acknowledge(night.now)
    night.cry(False)
    night.advance(1)
    result = night.monitor.take_function_test_result()
    assert result is not None
    assert result["passed"] is True
    assert night.monitor.take_function_test_result() is None

    restored = Night()
    restored.monitor.restore(night.monitor.to_dict())
    assert restored.monitor.function_test.last_passed == night.monitor.function_test.last_passed
