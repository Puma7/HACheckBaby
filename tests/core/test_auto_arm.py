"""Monitoring switches by itself: easily on, carefully off."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest

from custom_components.checkbaby.auto_arm import (
    BED_UNKNOWN_S,
    EMPTY_S,
    IN_BED_S,
    NEW_SLEEP_S,
    UP_S,
    ArmAction,
    ArmReason,
    AutoArm,
    window_id,
)
from custom_components.checkbaby.types import AutoArmMode, ChildState

EVENING, MORNING = 19 * 60, 7 * 60


class Home:
    """A child, a bed and the switch, driven second by second."""

    def __init__(self, mode: AutoArmMode, auto: AutoArm | None = None) -> None:
        self.auto = auto or AutoArm()
        self.now = 0.0
        self.armed = False
        self.facts: dict[str, Any] = {
            "mode": mode, "window": None, "in_bed": None, "state": ChildState.AWAKE, "unanswered": False,
        }  # fmt: skip

    def after(self, seconds: float, **facts: Any) -> list[ArmAction]:
        """Something changes, then time passes."""
        self.facts.update(facts)
        actions = []
        for _ in range(int(seconds // 10) + 1):
            mode = self.facts["mode"]
            rest = {key: value for key, value in self.facts.items() if key != "mode"}
            action = self.auto.update(mode, armed=self.armed, now=self.now, **rest)
            if action is not None:
                self.armed = action.armed
                actions.append(action)
            self.now += 10
        return actions

    def switch(self, armed: bool) -> None:
        """Somebody uses the switch."""
        self.armed = armed
        self.auto.by_hand()


@pytest.mark.parametrize(
    ("local", "start", "end", "expected"),
    [
        ("2026-12-22 18:59", EVENING, MORNING, None),
        ("2026-12-22 19:00", EVENING, MORNING, "2026-12-22 1140-420"),
        ("2026-12-23 06:59", EVENING, MORNING, "2026-12-22 1140-420"),
        ("2026-12-23 07:00", EVENING, MORNING, None),
        ("2026-12-22 12:30", 12 * 60, 14 * 60, "2026-12-22 720-840"),
        ("2026-12-22 14:00", 12 * 60, 14 * 60, None),
    ],
)
def test_window_is_named_after_its_evening(local: str, start: float, end: float, expected: str | None) -> None:
    assert window_id(datetime.fromisoformat(local), start, end) == expected


def test_off_does_nothing() -> None:
    home = Home(AutoArmMode.OFF)
    assert home.after(3600, window="a", in_bed=True, state=ChildState.ASLEEP) == []


def test_schedule_covers_the_night_and_ends_when_the_child_is_up() -> None:
    home = Home(AutoArmMode.SCHEDULE)
    assert home.after(600) == []
    assert home.after(3600, window="tonight", state=ChildState.ASLEEP) == [ArmAction(True, ArmReason.SCHEDULE)]
    # The scheduled time is over, but the child sleeps on: Monitoring stays on.
    assert home.after(3600, window=None) == []
    # Nor does it end while nobody knows, or while the child cries.
    assert home.after(UP_S * 2, state=ChildState.UNKNOWN) == []
    assert home.after(UP_S * 2, state=ChildState.CRYING) == []
    assert home.after(UP_S - 60, state=ChildState.AWAKE) == []
    assert home.after(UP_S - 60, state=ChildState.ASLEEP) == []
    # An unanswered alert keeps it on, however long the child has been up.
    assert home.after(UP_S * 2, state=ChildState.ATTENDED, unanswered=True) == []
    assert home.after(10, unanswered=False) == [ArmAction(False, ArmReason.CHILD_UP)]
    assert home.after(3600) == []


def test_a_choice_by_hand_stands_until_the_next_evening() -> None:
    home = Home(AutoArmMode.SCHEDULE)
    home.after(60, window="monday")
    home.switch(False)
    assert home.after(3600) == []
    assert home.after(3600, window=None) == []
    assert home.after(60, window="tuesday") == [ArmAction(True, ArmReason.SCHEDULE)]
    # Switched on by hand (again): the automatic does not switch it off.
    home.switch(True)
    assert home.after(UP_S * 2, window=None, state=ChildState.AWAKE) == []
    assert home.armed


def test_schedule_leaves_monitoring_alone_that_is_already_on() -> None:
    home = Home(AutoArmMode.SCHEDULE)
    home.switch(True)
    assert home.after(60, window="monday") == []
    assert home.after(UP_S * 2, window=None, state=ChildState.EMPTY) == []


def test_in_bed_switches_on_after_two_minutes_and_off_when_the_bed_stays_empty() -> None:
    home = Home(AutoArmMode.IN_BED)
    home.after(60, in_bed=False, state=ChildState.EMPTY)
    assert home.after(IN_BED_S - 20, in_bed=True, state=ChildState.AWAKE) == []
    assert home.after(60) == [ArmAction(True, ArmReason.IN_BED)]
    # A feed at night.
    assert home.after(EMPTY_S - 60, in_bed=False, state=ChildState.EMPTY) == []
    assert home.after(3600, in_bed=True, state=ChildState.ASLEEP) == []
    # A bed that cannot be read is not an empty one, and an open alert keeps it on.
    assert home.after(EMPTY_S * 2, in_bed=None, state=ChildState.UNKNOWN) == []
    assert home.after(EMPTY_S * 2, in_bed=False, state=ChildState.EMPTY, unanswered=True) == []
    assert home.after(10, unanswered=False) == [ArmAction(False, ArmReason.BED_EMPTY)]


def test_crying_in_bed_switches_on_at_once() -> None:
    home = Home(AutoArmMode.IN_BED)
    home.after(60, in_bed=False, state=ChildState.EMPTY)
    assert home.after(60, state=ChildState.CRYING) == []  # crying elsewhere: the bed is empty
    assert home.after(0, in_bed=True) == [ArmAction(True, ArmReason.CRYING)]


def test_switched_off_in_bed_stays_off_until_the_next_sleep() -> None:
    home = Home(AutoArmMode.IN_BED)
    home.after(IN_BED_S + 20, in_bed=True)
    home.switch(False)
    assert home.after(3600) == []
    # Out for a moment is not a new sleep.
    assert home.after(NEW_SLEEP_S - 60, in_bed=False) == []
    assert home.after(3600, in_bed=True) == []
    # A stretch in which the bed cannot be read does not count against a new sleep either.
    assert home.after(NEW_SLEEP_S + 60, in_bed=None) == []
    assert home.after(IN_BED_S + 20, in_bed=True) == [ArmAction(True, ArmReason.IN_BED)]
    home.switch(False)
    home.after(NEW_SLEEP_S + 60, in_bed=False)
    assert home.after(IN_BED_S + 20, in_bed=True) == [ArmAction(True, ArmReason.IN_BED)]


@pytest.mark.parametrize("flapping", [False, True])
def test_a_bed_that_cannot_be_read_counts_as_occupied(flapping: bool) -> None:
    home = Home(AutoArmMode.IN_BED)
    home.after(60, in_bed=False, state=ChildState.EMPTY)
    actions = []
    for turn in range(int(BED_UNKNOWN_S // 60) + 2):
        actions += home.after(50, in_bed=True if flapping and turn % 2 else None, state=ChildState.UNKNOWN)
    assert actions == [ArmAction(True, ArmReason.BED_UNKNOWN)]


def test_another_mode_starts_afresh() -> None:
    home = Home(AutoArmMode.SCHEDULE)
    home.after(60, window="monday")
    home.switch(False)
    # In bed right now, and never switched off in this mode.
    assert home.after(IN_BED_S + 20, mode=AutoArmMode.IN_BED, in_bed=True) == [ArmAction(True, ArmReason.IN_BED)]
    home.switch(False)
    assert home.after(60, mode=AutoArmMode.OFF) == []
    assert home.after(0, mode=AutoArmMode.SCHEDULE) == [ArmAction(True, ArmReason.SCHEDULE)]


def test_a_restart_keeps_every_decision() -> None:
    home = Home(AutoArmMode.SCHEDULE)
    home.after(60, window="monday")
    restored = AutoArm()
    restored.restore(home.auto.to_dict())
    later = Home(AutoArmMode.SCHEDULE, restored)
    later.armed = True
    assert later.after(60, window="monday", state=ChildState.ASLEEP) == []
    assert later.after(UP_S + 60, window=None, state=ChildState.AWAKE) == [ArmAction(False, ArmReason.CHILD_UP)]


@pytest.mark.parametrize("raw", [None, [], {"armed_by_itself": "yes", "window": 3, "bed_handled": 1}])
def test_malformed_storage_is_no_decision(raw: object) -> None:
    auto = AutoArm()
    auto.restore(raw)
    assert auto.to_dict() == {"armed_by_itself": False, "window": None, "bed_handled": False}
