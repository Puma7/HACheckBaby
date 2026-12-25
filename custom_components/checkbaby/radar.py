"""What the readings of a vital radar such as the Seeed MR60BHA2 mean. Pure, no Home Assistant imports.

What the ESPHome component of the MR60BHA2 does (seeed_mr60bha2.cpp, 2024.12
and later):

- A breathing or heart rate whose raw value is 0 is never published. When the
  module stops seeing breathing, the last value simply stays and is not
  reported again; the coordinator's age limit turns that into "no reading".
- When the module sees nobody at all, newer versions publish 0 for the
  breathing rate, the heart rate and the distance. A 0 therefore means "nobody
  in range", not "no breathing".
- Its presence ("Person Information") covers about 4 m, the whole room. The
  distance to the target is the only reading that says where that person is.

Measured on a real kit (Seeed firmware, December 2026): holding the breath in
front of it, the rate does not stay and does not drop to 0. After about 20 to
30 seconds it shows 1.0 and keeps reporting it. While someone breathes
normally it also dips to 1.0 now and then, for some seconds. Whether 1.0 means
"no breathing" or "lost the chest" therefore depends on how long it lasts, and
counting it as no breathing is a choice the user switches on.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

# A rate below this is not a breathing rate: nobody asleep breathes that slowly.
# The MR60BHA2 shows 1.0 when it sees no breathing movement, or has lost the chest.
MIN_BREATH_RATE = 5.0
# Interface bounds for this integration, not medical thresholds.
MAX_BREATH_RATE = 120.0
HEARTBEAT_MAX_AGE_S = 8.0
HEARTBEAT_MODULUS = 1_000_000
# Plausible human heart rate bounds (covers adults and newborns up to 220 bpm);
# rejects 0.0 (nobody in range) and sensor artefacts before they enter NightHistory.
MIN_HEART_RATE = 30.0
MAX_HEART_RATE = 220.0
# A rate below MIN_BREATH_RATE that lasts no longer than this is a dip of the
# module, not a broken sensor: it is not reported as a problem.
LOW_RATE_GRACE_S = 60.0
# How long the distance must stay inside the bed window before it counts as "in bed".
ENTER_S = 10.0
# How long it must stay outside before the bed counts as empty. Longer than
# ENTER_S on purpose: wrongly calling the bed empty pauses child alerts.
LEAVE_S = 60.0


def breathing_rate(rate: float | None, *, someone_in_bed: bool, low_is_no_breathing: bool = False) -> float | None:
    """Return the rate if it is a usable reading, else None.

    A rate of 0 only counts as "no breathing movement" if another source says,
    right now, that someone is in the bed. Without that it is what the module
    reports when it sees nobody, and an empty bed must never look like a child
    that stopped breathing.

    A rate above 0 but below MIN_BREATH_RATE is no reading, unless
    `low_is_no_breathing` is set: then it counts like 0 ("no breathing movement"),
    under the same condition. The time until the alarm debounces the dips.
    """
    if rate is None or not math.isfinite(rate) or not 0 <= rate <= MAX_BREATH_RATE:
        return None
    if rate == 0 or (low_is_no_breathing and rate < MIN_BREATH_RATE):
        return 0.0 if someone_in_bed else None
    if rate < MIN_BREATH_RATE:
        return None
    return rate


@dataclass
class RadarHeartbeat:
    """Track changes of the device counter, not repeats by a state cache."""

    counter: int | None = None
    observed_at: float | None = None
    status: str | None = None

    def observe(self, counter: float | None, stamp: float, now: float) -> tuple[float | None, bool]:
        """Return the sample time and whether a previous qualification must be discarded."""
        if counter is None or not 0 <= counter < HEARTBEAT_MODULUS or int(counter) != counter:
            return None, True
        interrupted = self.observed_at is not None and now - self.observed_at > HEARTBEAT_MAX_AGE_S
        if counter != self.counter:
            if self.counter is not None:
                # Permit a small jump over wrap for missed reports. A reset begins a new session.
                interrupted |= not 0 < (counter - self.counter) % HEARTBEAT_MODULUS <= 8
            self.counter = int(counter)
            self.observed_at = stamp
        if self.observed_at is None or not 0 <= now - self.observed_at <= HEARTBEAT_MAX_AGE_S:
            return None, True
        return self.observed_at, interrupted


def is_low(rate: float | None) -> bool:
    """True for a rate above 0 but too slow to be breathing (the MR60BHA2's 1.0)."""
    return rate is not None and math.isfinite(rate) and 0 < rate < MIN_BREATH_RATE


def heart_rate(rate: float | None) -> float | None:
    """Return the heart rate if it lies in a plausible physiological range, else None."""
    if rate is None or not math.isfinite(rate) or not MIN_HEART_RATE <= rate <= MAX_HEART_RATE:
        return None
    return rate


def parse_vital_status(state: str | None) -> tuple[bool, bool, bool]:
    """Map an explicit radar vital-status string to (valid, breathing, moving).

    Matches the CheckBaby vital-engine contract (periodic/breathing, gross_motion,
    no_motion); anything else (bed_empty, unusable, unknown) is not usable.
    """
    value = state.strip().lower() if state is not None else ""
    if value in ("periodic", "breathing"):
        return True, True, False
    if value == "gross_motion":
        return True, False, True
    if value == "no_motion":
        return True, False, False
    return False, False, False


def in_window(distance_cm: float | None, low_cm: float, high_cm: float) -> bool | None:
    """True if the distance lies inside the bed window, None without a reading."""
    if distance_cm is None or not math.isfinite(distance_cm):
        return None
    # 0 is what the module reports when it sees nobody.
    return distance_cm > 0 and low_cm <= distance_cm <= high_cm


@dataclass
class BedWindow:
    """Bed presence from the distance a radar reports, with a delay each way.

    Without a fresh reading the answer is None: a radar that fell silent says
    nothing about the bed, and must not make it look empty.
    """

    low_cm: float
    high_cm: float
    in_bed: bool | None = None
    _candidate: bool | None = None
    _candidate_since: float | None = None

    @property
    def leaving(self) -> bool:
        """True while the radar sees nobody in bed, but not yet for long enough to say so."""
        return self._candidate is False

    def update(self, distance_cm: float | None, now: float) -> bool | None:
        """Feed the current distance and return whether someone is in bed."""
        raw = in_window(distance_cm, self.low_cm, self.high_cm)
        if raw is None:
            self._candidate = None
            self._candidate_since = None
            return None
        if raw is self.in_bed:
            self._candidate = None
            self._candidate_since = None
            return raw
        if raw is not self._candidate:
            self._candidate = raw
            self._candidate_since = now
        held = now - (self._candidate_since if self._candidate_since is not None else now)
        needed = ENTER_S if raw else LEAVE_S
        if self.in_bed is None and raw:
            # Someone in bed right after start counts at once; an empty bed has to wait like any other.
            needed = 0.0
        if held >= needed:
            self.in_bed = raw
            self._candidate = None
            self._candidate_since = None
        return self.in_bed
