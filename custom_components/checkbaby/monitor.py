"""The monitor core: signals in, child state and notifications out. Pure.

No Home Assistant imports and no clock of its own: every method takes `now`
(epoch seconds), so whole nights can be replayed in tests.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
import math
from typing import Any

from .ai_policy import MIN_CONFIDENCE, evaluate_assessment, needs_recheck
from .ai_schema import Assessment
from .alerts import AlertManager, AlertTimes, Notification
from .coverage import Coverage
from .profiles import AgeProfile
from .rules import RULE_KINDS, Desired, Durations, RuleContext, evaluate
from .settings import Settings
from .signals import Signals
from .function_test import FunctionTest
from .sleep_log import SleepLog
from .night_history import NightHistory
from .vital_log import VitalLog
from .state_machine import DEFAULT_TIMES, StateTimes, next_state
from .types import AI_KINDS, HOUSE_KINDS, AlertKind, AlertLevel, ChildState
from .vox import VoxAction, VoxController
from .watchdog import Watchdog

# Why an assessment is due, the most pressing reason first. Only the first two
# have a reserve of their own in the budget.
AI_REASONS = ("no_breathing", "recheck", "state_change", "routine")
# A warning from the AI is looked at again this soon, with a fresh image.
RECHECK_AFTER_S = 15.0
# Restored rule alerts are held this long after startup so initial MQTT and
# entity states can arrive before a missing signal clears an active alert.
RESTORE_HOLD_S = 15.0
MAX_EVENTS = 300
# Frigate ends an audio event about 30 s after the sound stops. An ON this long
# after the counted one, with no OFF seen in between, is a new bout.
COUGH_STALE_S = 120.0
MICROPHONE = "microphone"
# Watchdog name of the sound level source (const.SOURCE_AUDIO) and crying sensor (const.SOURCE_CRY_SENSOR).
AUDIO = "audio_level"
CRY_SENSOR = "cry_sensor"
# Watchdog names of the sources behind the breathing-movement hint.
VITAL_SOURCES = frozenset({"engine", "vital_sensor"})
# The vital sources report, but for UNJUDGED_S none could have noticed that breathing stopped.
BREATHING_UNJUDGED = "breathing_unjudged"
# They could have noticed it for a small part of the last half hour of sleep only.
BREATHING_PATCHY = "breathing_patchy"
UNJUDGED_S = 600.0

# After its source was away, a bed counts as free of pets once it was reported empty this long.
PET_GONE_S = 60.0

# Awake after sleep and calm this long: the child woke without crying.
AWAKE_CALM_S = 60.0


@dataclass(frozen=True)
class Snapshot:
    """What the entities show."""

    state: ChildState
    state_since: float
    level: AlertLevel
    # The alert to show. Its level is below `level` while a worse one has been seen already.
    alert_kind: AlertKind | None
    alert_level: AlertLevel
    alert_detail: dict[str, Any]
    needs_attention: bool
    alerts: tuple[dict[str, Any], ...]
    problems: tuple[str, ...]
    crying: bool
    motion: bool
    in_bed: bool | None
    attended: bool
    breathing: bool | None
    breathing_rate: float | None
    breathing_sources: dict[str, float]
    level_db: float | None
    baseline_db: float | None
    temperature: float | None
    humidity: float | None
    last_motion: float | None
    asleep_since: float | None
    awake_since: float | None
    tired_from: float | None
    tired_until: float | None
    last_sleep_s: float | None
    slept_today_s: float
    cried_today_s: float
    wakeups_tonight: int
    coughs_tonight: int
    vox_playing: bool
    assessment: Assessment | None
    ai_available: bool | None


class Monitor:
    """Everything about one child that does not need Home Assistant."""

    def __init__(
        self,
        settings: Settings,
        now: float,
        *,
        state_times: StateTimes = DEFAULT_TIMES,
        alert_times: AlertTimes | None = None,
    ) -> None:
        """Start with nothing known."""
        self.settings = settings
        self.signals = Signals()
        self.watchdog = Watchdog(now)
        self.alerts = AlertManager(alert_times)
        self.sleep_log = SleepLog()
        self.vital_log = VitalLog()
        self.night_history = NightHistory()
        self.function_test = FunctionTest(created=now)
        self._function_test_result: dict[str, Any] | None = None
        # When the child woke from sleep without crying; a note follows once it stays calm.
        self._woke_at: float | None = None
        self._awake_note = False
        # The usual wake window for the child's age, set by the coordinator each refresh.
        self.wake_window: tuple[float, float] | None = None
        # The end of the sleep whose wake window has already been told.
        self._tired_told: float | None = None
        # The vital sources the active place has; None counts whatever has reported.
        self.expected_vitals: set[str] | None = None
        # Whether a crying detector (Frigate or cry entity) is configured; None infers from watchdog.
        self.crying_expected: bool | None = None
        self.vox = VoxController()
        self.durations = Durations()
        self.coverage = Coverage()
        self.state = ChildState.UNKNOWN
        self.state_since = now
        self.problems: list[str] = []
        self.assessment: Assessment | None = None
        self.ai_available: bool | None = None
        self._was_in_bed = False
        self.left_unattended = False
        # Since when the monitor has been on and out of privacy mode without a break.
        self._watching_since: float | None = None
        self.last_motion: float | None = None
        self.events: deque[dict[str, Any]] = deque(maxlen=MAX_EVENTS)
        self._state_times = state_times
        # Why an assessment is due. One picture answers all of them.
        self._ai_requests: set[str] = set()
        self._last_ai = now
        self._recheck_at: float | None = None
        self._vox_action: VoxAction | None = None
        # When the current cough bout began (the ON that was counted); None between bouts.
        self._cough_on_at: float | None = None
        # Rule alerts loaded by restore(); held briefly so tick 0 cannot wipe them before MQTT arrives.
        self._restored_rules: set[AlertKind] = set()
        self._restored_at: float | None = None
        # Problems listed by a restored alert, until their sources have reported again.
        self._restored_problems: set[str] = set()
        # The source of an alerted crying went away: since when it has been quiet again.
        self._crying_unconfirmed = False
        # It went away with a restart, so which detector had heard it is not known.
        self._crying_restored = False
        self._quiet_since: float | None = None
        # The source of the pet signal went away, and has not yet shown that the bed is free.
        self._pet_unconfirmed = False
        self._last_observation = now
        self.local_only = False

    # -- inputs ------------------------------------------------------------

    def set_presence(self, in_bed: bool | None, now: float, delay_s: float = 0.0) -> None:
        """The presence sensor reported whether the child is in bed.

        `delay_s` is how late the reading can be: the radar distance window
        confirms an empty bed only after a while, and a caregiver who lifted
        the child out may be gone by then.

        Only a child that left while the monitor was watching has left
        unattended. An unknown bed neither starts nor ends that.
        """
        self._follow_watching(now)
        if in_bed is True:
            self._was_in_bed = self._watching_since is not None
            self.left_unattended = False
        elif in_bed is False:
            self.signals.forget_breathing()
            # A late reading may tell of a time before the monitor was switched on.
            watched = self._watching_since is not None and now - self._watching_since >= delay_s
            if self._was_in_bed and watched and not self.signals.caregiver_present(now, extra_s=delay_s):
                self.left_unattended = True
            self._was_in_bed = False
        self.signals.presence = in_bed

    def forget_presence(self) -> None:
        """No source of this sleep place tells whether the bed is occupied."""
        self._was_in_bed = False
        self.left_unattended = False

    def _follow_watching(self, now: float) -> None:
        """Switching on, or the end of privacy mode, starts with a clean slate."""
        if not self.settings.armed or self.settings.privacy:
            self._watching_since = None
            self.forget_presence()
        elif self._watching_since is None:
            self._watching_since = now

    def set_cough(self, active: bool, now: float) -> None:
        """Frigate heard coughing, or stopped hearing it. Counted, never alerted on."""
        if not active:
            self._cough_on_at = None
            return
        # An ON long after the last one, with no OFF between, means the OFF was lost.
        if self._cough_on_at is None or now - self._cough_on_at >= COUGH_STALE_S:
            self._cough_on_at = now
            self.sleep_log.cough(now)
            self._log("cough", now)

    def set_motion(self, active: bool, now: float) -> None:
        """The camera reported movement."""
        if active or self.signals.motion.active:
            # Also when it ends: that is the latest moment something moved.
            self.signals.last_gross = now
        self.signals.motion.set(active, now)
        if active:
            self.last_motion = now

    def lose_motion(self, now: float) -> None:
        """The movement source is gone: no movement is known, and no calm either."""
        if self.signals.motion.active:
            self.set_motion(False, now)
        self.signals.motion.forget(now)

    def lose_pet(self, now: float) -> None:
        """The source is gone: whether a pet is in the bed is not known until it reports again."""
        self.signals.pet_in_bed.forget(now)
        self._pet_unconfirmed = True

    def change_place(self, now: float) -> None:
        """A different sleep place is active: forget what the old one reported."""
        self._enter(ChildState.UNKNOWN, now)
        self.vital_log.update(False, {}, now)
        self._ai_requests.clear()
        self._recheck_at = None
        self._awake_note = False
        self.ai_available = None
        self.last_motion = None
        # What somebody has seen, and what was only just told, was about the other bed.
        for kind in (AI_KINDS | RULE_KINDS) - HOUSE_KINDS:
            self.alerts.clear(kind, now)
            self.alerts.forget_cooldown(kind)
        self.signals = Signals()
        self.durations = Durations()
        self.coverage = Coverage()
        # The audio relay plays the old room, so it does not count as playing here.
        self.vox.playing = False
        self.forget_presence()
        self._cough_on_at = None
        self._restored_rules.clear()
        self._restored_at = None
        self._restored_problems.clear()
        self._crying_unconfirmed = False
        self.assessment = None
        self.watchdog.restart_grace(now)
        self.function_test.change_place()
        self._log("place_changed", now, place=self.settings.active_place)

    # -- the clock ---------------------------------------------------------

    def tick(self, now: float, profile: AgeProfile) -> None:
        """Re-evaluate state, rules and notification timing."""
        self._last_observation = now
        settings = self.settings
        active = settings.armed and not settings.privacy
        self._follow_watching(now)
        self.alerts.everyone = settings.mode.value == "babysitter"
        self.alerts.local_immediately = self.local_only or self.signals.internet is False
        self.alerts.snooze_until = settings.snooze_until
        if (self.alerts.times.warning_escalate_s, self.alerts.times.remind_s) != (
            settings.escalate_s, settings.remind_min * 60.0
        ):
            self.alerts.times = replace(
                self.alerts.times, warning_escalate_s=settings.escalate_s, remind_s=settings.remind_min * 60.0
            )

        problems = self.watchdog.problems(now)
        if self.signals.microphone_flat(now):
            problems.append(MICROPHONE)
        # Both keep their own time, also while only the more serious one is shown.
        unjudged, patchy = self._breathing_unjudged(now), self._breathing_patchy(now)
        if unjudged:
            problems.append(BREATHING_UNJUDGED)
        elif patchy:
            problems.append(BREATHING_PATCHY)
        if problems != self.problems:
            self._log("problems", now, problems=list(problems))
        self.problems = problems

        # The state must not lag behind the warning: with a short warning delay
        # the phone would say "crying" while the state still says "asleep".
        confirm = min(self._state_times.cry_confirm_s, settings.cry_warning_delay())
        new_state = next_state(
            self.state,
            self.state_since,
            self.signals,
            usable=self.watchdog.usable(now) and not settings.privacy,
            now=now,
            times=replace(self._state_times, cry_confirm_s=confirm),
        )
        if new_state is not self.state:
            if self.state is ChildState.CRYING and new_state is ChildState.UNKNOWN and AlertKind.CRYING in self.alerts.active:
                # The source went away before the quiet had lasted long enough.
                self._crying_unconfirmed, self._crying_restored = True, False
                self._quiet_since = None
            self._enter(new_state, now)
        if not active:
            self._forget_unconfirmed_crying()
        if self._woke_at is not None and (self.signals.crying.active or self.signals.scream.active):
            # Crying, even before it is confirmed as a state, is not a calm wake-up.
            self._woke_at = None
        if self._woke_at is not None and now - self._woke_at >= AWAKE_CALM_S:
            self._woke_at = None
            self._awake_note = active and settings.awake_note
        if self.state is ChildState.ATTENDED:
            self.left_unattended = False
            # The child may be lifted out; breathing has to be seen again afterwards.
            self.signals.forget_breathing()

        desired = evaluate(
            RuleContext(
                signals=self.signals,
                settings=settings,
                profile=profile,
                state=self.state,
                alerts=self.alerts,
                durations=self.durations,
                problems=self.problems,
                minor_problems=self._minor_problems(),
                left_unattended=self.left_unattended,
                now=now,
                waiting=self._waiting_problems(now),
                crying_held=self._crying_held(now),
            )
        )
        self.signals.distress_unconfirmed = self._crying_unconfirmed
        wanted = {item.kind for item in desired}
        pet_held = self._pet_held(now)
        if self._restored_rules:
            if self._restored_at is None:
                self._restored_at = now
            self._restored_rules -= wanted
            if now - self._restored_at >= RESTORE_HOLD_S:
                self._restored_rules.clear()
        for item in desired:
            current = self.alerts.active.get(item.kind)
            detail = item.detail
            if item.kind is AlertKind.NO_BREATHING and current and not current.shadow and not current.acked:
                # With two silent sources, losing one must not erase its
                # contribution while the other still reports silence.
                sources = set(current.detail.get("sources", [])) | set(detail["sources"])
                detail = {**detail, "sources": sorted(sources)}
            if self.alerts.track_causes(item.kind, item.level, detail, item.causes, item.fresh, item.known, now):
                continue
            self.alerts.raise_alert(item.kind, item.level, detail, now, shadow=item.shadow)
            if current is None:
                self._log("alert", now, kind=item.kind.value, level=int(item.level), shadow=item.shadow, detail=item.detail)
                if item.kind is AlertKind.NO_BREATHING:
                    self._ai_requests.add("no_breathing")
                    self.vital_log.hint(now, shadow=item.shadow)
        for kind in RULE_KINDS - wanted:
            if kind is AlertKind.NO_BREATHING and active and settings.breathing_alert:
                # Disconnect, conflicting occupancy or an expired sample is never
                # a recovery. Only new observations from the original sources
                # can resolve an unanswered live incident.
                incident = self.alerts.active.get(kind)
                if incident and not incident.shadow and not incident.acked:
                    sources = incident.detail.get("sources", [])
                    if not sources or not all(
                        (reading := self.signals.vitals.get(source)) is not None
                        and reading.usable(now) and reading.breathing and not reading.moving
                        and reading.last_breathing is not None and reading.last_breathing > incident.raised_at
                        and reading.quiet_for(now, self.signals.last_gross) == 0
                        for source in sources
                    ):
                        continue
            if kind is AlertKind.PET_IN_BED and active and pet_held:
                continue
            if kind in self._restored_rules and (active or kind is AlertKind.SMOKE) and self.state is not ChildState.ATTENDED:
                continue
            if kind in self.alerts.active:
                self.alerts.clear(kind, now)
                self._log("alert_cleared", now, kind=kind.value)
        signals = self.signals
        crying = [flag.since for flag in (signals.crying, signals.scream) if flag.active]
        crying_expected = (
            self.crying_expected
            if self.crying_expected is not None
            else (self.watchdog.expects(AUDIO) or self.watchdog.expects(CRY_SENSOR))
        )
        result = self.function_test.update(
            now,
            sound_expected=self.watchdog.expects(AUDIO),
            crying_expected=crying_expected,
            level_changed=signals.level_changed,
            crying_since=max(crying, default=None),
            problems=bool(self.problems) or not self.watchdog.ready(now),
        )
        if result is not None:
            self._function_test_result = result
            self._log("function_test", now, passed=result["passed"], steps=result["steps"])
        # The configured sources count from the start, also before their first reading.
        names = self.expected_vitals if self.expected_vitals is not None else set(self.signals.vitals)
        self.vital_log.update(
            active and self.state in (ChildState.ASLEEP, ChildState.RESTLESS),
            {
                name: reading is not None and reading.usable(now)
                for name in names
                for reading in (self.signals.vitals.get(name),)
            },
            now,
        )
        if not active or self.state is ChildState.ATTENDED:
            # The AI alerts pause with the child-related rules.
            for kind in AI_KINDS:
                self.alerts.clear(kind, now)
            self._recheck_at = None

        self.alerts.tick(now)

        signals = self.signals
        noise_for = max(signals.loud.active_for(now), signals.distress_for(now))
        quiet_for = min(signals.loud.inactive_for(now), signals.distress_quiet_for(now))
        action = self.vox.update(enabled=active and settings.vox_enabled, noise_for=noise_for, quiet_for=quiet_for, now=now)
        if action is not None:
            self._vox_action = action

        if active and settings.ai_enabled and self.state is not ChildState.ATTENDED:
            if self._recheck_at is not None and now >= self._recheck_at:
                self._recheck_at = None
                self._ai_requests.add("recheck")
            elif now - self._last_ai >= settings.ai_interval_min * 60.0:
                self._ai_requests.add("routine")
        else:
            self._ai_requests.clear()

    def _breathing_unjudged(self, now: float) -> bool:
        """True when the breathing-movement alert is on, but could not have been raised for a while.

        A child that is awake moves all the time, so it only counts while the
        child is taken to be asleep.
        """
        depends = self.settings.armed and not self.settings.privacy and self.settings.breathing_alert
        resting = self.state in (ChildState.ASLEEP, ChildState.RESTLESS)
        blind = depends and resting and self.signals.breathing_unjudged(now)
        return self.durations.held(BREATHING_UNJUDGED, blind, now) >= UNJUDGED_S

    def _breathing_patchy(self, now: float) -> bool:
        """True when the breathing-movement alert could have worked only now and then lately.

        One readable moment ends `breathing_unjudged`, although a stop may go
        unnoticed for all the minutes before and after it.
        """
        depends = self.settings.armed and not self.settings.privacy and self.settings.breathing_alert
        if not depends or self.state in (ChildState.ATTENDED, ChildState.EMPTY):
            # Whoever is there may have moved the sensor: what was before says nothing about now.
            self.coverage = Coverage()
        elif self.state in (ChildState.ASLEEP, ChildState.RESTLESS):
            readings = self.signals.vitals.values()
            self.coverage.look(
                now,
                reporting=any(reading.usable(now) for reading in readings),
                judged=any(reading.quiet_for(now, self.signals.last_gross) is not None for reading in readings),
            )
        else:
            self.coverage.pause()
        return self.coverage.poor

    def _minor_problems(self) -> frozenset[str]:
        """Problems that are shown but do not notify.

        A lost vital source counts fully once the breathing-movement alert is
        switched on: then an alert depends on it.
        """
        return frozenset(name for name in self.problems if self._is_minor(name))

    def _is_minor(self, name: str) -> bool:
        if name == BREATHING_PATCHY:
            # Restless sleep alone can cause it. Worth knowing, but not worth waking anybody.
            return True
        return self.watchdog.minor(name) and not (self.settings.breathing_alert and name in VITAL_SOURCES)

    def _waiting_problems(self, now: float) -> frozenset[str]:
        """Problems from before a restart that their sources have neither confirmed nor ended yet."""
        self._restored_problems = {name for name in self._restored_problems if self.watchdog.undecided(name, now)}
        return frozenset(name for name in self._restored_problems if not self._is_minor(name))

    def _crying_held(self, now: float) -> bool:
        """True while crying has to count although its source went away.

        A disconnect is not a child that calmed down. An unanswered alert ends
        when somebody answers or comes, or after the usual stretch of quiet from
        a source that works again. Frigate does not repeat the ON of a crying
        that simply goes on, so without a new report the room has to be quiet
        too. For the same reason a room that stays loud raises the alert when
        the source was lost before there was one.
        """
        signals = self.signals
        incident = self.alerts.active.get(AlertKind.CRYING)
        lost = signals.distress_lost()
        unreported = lost or (self._crying_restored and signals.crying.updated is None)
        heard = signals.crying.active or signals.scream.active
        if (
            (incident is not None and (incident.shadow or incident.acked))
            or self.state is ChildState.ATTENDED
            # The state alone is no report: it stays "crying" for a while without a source.
            or (self.state is ChildState.CRYING and heard)
        ):
            self._forget_unconfirmed_crying()
            return False
        if lost and not self._crying_unconfirmed:
            self._crying_unconfirmed, self._crying_restored = True, False
            self._quiet_since = None
        if not self._crying_unconfirmed:
            return False
        # Once the detector says that the crying ended, loudness alone raises nothing.
        ended = not (unreported or heard)
        held = incident is not None or (
            not ended and self.watchdog.usable(now)
            and signals.loud.active_for(now) >= self.settings.cry_warning_delay()
        )
        if (
            not self.watchdog.usable(now)
            or heard
            or (unreported and (signals.loud.active or signals.sound_masked(now)))
        ):
            self._quiet_since = None
            return held
        if self._quiet_since is None:
            self._quiet_since = now
        if now - self._quiet_since < self._state_times.crying_calm_s:
            return held
        self._forget_unconfirmed_crying()
        return False

    def _forget_unconfirmed_crying(self) -> None:
        """Somebody answered or came, quiet is confirmed, or nobody wants to be told."""
        self._crying_unconfirmed = False
        self._quiet_since = None
        self.signals.forget_lost_distress()

    def _pet_held(self, now: float) -> bool:
        """True while an unanswered pet alert has to stay although its source went away.

        A lost connection is not a pet that left. And a Frigate that has just
        started reports an empty bed before it has looked: only a bed that stays
        empty for a while counts.
        """
        pet = self.signals.pet_in_bed
        if not pet.lost and (pet.active or pet.inactive_for(now) >= PET_GONE_S):
            self._pet_unconfirmed = False
        incident = self.alerts.active.get(AlertKind.PET_IN_BED)
        return self._pet_unconfirmed and incident is not None and not incident.acked

    def serious_problems(self) -> list[str]:
        """Problems that mean the monitor cannot be relied on right now."""
        minor = self._minor_problems()
        return [name for name in self.problems if name not in minor]

    def _enter(self, new_state: ChildState, now: float) -> None:
        previous = self.state
        self.sleep_log.on_state(
            previous, new_state, now, mode=self.settings.mode.value, place=self.settings.active_place
        )
        woke = new_state is ChildState.AWAKE and previous in (ChildState.ASLEEP, ChildState.RESTLESS)
        self._woke_at = now if woke else None
        self.state = new_state
        self.state_since = now
        self._log("state", now, previous=previous.value, state=new_state.value)
        if new_state in (ChildState.CRYING, ChildState.AWAKE):
            self._ai_requests.add("state_change")

    # -- AI ----------------------------------------------------------------

    def peek_ai_request(self) -> str | None:
        """Return the most pressing reason why an assessment is due, without consuming it."""
        return next((reason for reason in AI_REASONS if reason in self._ai_requests), None)

    def take_ai_request(self, now: float) -> str | None:
        """Return why an assessment is due, once, or None."""
        reason = self.peek_ai_request()
        self._ai_requests.clear()
        if reason is not None:
            self._last_ai = now
        return reason

    def discard_ai_request(self, now: float | None = None) -> None:
        """Drop the most pressing reason only; what else was waiting still is."""
        if now is not None:
            self._log("ai_skipped", now, reason=self.peek_ai_request(), cause="priority_budget")
        self._ai_requests.discard(self.peek_ai_request() or "")

    def invalidate_assessment(self) -> None:
        """No assessment or scheduled second look crosses a privacy or place boundary."""
        self.assessment = None
        self.ai_available = None
        self._ai_requests.clear()
        self._recheck_at = None

    def apply_assessment(
        self, assessment: Assessment, now: float, profile: AgeProfile, reason: str, *, changed_frame: bool = True
    ) -> None:
        """Take in a validated AI answer. It can only touch the AI alert kinds."""
        previous = self.assessment
        self.assessment = assessment
        self.ai_available = True
        self._log(
            "assessment",
            now,
            reason=reason,
            verdict=assessment.verdict,
            position=assessment.position,
            airway_risk=assessment.airway_risk,
            confidence=assessment.confidence,
        )
        active = self.settings.armed and not self.settings.privacy
        if not active or self.state is ChildState.ATTENDED:
            return
        # A repeated blocked view may still warn of a camera problem.
        comparison = previous if changed_frame or not assessment.view_ok else None
        desired = [self._confirmed(item) for item in evaluate_assessment(assessment, comparison, profile)]
        wanted = {item.kind for item in desired}
        unsure = (
            not changed_frame or assessment.confidence < MIN_CONFIDENCE
            or not assessment.view_ok or assessment.presence == "not_visible"
        )

        def inconclusive(kind: AlertKind) -> bool:
            # A hint and an absent finding need the same evidence to lower a live alert.
            return (
                unsure
                or kind in (AlertKind.PRONE_POSITION, AlertKind.STANDING) and assessment.position == "unknown"
                or kind is AlertKind.AIRWAY_RISK and assessment.face_visible is None
            )

        for item in desired:
            existing = self.alerts.active.get(item.kind)
            if (
                existing is not None and existing.level >= AlertLevel.WARNING
                and item.level < existing.level and inconclusive(item.kind)
            ):
                continue
            self.alerts.raise_alert(item.kind, item.level, item.detail, now)
            if existing is None:
                self._log("alert", now, kind=item.kind.value, level=int(item.level), source="ai")
        for kind in AI_KINDS - wanted:
            existing = self.alerts.active.get(kind)
            if existing is None:
                continue
            if existing.level >= AlertLevel.WARNING and inconclusive(kind):
                continue
            self.alerts.clear(kind, now)
            self._log("alert_cleared", now, kind=kind.value)
        # One confirming look, never a loop of rechecks.
        if reason != "recheck" and needs_recheck(desired, profile):
            self._recheck_at = now + RECHECK_AFTER_S

    def _confirmed(self, item: Desired) -> Desired:
        """A danger that two looks have confirmed stays critical for as long as it is seen.

        The look before may be too old to confirm this one, but it is still the
        same danger. Calling it a warning now would only let the next look raise
        the same alarm again, also for somebody who has already answered it.
        """
        existing = self.alerts.active.get(item.kind)
        if (
            item.level is AlertLevel.WARNING
            and item.kind in (AlertKind.AIRWAY_RISK, AlertKind.PRONE_POSITION)
            and existing is not None and existing.level is AlertLevel.CRITICAL
        ):
            return replace(item, level=AlertLevel.CRITICAL)
        return item

    def ai_failed(self, now: float, error: str) -> None:
        """The AI did not answer usefully. Deterministic alerts are unaffected."""
        if self.ai_available is not False:
            self._log("ai_failed", now, error=error)
        self.ai_available = False
        self.assessment = None

    # -- user actions ------------------------------------------------------

    def acknowledge(self, now: float, *, from_push: bool = False, only: AlertKind | None = None) -> int:
        """Someone has seen the alerts.

        Only "Seen" on a phone counts for the function test: a button in Home
        Assistant proves nothing about the push.
        """
        test = self.alerts.active.get(AlertKind.TEST)
        if from_push and only in (None, AlertKind.TEST) and test is not None and not test.acked:
            self.function_test.seen()
        count = self.alerts.acknowledge(now, only=only)
        self._log("acknowledged", now, count=count)
        return count

    def snooze(self, seconds: float, now: float) -> None:
        """Hold warnings back for a while; critical alerts still come through."""
        self.settings.snooze_until = now + seconds
        self.alerts.snooze(self.settings.snooze_until, now)
        self._log("snoozed", now, seconds=seconds)

    def test_alert(self, now: float, level: AlertLevel = AlertLevel.CRITICAL) -> None:
        """Raise a test alert that runs the full notification chain."""
        self.alerts.clear(AlertKind.TEST, now)
        # Whoever presses the button twice wants to see two test alerts.
        self.alerts.forget_cooldown(AlertKind.TEST)
        self.alerts.raise_alert(AlertKind.TEST, level, {}, now)
        self._log("test_alert", now, level=int(level))

    def start_function_test(self, now: float) -> None:
        """Begin the guided function test: it starts with a critical test alert."""
        self.function_test.start(now)
        self._log("function_test_started", now)
        self.test_alert(now)

    def take_awake_note(self) -> bool:
        """True once after the child woke and stayed calm, if that note is switched on."""
        note, self._awake_note = self._awake_note, False
        return note

    def _tired_window(self) -> tuple[float, float] | None:
        """From when to when the child usually gets tired again, while it is known to be up."""
        awake = self.sleep_log.awake_since()
        if awake is None or self.wake_window is None or self.state is ChildState.UNKNOWN:
            return None
        return awake + self.wake_window[0], awake + self.wake_window[1]

    def take_tired_note(self, now: float) -> float | None:
        """Seconds awake, once per wake-up, when the wake window has begun and its note is on."""
        window = self._tired_window()
        awake = self.sleep_log.awake_since()
        settings = self.settings
        if window is None or awake is None or awake == self._tired_told:
            return None
        if not (settings.tired_note and settings.armed and not settings.privacy):
            return None
        if not window[0] <= now < window[1]:
            return None
        self._tired_told = awake
        return now - awake

    def take_function_test_result(self) -> dict[str, Any] | None:
        """Return and forget the result of a function test that has just ended."""
        result, self._function_test_result = self._function_test_result, None
        return result

    def report_interruption(self, seconds: float, now: float) -> None:
        """Monitoring was down while armed, e.g. during a restart."""
        self.alerts.raise_alert(AlertKind.INTERRUPTION, AlertLevel.WARNING, {"seconds": round(seconds)}, now)
        self._log("interruption", now, seconds=round(seconds))

    def force_state(self, state: ChildState, now: float) -> None:
        """Manually mark the child as asleep or awake."""
        if state is not self.state:
            self._enter(state, now)

    # -- outputs -----------------------------------------------------------

    def drain_notifications(self) -> list[Notification]:
        """Return and forget the pending notifications."""
        return self.alerts.drain()

    def take_vox_action(self) -> VoxAction | None:
        """Return and forget the pending audio relay action."""
        action, self._vox_action = self._vox_action, None
        return action

    def _log(self, event: str, now: float, /, **detail: Any) -> None:
        self.events.append({"at": now, "type": event, **detail})

    def _breathing(self, now: float) -> tuple[bool | None, float | None, dict[str, float]]:
        usable = sorted(
            ((name, reading) for name, reading in self.signals.vitals.items() if reading.usable(now)),
            key=lambda item: item[0],
        )
        if not usable:
            return None, None, {}
        rates = {name: round(reading.rate, 1) for name, reading in usable if reading.rate is not None}
        rate = next(iter(rates.values()), None)
        if any(reading.breathing for _, reading in usable):
            return True, rate, rates
        # Gross movement is a sign of life, never "no breathing movement".
        if any(reading.moving for _, reading in usable):
            return None, None, {}
        return False, None, {}

    def snapshot(self, now: float, day_start: float, night_start: float) -> Snapshot:
        """Return the values the entities show."""
        top = self.alerts.top
        breathing, rate, breathing_sources = self._breathing(now)
        signals = self.signals
        tired = self._tired_window()
        return Snapshot(
            state=self.state,
            state_since=self.state_since,
            level=self.alerts.level,
            alert_kind=top.kind if top else None,
            alert_level=top.level if top else AlertLevel.NONE,
            alert_detail=dict(top.detail) if top else {},
            needs_attention=self.alerts.needs_attention(),
            alerts=tuple(
                {
                    "kind": alert.kind.value,
                    "level": alert.level.name.lower(),
                    "acknowledged": alert.acked,
                    "shadow": alert.shadow,
                    "since": alert.raised_at,
                }
                for alert in self.alerts.active.values()
            ),
            problems=tuple(self.problems),
            crying=signals.crying.active or signals.scream.active,
            motion=signals.motion.active,
            in_bed=signals.presence,
            attended=self.state is ChildState.ATTENDED,
            breathing=breathing,
            breathing_rate=rate,
            breathing_sources=breathing_sources,
            level_db=signals.level_db,
            baseline_db=signals.baseline_db,
            temperature=signals.temperature,
            humidity=signals.humidity,
            last_motion=self.last_motion,
            asleep_since=self.sleep_log.asleep_since(),
            awake_since=self.sleep_log.awake_since(),
            tired_from=tired[0] if tired else None,
            tired_until=tired[1] if tired else None,
            last_sleep_s=self.sleep_log.last_session_seconds(),
            slept_today_s=self.sleep_log.slept_between(day_start, now),
            cried_today_s=self.sleep_log.cried_between(day_start, now),
            wakeups_tonight=self.sleep_log.wakeups_between(night_start, now),
            coughs_tonight=self.sleep_log.coughs_between(night_start, now),
            vox_playing=self.vox.playing,
            assessment=self.assessment,
            ai_available=self.ai_available,
        )

    # -- persistence -------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Return what must survive a restart."""
        return {
            "settings": self.settings.to_dict(),
            "alerts": self.alerts.to_dict(),
            "durations": self.durations.to_dict(),
            "sleep_log": self.sleep_log.to_dict(),
            "last_observation": self._last_observation,
            "vital_log": self.vital_log.to_dict(),
            "night_history": self.night_history.to_dict(),
            "function_test": self.function_test.to_dict(),
            "baseline_db": self.signals.baseline_db,
            # A bout in progress survives a restart, so a replayed ON is not counted twice.
            "cough_on_at": self._cough_on_at,
            # A wake window already told is not told again after a restart.
            "tired_told": self._tired_told,
        }

    def restore(self, raw: dict[str, Any] | None) -> None:
        """Take over stored alerts, sleep log and noise floor."""
        if not raw:
            return
        self.alerts.restore(raw.get("alerts"))
        saved = raw.get("last_alive", raw.get("last_observation"))
        if isinstance(saved, (int, float)) and math.isfinite(saved) and saved > self._last_observation:
            # A backwards clock step across a restart must not postpone
            # escalation or require a recovery reading from the future.
            shift = saved - self._last_observation
            self.alerts.snooze_until = self.settings.snooze_until = 0.0
            for incident in self.alerts.active.values():
                incident.raised_at -= shift
                incident.level_since -= shift
                incident.last_push -= shift
                if incident.acked_at is not None:
                    incident.acked_at -= shift
                if incident.unanswered_since is not None:
                    incident.unanswered_since -= shift
                incident.held_until = incident.deferred_until = 0.0
        # A test alert does not outlive a restart: a running function test does not either,
        # and a test alert left over would ring without a test behind it.
        self.alerts.active.pop(AlertKind.TEST, None)
        self._restored_rules = {kind for kind in self.alerts.active if kind in RULE_KINDS}
        self._restored_at = None
        observed = raw.get("last_observation", raw.get("last_alive"))
        # Time nobody was watching neither ages a condition nor makes a known cause new.
        gap = 0.0
        if isinstance(observed, (int, float)) and math.isfinite(observed):
            gap = self._last_observation - observed
        self.durations.restore(raw.get("durations"), gap, self._last_observation)
        for incident in self.alerts.active.values():
            incident.covered = {name: at + gap for name, at in incident.covered.items()}
            incident.quiet_until = {name: at + gap for name, at in incident.quiet_until.items()}
        failure = self.alerts.active.get(AlertKind.MONITORING_FAILURE)
        if failure is not None:
            self._restored_problems = {str(name) for name in failure.detail.get("problems", ())}
        # Nobody has seen the child come back: an empty bed is still an empty bed.
        self.left_unattended = any(
            kind in self.alerts.active for kind in (AlertKind.LEFT_BED, AlertKind.BED_EMPTY_UNSEEN)
        )
        # The ON behind an unanswered crying alert is not repeated after a restart.
        self._crying_unconfirmed = self._crying_restored = AlertKind.CRYING in self.alerts.active
        self.signals.distress_unconfirmed = self._crying_unconfirmed
        self.sleep_log.restore(raw.get("sleep_log"))
        self.sleep_log.interrupt(observed, resumed_at=self._last_observation)
        self.vital_log.restore(raw.get("vital_log"), resumed_at=self._last_observation)
        self.night_history.restore(raw.get("night_history"))
        if isinstance(observed, (int, float)) and observed > self._last_observation:
            self.night_history.discard_open_samples()
        self.function_test.restore(raw.get("function_test"))
        baseline = raw.get("baseline_db")
        if isinstance(baseline, (int, float)) and math.isfinite(baseline):
            self.signals.baseline_db = float(baseline)
        cough = raw.get("cough_on_at")
        if isinstance(cough, (int, float)):
            self._cough_on_at = float(cough)
        told = raw.get("tired_told")
        if isinstance(told, (int, float)):
            self._tired_told = float(told)
