"""Sleep sessions, wake-ups and crying time. Pure, no Home Assistant imports."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, TypeVar

from .types import ChildState

# A new sleep that starts this soon after the last one continues that session.
MERGE_GAP_S = 20 * 60.0
MAX_SESSIONS = 500
MAX_INTERVALS = 2000

_SLEEPING = (ChildState.ASLEEP, ChildState.RESTLESS)
_ENDS_SLEEP = (ChildState.AWAKE, ChildState.CRYING, ChildState.EMPTY, ChildState.ATTENDED, ChildState.UNKNOWN)


@dataclass
class Interval:
    """A stretch of time; `end` is None while it lasts."""

    start: float
    end: float | None = None


@dataclass
class SleepSession:
    """One sleep phase; `end` is None while it lasts."""

    start: float
    end: float | None = None
    mode: str = "night"
    place: str | None = None
    # When the child was awake for a short while within the phase.
    gaps: list[Interval] = field(default_factory=list[Interval])

    def stretches(self, since: float, until: float) -> list[float]:
        """Seconds of each uninterrupted sleep of this phase within the window."""
        end = until if self.end is None else self.end
        lengths: list[float] = []
        cursor = self.start
        for gap in self.gaps:
            lengths.append(_overlap(cursor, min(gap.start, end), since, until))
            cursor = max(cursor, end if gap.end is None else gap.end)
        lengths.append(_overlap(cursor, end, since, until))
        return [length for length in lengths if length > 0]


def _overlap(start: float, end: float, since: float, until: float) -> float:
    return max(0.0, min(end, until) - max(start, since))


_Span = TypeVar("_Span", SleepSession, Interval)


def _past(intervals: list[_Span], observed: float | None, resumed_at: float) -> list[_Span]:
    """Keep prior dates intact and count overlapping legacy intervals only once."""
    past: list[_Span] = []
    cursor = -math.inf
    for span in sorted(intervals, key=lambda item: item.start):
        end = span.end if span.end is not None else observed
        if end is None or not math.isfinite(span.start) or not math.isfinite(end):
            continue
        span.start = max(span.start, cursor)
        span.end = min(end, resumed_at)
        if span.start < span.end:
            past.append(span)
            cursor = span.end
    return past


class SleepLog:
    """Records when the child slept, woke and cried."""

    def __init__(self) -> None:
        """Start empty."""
        self.sessions: list[SleepSession] = []
        self.wakeups: list[float] = []
        self.crying: list[Interval] = []
        # When a coughing bout began (Frigate's audio label went on).
        self.coughs: list[float] = []
        self._interrupted = False

    def interrupt(self, last: Any, *, resumed_at: float = math.inf) -> None:
        """Close at the last observation and reserve the resumed timeline for fresh data."""
        self._interrupted = True
        observed = last if isinstance(last, (float, int)) and math.isfinite(last) else None
        self.sessions = _past(self.sessions, observed, resumed_at)
        self.crying = _past(self.crying, observed, resumed_at)
        self.wakeups = [t for t in self.wakeups if math.isfinite(t) and t <= resumed_at]
        self.coughs = [t for t in self.coughs if math.isfinite(t) and t <= resumed_at]

    @property
    def current(self) -> SleepSession | None:
        """The open sleep session, if the child is asleep."""
        if self.sessions and self.sessions[-1].end is None:
            return self.sessions[-1]
        return None

    def on_state(
        self, previous: ChildState, new: ChildState, now: float, *, mode: str, place: str | None
    ) -> None:
        """Update the log for a state change."""
        if new is ChildState.CRYING and previous is not ChildState.CRYING:
            self.crying.append(Interval(now))
            del self.crying[:-MAX_INTERVALS]
        elif previous is ChildState.CRYING and new is not ChildState.CRYING:
            if self.crying and self.crying[-1].end is None:
                self.crying[-1].end = now

        if new is ChildState.UNKNOWN:
            self._interrupted = True
        if new is ChildState.ASLEEP and self.current is None:
            last = self.sessions[-1] if self.sessions else None
            if (not self._interrupted and last is not None and last.place == place
                    and last.end is not None and 0 <= now - last.end < MERGE_GAP_S):
                last.gaps.append(Interval(last.end, now))
                last.end = None
            else:
                self.sessions.append(SleepSession(start=now, mode=mode, place=place))
                del self.sessions[:-MAX_SESSIONS]
            self._interrupted = False
        elif new in _ENDS_SLEEP and self.current is not None:
            self.current.end = now
            if previous in _SLEEPING and new in (ChildState.AWAKE, ChildState.CRYING):
                self.wakeups.append(now)
                del self.wakeups[:-MAX_INTERVALS]

    def asleep_since(self) -> float | None:
        """Start of the open session."""
        return self.current.start if self.current else None

    def slept_between(self, since: float, until: float) -> float:
        """Seconds asleep within the window."""
        return sum(sum(session.stretches(since, until)) for session in self.sessions)

    def cried_between(self, since: float, until: float) -> float:
        """Seconds of crying within the window."""
        total = 0.0
        cursor = since
        for interval in self.crying:
            end = min(interval.end if interval.end is not None else until, until)
            total += max(0.0, end - max(interval.start, cursor))
            cursor = max(cursor, end)
        return total

    def cough(self, now: float) -> None:
        """A coughing bout began."""
        self.coughs.append(now)
        del self.coughs[:-MAX_INTERVALS]

    def coughs_between(self, since: float, until: float) -> int:
        """Number of coughing bouts that began within the window."""
        return sum(1 for moment in self.coughs if since <= moment <= until)

    def wakeups_between(self, since: float, until: float) -> int:
        """Number of times the child woke within the window."""
        return sum(1 for moment in self.wakeups if since <= moment <= until)

    def awake_since(self) -> float | None:
        """When the last sleep ended, while the child is not asleep."""
        if not self.sessions or self.sessions[-1].end is None:
            return None
        return self.sessions[-1].end

    def last_session_seconds(self) -> float | None:
        """Seconds asleep in the most recent finished session."""
        for session in reversed(self.sessions):
            if session.end is not None:
                return sum(session.stretches(session.start, session.end))
        return None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable copy."""
        return {
            "sessions": [
                {
                    "start": s.start, "end": s.end, "mode": s.mode, "place": s.place,
                    "gaps": [[gap.start, gap.end] for gap in s.gaps],
                }
                for s in self.sessions
            ],
            "wakeups": list(self.wakeups),
            "crying": [[interval.start, interval.end] for interval in self.crying],
            "coughs": list(self.coughs),
        }

    def restore(self, raw: dict[str, Any] | None) -> None:
        """Take over stored data; malformed entries are dropped."""
        if not raw:
            return
        for item in raw.get("sessions", []):
            try:
                end = item.get("end")
                self.sessions.append(
                    SleepSession(
                        start=float(item["start"]),
                        end=None if end is None else float(end),
                        mode=str(item.get("mode", "night")),
                        place=item.get("place"),
                        gaps=[Interval(float(start), float(stop)) for start, stop in item.get("gaps", ())],
                    )
                )
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
        for moment in raw.get("wakeups", []):
            try:
                self.wakeups.append(float(moment))
            except (TypeError, ValueError):
                continue
        coughs = raw.get("coughs")
        for moment in coughs if isinstance(coughs, list) else []:
            try:
                self.coughs.append(float(moment))
            except (TypeError, ValueError):
                continue
        for interval in raw.get("crying", []):
            try:
                start, end = interval
                self.crying.append(Interval(float(start), None if end is None else float(end)))
            except (TypeError, ValueError):
                continue
