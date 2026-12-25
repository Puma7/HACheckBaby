"""Stopping, removing, failing and restarting: nothing stays on, and nothing comes back later."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from pathlib import Path
import sys
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry, async_capture_events, async_fire_mqtt_message, async_fire_time_changed, async_mock_service,
)
from pytest_homeassistant_custom_component.typing import MqttMockHAClient

from custom_components.checkbaby import notifier, relay as relay_module
from custom_components.checkbaby.const import (
    CONF_AUDIO_URL, CONF_CRY_ENTITY, CONF_DISTANCE_ENTITY, CONF_FRIGATE_CAMERA, CONF_NOTIFY_SERVICES, CONF_VOX_PLAYER, DOMAIN,
)
from custom_components.checkbaby.types import AlertKind, AutoArmMode, ChildState

from .conftest import CAMERA, PARENT_A, SIREN, advance, entity_id, make_entry, setup, state_of, turn_on
from .test_monitoring import BASE, Pushes, _sound, _start
from .test_outputs_end import PLAYER, URL, _stored

KITCHEN = "media_player.kitchen"


# -- the local alarm (#174, #190) ----------------------------------------------


async def test_seen_switches_off_a_siren_that_has_not_reported_yet(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory, pushes: Pushes,
) -> None:
    calls: list[str] = []

    async def slow(call: ServiceCall) -> None:
        calls.append(call.service)

    for service in ("turn_on", "turn_off"):
        hass.services.async_register("homeassistant", service, slow)
    hass.states.async_set(SIREN, "off")
    await _start(hass, config_entry, freezer)
    coordinator = config_entry.runtime_data.coordinator
    coordinator.test_alert()
    await _sound(hass, freezer, 62)
    assert calls[-1] == "turn_on"
    coordinator.acknowledge()
    await _sound(hass, freezer, 6)
    assert calls[-1] == "turn_off"


async def test_deleting_a_child_that_did_not_run_ends_what_it_left_on(
    hass: HomeAssistant, local_alarm: Pushes, hass_storage: dict[str, Any], tmp_path: Path
) -> None:
    hass.config.config_dir = str(tmp_path)
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    _stored(hass_storage, entry, pending_outputs=[SIREN, "nonsense", 3])
    hass.states.async_set(SIREN, "on")
    clip = tmp_path / ".cache" / DOMAIN / entry.entry_id / "clip.mp4"
    clip.parent.mkdir(parents=True)
    clip.write_bytes(b"video")
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert len(local_alarm["off"]) == 1
    assert not clip.exists()


# -- stored data (#175) --------------------------------------------------------


@pytest.mark.parametrize("end", ["reload", "remove"])
async def test_a_stopped_child_never_writes_again(
    hass: HomeAssistant, config_entry: MockConfigEntry, pushes: Pushes, hass_storage: dict[str, Any], end: str
) -> None:
    await setup(hass, config_entry)
    old = config_entry.runtime_data.coordinator
    key = f"{DOMAIN}.{config_entry.entry_id}"
    if end == "reload":
        assert await hass.config_entries.async_reload(config_entry.entry_id)
        await turn_on(hass, config_entry, "privacy_mode")
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=30))
        await hass.async_block_till_done()
    else:
        await hass.config_entries.async_remove(config_entry.entry_id)
    # A notification that was cut short finishes only now.
    old.notifier._cleared(AlertKind.CRYING, [])
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=60))
    await hass.async_block_till_done()
    if end == "reload":
        assert hass_storage[key]["data"]["settings"]["privacy"] is True
    else:
        assert key not in hass_storage


# -- the audio relay (#176, #189) ----------------------------------------------


@pytest.mark.parametrize("state", [None, "unavailable"])
async def test_a_speaker_that_is_not_there_neither_starts_nor_stops(hass: HomeAssistant, state: str | None) -> None:
    play = async_mock_service(hass, "media_player", "play_media")
    stop = async_mock_service(hass, "media_player", "media_stop")
    if state is not None:
        hass.states.async_set(PLAYER, state)
    relay = relay_module.AudioRelay(hass, lambda: None)
    assert await relay.async_start(PLAYER, URL) is False
    assert relay.player is None
    relay.restore({"relay_player": PLAYER})
    relay.request_stop()
    assert relay.due() is None
    await relay.async_release()
    # It may go on playing the room as soon as it is back, so it is not forgotten.
    assert relay.player == PLAYER and not play and not stop


@pytest.mark.usefixtures("speakers")
async def test_no_speaker_starts_once_the_child_stops(hass: HomeAssistant) -> None:
    play = async_mock_service(hass, "media_player", "play_media")
    stopping, stopped = asyncio.Event(), asyncio.Event()

    async def slow_stop(call: ServiceCall) -> None:
        stopping.set()
        await stopped.wait()

    hass.services.async_register("media_player", "media_stop", slow_stop)
    relay = relay_module.AudioRelay(hass, lambda: None)
    relay.restore({"relay_player": PLAYER})
    start = hass.async_create_task(relay.async_start(KITCHEN, URL))
    await stopping.wait()
    release = hass.async_create_task(relay.async_release())
    await asyncio.sleep(0)
    stopped.set()
    await asyncio.gather(start, release)
    assert not play and relay.player is None


async def test_failing_starts_do_not_keep_a_lost_speaker_forever(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    async_mock_service(hass, "media_player", "media_stop")
    relay = relay_module.AudioRelay(hass, lambda: None)
    relay.restore({"relay_player": PLAYER})
    for _ in range(25):
        relay.request_stop()
        assert relay.due() is None
        freezer.tick(30)
    assert relay.player is None


async def test_a_relay_without_a_speaker_is_shown_as_off(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        place={CONF_FRIGATE_CAMERA: CAMERA, CONF_AUDIO_URL: URL}, options={CONF_NOTIFY_SERVICES: [PARENT_A]}
    )
    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "audio_relay_enabled")
    await _sound(hass, freezer, 40, level=-15.0)
    assert state_of(hass, entry, "binary_sensor", "audio_relay") == "off"


@pytest.mark.usefixtures("speakers")
async def test_after_another_speaker_was_chosen_the_old_one_is_silent_first(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes, hass_storage: dict[str, Any]
) -> None:
    play = async_mock_service(hass, "media_player", "play_media")
    stop = async_mock_service(hass, "media_player", "media_stop")
    # The child cries before and after the change, so the relay would simply go on.
    hass.states.async_set("binary_sensor.cry", "on")
    entry = make_entry(
        place={CONF_CRY_ENTITY: "binary_sensor.cry", CONF_AUDIO_URL: URL},
        options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_VOX_PLAYER: KITCHEN},
    )
    _stored(hass_storage, entry, relay_player=PLAYER, settings={"vox_enabled": True, "armed": True})
    await setup(hass, entry)
    await advance(hass, freezer, 20)
    assert [call.data["entity_id"] for call in stop] == [PLAYER]
    assert [call.data["entity_id"] for call in play] == [KITCHEN]


# -- setting up (#211, #214) ---------------------------------------------------


async def test_a_setup_that_fails_leaves_nothing_running(
    hass: HomeAssistant, config_entry: MockConfigEntry, freezer: FrozenDateTimeFactory, pushes: Pushes,
    hass_storage: dict[str, Any],
) -> None:
    _stored(hass_storage, config_entry, settings={"armed": True})
    config_entry.add_to_hass(hass)
    with patch("custom_components.checkbaby.async_show_panel", side_effect=RuntimeError):
        assert not await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    # What was stored may be all there is.
    assert hass_storage[f"{DOMAIN}.{config_entry.entry_id}"]["data"] == {"settings": {"armed": True}}
    with patch("custom_components.checkbaby.monitor.Monitor.tick") as tick:
        await advance(hass, freezer, 6)
    assert not tick.called


async def test_a_subscription_the_broker_refuses_is_tried_again(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory, pushes: Pushes,
) -> None:
    with patch("homeassistant.components.mqtt.async_subscribe", side_effect=HomeAssistantError("not now")):
        await setup(hass, config_entry)
        await advance(hass, freezer, 2)
    assert config_entry.state is ConfigEntryState.LOADED
    await advance(hass, freezer, 2)
    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")
    assert config_entry.runtime_data.coordinator.monitor.signals.crying.active


async def test_a_slow_subscription_is_not_started_twice_and_ends_with_the_child(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory, pushes: Pushes,
) -> None:
    await setup(hass, config_entry)
    coordinator = config_entry.runtime_data.coordinator
    answer = asyncio.Event()
    started: list[str] = []
    ended: list[str] = []

    async def slow(*args: Any) -> Any:
        started.append(args[1])
        await answer.wait()
        return lambda: ended.append(args[1])

    with patch("homeassistant.components.mqtt.async_subscribe", slow):
        coordinator._mqtt_subscribed = False
        coordinator.async_refresh_now()
        await asyncio.sleep(0)
        coordinator.async_refresh_now()
        await asyncio.sleep(0)
        assert len(started) == 1
        await coordinator.async_stop()
        answer.set()
        await hass.async_block_till_done(wait_background_tasks=True)
    assert ended == started


async def test_an_older_refused_subscription_does_not_disturb_the_newer(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory, pushes: Pushes,
) -> None:
    await setup(hass, config_entry)
    coordinator = config_entry.runtime_data.coordinator

    async def refuse(*_: Any) -> Any:
        coordinator._subscribe_generation += 1
        coordinator._mqtt_subscribing = True
        raise HomeAssistantError("not now")

    with patch("homeassistant.components.mqtt.async_subscribe", refuse):
        await coordinator._async_subscribe_sources()
    assert coordinator._mqtt_subscribing


async def test_without_a_picture_nothing_needs_the_camera_component(hass: HomeAssistant) -> None:
    """It loads an image library that a Home Assistant without cameras may not have (#214)."""
    script = (
        "import sys; sys.modules['homeassistant.components.camera'] = None; import custom_components.checkbaby"
    )
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-c", script, cwd=Path(__file__).resolve().parents[1], stderr=asyncio.subprocess.PIPE
    )
    _, errors = await process.communicate()
    assert process.returncode == 0, errors.decode()


# -- the sleep place (#211, #222) ----------------------------------------------


async def test_choosing_the_active_place_again_changes_nothing(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory, pushes: Pushes,
) -> None:
    await _start(hass, config_entry, freezer)
    await _sound(hass, freezer, 200)
    coordinator = config_entry.runtime_data.coordinator
    monitor = coordinator.monitor
    assert monitor.state is ChildState.ASLEEP
    signals, session = monitor.signals, monitor.sleep_log.current
    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")
    await _sound(hass, freezer, 60)
    assert monitor.alerts.needs_attention()
    target = {"entity_id": entity_id(hass, config_entry, "select", "active_place"), "option": "Crib"}
    await hass.services.async_call("select", "select_option", target, blocking=True)
    assert monitor.signals is signals and signals.crying.active and session is not None
    assert monitor.alerts.needs_attention() and not monitor.watchdog.in_grace(coordinator._now())


async def test_the_bed_automatic_rests_at_a_place_without_a_bed_sensor(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(places=[
        ("Crib", {CONF_DISTANCE_ENTITY: "sensor.distance"}), ("Pram", {CONF_FRIGATE_CAMERA: CAMERA}),
    ])
    await setup(hass, entry)
    coordinator = entry.runtime_data.coordinator
    await coordinator.async_set_setting("auto_arm", AutoArmMode.IN_BED)
    pram = next(key for key, place in coordinator.places.items() if place.frigate_camera)
    await coordinator.async_set_setting("active_place", pram)
    await _sound(hass, freezer, 700)
    assert coordinator.settings.armed is False


async def test_a_function_test_that_runs_out_is_shown_at_once(
    hass: HomeAssistant, config_entry: MockConfigEntry, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    await setup(hass, config_entry)
    coordinator = config_entry.runtime_data.coordinator
    await advance(hass, freezer, 4)
    told: list[None] = []
    coordinator.async_add_listener(lambda: told.append(None))
    with patch.object(coordinator.monitor, "take_function_test_result", return_value={"passed": False, "steps": {}}):
        coordinator.async_refresh_now()
    assert told


# -- shown times (#224) --------------------------------------------------------


async def test_reading_two_clocks_does_not_change_a_time(
    hass: HomeAssistant, config_entry: MockConfigEntry, pushes: Pushes
) -> None:
    """Without a frozen clock, as in real life."""
    await setup(hass, config_entry)
    coordinator = config_entry.runtime_data.coordinator
    changes = async_capture_events(hass, "state_changed")
    for step in range(30):
        coordinator.monitor.signals.level_db = -50.0 + step
        coordinator.async_refresh_now()
    await hass.async_block_till_done()
    state = entity_id(hass, config_entry, "sensor", "state")
    assert not [event for event in changes if event.data["entity_id"] == state]
    assert len({coordinator.to_wall(1_000.0) for _ in range(1_000)}) == 1


async def test_restored_channels_take_only_entities(hass: HomeAssistant) -> None:
    notifier.restore_channels(hass, "siren.hall")
    notifier.restore_channels(hass, ["siren.hall", "no entity"])
    assert list(hass.data[f"{DOMAIN}_outputs"].channels) == ["siren.hall"]
