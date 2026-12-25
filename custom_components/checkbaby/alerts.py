"""Alert lifecycle: raise, notify, repeat, escalate, acknowledge. Pure.

Rules that must hold (tests pin each one):
- A critical alert is never held back by snooze or cooldown.
- Acknowledging stops the notification chain, not the monitoring: the alert
  stays active while its cause lasts and speaks up again if it gets worse.
- Shadow alerts are recorded but never notify and never count towards the level.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from .types import ONE_SHOT_KINDS, AlertKind, AlertLevel, Audience, Stage

# Warnings of these kinds also trigger the local channel when nobody reacts.
LOCAL_WARNING_KINDS = frozenset(
    {AlertKind.CRYING, AlertKind.LEFT_BED, AlertKind.BED_EMPTY_UNSEEN, AlertKind.PET_IN_BED, AlertKind.AIRWAY_RISK}
)

# "Seen" does not end the danger of these. If one goes on for long, somebody is told again.
REMIND_KINDS = frozenset({AlertKind.CRYING, AlertKind.NO_BREATHING, AlertKind.PET_IN_BED, AlertKind.SMOKE})

# Watchdog names of sources that fail together with another one.
CONSEQUENCES = {"mqtt": ("audio_level", "engine", "frigate"), "frigate": ("audio_level",)}


def _times(raw: Any) -> dict[str, float]:
    """A stored mapping of names to times; raises on anything malformed."""
    return {str(name): float(at) for name, at in dict(raw or {}).items()}


@dataclass(frozen=True)
class AlertTimes:
    """Durations in seconds that drive notification behaviour."""

    # How often a critical alert is repeated, by the time it has gone unanswered. The push
    # service allows 500 messages a day per phone: at 30 s forever they are gone after four hours.
    critical_repeat_s: tuple[tuple[float, float], ...] = ((600.0, 30.0), (3600.0, 60.0), (float("inf"), 300.0))
    local_after_s: float = 60.0
    warning_escalate_s: float = 180.0
    # An acknowledged alert that goes on this long notifies again; 0 = never.
    remind_s: float = 600.0
    cooldown_s: float = 120.0
    one_shot_ttl_s: float = 600.0


@dataclass
class Alert:
    """One active alert."""

    kind: AlertKind
    level: AlertLevel
    detail: dict[str, Any]
    raised_at: float
    level_since: float
    acked: bool = False
    acked_at: float | None = None
    notified: bool = False
    last_push: float = 0.0
    escalated: bool = False
    local_fired: bool = False
    shadow: bool = False
    # Since when a notification has been out without an answer. It survives the
    # alert getting worse: a minute without a reaction is a minute, whatever the level.
    unanswered_since: float | None = None
    # Never restore a phone action from another runtime or alert generation.
    action_id: str = field(default_factory=lambda: uuid4().hex)
    sent_to_all: bool = False
    pending_reissue: bool = False
    held_until: float = 0.0
    deferred_until: float = 0.0
    # An alert with several causes (`detail["problems"]`): the ones somebody has
    # acknowledged, each with the last time it was there.
    covered: dict[str, float] = field(default_factory=dict[str, float])
    # Those of them that were acknowledged while the alert was critical.
    covered_critical: set[str] = field(default_factory=set[str])
    # Causes that ended before anybody answered; they stay quiet this long.
    quiet_until: dict[str, float] = field(default_factory=dict[str, float])

    def uncovered(self, names: Iterable[str], now: float, cooldown_s: float) -> frozenset[str]:
        """The causes nobody has acknowledged.

        One that was away longer than the cooldown is a new incident, one that
        only flaps is not.
        """
        return frozenset(
            name for name in names
            if now - self.covered.get(name, float("-inf")) > cooldown_s and not self.quiet(name, now)
        )

    def quiet(self, name: str, now: float) -> bool:
        """True while a cause is not worth telling: it flaps, or it follows from a known one."""
        return now < self.quiet_until.get(name, 0.0)


@dataclass(frozen=True)
class Notification:
    """Something the notifier has to do."""

    kind: AlertKind
    level: AlertLevel
    stage: Stage
    audience: Audience
    detail: dict[str, Any] = field(default_factory=dict[str, Any])
    action_id: str = ""


class AlertManager:
    """Holds the active alerts and decides who is told what, and when."""

    def __init__(self, times: AlertTimes | None = None) -> None:
        """Start without alerts."""
        self.times = times or AlertTimes()
        self.active: dict[AlertKind, Alert] = {}
        self.snooze_until = 0.0
        # Babysitter mode: everything goes to everyone.
        self.everyone = False
        # Internet down: the local channel fires at once instead of after a delay.
        self.local_immediately = False
        # HA may still be loading the phone services on the first few ticks.
        self.reissue_ready = True
        self._cleared_at: dict[AlertKind, float] = {}
        self._out: list[Notification] = []

    # -- queries ---------------------------------------------------------

    @property
    def level(self) -> AlertLevel:
        """Highest level among the real (non-shadow) alerts."""
        levels = [alert.level for alert in self.active.values() if not alert.shadow]
        return max(levels, default=AlertLevel.NONE)

    @property
    def top(self) -> Alert | None:
        """The alert to show: one that nobody has answered first, then the most severe, then the oldest."""
        real = [alert for alert in self.active.values() if not alert.shadow]
        if not real:
            return None
        return max(
            real,
            key=lambda alert: (not alert.acked and alert.level >= AlertLevel.WARNING, alert.level, -alert.raised_at),
        )

    def needs_attention(self) -> bool:
        """True while a warning or critical alert is unacknowledged."""
        return any(
            not alert.shadow and not alert.acked and alert.level >= AlertLevel.WARNING
            for alert in self.active.values()
        )

    def local_wanted(self) -> bool:
        """True while an unanswered alert has reached the local alarm channel."""
        return any(
            alert.local_fired and not alert.acked and not alert.shadow and alert.level >= AlertLevel.WARNING
            for alert in self.active.values()
        )

    def drain(self) -> list[Notification]:
        """Return and forget the pending notifications."""
        out, self._out = self._out, []
        return out

    # -- changes ---------------------------------------------------------

    def raise_alert(
        self,
        kind: AlertKind,
        level: AlertLevel,
        detail: dict[str, Any],
        now: float,
        *,
        shadow: bool = False,
    ) -> None:
        """Create the alert, or update it; a higher level notifies again."""
        alert = self.active.get(kind)
        if alert is None:
            alert = Alert(kind, level, detail, raised_at=now, level_since=now, shadow=shadow)
            self.active[kind] = alert
            if shadow or level < AlertLevel.WARNING:
                return
            self._announce(alert, Stage.FIRST, now)
            return

        alert.detail = detail
        if alert.shadow and shadow:
            alert.level = level
            return
        if alert.shadow and not shadow:
            # The alert was only being recorded and is now switched live.
            alert.shadow = False
            alert.level = level
            alert.level_since = now
            alert.acked = False
            if level >= AlertLevel.WARNING:
                self._push(alert, Stage.FIRST, now)
            return
        if shadow:
            # A live alert was switched to record-only: take it off the phones first.
            self.clear(kind, now)
            self.active[kind] = Alert(kind, level, detail, raised_at=now, level_since=now, shadow=True)
            return
        if level > alert.level:
            was_hint = alert.level < AlertLevel.WARNING
            alert.level = level
            alert.level_since = now
            alert.acked = False
            alert.escalated = False
            # local_fired is kept: a local alarm that is sounding must not pause
            # just because the alert got worse.
            if was_hint and level >= AlertLevel.WARNING:
                self._announce(alert, Stage.UPGRADE, now)
            elif level >= AlertLevel.WARNING:
                self._push(alert, Stage.UPGRADE, now)
        elif level < alert.level:
            # A critical push stays on the phones at warning level. Its Seen
            # button belongs to this incident until we clear or replace it.
            if level < AlertLevel.WARNING:
                alert.action_id = uuid4().hex
                alert.pending_reissue = False
                alert.local_fired = False
                alert.escalated = False
                alert.unanswered_since = None
                # "Quiet for 5 min" goes on: the warning may be back before it ends.
                alert.deferred_until = 0.0
                alert.covered, alert.covered_critical, alert.quiet_until = {}, set(), {}
            if alert.notified and level < AlertLevel.WARNING <= alert.level:
                # No longer worth a notification: remove the one that is showing. For the
                # phones it is over, so its return is as much of a flap as after `clear`.
                alert.notified = False
                self._cleared_at[kind] = now
                self._out.append(Notification(kind, alert.level, Stage.CLEARED, Audience.ALL, alert.detail))
            alert.level = level

    def _announce(self, alert: Alert, stage: Stage, now: float) -> None:
        """Tell the phones about a new warning, unless it was there a moment ago."""
        cooldown_until = self._cleared_at.get(alert.kind, float("-inf")) + self.times.cooldown_s
        if alert.level is AlertLevel.WARNING and now < cooldown_until:
            # Only a warning that actually reached the notification path can
            # start a cooldown. Suppressed episodes must not renew it.
            alert.deferred_until = cooldown_until
            alert.unanswered_since = now
            return
        self._push(alert, stage, now)

    def track_causes(
        self,
        kind: AlertKind,
        level: AlertLevel,
        detail: dict[str, Any],
        present: Iterable[str],
        fresh: frozenset[str],
        known: bool,
        now: float,
    ) -> bool:
        """Follow the causes of an alert that somebody has acknowledged.

        Seen covers the causes that were listed then. A further one (`fresh`)
        notifies again. Once all that is left has been acknowledged at this
        level (`known`), so is the alert. Returns True if nothing else is to be
        done for the alert in this tick.
        """
        alert = self.active.get(kind)
        if alert is None or alert.shadow or not alert.covered:
            return False
        for name in present:
            # One that was away for long and is only quiet for now is not covered again.
            if now - alert.covered.get(name, float("-inf")) <= self.times.cooldown_s:
                alert.covered[name] = now
                # Whoever knows that Frigate is down is not told that its sound is
                # missing too, unless that is still so a while after Frigate is back.
                for follower in CONSEQUENCES.get(name, ()):
                    alert.quiet_until[follower] = now + self.times.cooldown_s
        alert.covered_critical -= fresh
        if fresh and alert.acked and level >= AlertLevel.WARNING:
            alert.detail = detail
            alert.level = level
            alert.level_since = now
            alert.acked = alert.escalated = alert.local_fired = False
            self._push(alert, Stage.UPGRADE, now)
            return True
        if not known:
            return False
        if not alert.acked:
            # What nobody had answered is gone, whether it was a further cause
            # or a known one that had become critical.
            told = set(alert.detail.get("problems", ())) - set(alert.covered)
            alert.quiet_until |= dict.fromkeys(told, now + self.times.cooldown_s)
            alert.unanswered_since = None
            alert.escalated = alert.local_fired = False
            self._out.append(Notification(kind, level, Stage.ACKNOWLEDGED, Audience.ALL, detail))
        alert.acked = True
        alert.detail = detail
        alert.level = level
        return True

    def clear(self, kind: AlertKind, now: float) -> None:
        """The cause is gone."""
        alert = self.active.pop(kind, None)
        if alert is None:
            return
        if alert.notified and not alert.shadow:
            # Only an alert that was on the phones can "flap back": a hint that
            # ends must not swallow the first notification of a real warning.
            self._cleared_at[kind] = now
            self._out.append(Notification(kind, alert.level, Stage.CLEARED, Audience.ALL, alert.detail))

    def forget_cooldown(self, kind: AlertKind) -> None:
        """Let the next alert of this kind notify at once."""
        self._cleared_at.pop(kind, None)

    def acknowledge(self, now: float, *, only: AlertKind | None = None) -> int:
        """Someone has seen the alerts. Returns how many were acknowledged."""
        count = 0
        for alert in list(self.active.values()):
            if only is not None and alert.kind != only:
                continue
            if alert.shadow or alert.acked or alert.level < AlertLevel.WARNING:
                continue
            alert.acked = True
            alert.acked_at = now
            alert.unanswered_since = None
            # Answered in time or not: if it gets worse, the wait for the local alarm starts anew.
            alert.local_fired = False
            causes = alert.detail.get("problems", ())
            alert.covered |= dict.fromkeys(causes, now)
            if alert.level is AlertLevel.CRITICAL:
                alert.covered_critical |= set(causes)
            count += 1
            self._out.append(
                Notification(alert.kind, alert.level, Stage.ACKNOWLEDGED, Audience.ALL, alert.detail)
            )
            if alert.kind in ONE_SHOT_KINDS:
                del self.active[alert.kind]
        return count

    def snooze(self, until: float, now: float, *, only: AlertKind | None = None) -> None:
        """Hold warnings back until `until`. Critical alerts are not affected."""
        if only is None:
            self.snooze_until = until
        for alert in self.active.values():
            if only is not None and alert.kind != only:
                continue
            if alert.shadow or alert.acked or alert.level is not AlertLevel.WARNING:
                continue
            alert.held_until = until
            alert.pending_reissue = False
            alert.unanswered_since = None
            alert.local_fired = False
            if alert.notified:
                alert.notified = False
                self._out.append(
                    Notification(alert.kind, alert.level, Stage.ACKNOWLEDGED, Audience.ALL, alert.detail)
                )

    def tick(self, now: float) -> None:
        """Advance repeats, escalation, reminders, the local channel and one-shot expiry."""
        for alert in list(self.active.values()):
            if alert.kind in ONE_SHOT_KINDS and now - alert.raised_at >= self.times.one_shot_ttl_s:
                self.clear(alert.kind, now)
                continue
            if alert.shadow or alert.level < AlertLevel.WARNING:
                continue
            held_until = max(self.snooze_until, alert.held_until)
            if alert.level is AlertLevel.WARNING and now < held_until:
                continue
            waiting = alert.level is AlertLevel.WARNING and not (alert.acked or alert.notified)
            if waiting and alert.level_since < held_until:
                # The pause was an answer. The warning starts over: first whoever
                # is on duty, and everybody only if nobody reacts this time either.
                alert.level_since = alert.unanswered_since = now
                alert.escalated = False
            if alert.acked:
                if not self._reminder_due(alert, now):
                    continue
                alert.acked = alert.escalated = alert.local_fired = False
                alert.level_since = now
                self._push(alert, Stage.UPGRADE, now)
            if not alert.notified and (self.local_immediately or now >= alert.deferred_until):
                self._push(alert, Stage.FIRST, now)
            age = now - alert.level_since
            if alert.level is AlertLevel.CRITICAL:
                interval = next(every for until, every in self.times.critical_repeat_s if age < until)
                if now - alert.last_push >= interval:
                    self._push(alert, Stage.REPEAT, now)
            elif not alert.escalated and age >= self.times.warning_escalate_s:
                alert.escalated = True
                self._push(alert, Stage.ESCALATE, now)
            # Reconcile the cause first. An ordinary push already due above
            # supplies the new buttons. Otherwise replace them once, without
            # moving the repeat, escalation or local alarm deadlines.
            if alert.pending_reissue and self.reissue_ready:
                self._queue_push(alert, Stage.REPEAT)
            wants_local = alert.level is AlertLevel.CRITICAL or alert.kind in LOCAL_WARNING_KINDS
            waited = now - (alert.unanswered_since if alert.unanswered_since is not None else now)
            local_due = self.local_immediately or waited >= self.times.local_after_s
            if wants_local and local_due and not alert.local_fired:
                alert.local_fired = True
                self._out.append(Notification(alert.kind, alert.level, Stage.LOCAL, Audience.ALL, alert.detail))

    def _reminder_due(self, alert: Alert, now: float) -> bool:
        """True once an alert has gone on for long although somebody has seen it."""
        if alert.acked_at is None:
            # Stored by a version that did not keep the time.
            alert.acked_at = now
        return alert.kind in REMIND_KINDS and 0 < self.times.remind_s <= now - alert.acked_at

    def _push(self, alert: Alert, stage: Stage, now: float) -> None:
        if alert.level < AlertLevel.CRITICAL and now < max(self.snooze_until, alert.held_until):
            alert.notified = False
            return
        if stage in (Stage.FIRST, Stage.UPGRADE):
            alert.action_id = uuid4().hex
        alert.notified = True
        alert.last_push = now
        if alert.unanswered_since is None:
            alert.unanswered_since = now
        self._queue_push(alert, stage)

    def _queue_push(self, alert: Alert, stage: Stage) -> None:
        # Before the phones are there it only reaches Home Assistant itself; send it again then.
        alert.pending_reissue = not self.reissue_ready
        # Include both phones when replacing a previously escalated warning
        # or a critical push that has since dropped to warning.
        alert.sent_to_all = (
            alert.level is AlertLevel.CRITICAL or self.everyone or stage is Stage.ESCALATE
            or (stage is Stage.REPEAT and (alert.sent_to_all or alert.escalated))
        )
        audience = Audience.ALL if alert.sent_to_all else Audience.ON_DUTY
        self._out.append(Notification(alert.kind, alert.level, stage, audience, alert.detail, alert.action_id))

    # -- persistence -----------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable copy of the active alerts."""
        return {
            "snooze_until": self.snooze_until,
            "active": [
                {
                    "kind": alert.kind.value,
                    "level": int(alert.level),
                    "detail": alert.detail,
                    "raised_at": alert.raised_at,
                    "level_since": alert.level_since,
                    "acked": alert.acked,
                    "acked_at": alert.acked_at,
                    "notified": alert.notified,
                    "sent_to_all": alert.sent_to_all,
                    "last_push": alert.last_push,
                    "escalated": alert.escalated,
                    "local_fired": alert.local_fired,
                    "shadow": alert.shadow,
                    "unanswered_since": alert.unanswered_since,
                    "held_until": alert.held_until,
                    "deferred_until": alert.deferred_until,
                    "covered": dict(alert.covered),
                    "covered_critical": sorted(alert.covered_critical),
                    "quiet_until": dict(alert.quiet_until),
                }
                for alert in self.active.values()
            ],
        }

    def restore(self, raw: dict[str, Any] | None) -> None:
        """Take over stored alerts; anything malformed is dropped."""
        if not raw:
            return
        try:
            self.snooze_until = float(raw.get("snooze_until", 0.0))
        except (TypeError, ValueError):
            self.snooze_until = 0.0
        for item in raw.get("active", []):
            try:
                alert = Alert(
                    kind=AlertKind(item["kind"]),
                    level=AlertLevel(int(item["level"])),
                    detail=dict(item.get("detail") or {}),
                    raised_at=float(item["raised_at"]),
                    level_since=float(item["level_since"]),
                    acked=bool(item.get("acked", False)),
                    acked_at=None if item.get("acked_at") is None else float(item["acked_at"]),
                    notified=bool(item.get("notified", False)),
                    sent_to_all=bool(item.get("sent_to_all", False)),
                    last_push=float(item.get("last_push", 0.0)),
                    escalated=bool(item.get("escalated", False)),
                    local_fired=bool(item.get("local_fired", False)),
                    shadow=bool(item.get("shadow", False)),
                    unanswered_since=None if item.get("unanswered_since") is None else float(item["unanswered_since"]),
                    held_until=float(item.get("held_until", 0.0)),
                    deferred_until=float(item.get("deferred_until", 0.0)),
                    covered=_times(item.get("covered")),
                    covered_critical={str(name) for name in item.get("covered_critical") or ()},
                    quiet_until=_times(item.get("quiet_until")),
                )
            except (KeyError, TypeError, ValueError):
                continue
            alert.pending_reissue = alert.notified and not alert.acked and alert.kind is not AlertKind.TEST
            self.active[alert.kind] = alert
