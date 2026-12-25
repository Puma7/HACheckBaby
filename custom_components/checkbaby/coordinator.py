"""Connects the monitor core to Home Assistant: sources in, actions out."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Coroutine
from datetime import date, datetime, timedelta
from dataclasses import fields, replace
from functools import partial
import hashlib
import time
import logging
import math
from typing import TYPE_CHECKING, Any

from homeassistant.components import persistent_notification
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    EVENT_HOMEASSISTANT_STOP,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfLength,
    UnitOfTemperature,
)
from homeassistant.core import CALLBACK_TYPE, CoreState, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import DistanceConverter

from .ai_policy import Budget
from .ai_schema import INSTRUCTIONS, STRUCTURE, Assessment, parse_assessment
from .alerts import Notification
from .auto_arm import AutoArm, window_id
from .batteries import PhoneWatch, find_phones, low_sensors
from .const import (
    ACTION_ACK,
    ACTION_SNOOZE,
    AI_TIMEOUT_SECONDS,
    CONF_AI_BUDGET,
    CONF_AI_CONSENT,
    CONF_AI_ENTITIES,
    CONF_DECISION_KEY,
    CONF_INTERNET_ENTITY,
    CONF_LOCAL_ALARM,
    CONF_SMOKE_ENTITIES,
    CONF_TOPIC_PREFIX,
    CONF_VOX_PLAYER,
    DEFAULT_AI_BUDGET,
    DEFAULT_ENGINE_PREFIX,
    DEFAULT_TOPIC_PREFIX,
    DOMAIN,
    HEARTBEAT_SECONDS,
    INTERRUPTION_SECONDS,
    SNOOZE_SECONDS,
    SOURCE_AUDIO,
    SOURCE_CAMERA,
    SOURCE_CRY_SENSOR,
    SOURCE_DOOR,
    SOURCE_ENGINE,
    SOURCE_FRIGATE,
    SOURCE_HUMIDITY,
    SOURCE_INTERNET,
    SOURCE_LOCAL_ALARM,
    SOURCE_MOTION,
    SOURCE_MQTT,
    SOURCE_NOTIFY,
    SOURCE_PLACE,
    SOURCE_PRESENCE,
    SOURCE_DISTANCE_SENSOR,
    SOURCE_SMOKE,
    SOURCE_TEMPERATURE,
    SOURCE_VITAL_SENSOR,
    SUBENTRY_PLACE,
    TICK_SECONDS,
    VITAL_RADAR,
    VITAL_VIDEO,
)
from .models import CheckBabyConfigEntry, SleepPlace
from .monitor import Monitor, Snapshot
from .night_history import NightHistory
from .notifier import Notifier, settings_tag
from .nights import Night
from .openrouter import DecisionError, async_decide
from .overview import ViewInput, overview, stopped_overview
from .profiles import AgeProfile, age_in_days, profile_for
from .radar import (
    HEARTBEAT_MAX_AGE_S,
    LEAVE_S,
    LOW_RATE_GRACE_S,
    BedWindow,
    RadarHeartbeat,
    breathing_rate,
    heart_rate as filter_heart_rate,
    in_window,
    is_low,
    parse_vital_status,
)
from .decisions import DECISION_MODEL, build_request, read_decisions
from .function_test import DURATION_S as FUNCTION_TEST_S
from .report import morning_report_text, night_report, night_report_text, quick_check_text
from .settings import Settings
from .signals import AUDIO_FAULT_DISPROVED_S, VITAL_STALE_S, Flag, engine_observation, frigate_heard
from .texts import assessment_text, auto_arm_text, function_test_text, state_name, text
from .wake_window import wake_window_s
from .types import AlertKind, AlertLevel, Audience, AutoArmMode, ChildState, Mode, Stage
from .relay import AudioRelay
from .vox import VoxAction

if TYPE_CHECKING:
    # Loads an image library that a Home Assistant without cameras may not have.
    from homeassistant.components.camera import Image

_LOGGER = logging.getLogger(__name__)
_SETTING_KEYS = frozenset(item.name for item in fields(Settings))

_SOURCES = (
    "radar_disagreement",
    "motion_stale",
    "caregiver_stale",
    "crying_stale",
    "engine_simulated",
    SOURCE_MQTT,
    SOURCE_FRIGATE,
    SOURCE_AUDIO,
    SOURCE_CAMERA,
    SOURCE_CRY_SENSOR,
    SOURCE_DOOR,
    SOURCE_ENGINE,
    SOURCE_PLACE,
    SOURCE_SMOKE,
    SOURCE_VITAL_SENSOR,
    SOURCE_DISTANCE_SENSOR,
    SOURCE_LOCAL_ALARM,
    SOURCE_PRESENCE,
    SOURCE_MOTION,
    SOURCE_TEMPERATURE,
    SOURCE_HUMIDITY,
    SOURCE_INTERNET,
)
_PRIORITY_AI_REASONS = frozenset({"recheck", "no_breathing"})
_LANGUAGE_NAMES = {"de": "German", "en": "English"}
# MQTT topics whose last message still holds when it is delivered late (retained).
_LASTING_TOPICS = ("/available", "/availability", "/status/audio", "/audio/state", "/state")
# A smaller difference between the clocks is reading time and drift, not a step.
_CLOCK_STEP_S = 0.5
# A legacy distance sensor may only report occasionally. It cannot refresh a vital.
_DISTANCE_MAX_AGE = 120.0
_BED_SYNC_S = 4.0
# Entities are told about a new snapshot at least this often, even if nothing changed.
_REFRESH_SECONDS = 60.0
# The parents' view does not trust an evaluation older than this.
_VIEW_STALE_S = 150.0
# Without a morning report the night is recorded at noon.
_NIGHT_CLOSES_HOUR = 12.0
# The night is named after its evening: from this hour on a new night runs.
_EVENING_HOUR = 18.0
# A stored clock offset beyond this is not a clock step but corrupt data.
_MAX_CLOCK_OFFSET_S = 366 * 86400.0
# A morning report later than this many hours after its time is not sent (Home Assistant was down).
_MORNING_REPORT_LATE_H = 2.0
_SAVE_DELAY_SECONDS = 15
# While armed, refresh last_alive on disk at most this often when nothing else changed.
_SAVE_ALIVE_SECONDS = 45.0
_HEARTBEAT_PRESS_TIMEOUT_S = 5.0
# Batteries empty over hours; looking them up is not worth more.
_BATTERIES_S = 60.0


def _heartbeat_failure(language: str, domain: str) -> str:
    """Keep device responses and exception details out of the notice."""
    if language.split("-")[0].lower() == "de":
        return (
            f"Das Lebenszeichen für den Ausfallsummer ({domain}.press) kam nicht an: Der Taster fehlt oder ist nicht "
            "erreichbar, oder der Aufruf ist fehlgeschlagen oder hat zu lange gedauert. Prüfe die Verbindung und direkt am Gerät, ob der Summer scharfgeschaltet ist."
        )
    return (
        f"The heartbeat for the outage buzzer ({domain}.press) did not get through: the button is missing or "
        "unavailable, or the call failed or timed out. Check the connection and verify at the device that the buzzer is armed."
    )


def _evening(night: float) -> date:
    """The local date of the evening a night began."""
    return dt_util.as_local(dt_util.utc_from_timestamp(night)).date()


def _close_night(history: NightHistory, night: float, report: dict[str, Any]) -> None:
    """Record a night that is over."""
    history.close(
        night,
        coughs=report["coughs"],
        slept_s=report["slept_seconds"],
        wakeups=report["wakeups"],
        cried_s=report["cried_seconds"],
        longest_s=report["longest_stretch_seconds"],
    )


class CheckBabyCoordinator(DataUpdateCoordinator[Snapshot]):
    """Feeds one child's monitor and carries out what it decides."""

    config_entry: CheckBabyConfigEntry

    def __init__(self, hass: HomeAssistant, entry: CheckBabyConfigEntry, child_name: str, birth_date: date) -> None:
        """Prepare the monitor; nothing is subscribed until async_start."""
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} {child_name}")
        # Runtime clock is epoch-shaped for logs, but deadlines advance only
        # with elapsed time. A wall clock step during a run is carried over
        # to the next run (clock_offset), so stored times stay comparable.
        self._epoch = dt_util.utcnow().timestamp() - time.monotonic()
        self._context = 0
        self.child_name = child_name
        self.birth_date = birth_date
        self.places: dict[str, SleepPlace] = {
            subentry_id: SleepPlace.from_data(subentry_id, subentry.title, subentry.data)
            for subentry_id, subentry in entry.subentries.items()
            if subentry.subentry_type == SUBENTRY_PLACE
        }
        self.settings = Settings()
        self.monitor = Monitor(self.settings, self._now())
        self.notifier = Notifier(hass, self)
        self.auto_arm = AutoArm()
        self.relay = AudioRelay(hass, self._schedule_save)
        self.phone_watch = PhoneWatch()
        self.low_sensors: list[str] = []
        self._batteries_at: float | None = None
        self._leftovers_cleared = False
        self.budget = Budget(int(entry.options.get(CONF_AI_BUDGET, DEFAULT_AI_BUDGET)))
        self.heart_rate: float | None = None
        self._shown_heart_rate: float | None = None
        self._bed_window: BedWindow | None = None
        self._radar_clock = RadarHeartbeat()
        self._disagreement_since: float | None = None
        self._sample_times: dict[str, tuple[datetime, float]] = {}
        self._test_due: bool | None = None
        # The end of the sleep whose wake window was already noted.
        self._subscribe_generation = 0
        self._in_bed_since: float | None = None
        # Since when the radar shows a rate too slow to be breathing (its 1.0).
        self._low_rate_since: float | None = None
        self.alert_listeners: list[Callable[[Notification], None]] = []
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self._settings_review: set[str] = set()
        self._source_unsubs: list[CALLBACK_TYPE] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._mqtt_expected = False
        self._mqtt_subscribed = self._mqtt_subscribing = False
        # The last value of each Frigate scream label and bed-zone animal, so a
        # lost connection can forget them together with the flags they feed.
        self._screams: dict[str, bool] = {}
        # The detectors behind the smoke alarm; None until they were read for the first time.
        self._smoke_from: set[str] | None = None
        # None: was there when the connection was lost.
        self._pets: dict[str, bool | None] = {}
        self._save_scheduled = False
        self._last_saved = 0.0
        self._saved_key: tuple[Any, ...] | None = None
        self._assessing = False
        self._last_frame: bytes | None = None
        self.ai_error = ""
        self._last_heartbeat = 0.0
        self._heartbeat_notices: set[str] = set()
        self._heartbeat_absent: set[str] = set()
        self._last_refresh = 0.0
        self._stopping = False
        self._offset = 0.0

    # -- small helpers -----------------------------------------------------

    def _now(self) -> float:
        return self._epoch + time.monotonic()

    def _wall_offset(self) -> float:
        """Seconds the wall clock is ahead of the runtime clock.

        Zero until the wall clock is stepped (NTP sync after start, a manual
        correction, a resumed VM). Deadlines keep the runtime clock; anything
        compared with the calendar or shown converts with this.
        """
        offset = dt_util.utcnow().timestamp() - self._now()
        # The two clocks are read one after the other. Without this a time that is shown
        # would differ by a microsecond each time, and count as a change of its entity.
        if abs(offset - self._offset) > _CLOCK_STEP_S:
            self._offset = offset
        return self._offset

    def runtime_now(self) -> float:
        """The clock deadlines and logs use, for readers outside the coordinator."""
        return self._now()

    def to_wall(self, at: float | None) -> float | None:
        """A runtime-clock time as a wall-clock timestamp, for display."""
        return None if at is None else at + self._wall_offset()

    @property
    def soothing(self) -> bool:
        """True while the gentle-soothing sound is reported as playing."""
        return self.monitor.signals.soothing(self._now())

    def set_soothing(self, playing: bool) -> None:
        """The soothing blueprint starts or stops its sound; not stored across restarts."""
        self.monitor.signals.set_soothing(playing, self._now())
        self.async_refresh_now()

    @property
    def profile(self) -> AgeProfile:
        """The age profile for today."""
        return profile_for(self.birth_date, dt_util.now().date())

    @property
    def active_place(self) -> SleepPlace | None:
        """The sleep place that is being monitored."""
        place_id = self.settings.active_place
        return self.places.get(place_id) if place_id else None

    @property
    def language(self) -> str:
        """Language for texts the integration writes itself."""
        return self.hass.config.language

    def _options(self, key: str, default: Any = None) -> Any:
        return self.config_entry.options.get(key, default)

    # -- lifecycle ---------------------------------------------------------

    async def async_start(self) -> None:
        """Load stored state, subscribe to the sources and start the clock."""
        raw: object = await self._store.async_load()
        stored: dict[str, Any] = raw if isinstance(raw, dict) else {}
        offset = stored.get("clock_offset")
        if isinstance(offset, (int, float)) and not isinstance(offset, bool) and abs(offset) < _MAX_CLOCK_OFFSET_S:
            # Continue the clock the stored times were taken with: a wall clock
            # stepped in the last run must not show up as an outage or shift
            # restored alerts. Shown times convert with _wall_offset().
            self._epoch -= float(offset)
        now = self._now()
        if raw is not None:
            self.settings, self._settings_review = Settings.restore_checked(
                stored.get("settings"), full_snapshot="last_observation" in stored
            )
            previous = stored.get("settings_review")
            if isinstance(previous, list):
                self._settings_review.update(name for name in _SETTING_KEYS if name in previous)
            if self._settings_review:
                self._notify_settings_review()
            self.monitor = Monitor(self.settings, now)
            self.monitor.restore(stored)
            self.auto_arm.restore(stored.get("auto_arm"))
            self.notifier.restore_outputs(stored)
            # Playing until the monitor says otherwise, which it does at once in a quiet room.
            self.monitor.vox.playing = self.relay.restore(stored)
            if self.relay.player not in (None, self._options(CONF_VOX_PLAYER)):
                # Another speaker was chosen meanwhile. The old one must not go on playing the room.
                self.relay.request_stop()
                self.monitor.vox.playing = False
        if self.settings.active_place is None:
            self.settings.active_place = next(iter(self.places), None)
        elif self.active_place is None and len(self.places) == 1:
            # The chosen place was deleted. The only one that is left needs no choice; among
            # several, a guess could watch an empty bed, so a person has to choose.
            self.settings.active_place = next(iter(self.places))
            self._leave_place(now)

        last_alive = stored.get("last_alive") if stored else None
        if self.settings.armed and not self.settings.privacy and isinstance(last_alive, (int, float)):
            gap = now - float(last_alive)
            if gap >= INTERRUPTION_SECONDS:
                self._follow_phones()
                self.monitor.report_interruption(gap, now)

        # A crash may have left a video behind.
        await self.notifier.clips.async_discard()
        await self._async_subscribe_sources()
        self._unsubs.append(
            async_track_time_interval(self.hass, self._handle_tick, timedelta(seconds=TICK_SECONDS))
        )
        self._unsubs.append(self.hass.bus.async_listen("mobile_app_notification_action", self._handle_action))
        self._unsubs.append(self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._handle_stop))
        self._update_issues()
        self.notifier.detach()
        self.async_refresh_now()

    async def async_stop(self, *, save: bool = True) -> None:
        """Unsubscribe everything, switch off this child's local alarm and save.

        A reload switches the alarm on again if the restored alerts still want it.
        """
        self._stopping = True
        self._context += 1
        # A subscription that is still under way ends itself.
        self._subscribe_generation += 1
        self.notifier.heartbeat_targets(self.settings.armed, False)
        for notice in self._heartbeat_notices:
            persistent_notification.async_dismiss(self.hass, notice)
        for unsub in (*self._unsubs, *self._source_unsubs):
            unsub()
        self._unsubs.clear()
        self._source_unsubs.clear()
        await asyncio.gather(
            self.notifier.async_release(), self.relay.async_release(), self.notifier.clips.async_discard()
        )
        if save:
            await self._store.async_save(self._data_to_save())

    def _data_to_save(self) -> dict[str, Any]:
        self._save_scheduled = False
        now = self._now()
        self._last_saved = now
        return {
            **self.monitor.to_dict(), "last_alive": now, "clock_offset": self._wall_offset(),
            "local_alarm_on": self.notifier.local_on,
            "pending_outputs": self.notifier.pending_outputs(),
            "reached": self.notifier.reached(),
            "relay_player": self.relay.player,
            "relay_stream": self.relay.stream,
            "settings_review": sorted(self._settings_review),
            "auto_arm": self.auto_arm.to_dict(),
        }

    def _notify_settings_review(self) -> None:
        """Only show known setting names. Keep the reminder separate for each entry."""
        entry_id = self.config_entry.entry_id
        tag = settings_tag(entry_id)
        if not self._settings_review:
            persistent_notification.async_dismiss(self.hass, tag)
            return
        names = ", ".join(f"`{key}`" for key in sorted(self._settings_review))
        persistent_notification.async_create(
            self.hass,
            text(self.language, "settings_review", fields=names),
            title=text(self.language, "settings_title", entry=entry_id[-6:]),
            notification_id=tag,
        )

    def _schedule_save(self) -> None:
        """Save soon. A pending save is left alone: rescheduling it on every tick would postpone it forever."""
        # What a cut short notification has to say after the stop is in that last save. A later
        # one would undo what the next run has stored, or bring a deleted child back.
        if not (self._save_scheduled or self._stopping):
            self._save_scheduled = True
            self._store.async_delay_save(self._data_to_save, _SAVE_DELAY_SECONDS)

    def _update_issues(self) -> None:
        entry_id = self.config_entry.entry_id
        placeholders = {"child": self.child_name}
        checks = {
            "no_alert_target": not self.notifier.has_target(),
            "no_sleep_place": not self.places,
            "choose_sleep_place": bool(self.places) and self.active_place is None,
            "mqtt_missing": self._mqtt_expected and not self._mqtt_available(),
        }
        for key, broken in checks.items():
            issue_id = f"{key}_{entry_id}"
            if broken:
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    issue_id,
                    is_fixable=False,
                    severity=ir.IssueSeverity.ERROR,
                    translation_key=key,
                    translation_placeholders=placeholders,
                )
            else:
                ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    def _update_test_reminder(self, now: float) -> None:
        """Show a repair note while the function test is due; touch the registry only on a change."""
        due = self.monitor.function_test.due(now, self.settings.function_test_days)
        if due == self._test_due:
            return
        self._test_due = due
        issue_id = f"function_test_due_{self.config_entry.entry_id}"
        if due:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="function_test_due",
                translation_placeholders={"child": self.child_name},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    # -- sources -----------------------------------------------------------

    def _mqtt_available(self) -> bool:
        return self.hass.config_entries.async_loaded_entries("mqtt") != []

    async def _async_subscribe_sources(self) -> None:
        """(Re)subscribe to everything the active sleep place provides."""
        self._subscribe_generation += 1
        self._radar_clock = RadarHeartbeat()
        self._disagreement_since = None
        self._in_bed_since = None
        self._sample_times.clear()
        for unsub in self._source_unsubs:
            unsub()
        self._source_unsubs.clear()
        watchdog = self.monitor.watchdog
        for name in _SOURCES:
            watchdog.forget(name)
        watchdog.expect(SOURCE_NOTIFY)
        if self._options(CONF_LOCAL_ALARM):
            # A local alarm that cannot be reached is shown; it wakes nobody by itself.
            watchdog.expect(SOURCE_LOCAL_ALARM, minor=True)
        if self._options(CONF_SMOKE_ENTITIES):
            watchdog.expect(SOURCE_SMOKE, minor=True)
        if self._options(CONF_INTERNET_ENTITY):
            watchdog.expect(SOURCE_INTERNET, minor=True)
        self._mqtt_expected = False
        self._mqtt_subscribed = self._mqtt_subscribing = False
        self._screams.clear()
        self._pets.clear()
        place = self.active_place
        self.monitor.expected_vitals = set()
        self.monitor.crying_expected = False
        if place is None:
            # Nothing is being monitored, and the state must say so.
            watchdog.expect(SOURCE_PLACE, core=True)
            watchdog.set_healthy(SOURCE_PLACE, False, self._now())
            return

        watched = [
            entity_id
            for entity_id in (
                place.presence_entity,
                place.door_entity,
                place.cry_entity,
                place.motion_entity,
                place.vital_heartbeat_entity or place.vital_status_entity,
                self._options(CONF_INTERNET_ENTITY),
                *self._options(CONF_SMOKE_ENTITIES, []),
            )
            if entity_id
        ]
        if watched:
            self._source_unsubs.append(
                async_track_state_change_event(self.hass, watched, self._handle_entity_event)
            )
        has_audio = bool(place.frigate_camera or place.cry_entity or place.level_entity)
        has_radar = bool(place.breath_rate_entity or place.vital_status_entity)
        self.monitor.crying_expected = bool(place.frigate_camera or place.cry_entity)
        if place.camera_entity:
            watchdog.expect(SOURCE_CAMERA, minor=True)
        for source, entity_id in (
            (SOURCE_DOOR, place.door_entity),
            (SOURCE_PRESENCE, place.presence_entity),
            # With a Frigate camera, movement comes from Frigate.
            (SOURCE_MOTION, None if place.frigate_camera else place.motion_entity),
            (SOURCE_TEMPERATURE, place.temperature_entity),
            (SOURCE_HUMIDITY, place.humidity_entity),
        ):
            if entity_id:
                watchdog.expect(source, minor=True)
        if has_radar:
            watchdog.expect(SOURCE_VITAL_SENSOR, core=not has_audio, minor=has_audio)
        if place.distance_entity:
            watchdog.expect(SOURCE_DISTANCE_SENSOR, minor=True)
        self._bed_window = (
            BedWindow(place.bed_distance_min_cm, place.bed_distance_max_cm) if place.distance_entity else None
        )
        # A low rate of the radar of another place says nothing about this one.
        self._low_rate_since = None
        if not place.frigate_camera:
            if place.level_entity:
                watchdog.expect(SOURCE_AUDIO, core=True)
            if place.cry_entity:
                watchdog.expect(SOURCE_CRY_SENSOR, core=True)

        # The vital sources this place has, counted in the night report from the start.
        self.monitor.expected_vitals = {
            name for name, on in ((VITAL_RADAR, has_radar), (VITAL_VIDEO, place.engine_id)) if on
        }
        if not (place.frigate_camera or place.engine_id):
            return
        self._mqtt_expected = True
        watchdog.expect(SOURCE_MQTT, core=bool(place.frigate_camera) or not has_audio)
        if place.frigate_camera:
            self._forget_suppressors(self._now())
            watchdog.expect(SOURCE_FRIGATE, core=True)
            watchdog.expect(SOURCE_AUDIO, max_age_s=60.0, core=True)
        if place.engine_id:
            self.monitor.signals.vitals.pop(VITAL_VIDEO, None)
            watchdog.expect(SOURCE_ENGINE, max_age_s=VITAL_STALE_S, core=not has_audio, minor=has_audio)
        if not self._mqtt_available():
            return
        from homeassistant.components import mqtt  # noqa: PLC0415 - only needed with MQTT sources

        generation = self._subscribe_generation
        self._mqtt_subscribing = True
        for topic, handler in self._mqtt_topics(place).items():
            try:
                unsub = await mqtt.async_subscribe(self.hass, topic, self._mqtt_callback(handler))
            except HomeAssistantError as err:
                # Asked again at the next tick. Until then the sources count as missing.
                _LOGGER.warning("Could not subscribe to %s: %s", topic, err)
                if generation == self._subscribe_generation:
                    self._mqtt_subscribing = False
                return
            if generation != self._subscribe_generation:
                # A newer (re)subscription started while this one waited, or this child stops:
                # drop the old place's topics.
                unsub()
                return
            self._source_unsubs.append(unsub)
        self._mqtt_subscribed, self._mqtt_subscribing = True, False

    def _mqtt_callback(self, handler: Callable[[str, float], None]) -> Callable[[Any], None]:
        generation = self._subscribe_generation

        @callback
        def _received(message: Any) -> None:
            if self._stopping or generation != self._subscribe_generation:
                return
            topic = str(message.topic)
            if message.retain and not topic.endswith(_LASTING_TOPICS):
                # What was heard or seen at some time says nothing about now.
                return
            if not message.retain and topic.endswith("/available"):
                # Frigate has just connected or gone. It may stop without saying "offline", so
                # a live "online" can be the only sign that an OFF was lost in between.
                self._forget_suppressors(self._now())
            # State frames must be live. Retained availability, by contrast, is intentional.
            retained = message.retain and topic.startswith(f"{DEFAULT_ENGINE_PREFIX}/") and topic.endswith("/state")
            handler("" if retained else str(message.payload), self._now())

        return _received

    def _mqtt_topics(self, place: SleepPlace) -> dict[str, Callable[[str, float], None]]:
        """Topic to handler for the active place."""
        monitor = self.monitor
        signals, watchdog = monitor.signals, monitor.watchdog
        topics: dict[str, Callable[[str, float], None]] = {}

        def flag(setter: Callable[[bool, float], None]) -> Callable[[str, float], None]:
            return lambda payload, now: setter(payload.strip().upper() == "ON", now)

        def count(setter: Callable[[bool, float], None]) -> Callable[[str, float], None]:
            def _handle(payload: str, now: float) -> None:
                try:
                    setter(int(float(payload)) > 0, now)
                except (ValueError, OverflowError):
                    return

            return _handle

        # When Frigate last said so. It says the all-clear only once, which can be missed.
        audio_faults: dict[str, float] = {}

        def level(payload: str, now: float) -> None:
            try:
                value = float(payload)
            except ValueError:
                return
            if not math.isfinite(value):
                return
            signals.set_level(value, self.settings.noise_margin_db, now)
            if audio_faults and now - max(audio_faults.values()) >= AUDIO_FAULT_DISPROVED_S:
                audio_faults.clear()
            if not audio_faults:
                watchdog.set_healthy(SOURCE_AUDIO, True, now)

        engine_online = False
        last_frame: float | None = None

        def engine_state(payload: str, now: float) -> None:
            nonlocal last_frame
            wall_time = dt_util.utcnow().timestamp()
            frame = engine_observation(payload, wall_time, last_frame) if engine_online else None
            status, rate, observed = "unusable", None, now
            if frame is not None:
                status, rate, stamp = frame
                observed = now - max(0.0, wall_time - stamp)
                if status != "unusable":
                    # Without a usable picture the engine tells the time of the message. The next
                    # frame may well be older than that, and is still newer than the last one.
                    last_frame = stamp
            usable = status != "unusable"
            since = self._in_bed_since
            if status == "gross_motion" and since is None and (place.presence_entity or place.distance_entity):
                # The first poll may still be queued. Unlike a rate, a motion
                # event updates a shared clock that cannot be undone afterwards.
                since = self._occupancy_report_time(place, now)
            previous_occupancy = usable and since is not None and observed < since
            signals.set_vital(
                VITAL_VIDEO,
                valid=usable and not previous_occupancy,
                breathing=status == "periodic",
                moving=status == "gross_motion",
                rate=rate,
                now=observed,
            )
            watchdog.set_healthy(SOURCE_ENGINE, usable, observed, pending=previous_occupancy)
            self._sync_vital_motion(place, now)

        def engine_availability(payload: str, now: float) -> None:
            nonlocal engine_online
            engine_online = payload.strip().lower() == "online"
            if not engine_online:
                signals.set_vital(VITAL_VIDEO, valid=False, breathing=False, moving=False, rate=None, now=now)
                watchdog.set_healthy(SOURCE_ENGINE, False, now)
                self._sync_vital_motion(place, now)

        def simulated(payload: str, now: float) -> None:
            active = payload.strip().lower() == "online"
            self._problem("engine_simulated", active, now, minor=True)
            if active and not engine_online:
                watchdog.set_healthy(SOURCE_ENGINE, False, now)

        def frigate_availability(payload: str, now: float) -> None:
            online = payload.strip().lower() == "online"
            watchdog.set_healthy(SOURCE_FRIGATE, online, now)
            if online:
                self.config_entry.async_create_background_task(
                    self.hass, self._async_ask_frigate(f"{prefix}/onConnect"), f"{DOMAIN} ask Frigate"
                )
            else:
                self._forget_suppressors(now)

        prefix = str(self._options(CONF_TOPIC_PREFIX, DEFAULT_TOPIC_PREFIX)).strip().strip("/")
        if place.frigate_camera:
            camera = f"{prefix}/{place.frigate_camera}"
            topics[f"{camera}/audio/crying"] = flag(signals.crying.set)
            # Frigate's audio label map uses "yell" for screaming/shrieking/wailing;
            # keep listening to "scream" too for custom maps and existing setups.
            screams = self._screams

            def scream(label: str) -> Callable[[bool, float], None]:
                def _set(active: bool, now: float) -> None:
                    screams[label] = active
                    signals.scream.set(any(screams.values()), now)

                return _set

            topics[f"{camera}/audio/yell"] = flag(scream("yell"))
            topics[f"{camera}/audio/scream"] = flag(scream("scream"))

            def heard(payload: str, now: float) -> None:
                # The answer to the question asked when Frigate is there: crying that began
                # while nobody listened. It only ever adds: a Frigate that has just started
                # hears nothing yet, which is no evidence of quiet.
                labels = frigate_heard(payload, str(place.frigate_camera))
                if "crying" in labels:
                    signals.crying.set(True, now)
                for label in labels & {"yell", "scream"}:
                    scream(label)(True, now)

            topics[f"{prefix}/audio_detections"] = heard
            topics[f"{camera}/audio/cough"] = flag(monitor.set_cough)
            topics[f"{camera}/audio/dBFS"] = level

            def audio_status(key: str) -> Callable[[str, float], None]:
                # Frigate 0.17+ reports audio role health ("online"/"offline"/"disabled") and
                # audio/state ("ON"/"OFF"). Faults mark audio unhealthy right away; clearing a
                # fault still requires live dBFS before audio counts as healthy again.
                def _handle(payload: str, now: float) -> None:
                    state = payload.strip().lower()
                    if state in ("offline", "disabled", "off"):
                        audio_faults[key] = now
                        watchdog.set_healthy(SOURCE_AUDIO, False, now)
                    elif state in ("online", "on"):
                        audio_faults.pop(key, None)

                return _handle

            topics[f"{camera}/status/audio"] = audio_status("status")
            topics[f"{camera}/audio/state"] = audio_status("state")
            topics[f"{camera}/motion"] = flag(self._motion_edge)
            if place.person_is_caregiver:
                topics[f"{camera}/person"] = count(lambda active, now: signals.person.set(active, now))
            if place.bed_zone:
                pets = self._pets

                def pet(animal: str) -> Callable[[bool, float], None]:
                    def _set(present: bool, now: float) -> None:
                        pets[animal] = present
                        if any(pets.values()) or None not in pets.values():
                            signals.pet_in_bed.set(any(pets.values()), now)
                        else:
                            # The other one was there when the connection was lost.
                            monitor.lose_pet(now)

                    return _set

                for animal in ("cat", "dog"):
                    topics[f"{prefix}/{place.bed_zone}/{animal}"] = count(pet(animal))
            # Last: its first message asks a question whose answer comes on a topic above.
            topics[f"{prefix}/available"] = frigate_availability
        if place.engine_id:
            engine = f"{DEFAULT_ENGINE_PREFIX}/{place.engine_id}"
            topics[f"{engine}/availability"] = engine_availability
            topics[f"{engine}/state"] = engine_state
            topics[f"checkbaby/lab/engine/{place.engine_id}/availability"] = simulated
        return topics

    async def _async_ask_frigate(self, topic: str) -> None:
        """Let Frigate (0.17+) say what it hears right now; it reports only changes on its own."""
        from homeassistant.components import mqtt  # noqa: PLC0415 - only needed with MQTT sources

        try:
            await mqtt.async_publish(self.hass, topic, "")
        except HomeAssistantError as err:
            # The connection is gone again. The next one brings "online", and with it this question.
            _LOGGER.debug("Frigate could not be asked: %s", err)

    def _problem(self, name: str, active: bool, now: float, *, minor: bool = False) -> None:
        """Track an exceptional condition only while it exists."""
        dog = self.monitor.watchdog
        if active:
            dog.expect(name, minor=minor, core=not minor)
            dog.set_healthy(name, False, now)
        else:
            dog.forget(name)

    def _forget_suppressors(self, now: float) -> None:
        """Never carry an unconfirmed ON across broker or Frigate outages.

        The OFF that ends crying, a scream, a pet or a cough bout may have been
        lost with the connection. An ON that outlives its source would veto
        the breathing-movement hint for the rest of the night.
        """
        signals = self.monitor.signals
        signals.person = Flag()
        self.monitor.set_motion(False, now)
        self._screams.clear()
        # An unanswered crying alert outlives this until quiet is confirmed.
        signals.crying.lose(now)
        signals.scream.lose(now)
        # So does an unanswered pet alert, until every pet that was there is reported as gone.
        self._pets.update({name: None for name, there in self._pets.items() if there})
        self.monitor.lose_pet(now)
        self.monitor.set_cough(False, now)

    def _motion_edge(self, active: bool, now: float) -> None:
        """Polling an unchanged binary state cannot supply a new movement time."""
        motion = self.monitor.signals.motion
        if motion.updated is None or motion.lost or motion.active != active:
            self.monitor.set_motion(active, now)

    def _is_on(self, entity_id: str | None) -> bool | None:
        """True/False for a binary entity, None if it is missing or unavailable."""
        state = self.hass.states.get(entity_id) if entity_id else None
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        return state.state == STATE_ON

    def _sample_time(self, entity_id: str | None, now: float, limit: float) -> float | None:
        """Map one physical report to the elapsed clock once, even across wall clock changes."""
        if not entity_id or (state := self.hass.states.get(entity_id)) is None:
            return None
        stamp = state.last_reported
        cached = self._sample_times.get(entity_id)
        if cached is None or cached[0] != stamp:
            age = (dt_util.utcnow() - stamp).total_seconds()
            if not -0.5 <= age <= limit:
                # Waiting for the wall clock to catch up must never turn a
                # rejected report into evidence without a new observation.
                self._sample_times[entity_id] = (stamp, -math.inf)
                return None
            cached = (stamp, now - max(age, 0.0))
            self._sample_times[entity_id] = cached
        return cached[1] if 0 <= now - cached[1] <= limit else None

    def _vital_status(self, place: SleepPlace, now: float) -> tuple[str | None, float]:
        """Only the counter can renew a deduplicated status. Other channels cannot."""
        status_id = place.vital_status_entity
        state = self.hass.states.get(status_id) if status_id else None
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            self._radar_clock.status = None
            return None, now
        status = state.state.strip().lower()
        counter_id = place.vital_heartbeat_entity
        if counter_id:
            seen = self._sample_time(counter_id, now, HEARTBEAT_MAX_AGE_S)
            previous = self._radar_clock.counter
            observed, reset = self._radar_clock.observe(
                self._number(counter_id) if seen is not None else None, seen if seen is not None else now, now
            )
            if reset:
                self.monitor.signals.vitals.pop(VITAL_RADAR, None)
                self._radar_clock.status = None
            # The firmware emits the counter last. Never apply the next status
            # to the timestamp of an earlier measurement during split delivery.
            if self._radar_clock.counter != previous:
                self._radar_clock.status = status
            return self._radar_clock.status, observed if observed is not None else now
        else:
            observed = self._sample_time(status_id, now, VITAL_STALE_S)
        if observed is None:
            return None, now
        return status, observed

    def _celsius(self, entity_id: str | None) -> float | None:
        """A temperature in degrees Celsius, whatever unit the sensor reports."""
        value = self._number(entity_id)
        state = self.hass.states.get(entity_id) if entity_id else None
        if value is None or state is None:
            return None
        if state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) == UnitOfTemperature.FAHRENHEIT:
            return (value - 32.0) * 5.0 / 9.0
        return value

    def _number(self, entity_id: str | None, *, max_age_s: float | None = None) -> float | None:
        """The numeric state of an entity, None if it has none or has not reported for too long.

        Without the age limit a sensor that died while showing a value would
        look like one that still measures it.
        """
        state = self.hass.states.get(entity_id) if entity_id else None
        if max_age_s is not None and self._sample_time(entity_id, self._now(), max_age_s) is None:
            return None
        try:
            value = float(state.state) if state is not None else float("nan")
        except ValueError:
            return None
        return value if math.isfinite(value) else None

    def _health(self, source: str, healthy: bool, now: float, *, pending: bool = False) -> None:
        """Record whether something Home Assistant provides is there.

        While Home Assistant is still starting, other integrations have not
        loaded their phones, entities and connections yet: missing then says
        nothing, and the watchdog's grace period covers the wait.
        """
        if healthy or self.hass.state is CoreState.running:
            self.monitor.watchdog.set_healthy(source, healthy, now, pending=pending)

    def _entity_health(self, source: str, entity_id: str, healthy: bool, now: float) -> None:
        """Like `_health`, but an entity may stay unknown until its first report after a start."""
        state = self.hass.states.get(entity_id)
        waiting = state is not None and state.state == STATE_UNKNOWN and self.monitor.watchdog.undecided(source, now)
        if healthy or not waiting:
            self._health(source, healthy, now)

    def _smoke_active(self, reports: dict[str, bool | None]) -> bool:
        """Whether a detector reports smoke, or did when it was last heard.

        A detector that goes silent during an alarm has not reported the end of
        it. After a restart it is not known which one raised the stored alarm.
        """
        if self._smoke_from is None:
            self._smoke_from = set(reports) if AlertKind.SMOKE in self.monitor.alerts.active else set()
        self._smoke_from = {
            entity_id for entity_id, on in reports.items() if on or (on is None and entity_id in self._smoke_from)
        }
        return bool(self._smoke_from)

    def _poll_entities(self, now: float) -> None:
        """Read the mapped entities into the monitor."""
        monitor = self.monitor
        signals = monitor.signals
        place = self.active_place

        smoke_entities = self._options(CONF_SMOKE_ENTITIES, [])
        smoke = [self._is_on(entity_id) for entity_id in smoke_entities]
        signals.smoke.set(self._smoke_active(dict(zip(smoke_entities, smoke, strict=True))), now)
        if smoke_entities:
            self._health(SOURCE_SMOKE, all(value is not None for value in smoke), now)
        internet_entity = self._options(CONF_INTERNET_ENTITY)
        internet = self._is_on(internet_entity) if internet_entity else None
        if internet_entity:
            self._entity_health(SOURCE_INTERNET, internet_entity, internet is not None, now)
        # A connection that was down is not back because its sensor is gone too.
        if internet is not None or not internet_entity or signals.internet is not False:
            signals.internet = internet
        notifier = self.notifier
        local, local_down = self._options(CONF_LOCAL_ALARM, []), notifier.local_alarm_unavailable()
        # Someone must be reachable: every chosen phone exists, and without a phone the local alarm works.
        reachable = bool(notifier.all_services()) or len(local_down) < len(local)
        self._health(SOURCE_NOTIFY, reachable and not notifier.missing_services(), now)
        if local:
            self._health(SOURCE_LOCAL_ALARM, not local_down, now)
        if self._mqtt_expected:
            connected = self._mqtt_connected()
            self._health(SOURCE_MQTT, connected, now)
            if not connected:
                if place and place.frigate_camera:
                    self._forget_suppressors(now)
                    self._health(SOURCE_FRIGATE, False, now)
                    self._health(SOURCE_AUDIO, False, now)
                if place and place.engine_id:
                    self._health(SOURCE_ENGINE, False, now)
                signals.vitals.pop(VITAL_VIDEO, None)
        if place is None:
            return

        external = bool(place.presence_entity or place.distance_entity)
        in_bed: bool | None = None
        someone_in_bed = False
        late_s = 0.0
        if external:
            in_bed, someone_in_bed, late_s = self._bed_presence(place, now)
            # Anchor a new occupancy to the input reports, not the later poll or the
            # end of distance debouncing. Older rates cannot qualify the new session.
            if not someone_in_bed:
                self._in_bed_since = None
            elif self._in_bed_since is None:
                self._in_bed_since = self._occupancy_report_time(place, now)
        if place.door_entity:
            door = self._is_on(place.door_entity)
            # Clear door_open if the sensor drops out, so child alerts cannot stay paused forever.
            signals.door_open.set(door is True, now)
            self._health(SOURCE_DOOR, door is not None, now)
        if not place.frigate_camera:
            # With a Frigate camera these come over MQTT; entities would overwrite them.
            if place.cry_entity:
                crying = self._is_on(place.cry_entity)
                # An unavailable sensor is no evidence of crying: keeping its
                # last ON would veto the breathing-movement hint indefinitely.
                # It is no evidence of quiet either, so an unanswered alert stays.
                if crying is None:
                    signals.crying.lose(now)
                else:
                    signals.crying.set(crying, now)
                self._health(SOURCE_CRY_SENSOR, crying is not None, now)
            if place.level_entity:
                signals.flat_detection = False
                stamp = self._sample_time(place.level_entity, now, 60.0)
                value = self._number(place.level_entity)
                if value is not None and stamp is not None and stamp != signals.level_updated:
                    signals.set_level(value, self.settings.noise_margin_db, stamp)
                self._health(SOURCE_AUDIO, value is not None and stamp is not None, now)
        self._problem("caregiver_stale", signals.person.stuck(now) or signals.adult_at_bed.stuck(now), now)
        self._problem("motion_stale", signals.motion.stuck(now), now)
        # Crying no longer vetoes the breathing-movement hint once it is stuck; say so.
        self._problem("crying_stale", signals.crying.stuck(now) or signals.scream.stuck(now), now, minor=True)
        signals.temperature = self._celsius(place.temperature_entity)
        signals.temperature_lost = bool(place.temperature_entity) and signals.temperature is None
        if place.temperature_entity:
            self._entity_health(SOURCE_TEMPERATURE, place.temperature_entity, not signals.temperature_lost, now)
        signals.humidity = self._number(place.humidity_entity)
        signals.humidity_lost = bool(place.humidity_entity) and signals.humidity is None
        if place.humidity_entity:
            self._entity_health(SOURCE_HUMIDITY, place.humidity_entity, not signals.humidity_lost, now)
        show_heart = not external or (someone_in_bed and in_bed is True)
        if place.vital_status_entity:
            show_heart = self._poll_status(place, now, in_bed, someone_in_bed, late_s)
        elif external:
            monitor.set_presence(in_bed, now, delay_s=late_s)
        else:
            monitor.forget_presence()
        if not place.vital_status_entity and place.breath_rate_entity:
            stamp = self._radar_sample_time(place.breath_rate_entity, now)
            raw = self._number(place.breath_rate_entity) if stamp is not None else None
            rate = breathing_rate(
                raw,
                someone_in_bed=someone_in_bed,
                low_is_no_breathing=self.settings.radar_low_rate,
            )
            if external and (not someone_in_bed or in_bed is not True):
                rate = None
            signals.set_vital(
                VITAL_RADAR, valid=rate is not None, breathing=bool(rate), moving=False, rate=rate,
                now=stamp if stamp is not None else now,
            )
            if not is_low(raw):
                self._low_rate_since = None
            elif self._low_rate_since is None:
                self._low_rate_since = now
            # The MR60BHA2 dips to 1.0 for some seconds while someone breathes: no reading, but no fault either.
            dip = self._low_rate_since is not None and now - self._low_rate_since < LOW_RATE_GRACE_S
            # A radar that sees nobody is expected while another source says the bed is empty.
            # The reading stays unknown all the same; only the problem is not raised.
            usable = rate is not None or signals.presence is False
            # Nor is it a fault in the minute it takes until the bed counts as empty.
            waits = dip or (self._bed_window is not None and self._bed_window.leaving)
            self._health(SOURCE_VITAL_SENSOR, usable or waits, now, pending=waits and not usable)
        if place.engine_id:
            self._check_video_occupancy()
        self._sync_vital_motion(place, now)
        # A radar keeps showing its last heart rate once the person is out of range.
        self.heart_rate = (
            None
            if not show_heart or self._radar_sample_time(place.heart_rate_entity, now) is None
            else filter_heart_rate(self._number(place.heart_rate_entity))
        )
        if place.camera_entity:
            camera = self.hass.states.get(place.camera_entity)
            self._health(SOURCE_CAMERA, camera is not None and camera.state != STATE_UNAVAILABLE, now)

    def _poll_status(
        self, place: SleepPlace, now: float, bed: bool | None, confirmed: bool, late_s: float
    ) -> bool:
        """Fuse independent occupancy and radar observations before publishing or logging rates."""
        status, stamp = self._vital_status(place, now)
        valid, breathing, moving = parse_vital_status(status)
        external = bool(place.presence_entity or place.distance_entity)
        if status == "raw_low":
            valid = self.settings.radar_low_rate and confirmed
        radar_bed = True if valid else (False if status == "bed_empty" else None)
        if not external:
            # A radar-only bed has no separate presence report. Its first
            # occupied frame starts the interval for independent rate sensors.
            if not radar_bed:
                self._in_bed_since = None
            elif self._in_bed_since is None:
                self._in_bed_since = stamp
        conflict = external and radar_bed is not None and (bed is not radar_bed or radar_bed != confirmed)
        if conflict:
            if self._disagreement_since is None:
                self._disagreement_since = now
            bed = None
            valid = breathing = moving = False
        else:
            self._disagreement_since = None
        if self._in_bed_since is not None and stamp < self._in_bed_since:
            # A cached positive status (including a repeated counter) is no
            # evidence that movement has resumed in the newly occupied bed.
            valid = breathing = moving = False
        persistent = self._disagreement_since is not None and now - self._disagreement_since >= _BED_SYNC_S
        self._problem("radar_disagreement", persistent, now)
        # The controller, too, reports an empty bed only after a while.
        self.monitor.set_presence(
            bed if external else radar_bed, now, delay_s=LEAVE_S if radar_bed is False else late_s
        )
        rate = None
        if breathing and self._radar_sample_time(place.breath_rate_entity, now) is not None:
            rate = breathing_rate(self._number(place.breath_rate_entity), someone_in_bed=False)
        self.monitor.signals.set_vital(
            VITAL_RADAR, valid=valid, breathing=breathing, moving=moving, rate=rate, now=stamp
        )
        self._health(SOURCE_VITAL_SENSOR, valid or status == "bed_empty" or conflict, now, pending=conflict)
        return breathing

    def _occupancy_report_time(self, place: SleepPlace, now: float) -> float:
        """Latest input time for a place with external bed sensors."""
        reports = (
            self._sample_time(entity_id, now, _DISTANCE_MAX_AGE)
            for entity_id in (place.presence_entity, place.distance_entity) if entity_id
        )
        return max(now if stamp is None else stamp for stamp in reports)

    def _check_video_occupancy(self) -> None:
        """MQTT frames can arrive before the first poll of a new occupancy."""
        signals = self.monitor.signals
        reading = signals.vitals.get(VITAL_VIDEO)
        since = self._in_bed_since
        if signals.presence is False:
            signals.vitals.pop(VITAL_VIDEO, None)
        elif since is None:
            return
        elif reading is None or reading.updated is None or reading.updated < since:
            # A previous frame can already have been discarded while empty.
            # Requiring a new one must not renew the engine's heartbeat.
            self.monitor.watchdog.require_observation(SOURCE_ENGINE)
            signals.vitals.pop(VITAL_VIDEO, None)
        elif reading.last_breathing is not None and reading.last_breathing < since:
            # A current no_motion frame may already have followed an old periodic one.
            reading.last_breathing = None

    def _sync_vital_motion(self, place: SleepPlace, now: float) -> None:
        """Drive the child-state motion flag: the movement sensor first, then fresh vital readings."""
        if place.frigate_camera:
            return
        if place.motion_entity:
            moving = self._is_on(place.motion_entity)
            self._entity_health(SOURCE_MOTION, place.motion_entity, moving is not None, now)
            if moving is not None:
                self._motion_edge(moving, now)
                return
        if place.vital_status_entity or place.engine_id:
            usable = [reading for reading in self.monitor.signals.vitals.values() if reading.usable(now)]
            if usable or not place.motion_entity:
                self._motion_edge(any(reading.moving for reading in usable), now)
                return
        if place.motion_entity and self.hass.state is CoreState.running:
            self.monitor.lose_motion(now)

    def _bed_presence(self, place: SleepPlace, now: float) -> tuple[bool | None, bool, float]:
        """Whether the child is in bed, whether every bed source says so right now, and how late "empty" is.

        The first value goes to the monitor: the presence entity and the radar
        distance window together, delayed by the window. Both sources must agree
        for "in bed"; "empty" only wins when no source disagrees and no named
        classifier is unsure (calling the bed empty pauses child alerts, so a
        conflict stays unknown). The second value is undelayed and decides
        whether a radar rate of 0 may count as no breathing movement. The third
        is the delay of the window if it took part in "empty"; a presence sensor
        alone reports at once.
        """
        late_s = 0.0
        answers: list[bool | None] = []
        now_answers: list[bool | None] = []
        adult = False
        # Only a sensor with its own states can name an adult; a binary sensor's "on" is the child.
        if place.presence_entity and place.presence_entity.startswith("sensor.") and place.caregiver_states:
            state = self.hass.states.get(place.presence_entity)
            adult = state is not None and state.state.strip().lower() in place.caregiver_states
        # Set on every refresh, so a place without the list (or a switch of place) clears it.
        self.monitor.signals.adult_at_bed.set(adult, now)
        unsure = False
        if place.presence_entity:
            on = self._bed_state(place, place.presence_entity)
            state = self.hass.states.get(place.presence_entity)
            # A state in none of the lists is an answer too, only not about the child.
            reports = state is not None and state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
            self._entity_health(SOURCE_PRESENCE, place.presence_entity, reports, now)
            answers.append(on)
            now_answers.append(on)
            unsure = on is None and self._named_states(place, place.presence_entity)
        if place.distance_entity and self._bed_window is not None:
            distance = self._distance_cm(place.distance_entity)
            self._health(SOURCE_DISTANCE_SENSOR, distance is not None, now)
            window = self._bed_window.update(distance, now)
            answers.append(window)
            late_s = LEAVE_S if window is False else 0.0
            now_answers.append(in_window(distance, place.bed_distance_min_cm, place.bed_distance_max_cm))
        if answers and all(answer is True for answer in answers):
            in_bed: bool | None = True
        elif False in answers and True not in answers and not unsure:
            in_bed = False
        else:
            in_bed = None
        return in_bed, bool(now_answers) and all(answer is True for answer in now_answers), late_s

    def _bed_state(self, place: SleepPlace, entity_id: str) -> bool | None:
        """Read the presence entity: on/off, or the states listed for "in bed" and "empty".

        With lists, a state in neither (an adult at the bed, a class the model
        is unsure of) says nothing: the bed is unknown then, not empty.
        """
        if not self._named_states(place, entity_id):
            return self._is_on(entity_id)
        state = self.hass.states.get(entity_id)
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        value = state.state.strip().lower()
        if value in place.in_bed_states:
            return True
        if value in place.empty_states:
            return False
        return None

    @staticmethod
    def _named_states(place: SleepPlace, entity_id: str) -> bool:
        """True if the presence entity is read through the state lists.

        Only a sensor has named states; a binary sensor is always on/off, also
        when lists from an earlier sensor were kept.
        """
        return entity_id.startswith("sensor.") and bool(place.in_bed_states or place.empty_states)

    def _radar_sample_time(self, entity_id: str | None, now: float) -> float | None:
        """Only accept a fresh report from the current occupancy."""
        stamp = self._sample_time(entity_id, now, VITAL_STALE_S)
        if stamp is None or (self._in_bed_since is not None and stamp < self._in_bed_since):
            return None
        return stamp

    def _distance_cm(self, entity_id: str) -> float | None:
        """A radar distance in centimetres; a sensor without a unit is taken as centimetres."""
        value = self._number(entity_id, max_age_s=_DISTANCE_MAX_AGE)
        state = self.hass.states.get(entity_id)
        if value is None or state is None:
            return None
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) or UnitOfLength.CENTIMETERS
        if unit not in DistanceConverter.VALID_UNITS:
            return None
        return DistanceConverter.convert(value, unit, UnitOfLength.CENTIMETERS)

    def _mqtt_connected(self) -> bool:
        if not self._mqtt_available():
            return False
        from homeassistant.components import mqtt  # noqa: PLC0415

        return bool(mqtt.is_connected(self.hass))

    # -- the clock ---------------------------------------------------------

    @callback
    def _handle_entity_event(self, event: Event[Any]) -> None:
        self.async_refresh_now()

    @callback
    def _handle_tick(self, moment: datetime) -> None:
        self.async_refresh_now()

    def _follow_phones(self) -> None:
        """Tell the monitor whether a phone can be reached. During a start the phones load later."""
        self.monitor.local_only = not any(
            self.hass.services.has_service("notify", name) for name in self.notifier.all_services()
        )
        self.monitor.alerts.reissue_ready = self.hass.state is CoreState.running and not self.monitor.local_only

    def _follow_batteries(self, now: float) -> None:
        """Look for batteries that run out, and tell a phone on duty once that it should be charged."""
        if self._batteries_at is None or not 0 <= now - self._batteries_at < _BATTERIES_S:
            self._batteries_at = now
            place = self.active_place
            entities = [
                getattr(place, field.name) for field in fields(SleepPlace) if field.name.endswith("_entity")
            ] if place else []
            self.low_sensors = low_sensors(
                self.hass, [entity_id for entity_id in (*entities, *self._options(CONF_SMOKE_ENTITIES, [])) if entity_id]
            )
            self.phone_watch.update(find_phones(self.hass, self.notifier.all_services()))
        if not self.settings.armed or self.settings.privacy:
            return
        # Babysitters cannot be chosen as "on duty", but in their mode they get every alert.
        audience = Audience.ALL if self.settings.mode is Mode.BABYSITTER else Audience.ON_DUTY
        for service, phone in self.phone_watch.untold(self.notifier.services_for(audience), now).items():
            self.config_entry.async_create_background_task(
                self.hass, self._async_tell_battery(service, round(phone.percent)), f"{DOMAIN} battery note"
            )

    async def _async_tell_battery(self, service: str, percent: int) -> None:
        """Ask for a charger, and keep the note due when the phone's service did not take it."""
        message = text(self.language, "phone_battery", child=self.child_name, percent=percent)
        if not await self.notifier.async_tell_phone(service, message, topic="battery"):
            self.phone_watch.failed(service, self._now())

    @callback
    def async_refresh_now(self) -> None:
        """Re-evaluate the monitor and carry out what it decided."""
        if self._stopping:
            return
        now = self._now()
        if (
            self._mqtt_expected and not (self._mqtt_subscribed or self._mqtt_subscribing) and self._mqtt_available()
        ):
            # MQTT came up after this entry started, or did not take the subscription: subscribe now.
            self._mqtt_subscribing = True
            self.config_entry.async_create_background_task(
                self.hass, self._async_subscribe_sources(), f"{DOMAIN} subscribe"
            )
            self._update_issues()
        self._poll_entities(now)
        self._follow_phones()
        self._follow_batteries(now)
        self.monitor.tick(now, self.profile)
        # After the evaluation: switching off needs the state and the alerts of this moment.
        switched = self._auto_arm(now)

        if (
            not self._leftovers_cleared
            and self.hass.state is CoreState.running
            and self.notifier.can_clear_leftovers()
        ):
            self._leftovers_cleared = True
            self.config_entry.async_create_background_task(
                self.hass, self.notifier.async_clear_leftovers(), f"{DOMAIN} clear leftovers"
            )
        elif (clears := self.notifier.retry_clears()) is not None:
            self.config_entry.async_create_background_task(self.hass, clears, f"{DOMAIN} clear again")
        for note in self.monitor.drain_notifications():
            self.config_entry.async_create_background_task(
                self.hass, self.notifier.async_handle(note), f"{DOMAIN} notify {note.kind.value}"
            )
            if note.stage in (Stage.FIRST, Stage.UPGRADE):
                for listener in self.alert_listeners:
                    listener(note)
        test_result = self.monitor.take_function_test_result()
        if test_result is not None:
            self.config_entry.async_create_background_task(
                self.hass,
                self.notifier.async_send_text(
                    function_test_text(self.language, self.child_name, test_result),
                    topic="function_test",
                    level=AlertLevel.INFO if test_result["passed"] else AlertLevel.WARNING,
                ),
                f"{DOMAIN} function test result",
            )
        self._update_test_reminder(now)
        local_call = self.notifier.local_change(self.monitor.alerts.local_wanted())
        if local_call is not None:
            self.config_entry.async_create_background_task(self.hass, local_call, f"{DOMAIN} local alarm")
        relay_call = self._relay_change()
        if relay_call is not None:
            self.config_entry.async_create_background_task(self.hass, relay_call, f"{DOMAIN} audio relay")
        if not self._assessing and self._ai_ready():
            pending = self.monitor.peek_ai_request()
            if pending is not None:
                priority = pending in _PRIORITY_AI_REASONS
                allowed = self.budget.allow_priority(now, pending) if priority else self.budget.allow(now)
                if allowed:
                    self.monitor.take_ai_request(now)
                    self.config_entry.async_create_background_task(
                        self.hass, self.async_assess(pending, priority=priority, context_id=self._context), f"{DOMAIN} assessment"
                    )
                elif priority:
                    self.monitor.discard_ai_request(now)
        permitted = self.notifier.heartbeat_targets(
            self.settings.armed, self.monitor.watchdog.usable(now) and not self.monitor.serious_problems()
        )
        if permitted and now - self._last_heartbeat >= HEARTBEAT_SECONDS:
            self._last_heartbeat = now
            self._heartbeat(permitted)

        self.monitor.wake_window = wake_window_s(age_in_days(self.birth_date, dt_util.now().date()))
        snapshot = self.monitor.snapshot(now, *self._day_and_night_start())
        self._update_nights(snapshot, now)
        self._gentle_notes(now)
        changed = (
            switched or test_result is not None
            or snapshot != self.data or self.heart_rate != self._shown_heart_rate
        )
        # Neither the function test nor the heart rate is part of the snapshot; their entities follow all the same.
        if changed or now - self._last_refresh >= _REFRESH_SECONDS:
            self._last_refresh = now
            self._shown_heart_rate = self.heart_rate
            self.async_set_updated_data(snapshot)
        save_key = (snapshot.state, snapshot.alerts, snapshot.problems, snapshot.assessment, snapshot.coughs_tonight)
        if save_key != self._saved_key or test_result is not None or (
            self.settings.armed and now - self._last_saved >= _SAVE_ALIVE_SECONDS
        ):
            self._saved_key = save_key
            self._schedule_save()

    @property
    def bed_known(self) -> bool:
        """True if a source of the active place can tell whether the child is in bed."""
        place = self.active_place
        return place is not None and bool(place.presence_entity or place.distance_entity or place.vital_status_entity)

    def _auto_arm(self, now: float) -> bool:
        """Switch Monitoring by schedule or bed; True if it was switched."""
        settings = self.settings
        # The mode may have been chosen for a sleep place with a bed sensor. Without one there is
        # nothing to go by, and nothing broken either.
        blindly = settings.auto_arm is AutoArmMode.IN_BED and not self.bed_known
        action = self.auto_arm.update(
            AutoArmMode.OFF if blindly else settings.auto_arm,
            armed=settings.armed,
            window=window_id(dt_util.now(), settings.auto_arm_from, settings.auto_arm_to),
            in_bed=self.monitor.signals.presence,
            state=self.monitor.state,
            unanswered=self.monitor.alerts.needs_attention() or bool(self.monitor.serious_problems()),
            now=now,
        )
        if action is None:
            return False
        self._forget_context()
        settings.armed = action.armed
        self._schedule_save()
        # Switched on in privacy mode, nothing is watched: that must not look like a normal start.
        blind = action.armed and settings.privacy
        self.config_entry.async_create_background_task(
            self.hass,
            self.notifier.async_send_text(
                auto_arm_text(self.language, self.child_name, action, privacy=blind),
                topic="auto_arm",
                level=AlertLevel.WARNING if blind else AlertLevel.INFO,
            ),
            f"{DOMAIN} auto arm note",
        )
        return True

    def _forget_context(self) -> None:
        """What a running AI check was asked for no longer applies."""
        self._context += 1
        self._last_frame = None
        self.monitor.invalidate_assessment()

    def _gentle_notes(self, now: float) -> None:
        """Information pushes that are switched on: awake but calm, tired window begins.

        Like the other notes they are sent once and not retried: a missed note
        is no safety matter, and a late one would no longer fit.
        """
        notes: list[tuple[str, str]] = []
        if self.monitor.take_awake_note():
            notes.append((text(self.language, "awake_note", child=self.child_name), "awake"))
        awake_s = self.monitor.take_tired_note(now)
        if awake_s is not None:
            minutes = round(awake_s / 60)
            notes.append((text(self.language, "tired_note", child=self.child_name, minutes=minutes), "tired"))
        for message, topic in notes:
            self.config_entry.async_create_background_task(
                self.hass, self.notifier.async_send_text(message, topic=topic), f"{DOMAIN} {topic} note"
            )

    def _update_nights(self, snapshot: Snapshot, now: float) -> None:
        """Average the rates while asleep; report in the morning, record at noon.

        The morning report goes out at the hour set in "Morning report hour",
        whatever that hour is, and only compares the night so far. The night
        itself is recorded at noon, after the child's night is over, so that
        an early report hour does not cut off the rest of it. A night that is
        still open when the next one begins (Home Assistant was down over
        noon) is recorded then.

        Only the radar's rates are averaged; a video rate is a different
        measurement and is left out.
        """
        _, night_start = self._wall_day_and_night()
        offset = self._wall_offset()
        history = self.monitor.night_history
        previous = history.open_night
        if previous is not None and previous < night_start and not history.closed(previous):
            missed = night_report(
                self.monitor.sleep_log, previous - offset, night_start - offset, self.monitor.vital_log
            )
            _close_night(history, previous, missed)
        if snapshot.state in (ChildState.ASLEEP, ChildState.RESTLESS):
            radar = self.monitor.signals.vitals.get(VITAL_RADAR)
            breath = radar.rate if radar is not None and radar.usable(now) else None
            history.sample(night_start, now, breath, self.heart_rate)
        local = dt_util.now()
        hour = local.hour + local.minute / 60
        report_hour = self.settings.morning_report_hour
        send = 0 < report_hour <= hour <= report_hour + _MORNING_REPORT_LATE_H
        if send and history.reported != night_start:
            history.reported = night_start
            report = self.night_report()
            trend = history.preview(
                night_start, coughs=report["coughs"], slept_s=report["slept_seconds"], wakeups=report["wakeups"]
            )
            if not self.settings.privacy and report["slept_seconds"] > 0:
                self.config_entry.async_create_background_task(
                    self.hass,
                    self.notifier.async_send_text(
                        morning_report_text(self.language, self.child_name, report, trend), topic="morning_report"
                    ),
                    f"{DOMAIN} morning report",
                )
        if _NIGHT_CLOSES_HOUR <= hour < _EVENING_HOUR and not history.closed(night_start):
            report = self.night_report()
            _close_night(history, night_start, report)

    def _day_and_night_start(self) -> tuple[float, float]:
        """Local midnight and the most recent 18:00, on the runtime clock the logs use."""
        day_start, evening = self._wall_day_and_night()
        offset = self._wall_offset()
        return day_start - offset, evening - offset

    def _wall_day_and_night(self) -> tuple[float, float]:
        """Local midnight and the most recent 18:00 as wall-clock timestamps.

        The evening also names the night in the night history, so a later
        wall clock step does not turn the running night into a new one.
        """
        local = dt_util.now()
        day_start = dt_util.start_of_local_day(local)
        evening = day_start + timedelta(hours=_EVENING_HOUR)
        if local < evening:
            evening -= timedelta(days=1)
        return day_start.timestamp(), evening.timestamp()

    def _heartbeat(self, buttons: list[str]) -> None:
        """Route each permitted heartbeat to the correct HA service."""
        for domain in ("button", "input_button"):
            targets = [name for name in buttons if name.startswith(domain + ".")]
            if targets:
                self.config_entry.async_create_background_task(
                    self.hass, self._async_heartbeat(domain, targets), f"{DOMAIN} heartbeat {domain}"
                )

    async def _async_heartbeat(self, domain: str, targets: list[str]) -> None:
        """A failed press must not veto the next heartbeat through the watchdog."""
        # Home Assistant silently skips a button that is missing or unavailable.
        absent = any(
            (state := self.hass.states.get(name)) is None or state.state == STATE_UNAVAILABLE for name in targets
        )
        loop = asyncio.get_running_loop()
        until = loop.time() + _HEARTBEAT_PRESS_TIMEOUT_S
        # A service can delay cancellation during cleanup. Report the timeout
        # on schedule and ignore late results, even after a successful retry.
        alarm = loop.call_at(until, self._heartbeat_result, domain, False)
        try:
            async with asyncio.timeout_at(until) as deadline:
                accepted = await self._async_call(domain, "press", {"entity_id": targets})
                if deadline.expired():
                    return
                if not absent:
                    self._heartbeat_absent.discard(domain)
                elif accepted and domain not in self._heartbeat_absent:
                    # Devices come back within seconds of a restart. Say nothing
                    # yet, and leave a notice of an earlier failure standing.
                    self._heartbeat_absent.add(domain)
                    return
                self._heartbeat_result(domain, accepted and not absent)
        except TimeoutError:
            # The deadline callback already reported this attempt. Cancellation
            # cleanup may finish after a subsequent press has succeeded.
            pass
        finally:
            alarm.cancel()

    @callback
    def _heartbeat_result(self, domain: str, accepted: bool) -> None:
        """Track the press service separately for each child and domain."""
        if self._stopping:
            return
        # Service acceptance cannot establish that the device is armed.
        notice = f"{DOMAIN}_{self.config_entry.entry_id}_heartbeat_{domain}"
        if accepted:
            if notice in self._heartbeat_notices:
                self._heartbeat_notices.remove(notice)
                persistent_notification.async_dismiss(self.hass, notice)
        elif notice not in self._heartbeat_notices:
            self._heartbeat_notices.add(notice)
            persistent_notification.async_create(
                self.hass, _heartbeat_failure(self.language, domain),
                title=f"CheckBaby · {self.child_name}", notification_id=notice,
            )

    async def _async_call(self, domain: str, service: str, data: dict[str, Any]) -> bool:
        try:
            await self.hass.services.async_call(domain, service, data, blocking=True)
        except Exception:  # noqa: BLE001 - a failing helper device must not stop monitoring
            _LOGGER.warning("Calling %s.%s failed", domain, service)
            return False
        return True

    def _relay_change(self) -> Coroutine[Any, Any, None] | None:
        action = self.monitor.take_vox_action()
        if action is VoxAction.STOP:
            self.relay.request_stop()
        elif action is VoxAction.START:
            player = self._options(CONF_VOX_PLAYER)
            place = self.active_place
            if player and place is not None and place.audio_url:
                return self._async_start_relay(player, place.audio_url)
            # Nothing to play, or nothing to play it on: shown as off.
            self.monitor.vox.start_failed(self._now())
        return self.relay.due()

    async def _async_start_relay(self, player: str, url: str) -> None:
        if not await self.relay.async_start(player, url):
            # Shown as off, and tried again while there is something to hear.
            self.monitor.vox.start_failed(self._now())
            # An earlier start may still play there.
            self.relay.request_stop()
            self.async_refresh_now()

    # -- notification actions and shutdown ---------------------------------

    @callback
    def _handle_action(self, event: Event[Any]) -> None:
        action = event.data.get("action")
        entry_id = self.config_entry.entry_id
        for incident in self.monitor.alerts.active.values():
            if incident.acked or not incident.notified:
                continue
            target = f"{entry_id}_{incident.action_id}"
            if action == f"{ACTION_ACK}_{target}":
                self.monitor.acknowledge(self._now(), from_push=True, only=incident.kind)
            elif action == f"{ACTION_SNOOZE}_{target}" and incident.level is AlertLevel.WARNING:
                now = self._now()
                self.monitor.alerts.snooze(now + SNOOZE_SECONDS, now, only=incident.kind)
            else:
                continue
            self.async_refresh_now()
            self._schedule_save()
            return

    async def _handle_stop(self, event: Event[Any]) -> None:
        """Home Assistant is going down: save first, then tell while armed."""
        await self._store.async_save(self._data_to_save())
        # Nobody is left to stop the speaker once Home Assistant is gone.
        await asyncio.gather(self._async_say_stopping(), self.relay.async_release())

    async def _async_say_stopping(self) -> None:
        if not self.settings.armed or self.settings.privacy:
            return
        try:
            async with asyncio.timeout(5):
                await self.notifier.async_send_text(
                    text(self.language, "stopping", child=self.child_name), topic="stopping"
                )
        except TimeoutError:
            _LOGGER.warning("Timed out sending shutdown notification for %s", self.child_name)

    # -- AI ----------------------------------------------------------------

    @property
    def _decision_key(self) -> str:
        return str(self._options(CONF_DECISION_KEY) or "").strip()

    def _ai_blocker(self) -> str | None:
        """Why no AI check can run, as the key of a text; None if one can."""
        place = self.active_place
        if not (self._options(CONF_AI_ENTITIES) or self._decision_key):
            return "ai_off_none"
        if not self._options(CONF_AI_CONSENT, False):
            return "ai_off_consent"
        if self.settings.privacy:
            # In privacy mode no image leaves the house, not even on request.
            return "ai_off_privacy"
        if place is None or not place.camera_entity:
            return "ai_off_camera"
        return None

    def _ai_ready(self) -> bool:
        return self._ai_blocker() is None

    async def async_assess_and_tell(self) -> Assessment | None:
        """Run a check someone asked for and show what came of it, also if nothing did."""
        blocker = "ai_off_busy" if self._assessing else self._ai_blocker()
        assessment = None
        if blocker is not None:
            message = text(self.language, blocker)
        else:
            context = self._context
            assessment = await self.async_assess("manual", manual=True)
            if self._stopping:
                return None
            if assessment is None and context != self._context:
                # Nothing failed: the check no longer fitted, for example because of privacy mode.
                message = text(self.language, self._ai_blocker() or "ai_dropped")
            elif assessment is None:
                message = text(self.language, "ai_failed", error=self.ai_error)
            else:
                message = assessment_text(self.language, assessment.verdict, assessment.confidence, assessment.reason)
        await self.notifier.async_send_text(message, topic="ai_check")
        return assessment

    async def async_assess(
        self, reason: str, *, manual: bool = False, priority: bool = False, context_id: int | None = None
    ) -> Assessment | None:
        """Ask the configured AI tasks, in order, for an assessment of a fresh image."""
        place = self.active_place
        generation = self._context if context_id is None else context_id

        def current() -> bool:
            return (
                generation == self._context and not self._stopping
                and self.active_place is place and self._ai_ready()
            )

        if not current() or place is None or not place.camera_entity or self._assessing:
            return None
        now = self._now()
        if not manual:
            allowed = self.budget.allow_priority(now, reason) if priority else self.budget.allow(now)
            if not allowed:
                return None
        self._assessing = True
        self.budget.record(now, priority_reason=reason if priority else None)
        profile = self.profile
        lang = _LANGUAGE_NAMES.get(self.language.split("-")[0].lower(), self.language)
        context = [
            f"age profile {profile.value}",
            f"monitor state '{self.monitor.state.value}'",
            f"trigger '{reason}'",
        ]
        if self.monitor.signals.temperature is not None:
            context.append(f"room temperature {self.monitor.signals.temperature:.1f} C")
        extra = ""
        if reason == "no_breathing":
            extra = (
                " Priority check: a vital sensor reports no breathing movement. Check carefully whether the child is "
                "still in bed and whether the face and airways are completely clear."
            )
        instructions = INSTRUCTIONS.format(language=lang) + f" Context: {', '.join(context)}.{extra}"
        error = "no AI task configured"
        from homeassistant.components import camera  # noqa: PLC0415 - only needed with a camera

        try:
            # The AI service resolves its own attachment and exposes no frame ID.
            # A separate local sample can veto confirmation on a frozen camera.
            # Different bytes alone cannot prove freshness of the delivered JPEG.
            fingerprint = None
            image: Image | None = None
            try:
                async with asyncio.timeout(3):
                    image = await camera.async_get_image(self.hass, place.camera_entity, timeout=3)
                    fingerprint = hashlib.sha256(image.content).digest() if image.content else None
            except Exception:  # noqa: BLE001 - the provider may still return a first warning
                _LOGGER.debug("No comparison image available for the AI check")
            providers: list[tuple[str, Callable[[], Awaitable[Any]]]] = []
            if key := self._decision_key:
                # Asked first: its probabilities are what the guard rails work with.
                context_text = f"Context: {', '.join(context)}.{extra}"
                providers.append((DECISION_MODEL, partial(self._async_ask_decisions, key, image, context_text)))
            providers += [
                (entity_id, partial(self._async_ask_ai_task, entity_id, place.camera_entity, instructions))
                for entity_id in self._options(CONF_AI_ENTITIES, [])
            ]
            for name, ask in providers:
                if not current():
                    return None
                try:
                    async with asyncio.timeout(AI_TIMEOUT_SECONDS):
                        data = await ask()
                except TimeoutError:
                    error = f"{name}: timeout"
                    continue
                except Exception as err:  # noqa: BLE001 - any provider error means "no answer"
                    error = f"{name}: {err}"
                    continue
                if not current():
                    return None
                assessment = parse_assessment(data, self._now())
                if assessment is not None:
                    changed = fingerprint is not None and self._last_frame is not None and fingerprint != self._last_frame
                    self._last_frame = fingerprint
                    self.monitor.apply_assessment(assessment, self._now(), profile, reason, changed_frame=changed)
                    no_breathing = self.monitor.alerts.active.get(AlertKind.NO_BREATHING)
                    if reason == "no_breathing" and no_breathing is not None and not no_breathing.shadow:
                        await self.notifier.async_send_text(
                            assessment_text(self.language, assessment.verdict, assessment.confidence, assessment.reason),
                            topic="no_breathing_ai",
                            level=AlertLevel.WARNING if assessment.verdict in ("warning", "critical") else AlertLevel.INFO,
                            audience=Audience.ALL,
                        )
                    return assessment
                error = f"{name}: unusable answer"
            if not current():
                return None
            self.ai_error = error
            self._last_frame = None
            self.monitor.ai_failed(self._now(), error)
            return None
        finally:
            self._assessing = False
            self.async_refresh_now()

    async def _async_ask_ai_task(self, entity_id: str, camera_entity: str, instructions: str) -> Any:
        """Ask a model that Home Assistant is connected to."""
        response = await self.hass.services.async_call(
            "ai_task",
            "generate_data",
            {
                "task_name": "CheckBaby",
                "entity_id": entity_id,
                "instructions": instructions,
                "structure": STRUCTURE,
                "attachments": [
                    {
                        "media_content_id": f"media-source://camera/{camera_entity}",
                        "media_content_type": "image/jpeg",
                    }
                ],
            },
            blocking=True,
            return_response=True,
        )
        return response.get("data") if isinstance(response, dict) else None

    async def _async_ask_decisions(self, key: str, image: Image | None, context: str) -> Any:
        """Ask the decision model about the very picture that was just taken."""
        if image is None or not image.content:
            raise DecisionError("no picture from the camera")
        answer = await async_decide(self.hass, key, build_request(image.content, image.content_type, context))
        return read_decisions(answer, self.language, self.profile)

    # -- user actions ------------------------------------------------------

    async def async_set_setting(self, name: str, value: Any) -> None:
        """Change one setting and apply it at once."""
        try:
            replace(self.settings, **{name: value}).validate()
        except (TypeError, ValueError) as err:
            raise HomeAssistantError(text(self.language, "setting_rejected")) from err
        if name == "auto_arm" and value is AutoArmMode.IN_BED and not self.bed_known:
            raise HomeAssistantError(text(self.language, "auto_arm_no_bed_sensor"))
        if name == "active_place" and self.active_place is not None and value == self.settings.active_place:
            # An automation that chooses the crib every evening changes nothing: what is
            # known about the child stays, and so does an alert that nobody has answered.
            self._confirm_setting(name)
            self._schedule_save()
            return
        # Without an active place nothing is monitored; an unanswered alert must not keep it that way.
        if name == "active_place" and (
            value not in self.places or (self.active_place is not None and self.monitor.alerts.needs_attention())
        ):
            raise HomeAssistantError(text(self.language, "place_rejected"))
        if name in ("active_place", "privacy", "armed", "ai_enabled"):
            self._forget_context()
        if name == "armed":
            self.auto_arm.by_hand()
        setattr(self.settings, name, value)
        self._confirm_setting(name)
        if name == "active_place":
            self.heart_rate = None
            self._batteries_at = None
            self._leave_place(self._now())
            await self._async_subscribe_sources()
            self._update_issues()
        self.async_refresh_now()
        if name == "privacy" and value:
            # Whatever alert is still active: nothing that shows the room is kept.
            await self.notifier.clips.async_discard()
        # Settings are not part of the snapshot: whoever shows them has to hear of the change anyway.
        self.async_update_listeners()
        self._schedule_save()

    def _confirm_setting(self, name: str) -> None:
        """Somebody chose this setting, so it needs no review any more."""
        if name in self._settings_review or "snooze_until" in self._settings_review:
            # A discarded transient snooze has no editable entity of its own.
            self._settings_review.difference_update((name, "snooze_until"))
            self._notify_settings_review()

    def _leave_place(self, now: float) -> None:
        """Another sleep place is active: forget the old one, and stop the speaker that plays its room."""
        self.monitor.change_place(now)
        self.relay.request_stop()

    def acknowledge(self, *, from_push: bool = False) -> int:
        """Acknowledge all active alerts; `from_push` for "Seen" on a phone."""
        count = self.monitor.acknowledge(self._now(), from_push=from_push)
        self.async_refresh_now()
        self._schedule_save()
        return count

    def snooze(self, seconds: float) -> None:
        """Hold warnings back for a while."""
        self.monitor.snooze(seconds, self._now())
        self.async_refresh_now()
        self._schedule_save()

    def start_function_test(self) -> None:
        """Begin the guided function test and say what to do now."""
        self.monitor.start_function_test(self._now())
        self.config_entry.async_create_background_task(
            self.hass,
            self.notifier.async_send_text(
                text(self.language, "function_test_started", minutes=round(FUNCTION_TEST_S / 60)),
                topic="function_test",
            ),
            f"{DOMAIN} function test",
        )
        self.async_refresh_now()
        self._schedule_save()

    def test_alert(self, level: AlertLevel = AlertLevel.CRITICAL) -> None:
        """Run the notification chain with a test alert."""
        self.monitor.test_alert(self._now(), level)
        self.async_refresh_now()
        self._schedule_save()

    def force_state(self, state: ChildState) -> None:
        """Manually mark the child asleep or awake."""
        self.monitor.force_state(state, self._now())
        self.async_refresh_now()
        self._schedule_save()

    def quick_check(self, assessment: Assessment | None = None) -> dict[str, Any]:
        """How is the child right now."""
        now = self._now()
        snapshot = self.monitor.snapshot(now, *self._day_and_night_start())
        # Report only the result of this request, never a cached reassurance.
        snapshot = replace(snapshot, assessment=assessment)
        return {
            "state": snapshot.state.value,
            "state_text": state_name(self.language, snapshot.state),
            "alert_level": snapshot.level.name.lower(),
            "alert": snapshot.alert_kind.value if snapshot.alert_kind else None,
            "asleep_minutes": round((now - snapshot.asleep_since) / 60)
            if snapshot.asleep_since is not None and snapshot.state in (ChildState.ASLEEP, ChildState.RESTLESS)
            else None,
            "noise_level": snapshot.level_db,
            "breathing_movement": snapshot.breathing,
            "problems": list(snapshot.problems),
            "assessment": None if assessment is None else assessment.verdict,
            "assessment_reason": None if assessment is None else assessment.reason,
            "summary": quick_check_text(self.language, self.child_name, snapshot, now),
        }

    @property
    def stalled(self) -> bool:
        """True if the clock that evaluates everything stands still: the last state proves nothing."""
        return self._now() - self._last_refresh > _VIEW_STALE_S

    def overview(self, language: str) -> dict[str, Any]:
        """The parents' view of this child, in the language of who is looking."""
        if self.stalled:
            return stopped_overview(language, self.child_name)
        now = self._now()
        settings, place = self.settings, self.active_place
        return overview(
            language,
            self.child_name,
            ViewInput(
                snapshot=self.monitor.snapshot(now, *self._day_and_night_start()),
                settings=settings,
                now=now,
                serious=self.monitor.serious_problems(),
                waiting=self.monitor.watchdog.waiting(now),
                has_phone=self.notifier.has_target(),
                low_phones=[(phone.name, round(phone.percent)) for phone in self.phone_watch.low.values()],
                low_sensors=self.low_sensors,
                watches_breathing=bool(
                    place and (place.breath_rate_entity or place.vital_status_entity or place.engine_id)
                ),
                bed_known=self.bed_known,
                in_window=window_id(dt_util.now(), settings.auto_arm_from, settings.auto_arm_to) is not None,
                function_test=self.monitor.function_test,
            ),
        )

    def nights(self) -> list[Night]:
        """The recorded nights and the running one, oldest first."""
        _, running = self._wall_day_and_night()
        history = self.monitor.night_history
        # Named after the evening: 18:00 local time.
        nights = [Night.from_record(_evening(record["night"]), record) for record in history.nights]
        if not history.closed(running):
            report = night_report(self.monitor.sleep_log, running - self._wall_offset(), self._now())
            nights.append(Night.from_report(_evening(running), report))
        return nights

    def night_report(self) -> dict[str, Any]:
        """Numbers and a sentence for the night so far."""
        now = self._now()
        _, night = self._wall_day_and_night()
        report = night_report(self.monitor.sleep_log, night - self._wall_offset(), now, self.monitor.vital_log)
        report["breath_rate_mean"], report["heart_rate_mean"] = self.monitor.night_history.means(night)
        report["summary"] = night_report_text(self.language, self.child_name, report)
        return report
