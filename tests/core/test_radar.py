"""How CheckBaby reads a vital radar such as the MR60BHA2."""

from __future__ import annotations

import pytest

from custom_components.checkbaby.radar import (
    ENTER_S,
    LEAVE_S,
    BedWindow,
    breathing_rate,
    heart_rate,
    in_window,
    is_low,
    parse_vital_status,
)


@pytest.mark.parametrize(
    ("rate", "someone_in_bed", "expected"),
    [
        (None, True, None),
        (float("nan"), True, None),
        (float("inf"), True, None),
        (-1.0, True, None),
        # The module publishes 0 only when it sees nobody: no reading, unless another source sees the child in bed.
        (0.0, False, None),
        (0.0, True, 0.0),
        # 1.0 is what it shows for minutes after losing the chest.
        (1.0, True, None),
        (4.9, True, None),
        (5.0, False, 5.0),
        (42.0, False, 42.0),
    ],
)
def test_breathing_rate(rate: float | None, someone_in_bed: bool, expected: float | None) -> None:
    assert breathing_rate(rate, someone_in_bed=someone_in_bed) == expected


@pytest.mark.parametrize(
    ("rate", "someone_in_bed", "expected"),
    [
        (None, True, None),
        # Switched on, the 1.0 of a radar that sees no breathing counts like 0.
        (1.0, True, 0.0),
        (4.9, True, 0.0),
        (1.0, False, None),
        (0.0, True, 0.0),
        (5.0, True, 5.0),
    ],
)
def test_low_rate_as_no_breathing(rate: float | None, someone_in_bed: bool, expected: float | None) -> None:
    assert breathing_rate(rate, someone_in_bed=someone_in_bed, low_is_no_breathing=True) == expected


@pytest.mark.parametrize(
    ("rate", "expected"),
    [(None, False), (float("nan"), False), (0.0, False), (1.0, True), (4.9, True), (5.0, False)],
)
def test_is_low(rate: float | None, expected: bool) -> None:
    assert is_low(rate) is expected


@pytest.mark.parametrize(
    ("rate", "expected"),
    [
        (None, None),
        (float("nan"), None),
        (0.0, None),
        (1.0, None),
        (29.9, None),
        (30.0, 30.0),
        (128.0, 128.0),
        (220.0, 220.0),
        (220.1, None),
    ],
)
def test_heart_rate(rate: float | None, expected: float | None) -> None:
    assert heart_rate(rate) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("periodic", (True, True, False)),
        ("  Breathing ", (True, True, False)),
        ("gross_motion", (True, False, True)),
        ("no_motion", (True, False, False)),
        ("bed_empty", (False, False, False)),
        ("unusable", (False, False, False)),
        (None, (False, False, False)),
    ],
)
def test_parse_vital_status(raw: str | None, expected: tuple[bool, bool, bool]) -> None:
    assert parse_vital_status(raw) == expected


@pytest.mark.parametrize(
    ("distance", "expected"),
    [
        (None, None),
        (float("nan"), None),
        (float("inf"), None),
        (0.0, False),
        (19.0, False),
        (20.0, True),
        (75.0, True),
        (120.0, True),
        (121.0, False),
    ],
)
def test_in_window(distance: float | None, expected: bool | None) -> None:
    assert in_window(distance, 20.0, 120.0) is expected


def test_bed_window_counts_in_bed_at_once_after_start_and_waits_before_empty() -> None:
    window = BedWindow(20.0, 120.0)
    assert window.update(None, 0.0) is None
    assert window.update(60.0, 1.0) is True

    # A short look elsewhere (turning over, a parent leaning in) changes nothing.
    assert window.update(250.0, 2.0) is True
    assert window.update(60.0, 2.0 + LEAVE_S - 1) is True
    assert window.update(0.0, 100.0) is True
    assert window.update(0.0, 100.0 + LEAVE_S - 1) is True
    assert window.update(0.0, 100.0 + LEAVE_S) is False

    # Back in bed takes ENTER_S without a break.
    assert window.update(60.0, 200.0) is False
    assert window.update(60.0, 200.0 + ENTER_S - 1) is False
    assert window.update(60.0, 200.0 + ENTER_S) is True


def test_bed_window_never_calls_a_silent_bed_empty() -> None:
    window = BedWindow(20.0, 120.0)
    # An empty bed right after start is not believed at once either.
    assert window.update(0.0, 0.0) is None
    assert window.update(0.0, LEAVE_S - 1) is None
    assert window.update(0.0, LEAVE_S) is False
    window = BedWindow(20.0, 120.0)
    assert window.update(60.0, 0.0) is True
    # The radar falls silent: unknown, not empty.
    assert window.update(None, 1.0) is None
    assert window.update(None, 1000.0) is None
    # When it speaks again, the old answer still holds until the new one has lasted.
    assert window.update(0.0, 1001.0) is True
