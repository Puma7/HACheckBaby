"""User-adjustable settings of one child. Pure, no Home Assistant imports."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
import sys
from typing import Any

from .profiles import AgeProfile
from .types import ON_DUTY_ALL, AutoArmMode, Mode, Sensitivity, VitalFusion

SENSITIVITY_FACTOR = {Sensitivity.LOW: 2.0, Sensitivity.MEDIUM: 1.0, Sensitivity.HIGH: 0.5}

# Keep restore and direct calls inside the same limits as the HA number entities.
LIMITS: dict[str, tuple[float, float]] = {
    "cry_warning_s": (5, 120), "cry_critical_s": (60, 900),
    "noise_margin_db": (3, 40), "no_breathing_s": (20, 60),
    "ai_interval_min": (2, 60), "temp_min": (10, 22), "temp_max": (18, 30),
    "humidity_min": (20, 50), "humidity_max": (45, 80),
    "escalate_s": (60, 600), "remind_min": (0, 60), "morning_report_hour": (0, 12), "function_test_days": (0, 90),
    "auto_arm_from": (0, 1439), "auto_arm_to": (0, 1439),
}

_PAIRS = (("temp_min", "temp_max"), ("humidity_min", "humidity_max"))


def _checked(name: str, default: Any, value: Any, *, stored: bool) -> Any:
    """Validate a single field, with narrowly scoped legacy storage conversions."""
    if isinstance(default, bool):
        if isinstance(value, bool):
            return value
        if stored and name == "armed" and type(value) is int and value in (0, 1):
            return bool(value)
    elif isinstance(default, float):
        # A finite upper bound also rejects integers too large to convert to float.
        low, high = LIMITS.get(name, (0.0, sys.float_info.max))
        if type(value) in (float, int) and low <= value <= high:
            return float(value)
    elif isinstance(default, (Mode, Sensitivity, VitalFusion, AutoArmMode)):
        if isinstance(value, type(default)) or (stored and isinstance(value, str)):
            return type(default)(value)
    elif name == "on_duty" and stored and type(value) is int:
        return str(value)
    elif (name == "active_place" and value is None) or (isinstance(value, str) and value.strip()):
        return value
    raise ValueError(f"Invalid setting: {name}")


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
    # Crying, missing breathing movement, a pet or smoke that goes on this many minutes after "Seen" notifies again; 0 = never.
    remind_min: float = 10.0
    # Gentle notes, off by default: awake but calm, and the usual wake window begins.
    awake_note: bool = False
    tired_note: bool = False
    # Send the morning report at this local hour (7.5 = 07:30); 0 = never.
    morning_report_hour: float = 7.0
    # Monitoring switches by itself: never, daily between two times, or with the child in bed.
    auto_arm: AutoArmMode = AutoArmMode.OFF
    # Minutes after local midnight.
    auto_arm_from: float = 19 * 60.0
    auto_arm_to: float = 7 * 60.0

    def cry_warning_delay(self) -> float:
        """Seconds of crying before a warning, scaled by sensitivity and mode."""
        delay = self.cry_warning_s * SENSITIVITY_FACTOR[self.sensitivity]
        if self.mode is Mode.BABYSITTER:
            delay *= 0.5
        return delay

    def validate(self) -> None:
        """Reject contradictory thresholds before they silently disable a rule."""
        for item in fields(self):
            _checked(item.name, item.default, getattr(self, item.name), stored=False)
        if self.temp_min > self.temp_max or self.humidity_min > self.humidity_max:
            raise ValueError("The lower limit must not exceed the upper limit")
        if self.auto_arm_from == self.auto_arm_to:
            raise ValueError("The schedule must not end when it begins")

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable copy."""
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> Settings:
        """Build settings without Home Assistant notification handling."""
        return cls() if raw is None else cls.restore_checked(raw)[0]

    @classmethod
    def restore_checked(cls, raw: object, *, full_snapshot: bool = False) -> tuple[Settings, set[str]]:
        """Return safe settings plus known field names to review, never stored values."""
        result = cls()
        rejected: set[str] = set()
        if not isinstance(raw, dict) or not raw:
            return cls(privacy=True, ai_enabled=False), {"privacy", "ai_enabled", "armed"}
        # Older stores can contain just the armed flag. In a complete snapshot
        # missing switches must not silently enable images or disarm monitoring.
        if full_snapshot:
            rejected.update({"privacy", "ai_enabled", "armed"}.difference(raw))
        for item in fields(cls):
            if item.name not in raw:
                continue
            try:
                setattr(result, item.name, _checked(item.name, item.default, raw[item.name], stored=True))
            except ValueError:
                rejected.add(item.name)
        if "privacy" in rejected or "active_place" in rejected:
            result.privacy = True
            rejected.add("privacy")
        if "ai_enabled" in rejected:
            result.ai_enabled = False
        for lower, upper in _PAIRS:
            if getattr(result, lower) > getattr(result, upper):
                rejected.update((lower, upper))
                setattr(result, lower, getattr(cls, lower))
                setattr(result, upper, getattr(cls, upper))
        if result.auto_arm_from == result.auto_arm_to:
            rejected.update(("auto_arm_from", "auto_arm_to"))
            result.auto_arm_from, result.auto_arm_to = cls.auto_arm_from, cls.auto_arm_to
        return result, rejected


def prone_alert_applies(profile: AgeProfile) -> bool:
    """Prone position is flagged in the first year only."""
    return profile in (AgeProfile.NEWBORN, AgeProfile.INFANT)


def prone_can_be_critical(profile: AgeProfile) -> bool:
    """Only for newborns: older infants may roll over on their own."""
    return profile is AgeProfile.NEWBORN


def left_bed_alert_applies(profile: AgeProfile) -> bool:
    """A child leaving the bed on its own is a toddler topic."""
    return profile is AgeProfile.TODDLER
