"""End to end: sources in, notifications out, through Home Assistant."""

from __future__ import annotations

import time

import json
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import CoreState, HomeAssistant, ServiceCall
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_mqtt_message,
    async_mock_service,
)
from pytest_homeassistant_custom_component.typing import MqttMockHAClient

from custom_components.checkbaby.coordinator import CheckBabyCoordinator
from custom_components.checkbaby.const import (
    CONF_AUDIO_URL,
    CONF_BED_DISTANCE_MAX,
    CONF_BED_DISTANCE_MIN,
    CONF_BED_ZONE,
    CONF_BREATH_RATE_ENTITY,
    CONF_CAMERA_ENTITY,
    CONF_CRY_ENTITY,
    CONF_DISTANCE_ENTITY,
    CONF_DOOR_ENTITY,
    CONF_EMPTY_STATES,
    CONF_ENGINE_ID,
    CONF_FRIGATE_CAMERA,
    CONF_HEART_RATE_ENTITY,
    CONF_HEARTBEAT_BUTTONS,
    CONF_HUMIDITY_ENTITY,
    CONF_CAREGIVER_STATES,
    CONF_IN_BED_STATES,
    CONF_INTERNET_ENTITY,
    CONF_LEVEL_ENTITY,
    CONF_LOCAL_ALARM,
    CONF_MOTION_ENTITY,
    CONF_NOTIFY_SERVICES,
    CONF_PERSON_IS_CAREGIVER,
    CONF_PRESENCE_ENTITY,
    CONF_SMOKE_ENTITIES,
    CONF_TEMPERATURE_ENTITY,
    CONF_VITAL_STATUS_ENTITY,
    CONF_VOX_PLAYER,
    DOMAIN,
)

from custom_components.checkbaby.types import AlertKind

from .conftest import (
    CAMERA,
    PARENT_A,
    PARENT_B,
    SIREN,
    advance,
    entity_id,
    make_entry,
    notices,
    setup,
    state_of,
    turn_on,
)

BASE = f"frigate/{CAMERA}"
Pushes = dict[str, list[ServiceCall]]


def _engine_frame(status: str, rate: float | None = None) -> str:
    """One current, live video-engine observation."""
    return json.dumps({
        "ts": dt_util.utcnow().timestamp(), "status": status, "rate": rate,
        "confidence": 0.8, "motion": 0.4, "synthetic": False,
    })


async def _radar_reports(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, entity: str, value: str, seconds: int,
    *, audio: bool = True,
) -> None:
    """Simulate repeated actual reports, including unchanging values."""
    for _ in range(0, seconds, 2):
        hass.states.async_set(entity, value, force_update=True)
        if audio:
            await _sound(hass, freezer, 2)
        else:
            await advance(hass, freezer, 2)


async def _start(
    hass: HomeAssistant, entry: MockConfigEntry, freezer: FrozenDateTimeFactory, *, armed: bool = True
) -> None:
    """Set up with Frigate online and sound coming in."""
    await setup(hass, entry)
    async_fire_mqtt_message(hass, "frigate/available", "online")
    await _sound(hass, freezer, 2)
    if armed:
        await turn_on(hass, entry, "monitoring")


async def _sound(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float, level: float = -50.0) -> None:
    """Let time pass while the camera keeps reporting a slightly varying level."""
    elapsed = 0.0
    while elapsed < seconds:
        async_fire_mqtt_message(hass, f"{BASE}/audio/dBFS", str(level + (0.3 if int(elapsed) % 4 else -0.3)))
        await advance(hass, freezer, 2)
        elapsed += 2


def _real(calls: list[ServiceCall]) -> list[dict[str, Any]]:
    """Pushes that show on the phone, without the clear messages."""
    return [dict(call.data) for call in calls if call.data.get("message") != "clear_notification"]


async def test_crying_from_warning_to_acknowledgement(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
    local_alarm: Pushes,
) -> None:
    await _start(hass, config_entry, freezer)
    assert state_of(hass, config_entry, "sensor", "state") == "asleep"

    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")
    await _sound(hass, freezer, 16)

    assert state_of(hass, config_entry, "sensor", "state") == "crying"
    assert state_of(hass, config_entry, "binary_sensor", "crying") == "on"
    assert state_of(hass, config_entry, "sensor", "alert_level") == "warning"
    assert state_of(hass, config_entry, "sensor", "alert_reason") == "crying"
    assert state_of(hass, config_entry, "binary_sensor", "alert_active") == "on"
    first = _real(pushes[PARENT_A])
    assert len(first) == 1
    assert first[0]["data"]["push"] == {"interruption-level": "time-sensitive"}
    assert first[0]["data"]["image"] == "/api/camera_proxy/camera.nursery"
    assert len(_real(pushes[PARENT_B])) == 1  # everyone is on duty by default
    event = hass.states.get(entity_id(hass, config_entry, "event", "alert"))
    assert event is not None
    assert (event.attributes["event_type"], event.attributes["level"]) == ("crying", "warning")
    # The alert also shows in Home Assistant itself, for whoever has no phone at hand.
    assert notices(hass) == {"crying": "Testkind is crying (16 s)."}

    # Nobody reacts: the local alarm joins after a minute, critical after three.
    await _sound(hass, freezer, 60)
    assert [call.data["entity_id"] for call in local_alarm["on"]] == [[SIREN]]
    await _sound(hass, freezer, 122)
    assert state_of(hass, config_entry, "sensor", "alert_level") == "critical"
    critical = _real(pushes[PARENT_B])[-1]
    assert critical["title"].startswith("ALARM")
    assert critical["data"]["push"]["sound"]["critical"] == 1
    assert critical["data"]["channel"] == "alarm_stream"

    # A parent taps "Seen" on the notification.
    before = len(_real(pushes[PARENT_A]))
    hass.bus.async_fire("mobile_app_notification_action", {"action": critical["data"]["actions"][0]["action"]})
    await hass.async_block_till_done()
    await _sound(hass, freezer, 90)

    assert len(_real(pushes[PARENT_A])) == before  # no more repeats
    assert pushes[PARENT_A][-1].data["message"] == "clear_notification"
    assert notices(hass) == {}
    assert [call.data["entity_id"] for call in local_alarm["off"]] == [[SIREN]]
    assert state_of(hass, config_entry, "binary_sensor", "alert_active") == "off"
    assert state_of(hass, config_entry, "sensor", "alert_level") == "critical"  # still crying

    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "OFF")
    await _sound(hass, freezer, 62)
    assert state_of(hass, config_entry, "sensor", "alert_level") == "none"
    assert state_of(hass, config_entry, "sensor", "state") == "awake"
    assert state_of(hass, config_entry, "sensor", "crying_today") != "0"


async def test_warning_goes_to_who_is_on_duty_and_snooze_action_holds_it_back(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
    local_alarm: Pushes,
) -> None:
    await _start(hass, config_entry, freezer)
    select = entity_id(hass, config_entry, "select", "on_duty")
    await hass.services.async_call("select", "select_option", {"entity_id": select, "option": PARENT_B}, blocking=True)

    async_fire_mqtt_message(hass, f"{BASE}/audio/scream", "ON")
    await _sound(hass, freezer, 16)
    assert _real(pushes[PARENT_A]) == []
    assert len(_real(pushes[PARENT_B])) == 1

    hass.bus.async_fire("mobile_app_notification_action", {"action": _real(pushes[PARENT_B])[-1]["data"]["actions"][1]["action"]})
    hass.bus.async_fire("mobile_app_notification_action", {"action": "SOMETHING_ELSE"})
    await hass.async_block_till_done()
    await _sound(hass, freezer, 100)
    assert len(_real(pushes[PARENT_B])) == 1
    assert local_alarm["on"] == []


async def test_frigate_going_offline_is_reported_and_state_is_unknown(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
) -> None:
    await _start(hass, config_entry, freezer)

    async_fire_mqtt_message(hass, "frigate/available", "offline")
    await _sound(hass, freezer, 4)

    assert state_of(hass, config_entry, "sensor", "state") == "unknown"
    assert state_of(hass, config_entry, "binary_sensor", "monitoring_problem") == "on"
    problems = hass.states.get(entity_id(hass, config_entry, "sensor", "monitoring_problems"))
    assert problems is not None
    assert (problems.state, problems.attributes["problems"]) == ("1", ["frigate"])
    assert "Frigate offline" in _real(pushes[PARENT_A])[0]["message"]

    async_fire_mqtt_message(hass, "frigate/available", "online")
    await _sound(hass, freezer, 4)
    assert state_of(hass, config_entry, "binary_sensor", "monitoring_problem") == "off"
    assert state_of(hass, config_entry, "sensor", "state") != "unknown"


async def test_silent_camera_is_reported_after_a_minute(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
) -> None:
    await _start(hass, config_entry, freezer)
    await _sound(hass, freezer, 130)
    assert _real(pushes[PARENT_A]) == []

    await advance(hass, freezer, 64)  # no more sound levels

    assert "audio_level" in config_entry.runtime_data.coordinator.monitor.problems
    assert len(_real(pushes[PARENT_A])) == 1


async def test_bad_payloads_are_ignored(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, config_entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    entry = make_entry(
        place={CONF_FRIGATE_CAMERA: CAMERA, CONF_ENGINE_ID: "crib", CONF_BED_ZONE: "bed", CONF_PERSON_IS_CAREGIVER: True}
    )
    await _start(hass, entry, freezer)
    for topic, payload in (
        (f"{BASE}/audio/dBFS", "loud"),
        (f"{BASE}/person", "many"),
        ("frigate/bed/cat", ""),
        ("checkbaby/engine/crib/state", "not json"),
        ("checkbaby/engine/crib/state", json.dumps({"rate": 30})),
        ("checkbaby/engine/crib/state", json.dumps({"status": "periodic", "rate": "fast"})),
    ):
        async_fire_mqtt_message(hass, topic, payload)
    await _sound(hass, freezer, 4)
    assert state_of(hass, entry, "sensor", "state") == "asleep"
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "unknown"


async def test_motion_person_pet_and_door(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: CAMERA,
            CONF_BED_ZONE: "bed",
            CONF_PERSON_IS_CAREGIVER: True,
            CONF_DOOR_ENTITY: "binary_sensor.door",
        }
    )
    hass.states.async_set("binary_sensor.door", "off")
    await _start(hass, entry, freezer)

    async_fire_mqtt_message(hass, f"{BASE}/motion", "ON")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "binary_sensor", "motion") == "on"
    assert state_of(hass, entry, "sensor", "last_motion") not in ("unknown", "unavailable")
    async_fire_mqtt_message(hass, f"{BASE}/motion", "OFF")

    async_fire_mqtt_message(hass, "frigate/bed/cat", "1")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "sensor", "alert_reason") == "pet_in_bed"
    async_fire_mqtt_message(hass, "frigate/bed/dog", "0")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "sensor", "alert_reason") == "pet_in_bed"  # the cat is still there
    async_fire_mqtt_message(hass, "frigate/bed/cat", "0")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "sensor", "alert_reason") == "none"

    async_fire_mqtt_message(hass, f"{BASE}/person", "1")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "binary_sensor", "attended") == "on"
    async_fire_mqtt_message(hass, f"{BASE}/person", "0")
    await _sound(hass, freezer, 24)
    assert state_of(hass, entry, "binary_sensor", "attended") == "off"

    hass.states.async_set("binary_sensor.door", "unavailable")
    await hass.async_block_till_done()
    assert state_of(hass, entry, "sensor", "state") != "attended"  # an unavailable contact says nothing

    hass.states.async_set("binary_sensor.door", "on")
    await hass.async_block_till_done()  # the state change itself triggers the monitor
    assert state_of(hass, entry, "sensor", "state") == "attended"
    assert state_of(hass, entry, "binary_sensor", "quiet_time") == "off"


async def test_radar_and_engine_feed_the_breathing_hint(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
) -> None:
    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: CAMERA,
            CONF_ENGINE_ID: "crib",
            CONF_BREATH_RATE_ENTITY: "sensor.radar_breath",
            CONF_HEART_RATE_ENTITY: "sensor.radar_heart",
            CONF_PRESENCE_ENTITY: "binary_sensor.in_bed",
            CONF_TEMPERATURE_ENTITY: "sensor.room_temperature",
            CONF_HUMIDITY_ENTITY: "sensor.room_humidity",
        }
    )
    hass.states.async_set("sensor.radar_breath", "42")
    hass.states.async_set("sensor.radar_heart", "128")
    hass.states.async_set("binary_sensor.in_bed", "on")
    hass.states.async_set("sensor.room_temperature", "19.5")
    hass.states.async_set("sensor.room_humidity", "nan")
    await _start(hass, entry, freezer)
    async_fire_mqtt_message(hass, "checkbaby/engine/crib/availability", "online")

    async def engine(status: str, seconds: int) -> None:
        for _ in range(seconds // 2):
            hass.states.async_set("sensor.radar_breath", "42" if status == "periodic" else "0" if status == "no_motion" else "unavailable", force_update=True)
            hass.states.async_set("sensor.radar_heart", "128", force_update=True)
            payload = _engine_frame(status, 40.0 if status == "periodic" else None)
            async_fire_mqtt_message(hass, "checkbaby/engine/crib/state", payload)
            await _sound(hass, freezer, 2)

    await engine("periodic", 20)
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "on"
    assert state_of(hass, entry, "sensor", "breathing_rate") in ("40.0", "42.0")
    assert state_of(hass, entry, "sensor", "heart_rate") == "128.0"
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "on"
    assert state_of(hass, entry, "sensor", "sleeping_bag") == "tog_2_5"

    # Both sources fall silent. The alert is off, so it is only recorded.
    hass.states.async_set("sensor.radar_breath", "0")
    await engine("no_motion", 30)
    monitor = entry.runtime_data.coordinator.monitor
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "off"
    assert any(alert.shadow for alert in monitor.alerts.active.values())
    assert _real(pushes[PARENT_A]) == []
    # Only the hint about the humidity sensor, which has no usable value.
    assert monitor.problems == ["humidity_sensor"]
    assert state_of(hass, entry, "sensor", "alert_level") == "info"

    await turn_on(hass, entry, "breathing_alert")
    await engine("no_motion", 4)
    assert state_of(hass, entry, "sensor", "alert_reason") == "no_breathing"
    assert _real(pushes[PARENT_B])[-1]["data"]["push"]["sound"]["critical"] == 1

    # Loss of both sources must not clear an unresolved critical incident.
    hass.states.async_set("sensor.radar_breath", "unavailable")
    await engine("unusable", 6)
    assert state_of(hass, entry, "sensor", "alert_reason") == "no_breathing"
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "unknown"
    async_fire_mqtt_message(hass, "checkbaby/engine/crib/availability", "offline")
    await _sound(hass, freezer, 2)
    assert set(monitor.problems) == {"engine", "vital_sensor", "humidity_sensor"}


async def test_smoke_is_passed_through_even_when_monitoring_is_off(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
    local_alarm: Pushes,
) -> None:
    entry = make_entry(
        options={
            CONF_NOTIFY_SERVICES: [PARENT_A],
            CONF_LOCAL_ALARM: [SIREN],
            CONF_SMOKE_ENTITIES: ["binary_sensor.smoke"],
            CONF_INTERNET_ENTITY: "binary_sensor.internet",
        }
    )
    hass.states.async_set("binary_sensor.smoke", "off")
    hass.states.async_set("binary_sensor.internet", "off")
    await _start(hass, entry, freezer, armed=False)

    hass.states.async_set("binary_sensor.smoke", "on")
    await hass.async_block_till_done()
    await _sound(hass, freezer, 2)

    assert _real(pushes[PARENT_A])[0]["title"].startswith("ALARM")
    # The internet is down, so the local alarm does not wait a minute.
    assert len(local_alarm["on"]) == 1


@pytest.mark.usefixtures("speakers")
async def test_audio_relay_heartbeat_and_stop_message(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        place={CONF_FRIGATE_CAMERA: CAMERA, CONF_AUDIO_URL: "http://go2rtc.local/stream.mp3"},
        options={
            CONF_NOTIFY_SERVICES: [PARENT_A],
            CONF_VOX_PLAYER: "media_player.bedroom",
            CONF_HEARTBEAT_BUTTONS: ["button.deadman"],
        },
    )
    play = async_mock_service(hass, "media_player", "play_media")
    stop = async_mock_service(hass, "media_player", "media_stop")
    await _start(hass, entry, freezer)
    # Registered after setup: the integration's own buttons bring the real service.
    presses = async_mock_service(hass, "button", "press")
    await turn_on(hass, entry, "audio_relay_enabled")

    await _sound(hass, freezer, 32)
    assert presses and presses[-1].data["entity_id"] == ["button.deadman"]
    assert play == []

    await _sound(hass, freezer, 6, level=-15.0)
    assert [call.data["media_content_id"] for call in play] == ["http://go2rtc.local/stream.mp3"]
    assert state_of(hass, entry, "binary_sensor", "audio_relay") == "on"
    await _sound(hass, freezer, 64)
    assert len(stop) == 1

    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    assert "stopping" in _real(pushes[PARENT_A])[-1]["message"]


async def test_heartbeat_continues_when_only_the_picture_is_lost(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_HEARTBEAT_BUTTONS: ["button.deadman"]})
    await _start(hass, entry, freezer)
    presses = async_mock_service(hass, "button", "press")
    hass.states.async_set("camera.nursery", "unavailable")
    await _sound(hass, freezer, 70)
    assert entry.runtime_data.coordinator.monitor.problems == ["camera"]
    assert len(presses) >= 2


async def test_no_heartbeat_while_there_is_a_problem(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_HEARTBEAT_BUTTONS: ["button.deadman"]})
    await _start(hass, entry, freezer)
    presses = async_mock_service(hass, "button", "press")
    async_fire_mqtt_message(hass, "frigate/available", "offline")
    await _sound(hass, freezer, 70)
    assert presses == []


async def test_place_without_frigate_uses_entities(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        place={
            CONF_CRY_ENTITY: "binary_sensor.cam_cry",
            CONF_MOTION_ENTITY: "binary_sensor.cam_motion",
            CONF_LEVEL_ENTITY: "sensor.cam_level",
            CONF_CAMERA_ENTITY: "camera.nursery",
        }
    )
    hass.states.async_set("binary_sensor.cam_cry", "off")
    hass.states.async_set("binary_sensor.cam_motion", "on")
    hass.states.async_set("sensor.cam_level", "-48")
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    await advance(hass, freezer, 4)
    assert state_of(hass, entry, "binary_sensor", "motion") == "on"
    assert state_of(hass, entry, "sensor", "noise_level") == "-48.0"
    assert state_of(hass, entry, "binary_sensor", "monitoring_problem") == "off"

    hass.states.async_set("binary_sensor.cam_cry", "on")
    await hass.async_block_till_done()
    await advance(hass, freezer, 16)
    assert len(_real(pushes[PARENT_A])) == 1

    hass.states.async_set("sensor.cam_level", "unavailable")
    hass.states.async_set("camera.nursery", "unavailable")
    await advance(hass, freezer, 4)
    assert set(entry.runtime_data.coordinator.monitor.problems) == {"audio_level", "camera"}


async def test_switching_the_sleep_place_resubscribes(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        places=[("Crib", {CONF_FRIGATE_CAMERA: CAMERA}), ("Pram", {CONF_FRIGATE_CAMERA: "living_room"})]
    )
    await _start(hass, entry, freezer)
    select = entity_id(hass, entry, "select", "active_place")
    state = hass.states.get(select)
    assert state is not None
    assert (state.state, state.attributes["options"]) == ("Crib", ["Crib", "Pram"])

    await hass.services.async_call("select", "select_option", {"entity_id": select, "option": "Pram"}, blocking=True)
    await hass.async_block_till_done()
    async_fire_mqtt_message(hass, "frigate/available", "online")
    async_fire_mqtt_message(hass, "frigate/living_room/audio/dBFS", "-40")
    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")  # the old place no longer counts
    async_fire_mqtt_message(hass, "frigate/living_room/motion", "ON")
    await advance(hass, freezer, 2)

    assert state_of(hass, entry, "select", "active_place") == "Pram"
    assert state_of(hass, entry, "binary_sensor", "crying") == "off"
    assert state_of(hass, entry, "binary_sensor", "motion") == "on"


async def test_settings_alerts_and_sleep_survive_a_reload(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
) -> None:
    await _start(hass, config_entry, freezer)
    number = entity_id(hass, config_entry, "number", "cry_warning_s")
    await hass.services.async_call("number", "set_value", {"entity_id": number, "value": 30}, blocking=True)
    await _sound(hass, freezer, 20)

    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()

    settings = config_entry.runtime_data.coordinator.settings
    assert (settings.armed, settings.cry_warning_s) == (True, 30.0)
    assert state_of(hass, config_entry, "switch", "monitoring") == "on"
    assert state_of(hass, config_entry, "number", "cry_warning_s") == "30.0"
    assert config_entry.runtime_data.coordinator.monitor.sleep_log.sessions


async def test_downtime_while_armed_is_reported_after_restart(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
    hass_storage: dict[str, Any],
) -> None:
    hass_storage[f"{DOMAIN}.{config_entry.entry_id}"] = {
        "version": 1,
        "minor_version": 1,
        "key": f"{DOMAIN}.{config_entry.entry_id}",
        "data": {"settings": {"armed": True}, "last_alive": dt_util.utcnow().timestamp() - 600},
    }
    await _start(hass, config_entry, freezer, armed=False)
    await _sound(hass, freezer, 2)

    messages = [push["message"] for push in _real(pushes[PARENT_A])]
    assert any("interrupted for 10 min" in message for message in messages)


async def test_state_is_saved_while_running_and_the_local_alarm_is_remembered(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
    local_alarm: Pushes,
    hass_storage: dict[str, Any],
) -> None:
    key = f"{DOMAIN}.{config_entry.entry_id}"
    await _start(hass, config_entry, freezer)
    await _call_test_alert(hass)
    await _sound(hass, freezer, 80)

    # Saved by the running monitor, not only on shutdown.
    stored = hass_storage[key]["data"]
    assert stored["settings"]["armed"] is True
    assert stored["last_alive"] == pytest.approx(dt_util.utcnow().timestamp(), abs=20)
    assert stored["local_alarm_on"] is True
    assert len(local_alarm["on"]) == 1

    # After a restart the alarm that was left on can still be switched off.
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    hass.bus.async_fire("mobile_app_notification_action", {"action": f"CHECKBABY_ACK_{config_entry.entry_id}"})
    await hass.async_block_till_done()
    await _sound(hass, freezer, 2)
    assert len(local_alarm["off"]) == 1


async def _call_test_alert(hass: HomeAssistant) -> None:
    await hass.services.async_call(DOMAIN, "test_alert", {}, blocking=True)


async def test_without_a_sleep_place_the_state_is_unknown_and_reported(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(places=[])
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    await advance(hass, freezer, 4)

    assert state_of(hass, entry, "sensor", "state") == "unknown"
    assert entry.runtime_data.coordinator.monitor.problems == ["sleep_place"]
    assert "no sleep place" in _real(pushes[PARENT_A])[0]["message"]


async def test_unavailable_crying_sensor_is_a_problem(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={CONF_CRY_ENTITY: "binary_sensor.cam_cry"})
    hass.states.async_set("binary_sensor.cam_cry", "off")
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    await advance(hass, freezer, 4)
    assert state_of(hass, entry, "sensor", "state") == "asleep"

    hass.states.async_set("binary_sensor.cam_cry", "unavailable")
    await advance(hass, freezer, 4)
    assert state_of(hass, entry, "sensor", "state") == "unknown"
    assert entry.runtime_data.coordinator.monitor.problems == ["cry_sensor"]


async def test_mqtt_that_comes_up_later_is_subscribed(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
) -> None:
    # MQTT is not loaded yet when CheckBaby starts.
    with patch.object(CheckBabyCoordinator, "_mqtt_available", return_value=False):
        await setup(hass, config_entry)
        coordinator = config_entry.runtime_data.coordinator
        await turn_on(hass, config_entry, "monitoring")
        await advance(hass, freezer, 2)
        async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")
        await advance(hass, freezer, 2)
        assert "mqtt" in coordinator.monitor.problems
        assert state_of(hass, config_entry, "binary_sensor", "crying") == "off"

    await advance(hass, freezer, 4)
    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")
    await advance(hass, freezer, 2)

    assert state_of(hass, config_entry, "binary_sensor", "crying") == "on"
    assert "mqtt" not in coordinator.monitor.problems


async def test_local_alarm_goes_off_when_a_snoozed_alert_ends(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
    local_alarm: Pushes,
) -> None:
    await _start(hass, config_entry, freezer)
    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")
    await _sound(hass, freezer, 80)
    assert len(local_alarm["on"]) == 1

    hass.bus.async_fire("mobile_app_notification_action", {"action": _real(pushes[PARENT_B])[-1]["data"]["actions"][1]["action"]})
    await hass.async_block_till_done()
    await _sound(hass, freezer, 2)
    assert len(local_alarm["off"]) == 1  # quiet means quiet

    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "OFF")
    await _sound(hass, freezer, 70)
    assert state_of(hass, config_entry, "sensor", "alert_level") == "none"
    assert config_entry.runtime_data.coordinator.notifier.local_on is False
    assert len(local_alarm["on"]) == 1


async def test_frigate_camera_wins_over_mapped_entities_and_fahrenheit_is_converted(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: CAMERA,
            CONF_CRY_ENTITY: "binary_sensor.cam_cry",
            CONF_MOTION_ENTITY: "binary_sensor.cam_motion",
            CONF_LEVEL_ENTITY: "sensor.cam_level",
            CONF_TEMPERATURE_ENTITY: "sensor.room_temperature",
        }
    )
    hass.states.async_set("binary_sensor.cam_cry", "off")
    hass.states.async_set("binary_sensor.cam_motion", "off")
    hass.states.async_set("sensor.cam_level", "-10")
    hass.states.async_set("sensor.room_temperature", "68", {"unit_of_measurement": "°F"})
    await _start(hass, entry, freezer)

    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")
    async_fire_mqtt_message(hass, f"{BASE}/motion", "ON")
    await _sound(hass, freezer, 4)

    assert state_of(hass, entry, "binary_sensor", "crying") == "on"  # not overwritten by the entity
    assert state_of(hass, entry, "binary_sensor", "motion") == "on"
    assert float(state_of(hass, entry, "sensor", "noise_level")) < -40
    assert entry.runtime_data.coordinator.monitor.signals.temperature == pytest.approx(20.0)
    assert state_of(hass, entry, "sensor", "sleeping_bag") == "tog_1_0"  # 20 °C: the lighter bag


async def test_constant_level_from_an_entity_is_not_a_dead_microphone(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={CONF_CRY_ENTITY: "binary_sensor.cam_cry", CONF_LEVEL_ENTITY: "sensor.cam_level"})
    hass.states.async_set("binary_sensor.cam_cry", "off")
    hass.states.async_set("sensor.cam_level", "-40")
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    for _ in range(14):
        hass.states.async_set("sensor.cam_level", "-40", force_update=True)
        await advance(hass, freezer, 50, step=10)
    assert entry.runtime_data.coordinator.monitor.problems == []


async def test_radar_that_stops_reporting_is_a_problem_not_continued_breathing(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={CONF_FRIGATE_CAMERA: CAMERA, CONF_BREATH_RATE_ENTITY: "sensor.radar_breath"})
    hass.states.async_set("sensor.radar_breath", "42")
    await _start(hass, entry, freezer)
    await _sound(hass, freezer, 10)
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "on"

    await _sound(hass, freezer, 6)  # a cached value is not a new report

    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "unknown"
    assert entry.runtime_data.coordinator.monitor.problems == ["vital_sensor"]

    hass.states.async_set("sensor.radar_breath", "41")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "on"


async def test_lost_camera_picture_is_shown_but_wakes_nobody(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
) -> None:
    await _start(hass, config_entry, freezer)
    hass.states.async_set("camera.nursery", "unavailable")
    await _sound(hass, freezer, 400)

    assert config_entry.runtime_data.coordinator.monitor.problems == ["camera"]
    assert config_entry.runtime_data.coordinator.monitor.serious_problems() == []
    assert state_of(hass, config_entry, "binary_sensor", "monitoring_problem") == "on"
    assert state_of(hass, config_entry, "sensor", "alert_level") == "info"
    assert state_of(hass, config_entry, "sensor", "state") == "asleep"
    assert _real(pushes[PARENT_A]) == []


async def test_door_closed_at_start_is_not_someone_with_the_child(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={CONF_FRIGATE_CAMERA: CAMERA, CONF_DOOR_ENTITY: "binary_sensor.door"})
    hass.states.async_set("binary_sensor.door", "off")
    await _start(hass, entry, freezer)
    assert state_of(hass, entry, "sensor", "state") == "asleep"


async def test_issues_for_missing_mqtt_targets_and_places(hass: HomeAssistant) -> None:
    entry = make_entry(options={}, places=[])
    await setup(hass, entry)
    registry = ir.async_get(hass)
    assert registry.async_get_issue(DOMAIN, f"no_alert_target_{entry.entry_id}") is not None
    assert registry.async_get_issue(DOMAIN, f"no_sleep_place_{entry.entry_id}") is not None
    assert state_of(hass, entry, "select", "active_place") == "unknown"

    needs_mqtt = make_entry()
    needs_mqtt = MockConfigEntry(
        domain=DOMAIN, title="Zwei", unique_id="zwei", data=dict(needs_mqtt.data),
        options=dict(needs_mqtt.options), subentries_data=[
            {"data": dict(s.data), "subentry_type": s.subentry_type, "title": s.title, "unique_id": None}
            for s in needs_mqtt.subentries.values()
        ],
    )  # fmt: skip
    await setup(hass, needs_mqtt)
    assert registry.async_get_issue(DOMAIN, f"mqtt_missing_{needs_mqtt.entry_id}") is not None
    assert registry.async_get_issue(DOMAIN, f"no_alert_target_{needs_mqtt.entry_id}") is None
    assert "mqtt" in needs_mqtt.runtime_data.coordinator.monitor.watchdog.problems(dt_util.utcnow().timestamp())

    # A due function-test reminder goes with the child, too.
    ir.async_create_issue(
        hass, DOMAIN, f"function_test_due_{entry.entry_id}", is_fixable=False,
        severity=ir.IssueSeverity.WARNING, translation_key="function_test_due",
    )  # fmt: skip
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get_issue(DOMAIN, f"no_alert_target_{entry.entry_id}") is None
    assert registry.async_get_issue(DOMAIN, f"function_test_due_{entry.entry_id}") is None


@pytest.mark.parametrize("missing", [PARENT_A])
async def test_missing_notify_service_is_a_monitoring_problem(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    missing: str,
) -> None:
    reachable = async_mock_service(hass, "notify", PARENT_B)
    await _start(hass, config_entry, freezer)
    await _sound(hass, freezer, 4)
    assert config_entry.runtime_data.coordinator.monitor.problems == ["notify"]
    # The phone that still exists is told about it.
    assert "notification target is missing" in _real(reachable)[0]["message"]


async def test_failing_helpers_do_not_stop_the_alert_chain(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        place={CONF_FRIGATE_CAMERA: CAMERA, CONF_AUDIO_URL: "http://go2rtc.local/stream.mp3"},
        options={
            CONF_NOTIFY_SERVICES: [PARENT_A, PARENT_B],
            CONF_LOCAL_ALARM: [SIREN],
            CONF_HEARTBEAT_BUTTONS: ["button.deadman"],
        },
    )

    async def broken(call: ServiceCall) -> None:
        raise RuntimeError("device offline")

    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "audio_relay_enabled")  # no speaker configured: the relay does nothing
    hass.services.async_register("homeassistant", "turn_on", broken)
    hass.services.async_register("button", "press", broken)
    hass.services.async_register("notify", PARENT_A, broken)
    delivered = async_mock_service(hass, "notify", PARENT_B)

    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")
    await _sound(hass, freezer, 80, level=-15.0)

    assert len(_real(delivered)) == 1
    assert state_of(hass, entry, "sensor", "alert_reason") == "crying"


async def test_unreachable_local_alarm_is_shown_but_wakes_nobody(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
) -> None:
    await _start(hass, config_entry, freezer)
    # A lamp that is switched off at the wall: Home Assistant cannot reach it.
    hass.states.async_set(SIREN, "unavailable")
    await _sound(hass, freezer, 20)

    monitor = config_entry.runtime_data.coordinator.monitor
    assert monitor.problems == ["local_alarm"]
    assert monitor.serious_problems() == []  # the phones still work
    assert state_of(hass, config_entry, "sensor", "state") == "asleep"
    assert _real(pushes[PARENT_A]) == []

    hass.states.async_set(SIREN, "off")
    await _sound(hass, freezer, 4)
    assert monitor.problems == []


async def test_local_alarm_as_the_only_target_must_be_reachable(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory
) -> None:
    entry = make_entry(options={CONF_LOCAL_ALARM: [SIREN, "light.gone"]})
    await _start(hass, entry, freezer)
    monitor = entry.runtime_data.coordinator.monitor
    # One of the two works: alerts can still reach someone.
    assert monitor.serious_problems() == []
    assert monitor.problems == ["local_alarm"]

    hass.states.async_remove(SIREN)
    await _sound(hass, freezer, 4)
    assert monitor.serious_problems() == ["notify"]


async def test_test_alert_says_where_it_went(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    local_alarm: Pushes,
) -> None:
    delivered = async_mock_service(hass, "notify", PARENT_B)  # the other phone is gone
    await _start(hass, config_entry, freezer)
    hass.states.async_set(SIREN, "unavailable")
    coordinator = config_entry.runtime_data.coordinator

    coordinator.test_alert()
    # Each destination has an independent task. Let the delivery report join them.
    await hass.async_block_till_done(wait_background_tasks=True)

    assert [push["message"] for push in _real(delivered)][-1] == "Test alert. Tap “Seen” to end it."
    shown = notices(hass)
    assert shown["test"] == "Test alert. Tap “Seen” to end it."
    report = shown["test_delivery"]
    assert "Sent to: notify.mobile_app_parent_b." in report
    assert "Could NOT be sent to: notify.mobile_app_parent_a." in report
    assert "Local alarm NOT reachable: siren.bedroom." in report

    # Answering the test ends the alert; the report stays to be read.
    coordinator.acknowledge()
    await _sound(hass, freezer, 2)
    assert "test" not in notices(hass)
    assert "test_delivery" in notices(hass)


async def test_test_alert_without_a_phone_says_so(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, local_alarm: Pushes
) -> None:
    entry = make_entry(options={CONF_LOCAL_ALARM: [SIREN]})
    await _start(hass, entry, freezer)
    entry.runtime_data.coordinator.test_alert()
    await _sound(hass, freezer, 2)
    report = notices(hass)["test_delivery"]
    assert "No phone is chosen" in report
    assert "Local alarm: siren.bedroom." in report


async def test_while_home_assistant_starts_missing_things_are_not_problems_yet(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    # After a restart at night the phones and lamps of other integrations load a little later.
    hass.set_state(CoreState.starting)
    entry = make_entry(options={CONF_NOTIFY_SERVICES: [PARENT_A, "mobile_app_late"], CONF_LOCAL_ALARM: ["light.late"]})
    await _start(hass, entry, freezer)
    await _sound(hass, freezer, 10)
    monitor = entry.runtime_data.coordinator.monitor
    assert monitor.problems == []
    assert _real(pushes[PARENT_A]) == []

    # Once Home Assistant runs, what is still missing is missing.
    hass.set_state(CoreState.running)
    await _sound(hass, freezer, 4)
    assert monitor.problems == ["local_alarm", "notify"]


async def test_implausibly_slow_radar_rate_is_not_breathing(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """The MR60BHA2 shows 1.0 for minutes when it has lost the chest: that is no reading."""
    entry = make_entry(place={CONF_FRIGATE_CAMERA: CAMERA, CONF_BREATH_RATE_ENTITY: "sensor.radar_breath"})
    hass.states.async_set("sensor.radar_breath", "42")
    await _start(hass, entry, freezer)
    await _radar_reports(hass, freezer, "sensor.radar_breath", "20", 20)
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "on"

    hass.states.async_set("sensor.radar_breath", "1.0")
    await _radar_reports(hass, freezer, "sensor.radar_breath", "1.0", 20)

    # It dips to 1.0 for some seconds while someone breathes: no reading, but no fault.
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "unknown"
    assert entry.runtime_data.coordinator.monitor.problems == []

    # A minute of 1.0 is the radar that lost the chest.
    hass.states.async_set("sensor.radar_breath", "1.0", force_update=True)
    await _radar_reports(hass, freezer, "sensor.radar_breath", "1.0", 42)
    assert entry.runtime_data.coordinator.monitor.problems == ["vital_sensor"]

    hass.states.async_set("sensor.radar_breath", "38")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "on"
    assert entry.runtime_data.coordinator.monitor.problems == []


async def test_radar_rate_of_one_can_count_as_no_breathing(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """Holding the breath, the MR60BHA2 shows 1.0 after 20 to 30 s. Switched on, that counts as no breathing."""
    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: CAMERA,
            CONF_BREATH_RATE_ENTITY: "sensor.radar_breath",
            CONF_PRESENCE_ENTITY: "binary_sensor.in_bed",
        }
    )
    hass.states.async_set("binary_sensor.in_bed", "on")
    hass.states.async_set("sensor.radar_breath", "20")
    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "radar_low_rate")
    await _radar_reports(hass, freezer, "sensor.radar_breath", "20", 20)
    monitor = entry.runtime_data.coordinator.monitor
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "on"

    def no_breathing() -> bool:
        return any(alert.kind.value == "no_breathing" for alert in monitor.alerts.active.values())

    # A dip shorter than the time until the alarm is no alarm and no fault.
    hass.states.async_set("sensor.radar_breath", "1.0")
    await _sound(hass, freezer, 12)
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "off"
    assert not no_breathing()
    assert monitor.problems == []
    hass.states.async_set("sensor.radar_breath", "21")
    await _sound(hass, freezer, 4)
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "on"

    # 1.0 for the time until the alarm (20 s) is no breathing movement.
    hass.states.async_set("sensor.radar_breath", "1.0")
    await _radar_reports(hass, freezer, "sensor.radar_breath", "1.0", 22)
    assert no_breathing()
    assert monitor.problems == []

    # Breathing again ends it.
    hass.states.async_set("sensor.radar_breath", "18")
    await _sound(hass, freezer, 4)
    assert not no_breathing()

    # Nobody in bed: 1.0 is no reading, never no breathing.
    hass.states.async_set("binary_sensor.in_bed", "off")
    hass.states.async_set("sensor.radar_breath", "1.0")
    await _sound(hass, freezer, 40)
    assert not no_breathing()
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "unknown"


async def test_heart_rate_follows_the_radar_and_expires(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: CAMERA,
            CONF_BREATH_RATE_ENTITY: "sensor.radar_breath",
            CONF_HEART_RATE_ENTITY: "sensor.radar_heart",
        }
    )
    hass.states.async_set("sensor.radar_breath", "42")
    hass.states.async_set("sensor.radar_heart", "120")
    await _start(hass, entry, freezer)
    await _sound(hass, freezer, 10)
    assert state_of(hass, entry, "sensor", "heart_rate") == "120.0"

    # A new heart rate shows within a tick, not only with the next minute's refresh.
    hass.states.async_set("sensor.radar_heart", "124")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "sensor", "heart_rate") == "124.0"

    # Out of range the radar keeps its last value but stops reporting it.
    await _sound(hass, freezer, 124)
    assert state_of(hass, entry, "sensor", "heart_rate") == "unknown"


async def test_radar_rate_of_zero_means_nobody_in_range(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """The MR60BHA2 publishes 0 only when it sees nobody; without a bed source that is no reading, not apnoea."""
    entry = make_entry(place={CONF_FRIGATE_CAMERA: CAMERA, CONF_BREATH_RATE_ENTITY: "sensor.radar_breath"})
    hass.states.async_set("sensor.radar_breath", "42")
    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "breathing_alert")
    await _radar_reports(hass, freezer, "sensor.radar_breath", "20", 20)
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "on"

    # The child is lifted out and the room is empty.
    hass.states.async_set("sensor.radar_breath", "0.0")
    await _sound(hass, freezer, 60)

    monitor = entry.runtime_data.coordinator.monitor
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "unknown"
    assert state_of(hass, entry, "sensor", "alert_reason") != "no_breathing"
    assert not any(alert.kind.value == "no_breathing" for alert in monitor.alerts.active.values())
    # Without anything that says the bed is empty, a radar that sees nobody is still a problem.
    assert monitor.problems == ["vital_sensor"]


async def test_radar_distance_window_is_the_bed(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes, local_alarm: Pushes
) -> None:
    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: CAMERA,
            CONF_BREATH_RATE_ENTITY: "sensor.radar_breath",
            CONF_DISTANCE_ENTITY: "sensor.radar_distance",
            CONF_BED_DISTANCE_MIN: 30,
            CONF_BED_DISTANCE_MAX: 90,
        }
    )
    hass.states.async_set("sensor.radar_breath", "40")
    hass.states.async_set("sensor.radar_distance", "0.6", {"unit_of_measurement": "m"})
    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "breathing_alert")
    await _sound(hass, freezer, 20)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "on"

    # Nobody in range: the module sets rate and distance to 0 together. That is never "no breathing",
    # even while the bed still counts as occupied for the delay.
    hass.states.async_set("sensor.radar_breath", "0.0")
    hass.states.async_set("sensor.radar_distance", "0.0", {"unit_of_measurement": "m"})
    await _sound(hass, freezer, 30)
    monitor = entry.runtime_data.coordinator.monitor
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "on"
    assert not any(alert.kind.value == "no_breathing" for alert in monitor.alerts.active.values())

    # After a minute the bed counts as empty, and a radar that sees nobody is no problem then.
    await _sound(hass, freezer, 40)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "off"
    assert monitor.problems == []

    # A radar that falls silent makes the bed unknown, never empty, and is a problem again,
    # both for its rate and for its distance.
    await _sound(hass, freezer, 130)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "unknown"
    assert sorted(monitor.problems) == ["distance_sensor", "vital_sensor"]
    # Nobody has answered the empty bed, and losing the radar is no answer.
    assert AlertKind.BED_EMPTY_UNSEEN in monitor.alerts.active

    # Back in bed, in centimetres this time.
    hass.states.async_set("sensor.radar_breath", "38")
    hass.states.async_set("sensor.radar_distance", "55", {"unit_of_measurement": "cm"})
    await _sound(hass, freezer, 12)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "on"
    assert monitor.problems == []


async def test_a_zero_from_before_the_bed_was_occupied_is_stale(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: CAMERA,
            CONF_BREATH_RATE_ENTITY: "sensor.radar_breath",
            CONF_DISTANCE_ENTITY: "sensor.radar_distance",
            CONF_BED_DISTANCE_MIN: 30,
            CONF_BED_DISTANCE_MAX: 90,
        }
    )
    # Nobody in range: rate and distance 0.
    hass.states.async_set("sensor.radar_breath", "0.0")
    hass.states.async_set("sensor.radar_distance", "0", {"unit_of_measurement": "cm"})
    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "breathing_alert")
    await _sound(hass, freezer, 4)
    # The child is laid down; the distance is reported before a new rate.
    hass.states.async_set("sensor.radar_distance", "60", {"unit_of_measurement": "cm"})
    await _sound(hass, freezer, 40)
    monitor = entry.runtime_data.coordinator.monitor
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "on"
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "unknown"
    assert not any(alert.kind.value == "no_breathing" for alert in monitor.alerts.active.values())

    # A 0 reported now, with the bed occupied, is a reading again.
    hass.states.async_set("sensor.radar_breath", "0.0", force_update=True)
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "off"



async def test_radar_distance_in_an_unknown_unit_is_no_reading(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: CAMERA,
            CONF_DISTANCE_ENTITY: "sensor.radar_distance",
            # A broken stored value falls back to the default window.
            CONF_BED_DISTANCE_MIN: "far",
        }
    )
    hass.states.async_set("sensor.radar_distance", "60", {"unit_of_measurement": "parsec"})
    await _start(hass, entry, freezer)
    await _sound(hass, freezer, 4)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "unknown"
    assert entry.runtime_data.coordinator.active_place is not None
    assert entry.runtime_data.coordinator.active_place.bed_distance_min_cm == 20


async def test_bed_from_named_states_such_as_a_frigate_state_classification(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: CAMERA,
            CONF_PRESENCE_ENTITY: "sensor.nursery_crib",
            CONF_IN_BED_STATES: "Baby_in_bed, baby_moving",
            CONF_EMPTY_STATES: "empty",
        }
    )
    hass.states.async_set("sensor.nursery_crib", "baby_in_bed")
    await _start(hass, entry, freezer)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "on"

    hass.states.async_set("sensor.nursery_crib", "BABY_MOVING")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "on"

    # An adult at the bed is in neither list: unknown, not empty.
    hass.states.async_set("sensor.nursery_crib", "adult")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "unknown"

    hass.states.async_set("sensor.nursery_crib", "empty")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "off"
    assert state_of(hass, entry, "sensor", "state") == "empty"

    hass.states.async_set("sensor.nursery_crib", "unavailable")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "unknown"


async def test_an_adult_state_counts_as_someone_with_the_child(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: CAMERA,
            CONF_PRESENCE_ENTITY: "sensor.nursery_crib",
            CONF_IN_BED_STATES: "baby",
            CONF_EMPTY_STATES: "empty",
            CONF_CAREGIVER_STATES: "Adult",
        }
    )
    hass.states.async_set("sensor.nursery_crib", "baby")
    await _start(hass, entry, freezer)
    hass.states.async_set("sensor.nursery_crib", "adult")
    await _sound(hass, freezer, 2)
    assert entry.runtime_data.coordinator.monitor.signals.caregiver_present(time.time())
    assert state_of(hass, entry, "sensor", "state") == "attended"

    hass.states.async_set("sensor.nursery_crib", "empty")
    await _sound(hass, freezer, 60)
    assert "bed_empty_unseen" not in str(pushes[PARENT_A])


async def test_a_binary_presence_sensor_never_counts_as_an_adult(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory
) -> None:
    # Stored before the form rejected it: "on" as an adult would hide the child in bed.
    entry = make_entry(
        place={CONF_FRIGATE_CAMERA: CAMERA, CONF_PRESENCE_ENTITY: "binary_sensor.crib", CONF_CAREGIVER_STATES: "on"}
    )
    hass.states.async_set("binary_sensor.crib", "on")
    await _start(hass, entry, freezer)
    await _sound(hass, freezer, 2)
    assert not entry.runtime_data.coordinator.monitor.signals.adult_at_bed.active


async def test_bed_empty_with_nobody_seen_warns(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: CAMERA,
            CONF_PRESENCE_ENTITY: "sensor.nursery_crib",
            CONF_IN_BED_STATES: "baby",
            CONF_EMPTY_STATES: "empty",
            CONF_CAREGIVER_STATES: "adult",
        }
    )
    hass.states.async_set("sensor.nursery_crib", "baby")
    await _start(hass, entry, freezer)
    hass.states.async_set("sensor.nursery_crib", "empty")
    await _sound(hass, freezer, 4)
    assert any("nobody was seen" in str(push) for push in _real(pushes[PARENT_A]))


async def test_an_outdated_subscription_drops_the_old_cameras_topics(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={CONF_FRIGATE_CAMERA: CAMERA})
    await _start(hass, entry, freezer)
    coordinator = entry.runtime_data.coordinator
    dropped: list[str] = []

    async def subscribe(hass: HomeAssistant, topic: str, callback: Any) -> Any:
        # A newer place change starts while this subscription waits.
        coordinator._subscribe_generation += 1
        return lambda: dropped.append(topic)

    with patch("homeassistant.components.mqtt.async_subscribe", subscribe):
        await coordinator._async_subscribe_sources()
    assert len(dropped) == 1
    assert coordinator._source_unsubs == []


async def test_coughing_is_counted_and_never_alerted_on(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={CONF_FRIGATE_CAMERA: CAMERA})
    await _start(hass, entry, freezer)
    for _ in range(3):
        async_fire_mqtt_message(hass, f"{BASE}/audio/cough", "ON")
        await _sound(hass, freezer, 2)
        # Repeated ON within one bout counts once.
        async_fire_mqtt_message(hass, f"{BASE}/audio/cough", "ON")
        await _sound(hass, freezer, 2)
        async_fire_mqtt_message(hass, f"{BASE}/audio/cough", "OFF")
        await _sound(hass, freezer, 2)

    assert state_of(hass, entry, "sensor", "coughs_tonight") == "3"
    assert _real(pushes[PARENT_A]) == []
    report = entry.runtime_data.coordinator.night_report()
    assert report["coughs"] == 3


async def test_an_unsure_classification_keeps_the_distance_from_emptying_the_bed(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: CAMERA,
            CONF_PRESENCE_ENTITY: "sensor.nursery_crib",
            CONF_IN_BED_STATES: "baby",
            CONF_EMPTY_STATES: "empty",
            CONF_DISTANCE_ENTITY: "sensor.radar_distance",
            CONF_BED_DISTANCE_MIN: 30,
            CONF_BED_DISTANCE_MAX: 90,
        }
    )
    hass.states.async_set("sensor.nursery_crib", "baby")
    hass.states.async_set("sensor.radar_distance", "60", {"unit_of_measurement": "cm"})
    await _start(hass, entry, freezer)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "on"
    # The radar sees someone outside the bed window; the classifier is not sure.
    hass.states.async_set("sensor.nursery_crib", "adult")
    hass.states.async_set("sensor.radar_distance", "150", {"unit_of_measurement": "cm"})
    for _ in range(40):
        hass.states.async_set("sensor.radar_distance", "150", {"unit_of_measurement": "cm"}, force_update=True)
        await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "unknown"
    # Once it says "empty", the bed is empty.
    hass.states.async_set("sensor.nursery_crib", "empty")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "off"


@pytest.mark.parametrize(
    ("distance", "status", "warned"),
    [("silent", None, True), ("outside", None, False), (None, "silent", True), (None, "bed_empty", False)],
)
async def test_only_a_late_reading_looks_further_back_for_a_parent(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes,
    distance: str | None, status: str | None, warned: bool,
) -> None:
    """The door closed 40 s before the bed sensor says "empty"."""
    place: dict[str, Any] = {
        CONF_FRIGATE_CAMERA: CAMERA, CONF_PRESENCE_ENTITY: "binary_sensor.crib", CONF_DOOR_ENTITY: "binary_sensor.door",
    }
    if distance:
        place |= {CONF_DISTANCE_ENTITY: "sensor.radar_distance", CONF_BED_DISTANCE_MIN: 30, CONF_BED_DISTANCE_MAX: 90}
    if status:
        place |= {CONF_VITAL_STATUS_ENTITY: "sensor.radar_status"}

    async def rest(seconds: int, cm: str, radar: str) -> None:
        for _ in range(seconds // 2):
            hass.states.async_set("sensor.radar_distance", cm, {"unit_of_measurement": "cm"}, force_update=True)
            hass.states.async_set("sensor.radar_status", radar, force_update=True)
            await _sound(hass, freezer, 2)

    entry = make_entry(place=place)
    hass.states.async_set("binary_sensor.crib", "on")
    hass.states.async_set("binary_sensor.door", "on")
    hass.states.async_set("sensor.radar_distance", "60", {"unit_of_measurement": "cm"})
    hass.states.async_set("sensor.radar_status", "periodic")
    await _start(hass, entry, freezer)
    await rest(70, "60", "periodic")
    hass.states.async_set("binary_sensor.door", "off")
    gone = ("150" if distance == "outside" else "unavailable", "bed_empty" if status == "bed_empty" else "unavailable")
    if distance == "outside":
        # The window needs its minute, so the door closes later.
        hass.states.async_set("binary_sensor.door", "on")
        await rest(40, *gone)
        hass.states.async_set("binary_sensor.door", "off")
    await rest(40, *gone)
    assert not entry.runtime_data.coordinator.monitor.left_unattended
    hass.states.async_set("binary_sensor.crib", "off")
    await rest(4, *gone)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "off"
    assert entry.runtime_data.coordinator.monitor.left_unattended is warned


async def test_a_binary_sensor_ignores_state_lists_kept_from_a_sensor(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: CAMERA,
            CONF_PRESENCE_ENTITY: "binary_sensor.crib",
            CONF_IN_BED_STATES: "baby",
            CONF_EMPTY_STATES: "empty",
        }
    )
    hass.states.async_set("binary_sensor.crib", "on")
    await _start(hass, entry, freezer)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "on"
    hass.states.async_set("binary_sensor.crib", "off")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "off"


async def test_frigate_yell_and_zero_dbfs_behaviour(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry()
    await _start(hass, entry, freezer)
    await _sound(hass, freezer, 10)
    # Frigate publishes "yell" (not "scream"): turning "scream" OFF must not cancel active "yell".
    async_fire_mqtt_message(hass, f"{BASE}/audio/yell", "ON")
    async_fire_mqtt_message(hass, f"{BASE}/audio/scream", "OFF")
    await _sound(hass, freezer, 20)
    assert state_of(hass, entry, "sensor", "state") == "crying"
    assert state_of(hass, entry, "sensor", "alert_reason") == "crying"
    async_fire_mqtt_message(hass, f"{BASE}/audio/yell", "OFF")
    await _sound(hass, freezer, 30)

    # Exact 0.0 dBFS from Frigate is digital silence (not loud) and triggers flat-microphone after 10 min.
    for _ in range(130):
        async_fire_mqtt_message(hass, f"{BASE}/audio/dBFS", "0.0")
        await advance(hass, freezer, 5)
    assert entry.runtime_data.coordinator.monitor.signals.loud.active is False
    prob_state = hass.states.get(entity_id(hass, entry, "sensor", "monitoring_problems"))
    assert prob_state is not None
    assert "microphone" in prob_state.attributes["problems"]


async def test_unavailable_door_smoke_and_motion_fail_safe(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        place={
            CONF_CRY_ENTITY: "binary_sensor.cry",
            CONF_DOOR_ENTITY: "binary_sensor.door",
            CONF_MOTION_ENTITY: "binary_sensor.motion",
        },
        options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_SMOKE_ENTITIES: ["binary_sensor.smoke"]},
    )
    hass.states.async_set("binary_sensor.cry", "off")
    hass.states.async_set("binary_sensor.door", "on")
    hass.states.async_set("binary_sensor.motion", "on")
    hass.states.async_set("binary_sensor.smoke", "off")
    await _start(hass, entry, freezer)
    assert state_of(hass, entry, "sensor", "state") == "attended"
    assert state_of(hass, entry, "binary_sensor", "motion") == "on"

    # When sensors drop out, stuck flags clear and monitoring_problems reports the failures.
    hass.states.async_set("binary_sensor.door", "unavailable")
    hass.states.async_set("binary_sensor.motion", "unavailable")
    hass.states.async_set("binary_sensor.smoke", "unavailable")
    await advance(hass, freezer, 30)
    assert state_of(hass, entry, "binary_sensor", "attended") == "off"
    assert state_of(hass, entry, "binary_sensor", "motion") == "off"
    prob_state = hass.states.get(entity_id(hass, entry, "sensor", "monitoring_problems"))
    assert prob_state is not None
    assert {"door_sensor", "smoke_sensor", "motion_sensor"} <= set(prob_state.attributes["problems"])


async def test_bed_presence_conflict_stays_unknown_and_heart_rate_is_filtered(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: CAMERA,
            CONF_PRESENCE_ENTITY: "binary_sensor.crib",
            CONF_DISTANCE_ENTITY: "sensor.radar_distance",
            CONF_BED_DISTANCE_MIN: 30,
            CONF_BED_DISTANCE_MAX: 90,
            CONF_HEART_RATE_ENTITY: "sensor.radar_hr",
        }
    )
    hass.states.async_set("binary_sensor.crib", "on")
    hass.states.async_set("sensor.radar_distance", "60", {"unit_of_measurement": "cm"})
    hass.states.async_set("sensor.radar_hr", "1.0")
    await _start(hass, entry, freezer)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "on"
    # Implausible heart rate (1.0 bpm) is filtered out.
    assert state_of(hass, entry, "sensor", "heart_rate") == "unknown"

    hass.states.async_set("sensor.radar_hr", "130")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "sensor", "heart_rate") == "130.0"

    # Distance says outside bed while binary_sensor.crib still says on: conflict stays unknown, not off.
    for _ in range(35):
        hass.states.async_set("sensor.radar_distance", "180", {"unit_of_measurement": "cm"}, force_update=True)
        await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "unknown"

    # Once both agree the bed is empty, stale/frozen heart rate is cleared immediately.
    hass.states.async_set("binary_sensor.crib", "off")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "off"
    assert state_of(hass, entry, "sensor", "heart_rate") == "unknown"


async def test_radar_only_vital_status_entity_end_to_end(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    from custom_components.checkbaby.const import CONF_VITAL_STATUS_ENTITY  # noqa: PLC0415

    entry = make_entry(
        place={
            CONF_VITAL_STATUS_ENTITY: "sensor.radar_vital_status",
            CONF_BREATH_RATE_ENTITY: "sensor.radar_breath",
            CONF_PRESENCE_ENTITY: "binary_sensor.radar_in_bed",
        }
    )
    hass.states.async_set("binary_sensor.radar_in_bed", "on")
    hass.states.async_set("sensor.radar_vital_status", "periodic")
    hass.states.async_set("sensor.radar_breath", "34")
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    await turn_on(hass, entry, "breathing_alert")
    await advance(hass, freezer, 15)

    assert state_of(hass, entry, "sensor", "state") == "asleep"
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "on"
    rate_state = hass.states.get(entity_id(hass, entry, "sensor", "breathing_rate"))
    assert rate_state is not None
    assert rate_state.state == "34.0"
    assert rate_state.attributes["sources"] == {"radar": 34.0}

    # Gross motion sets motion and reports breathing_movement as unknown (not off).
    hass.states.async_set("sensor.radar_vital_status", "gross_motion")
    await advance(hass, freezer, 5)
    assert state_of(hass, entry, "binary_sensor", "motion") == "on"
    assert state_of(hass, entry, "binary_sensor", "breathing_movement") == "unknown"

    # Back to periodic breathing, then no_motion triggers NO_BREATHING critical alert.
    hass.states.async_set("sensor.radar_vital_status", "periodic")
    hass.states.async_set("sensor.radar_breath", "34", force_update=True)
    await _radar_reports(hass, freezer, "sensor.radar_vital_status", "periodic", 16, audio=False)
    await _radar_reports(hass, freezer, "sensor.radar_vital_status", "no_motion", 26, audio=False)
    assert state_of(hass, entry, "sensor", "alert_reason") == "no_breathing"
    assert state_of(hass, entry, "sensor", "alert_level") == "critical"

    # bed_empty keeps radar healthy (no monitoring problem) without claiming breathing.
    hass.states.async_set("binary_sensor.radar_in_bed", "off")
    hass.states.async_set("sensor.radar_vital_status", "bed_empty")
    await advance(hass, freezer, 5)
    prob_state = hass.states.get(entity_id(hass, entry, "sensor", "monitoring_problems"))
    assert prob_state is not None
    assert "vital_sensor" not in prob_state.attributes["problems"]

    # Unusable or stale vital_status on a Radar-Only place marks the core source down -> state unknown.
    hass.states.async_set("sensor.radar_vital_status", "unusable")
    await advance(hass, freezer, 5)
    assert state_of(hass, entry, "sensor", "state") == "unknown"
    prob_state = hass.states.get(entity_id(hass, entry, "sensor", "monitoring_problems"))
    assert prob_state is not None
    assert "vital_sensor" in prob_state.attributes["problems"]

    # Recovery, then staleness also fails safe to unknown.
    hass.states.async_set("binary_sensor.radar_in_bed", "on")
    hass.states.async_set("sensor.radar_vital_status", "periodic")
    await advance(hass, freezer, 5)
    assert state_of(hass, entry, "sensor", "state") == "asleep"

    # Guided function test in Radar-Only mode passes without requiring sound/crying.
    button = entity_id(hass, entry, "button", "function_test")
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    await advance(hass, freezer, 2)
    hass.bus.async_fire("mobile_app_notification_action", {"action": _real(pushes[PARENT_A])[-1]["data"]["actions"][0]["action"]})
    await advance(hass, freezer, 2)
    assert state_of(hass, entry, "sensor", "last_function_test") not in ("unknown", "unavailable")

    await advance(hass, freezer, 130)
    assert state_of(hass, entry, "sensor", "state") == "unknown"

    # Even when in_bed is off, an offline/unusable vital_status_entity is never hidden as "all fine".
    hass.states.async_set("binary_sensor.radar_in_bed", "off")
    hass.states.async_set("sensor.radar_vital_status", "unavailable")
    await advance(hass, freezer, 5)
    assert state_of(hass, entry, "sensor", "state") == "unknown"
    prob_state = hass.states.get(entity_id(hass, entry, "sensor", "monitoring_problems"))
    assert prob_state is not None
    assert "vital_sensor" in prob_state.attributes["problems"]


async def test_push_image_disabled_and_android_critical_tts(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
    local_alarm: Pushes,
) -> None:
    from custom_components.checkbaby.const import CONF_CRITICAL_TTS_SERVICES, CONF_PUSH_IMAGE  # noqa: PLC0415

    entry = make_entry(
        options={
            CONF_NOTIFY_SERVICES: [PARENT_A, PARENT_B],
            CONF_LOCAL_ALARM: [SIREN],
            CONF_PUSH_IMAGE: False,
            CONF_CRITICAL_TTS_SERVICES: [PARENT_A],
        }
    )
    await _start(hass, entry, freezer)

    # Warning: camera image omitted, and no TTS yet (only on CRITICAL).
    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")
    await _sound(hass, freezer, 16)
    warn_a = _real(pushes[PARENT_A])
    assert len(warn_a) == 1
    assert "image" not in warn_a[0]["data"]
    assert "entity_id" not in warn_a[0]["data"]
    assert not any(msg["message"] == "TTS" for msg in warn_a)

    # Escalate to CRITICAL: PARENT_A receives normal push + TTS over alarm_stream_max; PARENT_B receives push only.
    await _sound(hass, freezer, 182)
    assert state_of(hass, entry, "sensor", "alert_level") == "critical"
    tts_a = [msg for msg in _real(pushes[PARENT_A]) if msg["message"] == "TTS"]
    tts_b = [msg for msg in _real(pushes[PARENT_B]) if msg["message"] == "TTS"]
    assert len(tts_a) == 1
    assert tts_a[0]["data"]["media_stream"] == "alarm_stream_max"
    assert "Testkind" in tts_a[0]["data"]["tts_text"]
    assert tts_b == []
    assert all("image" not in msg["data"] for msg in _real(pushes[PARENT_B]))


async def test_frigate_audio_status_and_state_topics(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
) -> None:
    await _start(hass, config_entry, freezer)
    assert state_of(hass, config_entry, "binary_sensor", "monitoring_problem") == "off"

    # Frigate 0.17+ status/audio offline flags audio_level immediately, even if a stray dBFS arrives.
    async_fire_mqtt_message(hass, f"{BASE}/status/audio", "offline")
    async_fire_mqtt_message(hass, f"{BASE}/audio/dBFS", "-50.0")
    await advance(hass, freezer, 4)
    assert state_of(hass, config_entry, "sensor", "state") == "unknown"
    assert "audio_level" in config_entry.runtime_data.coordinator.monitor.problems

    # status/audio returning online alone does not clear the problem until real dBFS arrives.
    async_fire_mqtt_message(hass, f"{BASE}/status/audio", "online")
    await advance(hass, freezer, 4)
    assert "audio_level" in config_entry.runtime_data.coordinator.monitor.problems

    await _sound(hass, freezer, 4)
    assert state_of(hass, config_entry, "binary_sensor", "monitoring_problem") == "off"
    assert state_of(hass, config_entry, "sensor", "state") == "asleep"

    # Frigate audio/state OFF also flags immediately; unknown status values are ignored safely.
    async_fire_mqtt_message(hass, f"{BASE}/audio/state", "OFF")
    await advance(hass, freezer, 4)
    assert "audio_level" in config_entry.runtime_data.coordinator.monitor.problems
    async_fire_mqtt_message(hass, f"{BASE}/status/audio", "starting")
    await advance(hass, freezer, 2)
    assert "audio_level" in config_entry.runtime_data.coordinator.monitor.problems
    async_fire_mqtt_message(hass, f"{BASE}/audio/state", "ON")
    await _sound(hass, freezer, 4)
    assert state_of(hass, config_entry, "binary_sensor", "monitoring_problem") == "off"


async def test_vital_heartbeat_and_paired_sensor_keep_steady_vital_status_fresh(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    from custom_components.checkbaby.const import (  # noqa: PLC0415
        CONF_VITAL_HEARTBEAT_ENTITY,
        CONF_VITAL_STATUS_ENTITY,
    )

    # 1) Explicit vital_heartbeat_entity keeps steady ESPHome text_sensor states fresh past 120 s.
    entry = make_entry(
        place={
            CONF_VITAL_STATUS_ENTITY: "sensor.radar_vital_status",
            CONF_VITAL_HEARTBEAT_ENTITY: "sensor.radar_heartbeat",
        }
    )
    hass.states.async_set("sensor.radar_vital_status", "periodic")
    hass.states.async_set("sensor.radar_heartbeat", "1")
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    await advance(hass, freezer, 2)
    assert state_of(hass, entry, "sensor", "state") == "asleep"

    # Never touch sensor.radar_vital_status again (simulating HA ESPHome text_sensor deduplication);
    # ticking the heartbeat counter keeps the radar healthy past 120 s.
    for tick in range(2, 65):
        await advance(hass, freezer, 2)
        hass.states.async_set("sensor.radar_heartbeat", str(tick))
    await advance(hass, freezer, 5)
    assert state_of(hass, entry, "sensor", "state") == "asleep"
    assert state_of(hass, entry, "binary_sensor", "monitoring_problem") == "off"

    # Once the heartbeat stops updating for > 120 s, the source fails safe to unknown.
    await advance(hass, freezer, 130)
    assert state_of(hass, entry, "sensor", "state") == "unknown"
    prob_state = hass.states.get(entity_id(hass, entry, "sensor", "monitoring_problems"))
    assert prob_state is not None
    assert "vital_sensor" in prob_state.attributes["problems"]

    # 2) A second channel cannot keep an abandoned status alive.
    entry2 = make_entry(
        place={
            CONF_VITAL_STATUS_ENTITY: "sensor.radar2_status",
            CONF_BREATH_RATE_ENTITY: "sensor.radar2_breath",
        }
    )
    hass.states.async_set("sensor.radar2_status", "periodic")
    hass.states.async_set("sensor.radar2_breath", "34")
    await setup(hass, entry2)
    await turn_on(hass, entry2, "monitoring")
    await advance(hass, freezer, 15)
    for tick in range(5):
        await advance(hass, freezer, 30)
        hass.states.async_set("sensor.radar2_breath", str(34 + (tick % 2)))
    await advance(hass, freezer, 5)
    assert state_of(hass, entry2, "sensor", "state") == "unknown"
    assert state_of(hass, entry2, "binary_sensor", "monitoring_problem") == "on"


async def test_radar_only_vital_status_without_presence_propagates_empty_bed(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    from custom_components.checkbaby.const import (  # noqa: PLC0415
        CONF_HEART_RATE_ENTITY,
        CONF_VITAL_HEARTBEAT_ENTITY,
        CONF_VITAL_STATUS_ENTITY,
    )

    entry = make_entry(
        place={
            CONF_VITAL_STATUS_ENTITY: "sensor.radar_only_status",
            CONF_VITAL_HEARTBEAT_ENTITY: "sensor.radar_only_hb",
            CONF_HEART_RATE_ENTITY: "sensor.radar_only_hr",
        }
    )
    hass.states.async_set("sensor.radar_only_status", "bed_empty")
    hass.states.async_set("sensor.radar_only_hb", "1")
    hass.states.async_set("sensor.radar_only_hr", "78")
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")

    # Bed empty for 60 s: must report empty, clear frozen HR, and log zero sleep.
    for tick in range(2, 32):
        await advance(hass, freezer, 2)
        hass.states.async_set("sensor.radar_only_hb", str(tick))
    assert state_of(hass, entry, "sensor", "state") == "empty"
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "off"
    assert state_of(hass, entry, "sensor", "heart_rate") == "unknown"
    assert state_of(hass, entry, "binary_sensor", "monitoring_problem") == "off"
    assert state_of(hass, entry, "sensor", "sleep_today") == "0.0"
    assert entry.runtime_data.coordinator.monitor.sleep_log.to_dict()["sessions"] == []

    # Child enters crib and breathes -> initially awake, then settles to asleep, heart rate visible.
    hass.states.async_set("sensor.radar_only_status", "periodic")
    hass.states.async_set("sensor.radar_only_hr", "130")
    hass.states.async_set("sensor.radar_only_hb", "32")
    await advance(hass, freezer, 2)
    assert state_of(hass, entry, "sensor", "state") == "awake"
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "on"
    assert state_of(hass, entry, "sensor", "heart_rate") == "130.0"
    for tick in range(33, 190):
        await advance(hass, freezer, 2)
        hass.states.async_set("sensor.radar_only_hb", str(tick))
    assert state_of(hass, entry, "sensor", "state") == "asleep"

    # Unusable status clears presence to unknown and flags vital_sensor.
    hass.states.async_set("sensor.radar_only_status", "unusable")
    hass.states.async_set("sensor.radar_only_hb", "190")
    await advance(hass, freezer, 5)
    assert state_of(hass, entry, "sensor", "state") == "unknown"
    assert state_of(hass, entry, "binary_sensor", "in_bed") == "unknown"


async def test_radar_with_sound_level_only_passes_function_test_without_crying_source(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    from custom_components.checkbaby.const import CONF_LEVEL_ENTITY, CONF_VITAL_STATUS_ENTITY  # noqa: PLC0415

    entry = make_entry(
        place={
            CONF_VITAL_STATUS_ENTITY: "sensor.radar_level_status",
            CONF_LEVEL_ENTITY: "sensor.nursery_db",
        }
    )
    hass.states.async_set("sensor.radar_level_status", "periodic")
    hass.states.async_set("sensor.nursery_db", "-55.0")
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    await advance(hass, freezer, 4)
    assert state_of(hass, entry, "binary_sensor", "monitoring_problem") == "off"

    button = entity_id(hass, entry, "button", "function_test")
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    await advance(hass, freezer, 2)
    hass.states.async_set("sensor.nursery_db", "-48.0")
    hass.bus.async_fire("mobile_app_notification_action", {"action": _real(pushes[PARENT_A])[-1]["data"]["actions"][0]["action"]})
    await advance(hass, freezer, 5)

    last_test = hass.states.get(entity_id(hass, entry, "sensor", "last_function_test"))
    assert last_test is not None
    assert last_test.state not in ("unknown", "unavailable")
    assert last_test.attributes["steps"]["sound"] is True
    assert last_test.attributes["steps"]["crying"] is None
    assert last_test.attributes["steps"]["push_seen"] is True
    assert last_test.attributes["steps"]["no_problems"] is True


async def test_engine_only_unusable_reports_monitoring_failure_not_asleep(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={CONF_ENGINE_ID: "crib"})
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")

    # Online engine continuously publishing "unusable" must never satisfy the core watchdog.
    async_fire_mqtt_message(hass, "checkbaby/engine/crib/availability", "online")
    for _ in range(10):
        async_fire_mqtt_message(hass, "checkbaby/engine/crib/state", _engine_frame("unusable", None))
        await advance(hass, freezer, 5)
    assert state_of(hass, entry, "sensor", "state") == "unknown"
    assert "engine" in entry.runtime_data.coordinator.monitor.problems

    # Once usable periodic measurements arrive while online, engine becomes healthy and state recovers.
    async_fire_mqtt_message(hass, "checkbaby/engine/crib/state", _engine_frame("periodic", 38.0))
    await advance(hass, freezer, 5)
    assert state_of(hass, entry, "sensor", "state") == "asleep"
    assert state_of(hass, entry, "binary_sensor", "monitoring_problem") == "off"

    # Offline availability immediately marks engine unhealthy even if a stray periodic payload arrives.
    async_fire_mqtt_message(hass, "checkbaby/engine/crib/availability", "offline")
    async_fire_mqtt_message(hass, "checkbaby/engine/crib/state", _engine_frame("periodic", 38.0))
    await advance(hass, freezer, 5)
    assert state_of(hass, entry, "sensor", "state") == "unknown"
    assert "engine" in entry.runtime_data.coordinator.monitor.problems


async def test_engine_only_gross_motion_transitions_state_from_asleep_to_awake(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={CONF_ENGINE_ID: "crib"})
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")

    async_fire_mqtt_message(hass, "checkbaby/engine/crib/availability", "online")
    async_fire_mqtt_message(hass, "checkbaby/engine/crib/state", _engine_frame("periodic", 38.0))
    await advance(hass, freezer, 5)
    assert state_of(hass, entry, "sensor", "state") == "asleep"

    # Sustained engine gross_motion every 2 s for 4 minutes must transition asleep -> restless -> awake.
    for _ in range(120):
        async_fire_mqtt_message(hass, "checkbaby/engine/crib/state", _engine_frame("gross_motion", None))
        await advance(hass, freezer, 2)
    assert state_of(hass, entry, "sensor", "state") == "awake"
    assert entry.runtime_data.coordinator.monitor.signals.motion.active is True

    # Returning to periodic clears motion.
    async_fire_mqtt_message(hass, "checkbaby/engine/crib/state", _engine_frame("periodic", 38.0))
    await advance(hass, freezer, 2)
    assert entry.runtime_data.coordinator.monitor.signals.motion.active is False
