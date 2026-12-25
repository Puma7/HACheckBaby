"""Latest raw signals with the time they changed. Pure, no Home Assistant imports."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
from typing import Any

# The learned noise floor follows the level with this time constant.
BASELINE_TAU_S = 600.0
# Noise that lasts this long without crying is treated as the room's own sound.
AMBIENT_AFTER_S = 300.0
# Readings older than this no longer count as a valid vital signal.
VITAL_STALE_S = 15.0
# Breathing only counts as seen again once it is reported this long after the
# last large movement: sensors keep showing their last rate for a few seconds.
BREATHING_AFTER_MOVEMENT_S = 10.0
# A level that has not moved at all for this long means a dead microphone.
FLAT_LEVEL_S = 600.0
# After the door closes, a caregiver is still assumed present this long.
CAREGIVER_LINGER_S = 20.0
# A door left ajar longer than this stops holding "attended" on its own, so
# leaving the nursery door slightly open cannot silently disable monitoring all night.
DOOR_ATTENDED_MAX_S = 1800.0
# A missed OFF from an event-driven detector must not veto an entire night.
SUPPRESSOR_MAX_S = 1800.0
# Sound that still arrives this long after Frigate reported its audio as broken cannot
# have been under way already: the "online" that ends the fault was missed.
AUDIO_FAULT_DISPROVED_S = 10.0
# While CheckBaby's own soothing sound plays, and this long after it stops,
# the room level says nothing about the child. A soothing run that is never
# reported as stopped (a restart, a broken automation) masks at most this long.
SOOTHING_TAIL_S = 30.0
SOOTHING_MAX_S = 3600.0


def _wire_number(value: Any) -> float:
    """Reject booleans, numeric strings and non-finite JSON numbers."""
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError
    return float(value)


def engine_observation(payload: str, wall_time: float, previous: float | None) -> tuple[str, float | None, float] | None:
    """Validate a live frame. Source time is UTC; slight positive clock skew is tolerated."""
    try:
        data = json.loads(payload)
        if not isinstance(data, dict) or data["synthetic"] is not False:
            return None
        stamp = _wire_number(data["ts"])
        if not -0.5 <= wall_time - stamp <= VITAL_STALE_S or (previous is not None and stamp <= previous):
            return None
        if not 0 <= _wire_number(data["confidence"]) <= 1 or _wire_number(data["motion"]) < 0:
            return None
        status = data["status"]
        rate = data["rate"]
        if status == "periodic":
            rate = _wire_number(rate)
            if not 6 <= rate <= 120:
                return None
        elif status not in ("gross_motion", "no_motion", "unusable") or rate is not None:
            return None
        return str(status), rate, stamp
    except (TypeError, KeyError, ValueError, OverflowError, RecursionError):
        return None


def frigate_heard(payload: str, camera: str) -> frozenset[str]:
    """The sounds Frigate hears on this camera right now; empty if it does not say."""
    try:
        data = json.loads(payload)
    except (ValueError, RecursionError):
        return frozenset()
    labels = data.get(camera) if isinstance(data, dict) else None
    return frozenset(labels) if isinstance(labels, dict) else frozenset()


@dataclass
class Flag:
    """A boolean signal that remembers since when it has its current value."""

    active: bool = False
    since: float = 0.0
    updated: float | None = None
    ever_active: bool = False
    # It was on when its source went away, and nothing has been reported since.
    lost: bool = False

    def set(self, active: bool, now: float) -> None:
        """Record the value; `since` only moves when the value changes."""
        if self.updated is None or active != self.active or self.lost:
            self.since = now
        self.lost = False
        self.active = active
        self.ever_active = self.ever_active or active
        self.updated = now

    def lose(self, now: float) -> None:
        """The source is gone: the flag is no longer live, but it did not end either."""
        if self.active:
            self.set(False, now)
            self.lost = True

    def forget(self, now: float) -> None:
        """The source is gone: neither on nor off is known until it reports again."""
        self.set(False, now)
        self.lost = True

    def recently_active(self, now: float, within_s: float) -> bool:
        """True if the flag is on, or went off less than `within_s` ago.

        A flag that was only ever reported as off did not just go off: without
        this, every start would look like a door that has just been closed.
        """
        return self.active or (self.ever_active and self.inactive_for(now) < within_s)

    def active_for(self, now: float) -> float:
        """Seconds the flag has been on, 0 if it is off."""
        return max(0.0, now - self.since) if self.active else 0.0

    def stuck(self, now: float) -> bool:
        """A continuous affirmative signal needs explicit review after the limit."""
        return self.active_for(now) >= SUPPRESSOR_MAX_S

    def inactive_for(self, now: float) -> float:
        """Seconds the flag has been off; infinite if it was never reported."""
        if self.updated is None:
            return float("inf")
        return 0.0 if self.active else max(0.0, now - self.since)


@dataclass
class VitalReading:
    """One vital source: does it see breathing movement or body movement?"""

    valid: bool = False
    breathing: bool = False
    moving: bool = False
    rate: float | None = None
    updated: float | None = None
    last_breathing: float | None = None
    valid_since: float | None = None

    def usable(self, now: float) -> bool:
        """Valid and fresh."""
        return self.valid and self.updated is not None and 0 <= now - self.updated <= VITAL_STALE_S

    def quiet_for(self, now: float, last_gross: float | None) -> float | None:
        """Seconds without breathing movement, after breathing had been seen.

        None when the source cannot make that statement: it is not usable, it
        has not seen the child breathe, or the last sign of life was a large
        movement. Silence after a large movement usually means the child was
        lifted out, and it cannot be told apart from anything worse, so it is
        never counted. The source has to see breathing again first.
        """
        if not self.usable(now) or self.last_breathing is None or self.valid_since is None or self.updated is None:
            return None
        if last_gross is not None and self.last_breathing < last_gross + BREATHING_AFTER_MOVEMENT_S:
            return None
        if self.breathing or self.moving:
            return 0.0
        # A stopped publisher supplies no further evidence of stillness.
        return self.updated - max(self.last_breathing, self.valid_since)


@dataclass
class Signals:
    """Everything the sources reported, for the active sleep place."""

    crying: Flag = field(default_factory=Flag)
    scream: Flag = field(default_factory=Flag)
    motion: Flag = field(default_factory=Flag)
    loud: Flag = field(default_factory=Flag)
    door_open: Flag = field(default_factory=Flag)
    person: Flag = field(default_factory=Flag)
    # An adult at the bed, from a presence sensor with named states.
    adult_at_bed: Flag = field(default_factory=Flag)
    pet_in_bed: Flag = field(default_factory=Flag)
    smoke: Flag = field(default_factory=Flag)
    presence: bool | None = None
    internet: bool | None = None
    temperature: float | None = None
    humidity: float | None = None
    # A configured sensor has no value: that is not the same as a room in range.
    temperature_lost: bool = False
    humidity_lost: bool = False
    level_db: float | None = None
    level_updated: float | None = None
    level_changed: float | None = None
    baseline_db: float | None = None
    # A level read from another entity may legitimately stay constant.
    flat_detection: bool = True
    # An unanswered crying alert whose end nobody has confirmed (set by the monitor).
    distress_unconfirmed: bool = False
    # When the camera or a vital source last saw a large movement.
    last_gross: float | None = None
    # When the gentle-soothing sound started and stopped (None: not playing).
    soothing_since: float | None = None
    soothing_ended: float | None = None
    vitals: dict[str, VitalReading] = field(default_factory=dict[str, VitalReading])

    def set_level(self, level_db: float, margin_db: float, now: float) -> None:
        """Record a sound level, learn the noise floor and derive `loud`."""
        if not math.isfinite(level_db):
            return
        if self.level_db is None or abs(level_db - self.level_db) > 0.01:
            self.level_changed = now
        previous = self.level_updated
        self.level_db = level_db
        self.level_updated = now
        # Frigate publishes exact 0.0 dBFS when RMS is 0 (digital silence / muted
        # microphone). Treat that as silence rather than full-scale loudness, while
        # still recording level_updated/level_changed so microphone_flat catches it.
        if self.flat_detection and level_db == 0.0:
            self.loud.set(False, now)
            return
        if self.sound_masked(now):
            # The microphone hears the soothing sound, not the child: no noise,
            # no wake-up from it, and the floor does not learn the white noise.
            # Crying and screams come from their own detectors and still count.
            self.loud.set(False, now)
            return
        if self.baseline_db is None or not math.isfinite(self.baseline_db):
            self.baseline_db = level_db
        is_loud = level_db > self.baseline_db + margin_db
        self.loud.set(is_loud, now)
        # Learn the floor from quiet moments, so crying does not raise it. Noise
        # that simply stays, without any crying, is the room (a white-noise
        # machine, a humidifier): after a while the floor follows it up.
        ambient = not is_loud or self.loud.active_for(now) >= AMBIENT_AFTER_S
        # Crying whose source went away may go on: until quiet is confirmed, nothing
        # louder than the floor is taken for the room.
        uncertain = level_db > self.baseline_db and (self.distress_lost() or self.distress_unconfirmed)
        if ambient and not self.crying.active and not self.scream.active and not uncertain:
            elapsed = 1.0 if previous is None else min(60.0, max(0.0, now - previous))
            alpha = min(1.0, elapsed / BASELINE_TAU_S)
            self.baseline_db += alpha * (level_db - self.baseline_db)

    def set_soothing(self, playing: bool, now: float) -> None:
        """The gentle-soothing sound started or stopped."""
        if playing:
            if not self.soothing(now):
                self.soothing_since = now
            self.soothing_ended = None
        elif self.soothing_since is not None and self.soothing_ended is None:
            self.soothing_ended = now

    def soothing(self, now: float) -> bool:
        """True while the soothing sound is reported as playing, for at most SOOTHING_MAX_S."""
        return (
            self.soothing_since is not None
            and self.soothing_ended is None
            and now - self.soothing_since < SOOTHING_MAX_S
        )

    def sound_masked(self, now: float) -> bool:
        """True while the room level is the soothing sound's, including a short tail."""
        if self.soothing(now):
            return True
        return self.soothing_ended is not None and now - self.soothing_ended < SOOTHING_TAIL_S

    def microphone_flat(self, now: float) -> bool:
        """True when levels still arrive but have not moved for a long time."""
        return (
            self.flat_detection
            and self.level_changed is not None
            and self.level_updated is not None
            and now - self.level_changed >= FLAT_LEVEL_S
            and now - self.level_updated < FLAT_LEVEL_S
        )

    def set_vital(
        self,
        source: str,
        *,
        valid: bool,
        breathing: bool,
        moving: bool,
        rate: float | None,
        now: float,
    ) -> None:
        """Record a vital reading and when the source last saw a sign of life."""
        reading = self.vitals.setdefault(source, VitalReading())
        if valid and reading.valid and reading.updated == now and reading.breathing == breathing and reading.moving == moving:
            # Re-polling must not requalify a reading after caregiver/empty reset.
            reading.rate = rate if breathing else None
            return
        if not valid or not reading.usable(now):
            reading.last_breathing = None
            reading.valid_since = None
        if valid and reading.valid_since is None:
            reading.valid_since = now
        reading.valid = valid
        reading.breathing = valid and breathing
        reading.moving = valid and moving
        reading.rate = rate if valid and breathing else None
        reading.updated = now
        if reading.breathing:
            reading.last_breathing = now
        if reading.moving:
            self.last_gross = max(now, self.last_gross or now)

    def forget_breathing(self) -> None:
        """Someone was with the child: every source has to see breathing anew."""
        for reading in self.vitals.values():
            reading.last_breathing = None

    def caregiver_present(self, now: float, extra_s: float = 0.0) -> bool:
        """Someone is with the child: door open (or just closed), a person or an adult at the bed seen.

        `extra_s` widens the look back, for a reading that arrives late.
        """
        within = CAREGIVER_LINGER_S + extra_s
        door = self.door_open.recently_active(now, within) and self.door_open.active_for(now) < DOOR_ATTENDED_MAX_S
        return (
            door
            or (not self.person.stuck(now) and self.person.recently_active(now, within))
            or (not self.adult_at_bed.stuck(now) and self.adult_at_bed.recently_active(now, within))
        )

    def distress(self, cry_confirm_s: float, scream_confirm_s: float, now: float) -> bool:
        """Crying or screaming long enough to count."""
        crying = self.crying.active and self.crying.active_for(now) >= cry_confirm_s
        screaming = self.scream.active and self.scream.active_for(now) >= scream_confirm_s
        return crying or screaming

    def distress_lost(self) -> bool:
        """Crying or a scream was on when its source went away, with no word since."""
        return self.crying.lost or self.scream.lost

    def forget_lost_distress(self) -> None:
        """The lost crying or scream has been dealt with."""
        self.crying.lost = self.scream.lost = False

    def distress_for(self, now: float) -> float:
        """Seconds of uninterrupted crying or screaming."""
        return max(self.crying.active_for(now), self.scream.active_for(now))

    def distress_quiet_for(self, now: float) -> float:
        """Seconds since both crying and screaming stopped."""
        return min(self.crying.inactive_for(now), self.scream.inactive_for(now))

    def activity(self, now: float) -> bool:
        """Movement or noise right now."""
        return self.motion.active or (self.loud.active and not self.sound_masked(now))

    def rest_unknown(self, now: float) -> bool:
        """True while nothing can tell a resting child from an active one.

        The movement source is gone, or there is only the microphone and it
        hears the soothing sound.
        """
        return self.motion.lost or (self.sound_masked(now) and self.motion.updated is None)

    def calm_for(self, now: float) -> float:
        """Seconds without movement and without noise, as far as anybody could tell."""
        if self.rest_unknown(now):
            return 0.0
        still = self.motion.inactive_for(now)
        if self.sound_masked(now):
            return still
        return min(still, self.loud.inactive_for(now), self._unmasked_for(now))

    def activity_for(self, now: float) -> float:
        """Seconds of uninterrupted movement or noise."""
        return max(self.motion.active_for(now), 0.0 if self.sound_masked(now) else self.loud.active_for(now))

    def _unmasked_for(self, now: float) -> float:
        """Seconds since the soothing sound stopped covering the room; infinite if it never did."""
        if self.soothing_since is None:
            return math.inf
        if self.soothing_ended is None:
            return max(0.0, now - self.soothing_since - SOOTHING_MAX_S)
        return max(0.0, now - self.soothing_ended - SOOTHING_TAIL_S)

    def breathing_unjudged(self, now: float) -> bool:
        """True while vital sources report, but none of them could notice that breathing stopped.

        A source that sees nothing but large movement, or has not seen any
        breathing since the last one, is healthy and still says nothing.
        """
        usable = [reading for reading in self.vitals.values() if reading.usable(now)]
        return bool(usable) and all(reading.quiet_for(now, self.last_gross) is None for reading in usable)
