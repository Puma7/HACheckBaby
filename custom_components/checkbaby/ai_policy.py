"""What an AI assessment may do. Pure, no Home Assistant imports.

Guard rails:
- The AI only ever produces alerts of its own kinds (see AI_KINDS). It has no
  way to clear or lower an alert that came from a deterministic rule.
- On its own it reaches "warning". "Critical" needs a defined danger that a
  second assessment of a fresh image confirms.
"""

from __future__ import annotations

from collections import deque

from .ai_schema import Assessment
from .profiles import AgeProfile
from .rules import Desired
from .settings import prone_alert_applies, prone_can_be_critical
from .types import AlertKind, AlertLevel

# A previous assessment confirms the current one only if it is this recent.
CONFIRM_WINDOW_S = 180.0
# Below this confidence the assessment raises nothing above a hint.
MIN_CONFIDENCE = 0.5


def _airway(assessment: Assessment) -> bool:
    if assessment.presence != "in_bed":
        return False
    if assessment.airway_risk == "likely":
        return True
    # A model that answers in one go may say it with its verdict only. One that was
    # asked about the airway has answered, and its verdict may be about the position.
    return (
        assessment.airway_confidence is None
        and assessment.face_visible is False
        and assessment.verdict in ("warning", "critical")
    )


def _prone(assessment: Assessment) -> bool:
    return assessment.presence == "in_bed" and assessment.position == "prone"


def evaluate_assessment(
    current: Assessment, previous: Assessment | None, profile: AgeProfile
) -> list[Desired]:
    """Return the AI alerts that should be active after this assessment."""
    recent = previous if previous and 0 < current.at - previous.at <= CONFIRM_WINDOW_S else None
    confirming = recent if recent and recent.view_ok and recent.confidence >= MIN_CONFIDENCE else None
    confident = current.view_ok and current.confidence >= MIN_CONFIDENCE
    desired: list[Desired] = []
    detail = {"reason": current.reason, "confidence": current.confidence}

    if _airway(current) and confident:
        confirmed = confirming is not None and _airway(confirming)
        level = AlertLevel.CRITICAL if confirmed else AlertLevel.WARNING
        desired.append(Desired(AlertKind.AIRWAY_RISK, level, detail))
    elif current.presence == "in_bed" and (current.airway_risk != "none" or current.face_visible is False):
        desired.append(Desired(AlertKind.AIRWAY_RISK, AlertLevel.INFO, detail))

    if _prone(current) and prone_alert_applies(profile):
        level = AlertLevel.WARNING if confident else AlertLevel.INFO
        if confident and prone_can_be_critical(profile) and confirming is not None and _prone(confirming):
            level = AlertLevel.CRITICAL
        desired.append(Desired(AlertKind.PRONE_POSITION, level, detail))

    if current.presence == "in_bed" and current.position == "standing" and profile is AgeProfile.TODDLER:
        level = AlertLevel.WARNING if confident else AlertLevel.INFO
        desired.append(Desired(AlertKind.STANDING, level, detail))

    if current.hazards:
        # Loose blankets, pillows or toys in a newborn's bed are a direct safe-sleep
        # risk and merit a warning push; for older profiles they stay a hint.
        sure = current.confidence if current.hazard_confidence is None else current.hazard_confidence
        certain = current.view_ok and sure >= MIN_CONFIDENCE
        hazard_level = AlertLevel.WARNING if certain and profile is AgeProfile.NEWBORN else AlertLevel.INFO
        desired.append(Desired(AlertKind.HAZARD, hazard_level, {**detail, "hazards": list(current.hazards)}))

    if not current.view_ok:
        confirmed = recent is not None and not recent.view_ok
        level = AlertLevel.WARNING if confirmed else AlertLevel.INFO
        desired.append(Desired(AlertKind.CAMERA_VIEW, level, detail))

    return desired


def needs_recheck(desired: list[Desired], profile: AgeProfile) -> bool:
    """True when a second look could change something: confirm a warning, or a blocked view."""
    return any(
        item.level is AlertLevel.WARNING
        and (
            item.kind is AlertKind.AIRWAY_RISK
            or item.kind is AlertKind.PRONE_POSITION and prone_can_be_critical(profile)
        )
        or item.kind is AlertKind.CAMERA_VIEW
        and item.level is AlertLevel.INFO
        for item in desired
    )


# Hard emergency ceiling for automatic priority checks (no_breathing / recheck),
# independent of the routine hourly budget, plus per-reason cooldown against flapping inputs.
PRIORITY_PER_HOUR = 4
PRIORITY_GAP_S = 120.0


class Budget:
    """Caps the number of AI calls per hour."""

    def __init__(
        self,
        per_hour: int = 30,
        *,
        priority_per_hour: int = PRIORITY_PER_HOUR,
        priority_gap_s: float = PRIORITY_GAP_S,
    ) -> None:
        """Allow up to `per_hour` regular calls and `priority_per_hour` priority calls per sliding hour."""
        self.per_hour = per_hour
        self.priority_per_hour = priority_per_hour
        self.priority_gap_s = priority_gap_s
        self._calls: deque[float] = deque()
        self._priority_calls: deque[float] = deque()
        self._last_priority: dict[str, float] = {}

    def _trim(self, now: float) -> None:
        while self._calls and now - self._calls[0] >= 3600.0:
            self._calls.popleft()
        while self._priority_calls and now - self._priority_calls[0] >= 3600.0:
            self._priority_calls.popleft()

    def allow(self, now: float) -> bool:
        """True if another call fits into the budget."""
        self._trim(now)
        return len(self._calls) < self.per_hour

    def allow_priority(self, now: float, reason: str) -> bool:
        """True if a priority check fits within its hard hourly cap and per-reason cooldown."""
        self._trim(now)
        if len(self._priority_calls) >= self.priority_per_hour:
            return False
        last = self._last_priority.get(reason)
        return last is None or now - last >= self.priority_gap_s

    def record(self, now: float, *, priority_reason: str | None = None) -> None:
        """Count a call, and record priority usage when `priority_reason` is given."""
        self._calls.append(now)
        if priority_reason is not None:
            self._priority_calls.append(now)
            self._last_priority[priority_reason] = now

    def used(self, now: float) -> int:
        """Calls in the last hour. Only reads: a reader must never free budget."""
        return sum(1 for at in self._calls if 0 <= now - at < 3600.0)
