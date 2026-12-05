"""How well each vital source covered the child's sleep. Pure, no Home Assistant imports.

The plan is to run the radar and the vital engine in shadow mode for two weeks
and then decide, source by source, whether it may raise the breathing-movement
alert. That decision needs numbers: how much of the sleep a source had a
usable reading, how often it dropped out, and how often the rule would have
fired. This log keeps them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

MAX_ENTRIES = 2000


def _overlap(start: float, end: float, since: float, until: float) -> float:
    return max(0.0, min(end, until) - max(start, since))


@dataclass
class _Source:
    """Stretches of sleep in which one source had no usable reading."""

    # [start, end]; end is None while the gap lasts.
    gaps: list[list[float | None]] = field(default_factory=list[list[float | None]])
    # [start, end] of the sleep this source was watched in.
    watched: list[list[float | None]] = field(default_factory=list[list[float | None]])

    def mark(self, ok: bool, now: float) -> None:
        """Open or end a gap as the reading turns unusable or usable."""
        in_gap = bool(self.gaps) and self.gaps[-1][1] is None
        if not ok and not in_gap:
            self.gaps.append([now, None])
            del self.gaps[:-MAX_ENTRIES]
        elif ok and in_gap:
            self.gaps[-1][1] = now

    def close(self, now: float) -> None:
        for intervals in (self.gaps, self.watched):
            if intervals and intervals[-1][1] is None:
                intervals[-1][1] = now


class VitalLog:
    """Records, per vital source, the gaps in its readings while the child sleeps."""

    def __init__(self) -> None:
        """Start empty."""
        self._sources: dict[str, _Source] = {}
        # [moment, shadow] of every breathing-movement alert that was raised.
        self.hints: list[tuple[float, bool]] = []
        # The latest update; after a restart the time since then is a gap.
        self._last: float | None = None

    def update(self, sleeping: bool | None, usable: dict[str, bool], now: float) -> None:
        """Feed whether the child sleeps and which vital sources are usable right now.

        `sleeping` None means the state is not known (just after a restart):
        stretches that are open stay open and only their gaps follow the
        readings, none is started or ended.
        """
        self._last = now
        for name, source in self._sources.items():
            if sleeping is False or name not in usable:
                source.close(now)
        if not sleeping:
            if sleeping is None:
                for name, ok in usable.items():
                    known = self._sources.get(name)
                    if known is not None and known.watched and known.watched[-1][1] is None:
                        known.mark(ok, now)
            return
        for name, ok in usable.items():
            source = self._sources.setdefault(name, _Source())
            if not source.watched or source.watched[-1][1] is not None:
                source.watched.append([now, None])
                del source.watched[:-MAX_ENTRIES]
            source.mark(ok, now)

    def hint(self, now: float, *, shadow: bool) -> None:
        """A breathing-movement alert was raised (or only recorded, in shadow mode)."""
        self.hints.append((now, shadow))
        del self.hints[:-MAX_ENTRIES]

    def summary(self, since: float, until: float) -> dict[str, Any]:
        """Per source: watched sleep, share with a usable reading, dropouts, longest dropout."""
        sources: dict[str, Any] = {}
        for name, source in sorted(self._sources.items()):
            watched = sum(
                _overlap(float(start or 0.0), end if end is not None else until, since, until)
                for start, end in source.watched
            )
            if watched <= 0:
                continue
            gaps = [
                _overlap(float(start or 0.0), end if end is not None else until, since, until)
                for start, end in source.gaps
            ]
            gaps = [gap for gap in gaps if gap > 0]
            sources[name] = {
                "watched_seconds": round(watched),
                "usable_percent": round(100.0 * max(0.0, watched - sum(gaps)) / watched),
                "dropouts": len(gaps),
                "longest_dropout_seconds": round(max(gaps, default=0.0)),
            }
        hints = [shadow for moment, shadow in self.hints if since <= moment <= until]
        return {
            "sources": sources,
            "breathing_hints": len(hints),
            "breathing_hints_shadow": sum(1 for shadow in hints if shadow),
        }

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable copy."""
        return {
            "sources": {
                name: {"gaps": source.gaps, "watched": source.watched} for name, source in self._sources.items()
            },
            "hints": [[moment, shadow] for moment, shadow in self.hints],
            "last": self._last,
        }

    def restore(self, raw: dict[str, Any] | None) -> None:
        """Take over stored data; malformed entries are dropped.

        A stretch that was open stays open: while Home Assistant was down no
        source had a usable reading, so a gap is opened at the last update
        (if none is open), and the next update ends the stretch if the child
        is no longer asleep.
        """
        if not isinstance(raw, dict):
            return
        last = raw.get("last")
        last = float(last) if isinstance(last, (int, float)) else None
        sources = raw.get("sources")
        for name, item in (sources if isinstance(sources, dict) else {}).items():
            source = _Source()
            for target, key in ((source.gaps, "gaps"), (source.watched, "watched")):
                stored = item.get(key) if isinstance(item, dict) else None
                for interval in stored if isinstance(stored, list) else []:
                    try:
                        start, end = interval
                        target.append([float(start), None if end is None else float(end)])
                    except (TypeError, ValueError):
                        continue
            if last is not None and source.watched and source.watched[-1][1] is None:
                source.mark(False, last)
            self._sources[str(name)] = source
        self._last = last
        hints = raw.get("hints")
        for entry in hints if isinstance(hints, list) else []:
            try:
                moment, shadow = entry
                self.hints.append((float(moment), bool(shadow)))
            except (TypeError, ValueError):
                continue
