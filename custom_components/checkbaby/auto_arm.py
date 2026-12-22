"""Switches Monitoring on and off by itself. Pure, no Home Assistant imports.

The danger of any automatic is a night without monitoring that nobody notices.
So the two directions are not symmetric: switching on needs little, and an
unreadable bed sensor counts in favour of it. Switching off happens only if the
automatic itself switched on, nothing is unanswered, and the child has clearly
been awake or out of bed for a while. A choice made by hand always stands until
the next evening, or until the child is put to bed again.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any

from .types import AutoArmMode, ChildState

# In bed: long enough that laying the child down for a moment does not count.
IN_BED_S = 120.0
# A bed that cannot be read reliably for this long is treated like an occupied one.
BED_UNKNOWN_S = 600.0
# Out of bed: a feed or a nappy change at night does not switch off.
EMPTY_S = 900.0
# After this long without the child in bed, the next time counts as a new sleep.
NEW_SLEEP_S = 300.0
# After the scheduled end: awake, attended or out of bed for this long.
UP_S = 600.0

_UP = frozenset({ChildState.AWAKE, ChildState.ATTENDED, ChildState.EMPTY})


class ArmReason(StrEnum):
    """Why the automatic acted; also the suffix of the text that tells it."""

    SCHEDULE = "schedule"
    IN_BED = "in_bed"
    CRYING = "crying"
    BED_UNKNOWN = "bed_unknown"
    CHILD_UP = "child_up"
    BED_EMPTY = "bed_empty"


@dataclass(frozen=True)
class ArmAction:
    """Switch Monitoring on or off."""

    armed: bool
    reason: ArmReason


def window_id(local: datetime, start_min: float, end_min: float) -> str | None:
    """Name the scheduled window `local` lies in, None outside of it.

    The name holds the date of its beginning and both times: changing the
    schedule begins a new window, passing midnight does not.
    """
    minute = local.hour * 60 + local.minute
    if start_min < end_min:
        if not start_min <= minute < end_min:
            return None
        day = local.date()
    elif minute >= start_min:
        day = local.date()
    elif minute < end_min:
        day = local.date() - timedelta(days=1)
    else:
        return None
    return f"{day.isoformat()} {start_min:g}-{end_min:g}"


class AutoArm:
    """Decides when Monitoring switches by itself."""

    def __init__(self) -> None:
        """Start without having done anything."""
        # Monitoring is on because of the automatic, so the automatic may end it.
        self.armed_by_itself = False
        self._mode: AutoArmMode | None = None
        # The scheduled window that was already acted on, also if it was ended by hand.
        self._window: str | None = None
        # This time in bed was already acted on, also if it was ended by hand.
        self._bed_handled = False
        self._bed: bool | None = None
        self._bed_since: float | None = None
        self._out_since: float | None = None
        # Since when the bed has not been reported empty.
        self._maybe_in_bed_since: float | None = None
        self._up_since: float | None = None

    def by_hand(self) -> None:
        """Someone used the switch: that decision stands."""
        self.armed_by_itself = False
        self._bed_handled = True

    def update(
        self,
        mode: AutoArmMode,
        *,
        armed: bool,
        window: str | None,
        in_bed: bool | None,
        state: ChildState,
        unanswered: bool,
        now: float,
    ) -> ArmAction | None:
        """Return what to do now, if anything."""
        if self._mode not in (None, mode):
            # What was decided under another mode says nothing about this one.
            self._bed_handled = False
            self._window = None
        self._mode = mode
        self._follow(in_bed, state, now)
        if not armed:
            self.armed_by_itself = False
        if mode is AutoArmMode.SCHEDULE:
            return self._schedule(window, armed=armed, unanswered=unanswered, now=now)
        if mode is AutoArmMode.IN_BED:
            return self._in_bed(state, armed=armed, unanswered=unanswered, now=now)
        self.armed_by_itself = False
        return None

    def _follow(self, in_bed: bool | None, state: ChildState, now: float) -> None:
        if self._bed_since is None or in_bed is not self._bed:
            self._bed, self._bed_since = in_bed, now
        if in_bed is True:
            if self._out_since is not None and now - self._out_since >= NEW_SLEEP_S:
                self._bed_handled = False
            self._out_since = None
        elif self._out_since is None:
            self._out_since = now
        if in_bed is False:
            self._maybe_in_bed_since = None
        elif self._maybe_in_bed_since is None:
            self._maybe_in_bed_since = now
        if in_bed is False and now - self._bed_since >= NEW_SLEEP_S:
            self._bed_handled = False
        if state in _UP:
            self._up_since = now if self._up_since is None else self._up_since
        else:
            self._up_since = None

    def _on(self, reason: ArmReason) -> ArmAction:
        self.armed_by_itself = True
        return ArmAction(True, reason)

    def _off(self, reason: ArmReason) -> ArmAction:
        self.armed_by_itself = False
        return ArmAction(False, reason)

    def _schedule(self, window: str | None, *, armed: bool, unanswered: bool, now: float) -> ArmAction | None:
        if window is not None:
            if window == self._window:
                return None
            self._window = window
            return None if armed else self._on(ArmReason.SCHEDULE)
        up = self._up_since is not None and now - self._up_since >= UP_S
        if self.armed_by_itself and not unanswered and up:
            return self._off(ArmReason.CHILD_UP)
        return None

    def _in_bed(self, state: ChildState, *, armed: bool, unanswered: bool, now: float) -> ArmAction | None:
        in_state_s = now - (now if self._bed_since is None else self._bed_since)
        if armed:
            if (
                self.armed_by_itself and self._bed is False and in_state_s >= EMPTY_S
                and not unanswered and state in (ChildState.EMPTY, ChildState.ATTENDED)
            ):
                return self._off(ArmReason.BED_EMPTY)
            return None
        if self._bed_handled:
            return None
        reason = None
        if self._bed is not False and state is ChildState.CRYING:
            reason = ArmReason.CRYING
        elif self._bed is True and in_state_s >= IN_BED_S:
            reason = ArmReason.IN_BED
        elif self._bed is None and self._maybe_in_bed_since is not None and now - self._maybe_in_bed_since >= BED_UNKNOWN_S:
            # Also a sensor that keeps dropping out and never stays readable long enough.
            reason = ArmReason.BED_UNKNOWN
        if reason is None:
            return None
        self._bed_handled = True
        return self._on(reason)

    # -- persistence -------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Return what must survive a restart."""
        return {"armed_by_itself": self.armed_by_itself, "window": self._window, "bed_handled": self._bed_handled}

    def restore(self, raw: object) -> None:
        """Take over stored decisions; anything malformed counts as not decided yet."""
        if not isinstance(raw, dict):
            return
        self.armed_by_itself = raw.get("armed_by_itself") is True
        self._bed_handled = raw.get("bed_handled") is True
        window = raw.get("window")
        self._window = window if isinstance(window, str) else None
