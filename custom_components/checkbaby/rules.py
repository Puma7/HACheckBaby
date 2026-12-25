"""Deterministic alert rules: which alerts the signals call for right now. Pure.

The result is the full list of rule-based alerts that should be active. The
monitor raises those and clears rule-based alerts that are no longer listed.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
import math
from typing import Any

from .alerts import AlertManager
from .climate import climate_level, humidity_outside
from .profiles import AgeProfile
from .settings import Settings, left_bed_alert_applies
from .signals import Signals
from .types import AlertKind, AlertLevel, ChildState, VitalFusion

RULE_KINDS = frozenset(
    {
        AlertKind.CRYING,
        AlertKind.NO_BREATHING,
        AlertKind.LEFT_BED,
        AlertKind.BED_EMPTY_UNSEEN,
        AlertKind.PET_IN_BED,
        AlertKind.CLIMATE,
        AlertKind.HUMIDITY,
        AlertKind.SMOKE,
        AlertKind.MONITORING_FAILURE,
        AlertKind.INTERNET_DOWN,
    }
)

# A monitoring failure that lasts this long while armed becomes critical.
FAILURE_CRITICAL_S = 300.0
# The room must be outside its range this long before it is mentioned.
CLIMATE_HOLD_S = 600.0


@dataclass(frozen=True)
class Desired:
    """An alert that should be active."""

    kind: AlertKind
    level: AlertLevel
    detail: dict[str, Any] = field(default_factory=dict[str, Any])
    shadow: bool = False
    # For an alert with several causes: those present, those nobody has
    # acknowledged, and whether all of it has been acknowledged at this level.
    causes: frozenset[str] = frozenset()
    fresh: frozenset[str] = frozenset()
    known: bool = False


class Durations:
    """Remembers since when named conditions have been true."""

    def __init__(self) -> None:
        """Start with no condition held."""
        self._since: dict[str, float] = {}

    def held(self, key: str, active: bool, now: float) -> float:
        """Return how long the condition has been true without a break."""
        if not active:
            self._since.pop(key, None)
            return 0.0
        return now - self._since.setdefault(key, now)

    def each(self, group: str, names: Iterable[str], now: float) -> dict[str, float]:
        """Return how long each named member of a group has been there without a break."""
        present = {f"{group}:{name}": name for name in names}
        for key in [key for key in self._since if key.startswith(f"{group}:") and key not in present]:
            del self._since[key]
        return {name: self.held(key, True, now) for key, name in present.items()}

    def to_dict(self) -> dict[str, float]:
        """Return what must survive a restart."""
        return dict(self._since)

    def restore(self, raw: Any, gap_s: float, now: float) -> None:
        """Take over stored conditions. Time without observation (`gap_s`) does not count."""
        if not isinstance(raw, dict):
            return
        for key, since in raw.items():
            if isinstance(since, (int, float)) and math.isfinite(since):
                self._since[str(key)] = min(now, since + gap_s)


@dataclass
class RuleContext:
    """Everything the rules look at."""

    signals: Signals
    settings: Settings
    profile: AgeProfile
    state: ChildState
    alerts: AlertManager
    durations: Durations
    problems: list[str]
    # Problems that are only a hint: a lost picture, or a vital source nobody alerts on.
    minor_problems: frozenset[str]
    left_unattended: bool
    now: float
    # Problems from before a restart whose sources have not reported yet.
    waiting: frozenset[str] = frozenset()
    # Crying lost its source, and quiet is not confirmed: an alert goes on, a loud room raises one.
    crying_held: bool = False


def no_breathing_movement(ctx: RuleContext) -> list[str] | None:
    """Return the sources that report no sign of life, or None if the rule does not hold.

    Holds only when a usable source that has seen the child breathe now sees
    neither breathing nor movement for the configured time, with no large
    movement in between. Sources that are not usable never count as "no
    movement", and "all" means all sources that are usable right now.
    """
    signals = ctx.signals
    if signals.presence is False or ctx.state in (ChildState.ATTENDED, ChildState.EMPTY):
        return None
    # A sign of life vetoes the hint only while it is plausibly live: an ON whose
    # OFF was lost must not silence it for the rest of the night.
    if any(flag.active and not flag.stuck(ctx.now) for flag in (signals.motion, signals.crying, signals.scream)):
        return None
    quiet = {name: reading.quiet_for(ctx.now, signals.last_gross) for name, reading in signals.vitals.items()}
    usable = {name: seconds for name, seconds in quiet.items() if seconds is not None}
    if not usable:
        return None
    silent = sorted(name for name, seconds in usable.items() if seconds >= ctx.settings.no_breathing_s)
    if not silent:
        return None
    if ctx.settings.vital_fusion is VitalFusion.ALL and len(silent) < len(usable):
        return None
    return silent


def monitoring_failure(ctx: RuleContext) -> Desired | None:
    """One alert for everything that is wrong with the monitor itself.

    It becomes critical once the monitor has been impaired long enough. After
    somebody acknowledged it as critical, a further failure starts as a warning
    of its own instead of a full alarm for what may be a short dropout.
    """
    now = ctx.now
    alert = ctx.alerts.active.get(AlertKind.MONITORING_FAILURE)
    serious = [name for name in ctx.problems if name not in ctx.minor_problems]
    failing = frozenset(serious) | ctx.waiting
    failure_for = ctx.durations.held("failure", bool(failing), now)
    ages = ctx.durations.each("failure", failing, now)
    if not serious:
        if ctx.waiting and alert is not None:
            # Before the restart it was there, and nothing says that it is over.
            return Desired(
                AlertKind.MONITORING_FAILURE, alert.level, alert.detail, causes=failing, known=alert.acked
            )
        if not ctx.problems:
            return None
        return Desired(AlertKind.MONITORING_FAILURE, AlertLevel.INFO, {"problems": list(ctx.problems)})
    fresh: frozenset[str] = frozenset()
    known = False
    if alert is not None and alert.covered:
        fresh = alert.uncovered(serious, now, ctx.alerts.times.cooldown_s)
        accepted = alert.covered_critical - fresh
        rest = [name for name in serious if name not in accepted and not alert.quiet(name, now)]
        if accepted and rest:
            failure_for = max(ages[name] for name in rest)
        known = not fresh and (not rest or failure_for < FAILURE_CRITICAL_S)
    level = AlertLevel.CRITICAL if failure_for >= FAILURE_CRITICAL_S else AlertLevel.WARNING
    return Desired(
        AlertKind.MONITORING_FAILURE,
        level,
        {"problems": list(ctx.problems)},
        causes=failing,
        fresh=fresh,
        known=known,
    )


def room_for(ctx: RuleContext, key: str, outside: bool) -> float:
    """Return how long a room value has been outside its range; a short gap in it does not start anew."""
    ctx.durations.held(f"{key}_lost", False, ctx.now)
    return ctx.durations.held(key, outside, ctx.now)


def without_value(ctx: RuleContext, key: str, kind: AlertKind) -> list[Desired]:
    """Keep what is known about the room while its sensor has no value.

    A hot room does not cool down because the thermometer dropped out: the alert
    stays. Without one, a long gap ends what was measured before it.
    """
    alert = ctx.alerts.active.get(kind)
    if alert is not None:
        return [Desired(kind, alert.level, alert.detail)]
    if ctx.durations.held(f"{key}_lost", True, ctx.now) >= CLIMATE_HOLD_S:
        ctx.durations.held(key, False, ctx.now)
    return []


def evaluate(ctx: RuleContext) -> list[Desired]:
    """Return all rule-based alerts that should be active now."""
    signals, settings, now = ctx.signals, ctx.settings, ctx.now
    desired: list[Desired] = []

    # Smoke and CO are passed through no matter what mode the monitor is in.
    if signals.smoke.active:
        desired.append(Desired(AlertKind.SMOKE, AlertLevel.CRITICAL))

    if not settings.armed or settings.privacy:
        ctx.durations.held("failure", False, now)
        ctx.durations.each("failure", (), now)
        for key in ("climate", "climate_lost", "humidity", "humidity_lost"):
            ctx.durations.held(key, False, now)
        return desired

    failure = monitoring_failure(ctx)
    if failure is not None:
        desired.append(failure)

    if signals.internet is False:
        desired.append(Desired(AlertKind.INTERNET_DOWN, AlertLevel.INFO))

    climate = ctx.alerts.active.get(AlertKind.CLIMATE)
    room = climate_level(
        signals.temperature, settings.temp_min, settings.temp_max,
        warned=climate is not None and climate.level >= AlertLevel.WARNING,
    )
    if signals.temperature_lost:
        desired.extend(without_value(ctx, "climate", AlertKind.CLIMATE))
    elif room_for(ctx, "climate", room is not AlertLevel.NONE) >= CLIMATE_HOLD_S:
        temperature = round(signals.temperature, 1) if signals.temperature is not None else None
        desired.append(Desired(AlertKind.CLIMATE, room, {"temperature": temperature}))

    # Humidity is only ever a hint: dry air dries the airways, damp air feeds
    # mould, neither is urgent at night.
    dry_or_damp = humidity_outside(signals.humidity, settings.humidity_min, settings.humidity_max)
    if signals.humidity_lost:
        desired.extend(without_value(ctx, "humidity", AlertKind.HUMIDITY))
    elif room_for(ctx, "humidity", dry_or_damp) >= CLIMATE_HOLD_S and signals.humidity is not None:
        # One decimal, so that 34.9 % is not shown as an in-range 35 %.
        desired.append(Desired(AlertKind.HUMIDITY, AlertLevel.INFO, {"humidity": round(signals.humidity, 1)}))

    if signals.pet_in_bed.active:
        desired.append(Desired(AlertKind.PET_IN_BED, AlertLevel.WARNING))

    if ctx.state is ChildState.ATTENDED:
        # Someone is with the child; the child-related alerts pause.
        return desired

    crying = ctx.alerts.active.get(AlertKind.CRYING)
    cried_long_enough = (signals.crying.active or signals.scream.active) and signals.distress_for(
        now
    ) >= settings.cry_warning_delay()
    if cried_long_enough or ctx.crying_held or (crying is not None and ctx.state is ChildState.CRYING):
        level = AlertLevel.WARNING
        if crying is not None:
            # Snoozing is an answer too: the clock for "nobody reacts" starts when it ends.
            # `level_since` rather than `raised_at`: a reminder after "Seen" starts it again.
            unanswered_since = max(crying.level_since, settings.snooze_until, crying.held_until)
            unanswered = not crying.acked and now - unanswered_since >= settings.cry_critical_s
            if crying.level is AlertLevel.CRITICAL or unanswered:
                level = AlertLevel.CRITICAL
        seconds: Any = round(signals.distress_for(now))
        if ctx.crying_held:
            # No crying is reported right now: say how long it had been, or how long it has been loud.
            loud_for = round(signals.loud.active_for(now))
            seconds = crying.detail.get("seconds", loud_for) if crying is not None else loud_for
        desired.append(Desired(AlertKind.CRYING, level, {"seconds": seconds}))

    silent = no_breathing_movement(ctx)
    if silent is not None:
        desired.append(
            Desired(
                AlertKind.NO_BREATHING,
                AlertLevel.CRITICAL,
                {"sources": silent},
                shadow=not settings.breathing_alert,
            )
        )

    if ctx.left_unattended:
        # A toddler may climb out. A younger child cannot: an empty bed nobody
        # came to is either something serious or a bed sensor that is wrong, and
        # a wrong "empty" pauses the alerts about the child.
        kind = AlertKind.LEFT_BED if left_bed_alert_applies(ctx.profile) else AlertKind.BED_EMPTY_UNSEEN
        desired.append(Desired(kind, AlertLevel.WARNING))

    return desired
