"""User-adjustable settings of one child. Pure, no Home Assistant imports."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
import math
from typing import Any

from .profiles import AgeProfile
from .types import ON_DUTY_ALL, Mode, Sensitivity, VitalFusion

SENSITIVITY_FACTOR = {Sensitivity.LOW: 2.0, Sensitivity.MEDIUM: 1.0, Sensitivity.HIGH: 0.5}

# Keep restore and direct calls inside the same limits as the HA number entities.
LIMITS: dict[str, tuple[float, float]] = {
    "cry_warning_s": (5, 120), "cry_critical_s": (60, 900),
    "noise_margin_db": (3, 40), "no_breathing_s": (20, 60),
    "ai_interval_min": (2, 60), "temp_min": (10, 22), "temp_max": (18, 30),
    "humidity_min": (20, 50), "humidity_max": (45, 80),
    "escalate_s": (60, 600), "morning_report_hour": (0, 12), "function_test_days": (0, 90),
}


@dataclass
class Settings:
    """Everything the entities can change. Persisted across restarts."""

    armed: bool = False
    mode: Mode = Mode.NIGHT
    privacy: bool = False
    # On by default: the assessment only runs once AI tasks and consent are set
    # in the options, so this switch is a pause button, not a second place to enable it.
    ai_enabled: bool = True
    breathing_alert: bool = False
    # A radar rate above 0 but below 5 (the MR60BHA2's 1.0) counts as no breathing movement.
    radar_low_rate: bool = False
    vox_enabled: bool = False
    on_duty: str = ON_DUTY_ALL
    sensitivity: Sensitivity = Sensitivity.MEDIUM
    vital_fusion: VitalFusion = VitalFusion.ALL
    active_place: str | None = None
    cry_warning_s: float = 15.0
    cry_critical_s: float = 180.0
    noise_margin_db: float = 15.0
    no_breathing_s: float = 20.0
    ai_interval_min: float = 10.0
    temp_min: float = 16.0
    temp_max: float = 22.0
    # Relative humidity in per cent; outside this range for 10 minutes is a hint.
    humidity_min: float = 35.0
    humidity_max: float = 60.0
    snooze_until: float = 0.0
    # Remind of the function test this many days after it last passed; 0 = never.
    function_test_days: float = 30.0
    # A warning nobody answers goes to every phone after this long.
    escalate_s: float = 180.0
    # Gentle notes, off by default: awake but calm, and the usual wake window begins.
    awake_note: bool = False
    tired_note: bool = False
    # Send the morning report at this local hour (7.5 = 07:30); 0 = never.
    morning_report_hour: float = 7.0

    def cry_warning_delay(self) -> float:
        """Seconds of crying before a warning, scaled by sensitivity and mode."""
        delay = self.cry_warning_s * SENSITIVITY_FACTOR[self.sensitivity]
        if self.mode is Mode.BABYSITTER:
            delay *= 0.5
        return delay

    def validate(self) -> None:
        """Reject contradictory thresholds before they silently disable a rule."""
        for key, (low, high) in LIMITS.items():
            value = getattr(self, key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise ValueError(f"{key} must be between {low} and {high}")
        if self.temp_min > self.temp_max or self.humidity_min > self.humidity_max:
            raise ValueError("The lower limit must not exceed the upper limit")

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable copy."""
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> Settings:
        """Build settings from stored data; unknown or invalid values fall back to defaults."""
        result = cls()
        if not raw:
            return result
        for item in fields(cls):
            if item.name not in raw:
                continue
            default = getattr(result, item.name)
            value = raw[item.name]
            try:
                if isinstance(default, bool):
                    if value not in (True, False):
                        continue
                    coerced: Any = bool(value)
                elif isinstance(default, (Mode, Sensitivity, VitalFusion)):
                    coerced = type(default)(value)
                elif isinstance(default, float):
                    if isinstance(value, bool):
                        continue
                    coerced = float(value)
                    low, high = LIMITS.get(item.name, (0.0, math.inf))
                    if not math.isfinite(coerced) or not low <= coerced <= high:
                        continue
                elif item.name == "active_place":
                    coerced = None if value is None else str(value)
                else:
                    coerced = str(value)
            except (TypeError, ValueError, OverflowError):
                continue
            setattr(result, item.name, coerced)
        if result.temp_min > result.temp_max:
            result.temp_min, result.temp_max = cls.temp_min, cls.temp_max
        if result.humidity_min > result.humidity_max:
            result.humidity_min, result.humidity_max = cls.humidity_min, cls.humidity_max
        return result


def prone_alert_applies(profile: AgeProfile) -> bool:
    """Prone position is flagged in the first year only."""
    return profile in (AgeProfile.NEWBORN, AgeProfile.INFANT)


def prone_can_be_critical(profile: AgeProfile) -> bool:
    """Only for newborns: older infants may roll over on their own."""
    return profile is AgeProfile.NEWBORN


def left_bed_alert_applies(profile: AgeProfile) -> bool:
    """A child leaving the bed on its own is a toddler topic."""
    return profile is AgeProfile.TODDLER
