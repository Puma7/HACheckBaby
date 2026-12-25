"""Heartbeat of every source. Pure, no Home Assistant imports.

A monitor that fails silently is worse than none: every source that is
expected but stale or unhealthy becomes a named problem.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class _Source:
    max_age_s: float | None
    last_seen: float | None = None
    healthy: bool | None = None
    pending: bool = False
    core: bool = False
    minor: bool = False


class Watchdog:
    """Tracks freshness and health of the expected sources."""

    def __init__(self, started: float, grace_s: float = 120.0) -> None:
        """Start with a grace period in which missing sources are not problems yet."""
        self._started = started
        self._grace_s = grace_s
        self._sources: dict[str, _Source] = {}

    def expect(
        self, name: str, *, max_age_s: float | None = None, core: bool = False, minor: bool = False
    ) -> None:
        """Declare a source. With max_age_s it must report regularly.

        A core source decides whether the child's state is known at all. A minor
        source adds something (a picture, a vital reading); losing it is shown,
        but it is not worth waking anyone unless an alert depends on it.
        """
        existing = self._sources.get(name)
        if existing is None:
            self._sources[name] = _Source(max_age_s=max_age_s, core=core, minor=minor)
        else:
            existing.max_age_s = max_age_s
            existing.core = core
            existing.minor = minor

    def expects(self, name: str) -> bool:
        """True if the source is declared."""
        return name in self._sources

    def forget(self, name: str) -> None:
        """Stop expecting a source."""
        self._sources.pop(name, None)

    def restart_grace(self, now: float) -> None:
        """Begin a new grace period, e.g. after the sleep place changed."""
        self._started = now
        for source in self._sources.values():
            source.last_seen = None
            source.healthy = None
            source.pending = False

    def seen(self, name: str, now: float) -> None:
        """A source reported something."""
        source = self._sources.get(name)
        if source is not None:
            source.last_seen = now

    def require_observation(self, name: str) -> None:
        """Previous observations no longer qualify, even if the source is online."""
        source = self._sources.get(name)
        if source is not None and source.healthy:
            source.pending = True

    def set_healthy(self, name: str, healthy: bool, now: float, *, pending: bool = False) -> None:
        """A source can be online while its observation still needs confirmation."""
        source = self._sources.get(name)
        if source is not None:
            source.healthy = healthy
            source.last_seen = now
            source.pending = pending

    def in_grace(self, now: float) -> bool:
        """True right after start, while sources may not have reported yet."""
        return now - self._started < self._grace_s

    def _is_problem(self, source: _Source, now: float) -> bool:
        if source.healthy is False:
            return True
        if source.max_age_s is None:
            # Health-only source: silence after the grace period is a problem.
            return source.healthy is None and not self.in_grace(now)
        if source.last_seen is None:
            return not self.in_grace(now)
        return not 0 <= now - source.last_seen <= source.max_age_s

    def undecided(self, name: str, now: float) -> bool:
        """True while a source has not reported anything since the start and may still do so."""
        source = self._sources.get(name)
        return source is not None and source.last_seen is None and self.in_grace(now)

    def waiting(self, now: float) -> list[str]:
        """Sources that are no problem yet but have not proved that they work either."""
        return sorted(
            name for name, source in self._sources.items()
            if (source.pending or source.last_seen is None) and not self._is_problem(source, now)
        )

    def problems(self, now: float) -> list[str]:
        """Names of all sources that are unhealthy, stale or missing."""
        return sorted(name for name, source in self._sources.items() if self._is_problem(source, now))

    def minor(self, name: str) -> bool:
        """True if losing this source is a hint, not a warning."""
        source = self._sources.get(name)
        return source is not None and source.minor

    def usable(self, now: float) -> bool:
        """True while every core source works, so that the child's state can be told.

        Grace delays warnings, but does not prove that the monitor works. A minor
        source that waits for its confirmation takes nothing away from the others.
        """
        return all(
            not source.pending and source.last_seen is not None and not self._is_problem(source, now)
            for source in self._sources.values() if source.core
        )

    def ready(self, now: float) -> bool:
        """Require actual observations, including optional configured sources, for a test."""
        return not self.problems(now) and not self.waiting(now)
