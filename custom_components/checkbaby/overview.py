"""What the parents' view shows: one sentence, what is wrong, what to do. Pure, no Home Assistant imports.

The view is read half asleep, so it must never look better than things are. It
says "all sensors are reporting" only if every expected source has reported
since the start and none of them is faulty. An alert goes before everything
else, then the reasons why nothing is monitored, then faults, then the child.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from .function_test import DURATION_S, FunctionTest
from .monitor import Snapshot
from .settings import Settings
from .texts import alert_message, duration_text, problem_fix, problem_names, text
from .types import AlertKind, AlertLevel, AutoArmMode, ChildState

# The monitor counts this as a hint, for a parent it means: listen yourself.
_LISTEN_YOURSELF = frozenset({"crying_stale"})


class Tone(StrEnum):
    """How urgent the sentence is; the card picks colour and symbol from it."""

    OK = "ok"
    WAIT = "wait"
    NOTICE = "notice"
    OFF = "off"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass(frozen=True, slots=True)
class ViewInput:
    """Everything the view is made of, at one moment."""

    snapshot: Snapshot
    settings: Settings
    now: float
    # Problems the monitor cannot be relied on with, and sources that have not reported yet.
    serious: Collection[str]
    waiting: Sequence[str]
    has_phone: bool
    # Phones that may not last the night, with what is left; sensors that need a new battery.
    low_phones: Sequence[tuple[str, int]]
    low_sensors: Sequence[str]
    watches_breathing: bool
    bed_known: bool
    in_window: bool
    function_test: FunctionTest


def _state_sentence(language: str, child: str, data: ViewInput) -> str:
    """The child in one sentence."""
    snapshot = data.snapshot
    state = snapshot.state
    since = snapshot.state_since
    if state is ChildState.ASLEEP and snapshot.asleep_since is not None:
        since = snapshot.asleep_since
    lasted = data.now - since
    key = f"view_{state.value}"
    if state in (ChildState.ASLEEP, ChildState.AWAKE) and lasted < 60:
        key += "_now"
    return text(language, key, child=child, duration=duration_text(language, lasted))


def _alert(language: str, child: str, data: ViewInput) -> tuple[Tone, str, str] | None:
    """The active warning or critical alert, as long as it lasts."""
    snapshot = data.snapshot
    if snapshot.alert_kind is None or snapshot.alert_level < AlertLevel.WARNING:
        return None
    if snapshot.alert_kind is AlertKind.CRYING:
        # The alert outlasts the crying for a while; the sentence has to say what is true now.
        message = text(language, "view_crying" if snapshot.crying else "view_cried", child=child)
    else:
        message = alert_message(language, child, snapshot.alert_kind, snapshot.alert_level, snapshot.alert_detail)
    others = sum(
        not alert["shadow"] and alert["level"] in ("warning", "critical") for alert in snapshot.alerts
    ) - 1
    details = []
    if not snapshot.needs_attention:
        details.append(text(language, "view_seen"))
    elif snapshot.alert_kind is AlertKind.CRYING and snapshot.alert_level is AlertLevel.CRITICAL:
        details.append(text(language, "view_nobody_answered"))
    if others > 0:
        details.append(text(language, "view_more_alerts", count=others))
    return Tone.CRITICAL if snapshot.alert_level is AlertLevel.CRITICAL else Tone.WARNING, message, " ".join(details)


def _off(language: str, child: str, data: ViewInput) -> tuple[Tone, str, str]:
    """Monitoring is off: say so, and when that ends."""
    settings = data.settings
    if settings.auto_arm is AutoArmMode.SCHEDULE:
        minutes = int(settings.auto_arm_from)
        key = "view_off_window" if data.in_window else "view_off_schedule"
        detail = text(language, key, child=child, time=f"{minutes // 60}:{minutes % 60:02d}")
    elif settings.auto_arm is AutoArmMode.IN_BED and data.bed_known and data.snapshot.in_bed is not True:
        detail = text(language, "view_off_in_bed", child=child)
    else:
        detail = text(language, "view_off_plain", child=child)
    return Tone.OFF, text(language, "view_off"), detail


def _watching(language: str, child: str, data: ViewInput) -> tuple[Tone, str, str]:
    """Monitoring is on and nothing is alarming."""
    snapshot = data.snapshot
    sentence = _state_sentence(language, child, data)
    serious = [name for name in snapshot.problems if name in data.serious or name in _LISTEN_YOURSELF]
    if serious:
        return Tone.WARNING, sentence, text(language, "view_problem_serious", names=problem_names(language, serious))
    if snapshot.problems:
        names = problem_names(language, snapshot.problems)
        return Tone.NOTICE, sentence, text(language, "view_problem_minor", names=names)
    if data.waiting:
        names = ", ".join(text(language, f"source_{name}") for name in data.waiting)
        return Tone.WAIT, sentence, text(language, "view_waiting", names=names)
    if snapshot.alert_kind is not None:
        hint = alert_message(language, child, snapshot.alert_kind, snapshot.alert_level, snapshot.alert_detail)
        return Tone.NOTICE, sentence, hint
    left = data.settings.snooze_until - data.now
    if left > 0:
        return Tone.NOTICE, sentence, text(language, "view_snoozed", minutes=max(1, round(left / 60)))
    if snapshot.state is ChildState.UNKNOWN:
        return Tone.WAIT, sentence, text(language, "view_all_report")
    tone = Tone.NOTICE if snapshot.state is ChildState.CRYING else Tone.OK
    return tone, sentence, text(language, "view_all_report")


def _facts(language: str, data: ViewInput) -> list[dict[str, str]]:
    """A few numbers in plain words. Rates of the radar are left out: nobody has checked them on a baby."""
    snapshot = data.snapshot
    facts: list[tuple[str, str]] = []
    if snapshot.temperature is not None:
        value = f"{snapshot.temperature:.1f} °C"
        facts.append(("temperature", value.replace(".", ",") if language.startswith("de") else value))
    if snapshot.humidity is not None:
        facts.append(("humidity", f"{snapshot.humidity:.0f} %"))
    if snapshot.slept_today_s >= 60:
        facts.append(("slept", duration_text(language, snapshot.slept_today_s)))
    if snapshot.wakeups_tonight:
        facts.append(("wakeups", f"{snapshot.wakeups_tonight}×"))
    return [{"key": key, "label": text(language, f"view_fact_{key}"), "value": value} for key, value in facts]


def _todo(language: str, child: str, data: ViewInput) -> list[dict[str, str]]:
    """What is still missing before the monitor can be relied on; the most important first."""
    todo: list[dict[str, str]] = []

    def add(key: str, title: str, **values: Any) -> None:
        body = text(language, f"view_todo_{title}_text", child=child, **values)
        heading = "test" if title == "test_failed" else title
        todo.append({"key": key, "title": text(language, f"view_todo_{heading}"), "text": body})

    if not data.has_phone:
        add("phone", "phone")
    for name, percent in data.low_phones:
        add("charge", "charge", name=name, percent=percent)
    if data.low_sensors:
        add("batteries", "batteries", names=", ".join(data.low_sensors))
    test = data.function_test
    if not test.running:
        failed = [step for step, passed in test.last_steps.items() if passed is False]
        if failed:
            names = ", ".join(text(language, f"function_test_step_{step}") for step in failed)
            add("function_test", "test_failed", names=names)
        elif test.last_passed is None:
            add("function_test", "test")
        elif test.due(data.now, data.settings.function_test_days):
            add("function_test", "test_again")
    if not data.settings.armed and data.settings.auto_arm is AutoArmMode.OFF:
        add("auto_arm", "auto")
    return todo


def _running_test(language: str, data: ViewInput) -> dict[str, Any] | None:
    """The steps of a running function test, ticked off as they pass."""
    test = data.function_test
    if test.started is None:
        return None
    minutes = max(1, round((test.started + DURATION_S - data.now) / 60))
    return {
        "title": text(language, "view_test_running", minutes=minutes),
        "steps": [
            {"text": text(language, f"view_test_{step}"), "done": bool(test.steps[step])}
            for step in ("push_seen", "sound", "crying")
            if test.steps[step] is not None
        ],
    }


def _note(language: str, data: ViewInput) -> str:
    """What CheckBaby cannot do, always in sight."""
    breathing = "none"
    if data.watches_breathing:
        breathing = "on" if data.settings.breathing_alert else "off"
    return f"{text(language, 'view_note')} {text(language, f'view_note_breathing_{breathing}')}"


def overview(language: str, child: str, data: ViewInput) -> dict[str, Any]:
    """The parents' view of one child."""
    settings, snapshot = data.settings, data.snapshot
    result = alarm = _alert(language, child, data)
    if result is None and settings.privacy:
        result = Tone.OFF, text(language, "view_privacy"), text(language, "view_privacy_detail")
    if result is None and not settings.armed:
        result = _off(language, child, data)
    # While something is alarming, nothing else asks for attention.
    todo = [] if alarm else _todo(language, child, data)
    tone, headline, detail = result or _watching(language, child, data)
    return {
        "tone": tone.value,
        "headline": headline,
        "detail": detail,
        "monitoring": settings.armed,
        "privacy": settings.privacy,
        "answer": snapshot.needs_attention,
        # Only warnings can wait; a critical alarm needs somebody to look.
        "can_wait": snapshot.needs_attention and snapshot.alert_level is AlertLevel.WARNING,
        "faults": [
            {"name": problem_names(language, [name]), "fix": problem_fix(language, name)} for name in snapshot.problems
        ],
        "facts": _facts(language, data),
        "todo": todo,
        "test": _running_test(language, data),
        "note": _note(language, data),
    }


def stopped_overview(language: str, child: str) -> dict[str, Any]:
    """A child whose entry is not loaded: nothing is monitored, and that is said."""
    return {
        "tone": Tone.WARNING.value,
        "headline": text(language, "view_stopped", child=child),
        "detail": text(language, "view_stopped_detail"),
        "monitoring": False,
        "privacy": False,
        "answer": False,
        "can_wait": False,
        "faults": [],
        "facts": [],
        "todo": [],
        "test": None,
        "note": text(language, "view_note"),
    }


def view_labels(language: str) -> dict[str, str]:
    """The words of the card itself."""
    names = (
        "seen", "quiet", "monitoring", "privacy", "live", "no_picture", "offline", "offline_detail", "silent", "loading",
        "none", "start", "open", "on", "off", "settings", "expert", "faults", "failed", "seen_off",
        "nights", "nights_chart", "nights_report", "nights_csv",
        "talk", "talk_send", "talk_cancel", "talk_sending", "talk_sent", "talk_failed", "talk_no_microphone",
    )
    labels = {name: text(language, f"view_label_{name}") for name in names}
    # These seconds are counted in the browser.
    labels["old_picture"] = text(language, "view_label_old_picture", seconds="{seconds}")
    labels["talk_recording"] = text(language, "view_label_talk_recording", seconds="{seconds}")
    return labels
