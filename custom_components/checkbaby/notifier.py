"""Sends what the monitor decided: pushes, notifications in Home Assistant, the local alarm."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from dataclasses import dataclass, field
from itertools import chain
import logging
import time
from typing import TYPE_CHECKING, Any

from homeassistant.components import persistent_notification
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant, valid_entity_id

from .alerts import Notification
from .clips import AlertClips
from .const import (
    CONF_BABYSITTER_SERVICE,
    CONF_CRITICAL_TTS_SERVICES,
    CONF_DASHBOARD_PATH,
    CONF_LOCAL_ALARM,
    CONF_HEARTBEAT_BUTTONS,
    DOMAIN,
    CONF_NOTIFY_SERVICES,
    CONF_PUSH_CLIP,
    CONF_PUSH_IMAGE,
    DEFAULT_DASHBOARD_PATH,
    OLD_DASHBOARD_PATH,
    TICK_SECONDS,
)
from .push import build_clear, build_critical_tts, build_push, notification_tag
from .texts import alert_message, alert_title, delivery_report
from .types import ON_DUTY_ALL, AlertKind, AlertLevel, Audience, Mode, Stage

if TYPE_CHECKING:
    from .coordinator import CheckBabyCoordinator

_LOGGER = logging.getLogger(__name__)

_PUSH_STAGES = (Stage.FIRST, Stage.UPGRADE, Stage.REPEAT, Stage.ESCALATE)
_DELIVERY_SECONDS = 5.0
# How long to wait before a phone that could not be cleared is tried again.
_CLEAR_RETRY_SECONDS = 30.0
_CLEAR_RETRY_MAX_SECONDS = 3600.0
# How long stopping or deleting an entry waits for its alarms to switch off.
_RELEASE_SECONDS = 10.0


def as_list(value: Any) -> list[str]:
    """Options that may hold one name or several, as a list."""
    if not value:
        return []
    return [str(value)] if isinstance(value, str) else [str(item) for item in value]


@dataclass
class _Delivery:
    """Keep the current send ordered, discard queued sends superseded by a clear."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    generation: int = 0


@dataclass
class _Channel:
    """One command stream per physical entity, shared by every child."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    owners: set[str] = field(default_factory=set[str])
    managed: bool = False
    failed: bool = False
    retry_at: float = 0.0
    delay: float = 1.0


@dataclass
class _Outputs:
    channels: dict[str, _Channel] = field(default_factory=dict[str, _Channel])
    heartbeats: dict[str, dict[str, float]] = field(default_factory=dict[str, dict[str, float]])


def _delivery_tag(entry_id: str) -> str:
    """The report on where a test alert went."""
    return f"{notification_tag(entry_id, AlertKind.TEST)}_delivery"


def settings_tag(entry_id: str) -> str:
    """The reminder to look at settings that could not be restored."""
    return f"{DOMAIN}_settings_{entry_id}"


async def async_forget_alerts(hass: HomeAssistant, entry_id: str, reached: Any) -> None:
    """The child was deleted: take its alerts off the phones and out of Home Assistant."""
    calls = []
    persistent_notification.async_dismiss(hass, _delivery_tag(entry_id))
    persistent_notification.async_dismiss(hass, settings_tag(entry_id))
    for kind in AlertKind:
        persistent_notification.async_dismiss(hass, notification_tag(entry_id, kind))
        services = reached.get(kind.value) if isinstance(reached, dict) else None
        calls += [
            hass.services.async_call("notify", name, build_clear(entry_id, kind), blocking=True)
            for name in (services if isinstance(services, list) else ())
            if isinstance(name, str) and hass.services.has_service("notify", name)
        ]
    try:
        async with asyncio.timeout(_DELIVERY_SECONDS):
            await asyncio.gather(*calls, return_exceptions=True)
    except TimeoutError:
        _LOGGER.warning("A phone could not be told that the alerts of a deleted child are over")


def detach_outputs(hass: HomeAssistant, key: str) -> None:
    """Release a removed entry even after Home Assistant dropped its runtime data."""
    bus: _Outputs = hass.data.setdefault(f"{DOMAIN}_outputs", _Outputs())
    for channel in bus.channels.values():
        channel.owners.discard(key)
    bus.heartbeats.pop(key, None)


class Notifier:
    """Turns notifications into Home Assistant service calls."""

    def __init__(self, hass: HomeAssistant, coordinator: CheckBabyCoordinator) -> None:
        """Bind to one child."""
        self._hass = hass
        self._coordinator = coordinator
        # Remembered across restarts, so that an alarm left on can still be switched off.
        self.local_on = False
        self._bus: _Outputs = hass.data.setdefault(f"{DOMAIN}_outputs", _Outputs())
        self._sending: dict[tuple[str, str], _Delivery] = {}
        self._switching = False
        self._wanted = False
        # Where each alert is showing. Mode and phones may change before it ends.
        self._reached: dict[str, set[str]] = {}
        # Phones that could not be told that an alert is over, tried again later.
        self._uncleared: dict[str, set[str]] = {}
        self._clear_delay = _CLEAR_RETRY_SECONDS
        self._clear_at = 0.0
        self.clips = AlertClips(hass, coordinator.config_entry.entry_id)

    def detach(self) -> None:
        """Forget a removed owner. An unloaded armed entry withholds heartbeat until reload."""
        detach_outputs(self._hass, self._coordinator.config_entry.entry_id)

    @property
    def _options(self) -> dict[str, Any]:
        return dict(self._coordinator.config_entry.options)

    def all_services(self) -> list[str]:
        """Every configured notify service, plus the babysitters' in babysitter mode."""
        services = as_list(self._options.get(CONF_NOTIFY_SERVICES))
        if self._coordinator.settings.mode is Mode.BABYSITTER:
            services += [name for name in as_list(self._options.get(CONF_BABYSITTER_SERVICE)) if name not in services]
        return services

    def services_for(self, audience: Audience) -> list[str]:
        """The notify services an audience maps to.

        A phone on duty that Home Assistant does not have (any more) can take no
        warning: then everyone is told at once instead of after the escalation.
        """
        services = self.all_services()
        on_duty = self._coordinator.settings.on_duty
        if audience is Audience.ON_DUTY and on_duty != ON_DUTY_ALL and on_duty in services:
            if self._hass.services.has_service("notify", on_duty):
                return [on_duty]
        return services

    def missing_services(self) -> list[str]:
        """Configured notify services that Home Assistant does not have."""
        return [name for name in self.all_services() if not self._hass.services.has_service("notify", name)]

    def has_target(self) -> bool:
        """True if an alert can reach anyone at all."""
        return bool(self.all_services() or self._options.get(CONF_LOCAL_ALARM))

    def local_alarm_unavailable(self) -> list[str]:
        """Local alarm entities that are missing or unavailable: they would stay silent."""
        unavailable = []
        for entity_id in as_list(self._options.get(CONF_LOCAL_ALARM)):
            state = self._hass.states.get(entity_id)
            channel = self._bus.channels.get(entity_id)
            if state is None or state.state in (STATE_UNAVAILABLE, "unknown") or (channel and channel.failed):
                unavailable.append(entity_id)
        return unavailable

    async def async_handle(self, note: Notification) -> None:
        """Carry out one notification."""
        entry_id = self._coordinator.config_entry.entry_id
        tag = notification_tag(entry_id, note.kind)
        if note.stage in _PUSH_STAGES:
            language = self._hass.config.language
            child = self._coordinator.child_name
            title = alert_title(language, child, note.level)
            if note.stage is not Stage.REPEAT:
                persistent_notification.async_create(
                    self._hass,
                    alert_message(language, child, note.kind, note.level, note.detail),
                    title=title,
                    notification_id=tag,
                )
            sent, failed = await self._async_push(note)
            if note.stage is not Stage.REPEAT:
                if note.kind is AlertKind.TEST:
                    # A test is there to find out what works, so it says where it went.
                    # Its own notification: it stays when the test alert is answered.
                    report = delivery_report(
                        language,
                        sent=[f"notify.{name}" for name in sent],
                        failed=[f"notify.{name}" for name in failed],
                        local=as_list(self._options.get(CONF_LOCAL_ALARM)),
                        local_down=self.local_alarm_unavailable(),
                    )
                    persistent_notification.async_create(
                        self._hass, report, title=title, notification_id=_delivery_tag(entry_id)
                    )
            if note.stage is Stage.FIRST and note.level is AlertLevel.WARNING and sent:
                await self._async_add_clip(note)
            if note.level is AlertLevel.CRITICAL and not sent:
                active = self._coordinator.monitor.alerts.active.get(note.kind)
                if active and active.action_id == note.action_id and not active.acked and not active.local_fired:
                    active.local_fired = True
                    self._coordinator.async_refresh_now()
        elif note.stage is not Stage.LOCAL:
            await self._async_clear(note.kind)

    async def _async_add_clip(self, note: Notification) -> None:
        """Replace a warning that is still open by one with a clip, without another sound.

        Only for warnings: a critical alert is there to make somebody go, not
        to be watched. The first message never waits for the camera.
        """
        coordinator = self._coordinator
        place = coordinator.active_place
        if not self._options.get(CONF_PUSH_CLIP) or place is None or not place.camera_entity or coordinator.settings.privacy:
            return
        clip = await self.clips.async_record(place.camera_entity)
        if clip is None:
            return
        active = coordinator.monitor.alerts.active.get(note.kind)
        if (
            active is not None
            and not coordinator.settings.privacy
            and active.action_id == note.action_id
            and active.level is AlertLevel.WARNING
            and not active.acked
            and coordinator.active_place == place
        ):
            await self._async_push(note, clip=clip)
        else:
            # It ended, was answered or got worse while the camera was recording. Nobody gets
            # to see this clip, and nothing of the room is kept for nobody.
            await self.clips.async_discard()

    async def _async_discard_clip(self) -> None:
        """The video goes with the last alert that waits for an answer; a hint has none."""
        if not self._coordinator.monitor.alerts.needs_attention():
            await self.clips.async_discard()

    async def _async_clear(self, kind: AlertKind) -> None:
        entry_id = self._coordinator.config_entry.entry_id
        persistent_notification.async_dismiss(self._hass, notification_tag(entry_id, kind))
        # Kept until the phone was told: it may be away, or this may be cut short by a restart.
        self._clear_delay = _CLEAR_RETRY_SECONDS
        retry_at = time.monotonic() + self._clear_delay
        # A further alert that ends must not postpone what already waits.
        self._clear_at = min(self._clear_at, retry_at) if self._uncleared else retry_at
        waiting = self._uncleared.setdefault(kind.value, set())
        waiting |= self._reached.pop(kind.value, set())
        services = self.all_services()
        services += sorted(waiting.difference(services))
        sent, _ = await self._async_notify(services, build_clear(entry_id, kind))
        self._cleared(kind, sent)
        await self._async_discard_clip()

    def _cleared(self, kind: AlertKind, services: list[str]) -> None:
        waiting = self._uncleared.get(kind.value, set())
        waiting.difference_update(services)
        if not waiting:
            self._uncleared.pop(kind.value, None)
        self._coordinator._schedule_save()

    def _over(self, kind: AlertKind) -> bool:
        """True while no phone has to show this alert: it ended, was answered or is held back.

        One that was sent again is cleared everywhere when that is over.
        """
        alert = self._coordinator.monitor.alerts.active.get(kind)
        return alert is None or alert.acked or not alert.notified

    def _uncleared_now(self, kind: AlertKind) -> list[str]:
        """The phones that still show this alert, need not any more and can be told so now."""
        if not self._over(kind):
            return []
        return sorted(
            name for name in self._uncleared.get(kind.value, ()) if self._hass.services.has_service("notify", name)
        )

    def retry_clears(self) -> Coroutine[Any, Any, None] | None:
        """Tell the phones that could not be told yet that an alert is over, if it is time.

        A phone whose service is missing is waited for silently: it may still
        come during the start, or its app may have been removed for good.
        """
        now = time.monotonic()
        if now < self._clear_at or not any(self._uncleared_now(kind) for kind in AlertKind):
            return None
        self._clear_at = now + self._clear_delay
        self._clear_delay = min(_CLEAR_RETRY_MAX_SECONDS, 2 * self._clear_delay)
        return self._async_retry_clears()

    async def _async_retry_clears(self) -> None:
        entry_id = self._coordinator.config_entry.entry_id
        for kind in AlertKind:
            if services := self._uncleared_now(kind):
                sent, _ = await self._async_notify(services, build_clear(entry_id, kind))
                self._cleared(kind, sent)

    async def async_clear_leftovers(self) -> None:
        """Remove what is still showing from before a restart although it is over."""
        for kind in AlertKind:
            # Asked again for each one: while a slow phone is cleared, a new
            # incident of a later kind may have begun.
            if kind.value in self._reached and self._over(kind):
                await self._async_clear(kind)

    def can_clear_leftovers(self) -> bool:
        """True once a phone can be told, also one that is no longer configured.

        Without any configured phone there is nothing to wait for.
        """
        configured = self.all_services()
        return not configured or any(
            self._hass.services.has_service("notify", name) for name in {*configured, *chain(*self._reached.values())}
        )

    def _dashboard_path(self) -> str:
        """What a tap on a notification opens; the old default leads to the parents' view."""
        path = str(self._options.get(CONF_DASHBOARD_PATH) or DEFAULT_DASHBOARD_PATH)
        return DEFAULT_DASHBOARD_PATH if path == OLD_DASHBOARD_PATH else path

    async def _async_push(self, note: Notification, *, clip: str | None = None) -> tuple[list[str], list[str]]:
        coordinator = self._coordinator
        place = coordinator.active_place
        language = self._hass.config.language
        payload = build_push(
            language=language,
            child=coordinator.child_name,
            entry_id=coordinator.config_entry.entry_id,
            kind=note.kind,
            level=note.level,
            detail=note.detail,
            camera_entity=place.camera_entity if place and not coordinator.settings.privacy else None,
            action_id=note.action_id,
            dashboard_path=self._dashboard_path(),
            include_image=bool(self._options.get(CONF_PUSH_IMAGE, True)),
            clip=clip,
        )
        services = self.services_for(note.audience)
        self._reached.setdefault(note.kind.value, set()).update(services)
        _LOGGER.debug(
            "Alert %s (%s, %s) goes to %s", note.kind.value, note.level.name.lower(), note.stage.value, services or "no phone"
        )
        if note.level is AlertLevel.CRITICAL:
            tts_configured = set(as_list(self._options.get(CONF_CRITICAL_TTS_SERVICES)))
            tts_targets = [name for name in services if name in tts_configured]
            if tts_targets:
                tts_payload = build_critical_tts(
                    language=language,
                    child=coordinator.child_name,
                    kind=note.kind,
                    level=note.level,
                    detail=note.detail,
                )
                return await self._async_notify(
                    services, payload, spoken=[(name, tts_payload) for name in tts_targets]
                )
        return await self._async_notify(services, payload)

    async def async_send_text(
        self,
        message: str,
        *,
        topic: str,
        level: AlertLevel = AlertLevel.INFO,
        audience: Audience = Audience.ON_DUTY,
    ) -> None:
        """Show a result, e.g. a quick check or the night report.

        It goes to the chosen audience and into Home Assistant's own notifications,
        so that pressing a button always shows something, also without a phone.
        """
        if self._coordinator.settings.privacy and topic in (
            "morning_report", "stopping", "awake", "tired", "no_breathing_ai"
        ):
            return
        title = alert_title(self._hass.config.language, self._coordinator.child_name, level)
        tag = f"checkbaby_{self._coordinator.config_entry.entry_id}_{topic}"
        persistent_notification.async_create(self._hass, message, title=title, notification_id=tag)
        # The tag lets a newer result replace the older one on the phone.
        payload = {"title": title, "message": message, "data": {"tag": tag}}
        await self._async_notify(self.services_for(audience), payload)

    async def async_tell_phone(self, service: str, message: str, *, topic: str) -> bool:
        """A note that concerns only this one phone. Returns whether its service took it."""
        title = alert_title(self._hass.config.language, self._coordinator.child_name, AlertLevel.INFO)
        tag = f"checkbaby_{self._coordinator.config_entry.entry_id}_{topic}"
        sent, _ = await self._async_notify([service], {"title": title, "message": message, "data": {"tag": tag}})
        return bool(sent)

    async def _async_notify(
        self, services: list[str], payload: dict[str, Any], *,
        spoken: list[tuple[str, dict[str, Any]]] | None = None,
    ) -> tuple[list[str], list[str]]:
        """Schedule tagged sends in issue order, independently of optional speech."""
        async def deliver(name: str, message: dict[str, Any]) -> bool:
            if not self._hass.services.has_service("notify", name):
                _LOGGER.warning("Notify service notify.%s does not exist", name)
                return False
            tag = str(message["data"].get("tag", "tts"))
            delivery = self._sending.setdefault((name, tag), _Delivery())
            if message["message"] == "clear_notification":
                delivery.generation += 1
            generation = delivery.generation
            try:
                # A clear must follow its push on this phone. Other phones,
                # persistent notices and TTS never wait behind this lock.
                # Bound the entire wait as well as each service call. Allow
                # one stalled predecessor to time out before sending a clear.
                async with asyncio.timeout(2 * _DELIVERY_SECONDS), delivery.lock, asyncio.timeout(_DELIVERY_SECONDS):
                    if generation != delivery.generation:
                        return False
                    data = dict(message["data"])
                    if self._coordinator.settings.privacy:
                        data.pop("image", None)
                        data.pop("entity_id", None)
                        data.pop("video", None)
                    await self._hass.services.async_call("notify", name, {**message, "data": data}, blocking=True)
            except Exception:  # noqa: BLE001 - handle each destination independently
                _LOGGER.exception("Sending to notify.%s failed", name)
                return False
            return True

        # A nested gather only for TTS-enabled alerts lets a concurrent clear
        # reach the per-tag lock first. Submit all calls at the same depth.
        calls = [deliver(name, payload) for name in services]
        calls.extend(deliver(name, message) for name, message in spoken or [])
        results = (await asyncio.gather(*calls))[:len(services)]
        return ([n for n, ok in zip(services, results) if ok], [n for n, ok in zip(services, results) if not ok])

    def heartbeat_targets(self, armed: bool, healthy: bool) -> list[str]:
        """Every armed child using a given outage buzzer must still be healthy."""
        key = self._coordinator.config_entry.entry_id
        configured = as_list(self._options.get(CONF_HEARTBEAT_BUTTONS))
        now = time.monotonic()
        # A sibling which stops ticking must not give permission indefinitely.
        self._bus.heartbeats[key] = dict.fromkeys(configured, now if healthy else -float("inf")) if armed else {}
        return [
            name for name in configured if armed
            and all(
                name not in states or 0 <= now - states[name] <= 3 * TICK_SECONDS
                for states in self._bus.heartbeats.values()
            )
        ]

    def _confirmed(self, entity: str, on: bool) -> bool:
        return _confirmed(self._hass, entity, on)

    def _alarms(self) -> list[str]:
        """The local alarms to look after: the configured ones, and what somebody took out of the options while it was on."""
        configured = as_list(self._options.get(CONF_LOCAL_ALARM))
        return configured + [
            entity for entity, channel in self._bus.channels.items()
            if channel.managed and not channel.owners and entity not in configured
        ]

    def pending_outputs(self) -> list[str]:
        """Persist individual demands and pending stops, including partial success."""
        key = self._coordinator.config_entry.entry_id
        return [
            entity for entity in self._alarms()
            if (channel := self._bus.channels.get(entity)) is not None
            and channel.managed and (not channel.owners or key in channel.owners)
        ]

    def reached(self) -> dict[str, list[str]]:
        """The phones that still show an alert, by kind."""
        return {
            kind: sorted(self._reached.get(kind, set()) | self._uncleared.get(kind, set()))
            for kind in {**self._reached, **self._uncleared}
        }

    def restore_outputs(self, saved: dict[str, Any]) -> None:
        """Recover responsibility for reconciliation, never assume a device is on."""
        reached = saved.get("reached")
        if isinstance(reached, dict):
            self._reached = {
                str(kind): {str(name) for name in services} for kind, services in reached.items()
                if isinstance(services, list)
            }
        configured = as_list(self._options.get(CONF_LOCAL_ALARM))
        restore_channels(
            self._hass, saved.get("pending_outputs", configured if saved.get("local_alarm_on") is True else [])
        )

    def local_change(self, wanted: bool) -> Coroutine[Any, Any, None] | None:
        """Register demand synchronously even while a previous command is in flight."""
        self._wanted = wanted
        key = self._coordinator.config_entry.entry_id
        due: list[str] = []
        configured = as_list(self._options.get(CONF_LOCAL_ALARM))
        for entity in self._alarms():
            if entity not in configured and self._hass.states.get(entity) is None:
                # Not loaded yet, or removed from Home Assistant for good: nothing to switch.
                continue
            channel = self._bus.channels.setdefault(entity, _Channel())
            before = bool(channel.owners)
            if wanted and entity in configured:
                channel.owners.add(key)
            else:
                channel.owners.discard(key)
            on = bool(channel.owners)
            if before != on:
                channel.retry_at = 0.0
                channel.delay = 1.0
            if not channel.managed:
                if not on or (self._confirmed(entity, True) and not entity.startswith("siren.")):
                    # A lamp somebody had on already stays theirs: it must not go dark with "Seen".
                    continue
                channel.managed = True
            if _settled(self._hass, channel, entity, on) and not channel.lock.locked():
                channel.failed = False
                channel.managed = on
                channel.delay = 1.0
            elif time.monotonic() >= channel.retry_at:
                due.append(entity)
        if self._switching or not due:
            self.local_on = self._all_local_on()
            return None
        self._switching = True
        return self._async_local(due)

    def _all_local_on(self) -> bool:
        """True while the local alarm is wanted and every configured one is on; without any it never is."""
        configured = as_list(self._options.get(CONF_LOCAL_ALARM))
        return self._wanted and bool(configured) and all(self._confirmed(name, True) for name in configured)

    async def _async_local(self, due: list[str]) -> None:
        try:
            await asyncio.gather(*(self._switch(entity) for entity in due))
        finally:
            self._switching = False
            self.local_on = self._all_local_on()
            self._coordinator._schedule_save()

    async def async_release(self) -> None:
        """This child stops: withdraw its demand and switch off what nobody else wants.

        Without this a siren sounding for an unanswered alert stays on after
        the entry is disabled, deleted or fails to set up again (#98).
        """
        self._wanted = False
        key = self._coordinator.config_entry.entry_id
        # Only the alarm demand: the withheld heartbeat must keep vetoing a
        # shared outage buzzer until this child runs again or is deleted.
        for channel in self._bus.channels.values():
            channel.owners.discard(key)
        await async_switch_off_unwanted(self._hass)
        self.local_on = False

    async def _switch(self, entity: str) -> None:
        await _switch(self._hass, self._bus.channels[entity], entity)


def _confirmed(hass: HomeAssistant, entity: str, on: bool) -> bool:
    state = hass.states.get(entity)
    return state is not None and state.state == ("on" if on else "off")


def _settled(hass: HomeAssistant, channel: _Channel, entity: str, on: bool) -> bool:
    """True if the device needs no command.

    "off" does not settle a switch-on that was never confirmed: it may still take effect.
    """
    return _confirmed(hass, entity, on) and (on or not channel.failed)


def restore_channels(hass: HomeAssistant, saved: Any) -> None:
    """Look after the local alarms again that an earlier run left to be switched off."""
    bus: _Outputs = hass.data.setdefault(f"{DOMAIN}_outputs", _Outputs())
    for entity in saved if isinstance(saved, list) else ():
        if isinstance(entity, str) and valid_entity_id(entity):
            bus.channels.setdefault(entity, _Channel()).managed = True


async def async_switch_off_unwanted(hass: HomeAssistant) -> None:
    """Switch off each alarm CheckBaby switched on and no loaded child wants any more.

    Whether it is still in the options does not matter: a siren may have been
    taken out of them because it was sounding.

    Bounded, so that unloading or deleting an entry never hangs on a device.
    A device that was on before CheckBaby touched it is left alone.
    """
    bus: _Outputs = hass.data.setdefault(f"{DOMAIN}_outputs", _Outputs())
    due = [entity for entity, channel in bus.channels.items() if channel.managed and not channel.owners]
    for entity in due:
        bus.channels[entity].retry_at = 0.0
    try:
        async with asyncio.timeout(_RELEASE_SECONDS):
            await asyncio.gather(*(_switch(hass, bus.channels[entity], entity) for entity in due))
    except TimeoutError:
        _LOGGER.warning("Switching off local alarm %s timed out", ", ".join(due))


async def _switch(hass: HomeAssistant, channel: _Channel, entity: str) -> None:
    """Bring one device to what its owners want, with backoff after a failure."""
    async with channel.lock:
        on = bool(channel.owners)
        if _settled(hass, channel, entity, on):
            channel.managed, channel.failed = on, False
            return
        if time.monotonic() < channel.retry_at:
            return
        try:
            async with asyncio.timeout(5):
                await hass.services.async_call(
                    "homeassistant", "turn_on" if on else "turn_off", {"entity_id": [entity]}, blocking=True
                )
        except Exception:  # noqa: BLE001 - other devices still need to run
            _LOGGER.exception("Switching local alarm %s failed", entity)
        channel.failed = not _confirmed(hass, entity, on)
        channel.managed = on or bool(channel.owners) or not _confirmed(hass, entity, False)
        if channel.failed and on == bool(channel.owners):
            channel.retry_at = time.monotonic() + channel.delay
            channel.delay = min(30.0, channel.delay * 2)
        else:
            channel.retry_at = 0.0
            channel.delay = 1.0
