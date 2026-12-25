"""What CheckBaby started ends with the incident: the audio relay and the notifications."""

from __future__ import annotations

import asyncio
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_mqtt_message,
    async_mock_service,
)
from pytest_homeassistant_custom_component.typing import MqttMockHAClient

from custom_components.checkbaby import relay as relay_module
from custom_components.checkbaby.alerts import Alert
from custom_components.checkbaby.const import (
    CONF_AUDIO_URL,
    CONF_BABYSITTER_SERVICE,
    CONF_FRIGATE_CAMERA,
    CONF_LOCAL_ALARM,
    CONF_NOTIFY_SERVICES,
    CONF_VOX_PLAYER,
    DOMAIN,
)
from custom_components.checkbaby.push import notification_tag
from custom_components.checkbaby.types import AlertKind, AlertLevel

from .conftest import CAMERA, PARENT_A, PARENT_B, SIREN, advance, make_entry, notices, setup, state_of, turn_on
from .test_actions import _call
from .test_monitoring import _sound, _start

type Pushes = dict[str, list[ServiceCall]]

PLAYER = "media_player.bedroom"
pytestmark = pytest.mark.usefixtures("speakers")
URL = "http://go2rtc.local/stream.mp3"


def _relay_entry(**options: Any) -> MockConfigEntry:
    return make_entry(
        place={CONF_FRIGATE_CAMERA: CAMERA, CONF_AUDIO_URL: URL},
        options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_VOX_PLAYER: PLAYER, **options},
    )


async def _relaying(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> MockConfigEntry:
    entry = _relay_entry()
    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "audio_relay_enabled")
    await _sound(hass, freezer, 6, level=-15.0)
    assert state_of(hass, entry, "binary_sensor", "audio_relay") == "on"
    return entry


# -- the audio relay (#123) ------------------------------------------------


@pytest.mark.parametrize("level", [-50.0, -15.0], ids=["quiet afterwards", "still loud"])
async def test_reload_stops_the_relay_and_starts_it_again_only_if_wanted(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes, level: float
) -> None:
    play = async_mock_service(hass, "media_player", "play_media")
    stop = async_mock_service(hass, "media_player", "media_stop")
    entry = await _relaying(hass, freezer)
    assert len(play) == 1
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert [call.data["entity_id"] for call in stop] == [PLAYER]
    await _sound(hass, freezer, 30, level=level)
    assert len(play) == (1 if level < -40 else 2)
    assert len(stop) == 1


@pytest.mark.parametrize("remove", [False, True])
async def test_unload_stops_the_relay(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes, remove: bool
) -> None:
    async_mock_service(hass, "media_player", "play_media")
    stop = async_mock_service(hass, "media_player", "media_stop")
    entry = await _relaying(hass, freezer)
    if remove:
        await hass.config_entries.async_remove(entry.entry_id)
    else:
        assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(stop) == 1


async def test_a_speaker_the_entry_did_not_start_is_left_alone(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    stop = async_mock_service(hass, "media_player", "media_stop")

    async def refuse(call: ServiceCall) -> None:
        raise HomeAssistantError("in use")

    entry = _relay_entry()
    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "audio_relay_enabled")
    await _sound(hass, freezer, 30)
    # Nothing was playing yet; then the speaker refuses to start.
    assert await hass.config_entries.async_reload(entry.entry_id)
    hass.services.async_register("media_player", "play_media", refuse)
    await _sound(hass, freezer, 6, level=-15.0)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not stop


def _stored(hass_storage: dict[str, Any], entry: MockConfigEntry, **data: Any) -> None:
    key = f"{DOMAIN}.{entry.entry_id}"
    hass_storage[key] = {"version": 1, "minor_version": 1, "key": key, "data": data}


async def test_a_relay_left_on_by_a_crash_is_stopped_once_it_can_be_reached(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes,
    hass_storage: dict[str, Any],
) -> None:
    calls: list[ServiceCall] = []

    async def media_stop(call: ServiceCall) -> None:
        calls.append(call)
        if len(calls) == 1:
            raise HomeAssistantError("not yet")

    entry = _relay_entry()
    _stored(hass_storage, entry, relay_player=PLAYER)
    hass.states.async_set(PLAYER, "unavailable")
    await setup(hass, entry)
    hass.services.async_register("media_player", "media_stop", media_stop)
    await _sound(hass, freezer, 40)
    assert not calls
    hass.states.async_set(PLAYER, "playing")
    await _sound(hass, freezer, 10)
    assert len(calls) == 1
    await _sound(hass, freezer, 120)
    assert len(calls) == 2
    assert state_of(hass, entry, "binary_sensor", "audio_relay") == "off"


async def test_a_speaker_that_stays_away_is_given_up(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes,
    hass_storage: dict[str, Any],
) -> None:
    stop = async_mock_service(hass, "media_player", "media_stop")
    entry = _relay_entry()
    _stored(hass_storage, entry, relay_player=PLAYER)
    hass.states.async_set(PLAYER, "unavailable")
    await setup(hass, entry)
    await _sound(hass, freezer, 620)
    # Whoever uses it now keeps the music.
    hass.states.async_set(PLAYER, "playing")
    await _sound(hass, freezer, 60)
    assert not stop


async def test_an_entry_removed_while_not_loaded_stops_its_relay(
    hass: HomeAssistant, hass_storage: dict[str, Any]
) -> None:
    stop = async_mock_service(hass, "media_player", "media_stop")
    entry = _relay_entry()
    entry.add_to_hass(hass)
    _stored(hass_storage, entry, relay_player=PLAYER)
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert len(stop) == 1


async def test_a_hanging_speaker_does_not_block(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(relay_module, "_CALL_SECONDS", 0.01)
    forever = asyncio.Event()

    async def hang(call: ServiceCall) -> None:
        await forever.wait()

    for service in ("play_media", "media_stop"):
        hass.services.async_register("media_player", service, hang)
    relay = relay_module.AudioRelay(hass, lambda: None)
    await relay.async_start(PLAYER, URL)
    # It may play all the same, so it is remembered until a stop succeeds.
    assert relay.player == PLAYER
    async with relay._lock:
        await relay.async_release()
    await relay.async_release()
    assert relay.player == PLAYER
    await relay.async_start(PLAYER, URL)
    assert relay.player == PLAYER
    forever.set()


async def test_a_start_overtakes_a_stop_that_was_not_carried_out(hass: HomeAssistant) -> None:
    async_mock_service(hass, "media_player", "play_media")
    stop = async_mock_service(hass, "media_player", "media_stop")
    relay = relay_module.AudioRelay(hass, lambda: None)
    relay.request_stop()
    assert relay.due() is None
    await relay.async_start(PLAYER, URL)
    relay.request_stop()
    pending = relay.due()
    assert pending is not None
    await relay.async_start(PLAYER, URL)
    await pending
    assert not stop and relay.player == PLAYER


async def test_a_failed_restart_does_not_forget_what_still_plays(hass: HomeAssistant) -> None:
    refuse = False
    stop: list[ServiceCall] = []

    async def play(call: ServiceCall) -> None:
        if refuse:
            raise HomeAssistantError("busy")

    async def media_stop(call: ServiceCall) -> None:
        stop.append(call)
        if refuse:
            raise HomeAssistantError("busy")

    hass.services.async_register("media_player", "play_media", play)
    hass.services.async_register("media_player", "media_stop", media_stop)
    relay = relay_module.AudioRelay(hass, lambda: None)
    await relay.async_start(PLAYER, URL)
    relay.stream = URL
    # Quiet, but the speaker does not stop; then noise again, and it does not start either.
    refuse = True
    relay.request_stop()
    pending = relay.due()
    assert pending is not None
    await pending
    await relay.async_start(PLAYER, URL)
    assert (relay.player, relay.stream) == (PLAYER, URL)
    assert relay.due() is None
    refuse = False
    await relay.async_release()
    assert len(stop) == 2 and relay.player is None


@pytest.mark.parametrize("end", ["stops", "does not stop", "no longer wanted"])
async def test_another_speaker_starts_only_after_the_old_one_is_silent(hass: HomeAssistant, end: str) -> None:
    play = async_mock_service(hass, "media_player", "play_media")
    stop: list[str] = []
    relay = relay_module.AudioRelay(hass, lambda: None)

    async def media_stop(call: ServiceCall) -> None:
        stop.append(call.data["entity_id"])
        if end == "does not stop":
            raise HomeAssistantError("busy")
        if end == "no longer wanted":
            relay.request_stop()

    hass.services.async_register("media_player", "media_stop", media_stop)
    relay.restore({"relay_player": PLAYER})
    relay.request_stop()
    await relay.async_start("media_player.kitchen", URL)
    assert stop == [PLAYER]
    assert len(play) == (1 if end == "stops" else 0)
    assert relay.player == {"stops": "media_player.kitchen", "does not stop": PLAYER}.get(end)


async def test_a_stop_asked_for_while_a_start_waits_drops_the_start(hass: HomeAssistant) -> None:
    play = async_mock_service(hass, "media_player", "play_media")
    stopping, stopped = asyncio.Event(), asyncio.Event()

    async def slow_stop(call: ServiceCall) -> None:
        stopping.set()
        await stopped.wait()

    hass.services.async_register("media_player", "media_stop", slow_stop)
    relay = relay_module.AudioRelay(hass, lambda: None)
    await relay.async_start(PLAYER, URL)
    relay.request_stop()
    pending = relay.due()
    assert pending is not None
    stop = hass.async_create_task(pending)
    await stopping.wait()
    # Noise again, and privacy mode before the speaker has answered.
    start = hass.async_create_task(relay.async_start(PLAYER, URL))
    relay.request_stop()
    stopped.set()
    await asyncio.gather(stop, start)
    assert len(play) == 1
    assert relay.player is None


@pytest.mark.parametrize(
    ("shown", "then", "stops"),
    [
        (URL, URL, 1),
        (URL, "spotify:track:1", 0),
        (URL, None, 1),
        # Never showed the address, so nothing proves that somebody took over.
        ("x-rincon-mp3radio://1", "x-rincon-mp3radio://2", 1),
        (None, "spotify:track:1", 1),
    ],
)
@pytest.mark.parametrize("end", ["quiet", "unload", "crash", "remove after a crash"])
async def test_a_speaker_somebody_took_over_keeps_playing(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes,
    hass_storage: dict[str, Any], shown: str | None, then: str | None, stops: int, end: str,
) -> None:
    async_mock_service(hass, "media_player", "play_media")
    stop = async_mock_service(hass, "media_player", "media_stop")
    entry = await _relaying(hass, freezer)
    hass.states.async_set(PLAYER, "playing", {"media_content_id": shown})
    await _sound(hass, freezer, 20, level=-15.0)
    left_on = entry.runtime_data.coordinator._data_to_save()
    if end.endswith("crash"):
        assert await hass.config_entries.async_unload(entry.entry_id)
        stop.clear()
        _stored(hass_storage, entry, **left_on)
    hass.states.async_set(PLAYER, "playing", {"media_content_id": then})
    if end == "unload":
        assert await hass.config_entries.async_unload(entry.entry_id)
    elif end == "remove after a crash":
        await hass.config_entries.async_remove(entry.entry_id)
    else:
        if end == "crash":
            assert await hass.config_entries.async_setup(entry.entry_id)
        await _sound(hass, freezer, 80)
    await hass.async_block_till_done()
    assert len(stop) == stops


# -- notifications (#127, #128) ----------------------------------------------


def _messages(calls: list[ServiceCall]) -> list[str]:
    return [call.data["message"] for call in calls]


async def _mode(hass: HomeAssistant, entry: MockConfigEntry, mode: str) -> None:
    entry.runtime_data.coordinator.settings.mode = type(entry.runtime_data.coordinator.settings.mode)(mode)
    entry.runtime_data.coordinator.async_refresh_now()
    await hass.async_block_till_done()


async def _cry(hass: HomeAssistant, freezer: FrozenDateTimeFactory, on: bool = True) -> None:
    async_fire_mqtt_message(hass, f"frigate/{CAMERA}/audio/crying", "ON" if on else "OFF")
    await _sound(hass, freezer, 18 if on else 64)


@pytest.mark.parametrize("reload", [False, True])
async def test_the_babysitter_is_told_that_it_is_over_after_the_mode_ended(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes, reload: bool
) -> None:
    entry = make_entry(options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_BABYSITTER_SERVICE: PARENT_B})
    await _start(hass, entry, freezer)
    await _mode(hass, entry, "babysitter")
    await _cry(hass, freezer)
    assert len(pushes[PARENT_B]) == 1
    await _mode(hass, entry, "night")
    if reload:
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        async_fire_mqtt_message(hass, "frigate/available", "online")
    await _cry(hass, freezer, False)
    assert _messages(pushes[PARENT_B])[1:] == ["clear_notification"]
    assert _messages(pushes[PARENT_A])[-1] == "clear_notification"
    # Nothing new goes there, and the next end is none of its business.
    await advance(hass, freezer, 130)
    await _cry(hass, freezer)
    assert "crying" in _messages(pushes[PARENT_A])[-1]
    await _cry(hass, freezer, False)
    assert _messages(pushes[PARENT_A])[-1] == "clear_notification"
    assert len(pushes[PARENT_B]) == 2


async def test_a_phone_removed_from_the_options_is_cleared(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry()
    await _start(hass, entry, freezer)
    await _cry(hass, freezer)
    count = len(pushes[PARENT_B])
    hass.config_entries.async_update_entry(entry, options={CONF_NOTIFY_SERVICES: [PARENT_A]})
    await hass.async_block_till_done()
    async_fire_mqtt_message(hass, "frigate/available", "online")
    await _cry(hass, freezer, False)
    assert _messages(pushes[PARENT_B])[count:] == ["clear_notification"]


async def test_a_test_alert_that_ends_with_the_restart_leaves_no_notification(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry()
    await _start(hass, entry, freezer)
    await _call(hass, "test_alert", {"level": "critical"})
    await _sound(hass, freezer, 2)
    assert "test" in notices(hass)["test"].lower()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await _sound(hass, freezer, 2)
    for phone in pushes.values():
        assert _messages(phone)[-1] == "clear_notification"
    assert "test" not in notices(hass)


async def test_a_test_alert_is_cleared_on_the_last_phone_after_it_was_removed(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_LOCAL_ALARM: [SIREN]})
    await _start(hass, entry, freezer)
    await _call(hass, "test_alert", {"level": "critical"})
    await _sound(hass, freezer, 2)
    hass.config_entries.async_update_entry(entry, options={CONF_LOCAL_ALARM: [SIREN]})
    await hass.async_block_till_done()
    await _sound(hass, freezer, 2)
    assert _messages(pushes[PARENT_A])[-1] == "clear_notification"
    assert "test" not in notices(hass)


async def test_an_incident_that_begins_during_the_cleanup_keeps_its_notification(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry()
    await _start(hass, entry, freezer)
    notifier = entry.runtime_data.coordinator.notifier
    active = entry.runtime_data.coordinator.monitor.alerts.active
    first, later = [kind for kind in AlertKind if kind is not AlertKind.TEST and kind not in active][:2]
    notifier.restore_outputs({"reached": {first.value: [PARENT_A], later.value: [PARENT_A]}})
    waiting, answer = asyncio.Event(), asyncio.Event()

    async def slow(call: ServiceCall) -> None:
        pushes[PARENT_A].append(call)
        waiting.set()
        await answer.wait()

    hass.services.async_register("notify", PARENT_A, slow)
    count = len(pushes[PARENT_A])
    cleanup = hass.async_create_task(notifier.async_clear_leftovers())
    await waiting.wait()
    active[later] = Alert(later, AlertLevel.CRITICAL, {}, 0.0, 0.0, notified=True)
    answer.set()
    await cleanup
    assert [call.data["data"]["tag"] for call in pushes[PARENT_A][count:]] == [
        notification_tag(entry.entry_id, first)
    ]
    assert notifier.reached() == {later.value: [PARENT_A]}


async def test_malformed_record_of_reached_phones_is_ignored(
    hass: HomeAssistant, hass_storage: dict[str, Any]
) -> None:
    entry = make_entry()
    _stored(hass_storage, entry, reached={"test": 3, "crying": [PARENT_B]}, relay_player=5)
    await setup(hass, entry)
    coordinator = entry.runtime_data.coordinator
    assert coordinator.notifier.reached() == {"crying": [PARENT_B]}
    assert coordinator.relay.player is None


async def test_only_a_warning_offers_to_be_held_back(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry()
    await _start(hass, entry, freezer)

    def actions() -> list[str]:
        return [action["title"] for action in pushes[PARENT_A][-1].data["data"]["actions"]]

    await _call(hass, "test_alert", {"level": "warning"})
    await _sound(hass, freezer, 2)
    assert actions() == ["Seen", "Quiet for 5 min", "Live"]
    old = pushes[PARENT_A][-1].data["data"]["actions"][1]["action"]
    await _call(hass, "test_alert", {"level": "critical"})
    await _sound(hass, freezer, 2)
    assert actions() == ["Seen", "Live"]
    hass.bus.async_fire("mobile_app_notification_action", {"action": old})
    await hass.async_block_till_done()
    assert entry.runtime_data.coordinator.monitor.alerts.level is AlertLevel.CRITICAL
    assert entry.runtime_data.coordinator.monitor.alerts.needs_attention()


@pytest.mark.parametrize("why", ["missing", "failing"])
async def test_a_phone_that_could_not_be_cleared_is_told_later(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes,
    hass_storage: dict[str, Any], why: str,
) -> None:
    """One phone is back after the restart, the other needs longer."""
    entry = make_entry(options={CONF_NOTIFY_SERVICES: [PARENT_A, PARENT_B]})
    _stored(hass_storage, entry, reached={"test": [PARENT_A, PARENT_B]})
    refused: list[ServiceCall] = []

    async def refuse(call: ServiceCall) -> None:
        refused.append(call)
        raise HomeAssistantError("not yet")

    hass.services.async_remove("notify", PARENT_B)
    if why == "failing":
        hass.services.async_register("notify", PARENT_B, refuse)
    await _start(hass, entry, freezer)
    notifier = entry.runtime_data.coordinator.notifier
    await _sound(hass, freezer, 4)
    assert _messages(pushes[PARENT_A]) == ["clear_notification"]
    assert notifier.reached() == {"test": [PARENT_B]}
    await _sound(hass, freezer, 100)
    # Again after 30 and then 60 seconds, not with every tick.
    assert len(refused) == (3 if why == "failing" else 0)
    # Not lost with another restart either.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.coordinator.notifier.reached() == {"test": [PARENT_B]}
    back = async_mock_service(hass, "notify", PARENT_B)
    await _sound(hass, freezer, 130)
    assert _messages(back) == ["clear_notification"]
    assert entry.runtime_data.coordinator.notifier.reached() == {}


async def test_a_phone_is_not_cleared_while_the_same_alert_is_back(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(options={CONF_NOTIFY_SERVICES: [PARENT_A, PARENT_B]})
    await _start(hass, entry, freezer)
    await _cry(hass, freezer)
    hass.services.async_remove("notify", PARENT_B)
    await _cry(hass, freezer, False)
    notifier = entry.runtime_data.coordinator.notifier
    assert notifier.reached()["crying"] == [PARENT_B]
    back = async_mock_service(hass, "notify", PARENT_B)
    entry.runtime_data.coordinator.monitor.alerts.active[AlertKind.CRYING] = Alert(
        AlertKind.CRYING, AlertLevel.WARNING, {}, 0.0, 0.0, notified=True
    )
    notifier._clear_at = 0.0
    assert notifier.retry_clears() is None
    del entry.runtime_data.coordinator.monitor.alerts.active[AlertKind.CRYING]
    retry = notifier.retry_clears()
    assert retry is not None
    await retry
    assert _messages(back) == ["clear_notification"]


@pytest.mark.parametrize("answer", ["acknowledge", "snooze"])
@pytest.mark.parametrize("restart", [False, True])
async def test_an_answered_alert_that_goes_on_is_cleared_on_a_phone_that_comes_back(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes,
    answer: str, restart: bool,
) -> None:
    entry = make_entry(options={CONF_NOTIFY_SERVICES: [PARENT_A, PARENT_B]})
    await _start(hass, entry, freezer)
    await _cry(hass, freezer)
    hass.services.async_remove("notify", PARENT_B)
    coordinator = entry.runtime_data.coordinator
    if answer == "acknowledge":
        coordinator.acknowledge()
    else:
        coordinator.snooze(300)
    await _sound(hass, freezer, 10)
    assert AlertKind.CRYING in coordinator.monitor.alerts.active
    assert coordinator.notifier.reached()["crying"] == [PARENT_B]
    back = async_mock_service(hass, "notify", PARENT_B)
    if restart:
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        async_fire_mqtt_message(hass, "frigate/available", "online")
        async_fire_mqtt_message(hass, f"frigate/{CAMERA}/audio/crying", "ON")
    await _sound(hass, freezer, 32)
    assert AlertKind.CRYING in entry.runtime_data.coordinator.monitor.alerts.active
    tag = notification_tag(entry.entry_id, AlertKind.CRYING)
    assert [call.data["message"] for call in back if call.data["data"]["tag"] == tag] == ["clear_notification"]
    assert "crying" not in entry.runtime_data.coordinator.notifier.reached()
