"""Room climate rules. Pure, no Home Assistant imports."""

from __future__ import annotations

import math

from .types import AlertLevel

# Outside the range by more than this many degrees is a warning, not a hint.
WARNING_MARGIN_C = 3.0
# Once there is a warning, the room has to come back this much further. A
# thermometer that toggles by 0.1 degrees at the limit is one warning, not many.
WARNING_RELEASE_C = 0.5

# Sleeping bag thickness by room temperature: upper bound in degrees Celsius.
# The common chart (for example South Tees NHS Trust,
# https://www.southtees.nhs.uk/?p=48625): 2.5 TOG for 16-20 °C, 1.0 TOG for
# 20-24 °C, 0.5 TOG for 24-27 °C. At an edge the lighter bag is suggested,
# because overheating is the risk. A guideline, not a rule: the child's neck
# or chest tells whether it is too warm or too cold.
_TOG_STEPS: tuple[tuple[float, str], ...] = (
    (16.0, "tog_3_5"),
    (18.0, "tog_2_5_plus_layer"),
    (20.0, "tog_2_5"),
    (24.0, "tog_1_0"),
    (27.0, "tog_0_5"),
)
TOG_OPTIONS: tuple[str, ...] = (*(step[1] for step in _TOG_STEPS), "tog_0_2")


def tog_recommendation(temperature: float | None) -> str | None:
    """Return the sleeping bag suggestion for a room temperature."""
    if temperature is None or not math.isfinite(temperature):
        return None
    for upper, label in _TOG_STEPS:
        if temperature < upper:
            return label
    return "tog_0_2"


def humidity_outside(humidity: float | None, low: float, high: float) -> bool:
    """True if the relative humidity is outside the range.

    Unknown or non-finite readings are never outside, and neither is anything
    while the lower limit is set above the upper one: that range is empty and
    would otherwise flag every reading.
    """
    return humidity is not None and math.isfinite(humidity) and low <= high and not low <= humidity <= high


def climate_level(
    temperature: float | None, temp_min: float, temp_max: float, *, warned: bool = False
) -> AlertLevel:
    """How far the room is outside the configured range; `warned` while there is a warning already."""
    if temperature is None or not math.isfinite(temperature) or temp_min > temp_max or temp_min <= temperature <= temp_max:
        return AlertLevel.NONE
    distance = temp_min - temperature if temperature < temp_min else temperature - temp_max
    margin = WARNING_MARGIN_C - WARNING_RELEASE_C if warned else WARNING_MARGIN_C
    return AlertLevel.WARNING if distance > margin else AlertLevel.INFO
