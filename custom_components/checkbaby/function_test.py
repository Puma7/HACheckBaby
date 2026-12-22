"""The guided function test. Pure, no Home Assistant imports.

A monitor that is set up once and never tried again can fail without anyone
noticing: a phone that lost its permission for critical alerts, a camera that
lost its sound, a Frigate update that dropped "crying" from the list. The
function test walks through the chain end to end, and a reminder asks for it
again after some weeks.

Steps, all within DURATION_S after the start:

- sound: a new sound level (a changed value, not one read again) reached
  CheckBaby after the start. Not applicable only if the sleep place has no
  sound level at all (only a crying sensor).
- crying: crying or screaming began after the start, from a recording played
  next to the camera. This is the only proof that the detection itself works;
  crying that was already on when the test started does not count.
- push_seen: the test alert, sent at the start, was answered with "Seen" on a
  phone. This proves that a push arrived and that someone could act on it.
- no_problems: when the test ends, the watchdog reports no problem.

The test ends as soon as the first three have passed, or when the time is up.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

DURATION_S = 300.0
DAY_S = 86400.0
STEPS = ("sound", "crying", "push_seen", "no_problems")


@dataclass
class FunctionTest:
    """Runs the test and remembers when it last passed."""

    created: float
    started: float | None = None
    steps: dict[str, bool | None] = field(default_factory=dict[str, bool | None])
    last_run: float | None = None
    last_passed: float | None = None
    last_steps: dict[str, bool | None] = field(default_factory=dict[str, bool | None])

    @property
    def running(self) -> bool:
        """True while a test is in progress."""
        return self.started is not None

    def start(self, now: float) -> None:
        """Begin a test; a running one starts over."""
        self.started = now
        self.steps = {step: False for step in STEPS}

    def seen(self) -> None:
        """Someone answered the test alert with "Seen"."""
        if self.running:
            self.steps["push_seen"] = True

    def change_place(self) -> None:
        """Another sleep place is active: what the old one heard proves nothing about it."""
        if self.running:
            self.steps["sound"] = self.steps["crying"] = False

    def update(
        self,
        now: float,
        *,
        sound_expected: bool,
        crying_expected: bool = True,
        level_changed: float | None,
        crying_since: float | None,
        problems: bool,
    ) -> dict[str, Any] | None:
        """Advance the test; return the result once it has ended.

        `level_changed` is when the sound level last took a new value,
        `crying_since` when the current crying began (None while there is none).
        """
        if self.started is None:
            return None
        if not sound_expected:
            self.steps["sound"] = None
        elif level_changed is not None and level_changed >= self.started:
            self.steps["sound"] = True
        if not crying_expected:
            self.steps["crying"] = None
        elif crying_since is not None and crying_since >= self.started:
            self.steps["crying"] = True
        done = all(self.steps[step] is not False for step in ("sound", "crying", "push_seen"))
        if not done and now - self.started < DURATION_S:
            return None
        self.steps["no_problems"] = not problems
        passed = all(value is not False for value in self.steps.values())
        self.last_run = now
        self.last_steps = dict(self.steps)
        if passed:
            self.last_passed = now
        result = {"passed": passed, "steps": dict(self.steps), "seconds": round(now - self.started)}
        self.started = None
        self.steps = {}
        return result

    def due(self, now: float, every_days: float) -> bool:
        """True if a reminder is set and the last passed test (or the setup) is longer ago."""
        if every_days <= 0:
            return False
        since = self.last_passed if self.last_passed is not None else self.created
        return now - since >= every_days * DAY_S

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable copy. A running test is not kept over a restart."""
        return {
            "created": self.created,
            "last_run": self.last_run,
            "last_passed": self.last_passed,
            "last_steps": dict(self.last_steps),
        }

    def restore(self, raw: dict[str, Any] | None) -> None:
        """Take over stored data; malformed values are dropped."""
        if not isinstance(raw, dict):
            return
        for name in ("created", "last_run", "last_passed"):
            value = raw.get(name)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                setattr(self, name, float(value))
        steps = raw.get("last_steps")
        if isinstance(steps, dict):
            self.last_steps = {
                str(name): None if value is None else bool(value) for name, value in steps.items() if name in STEPS
            }
