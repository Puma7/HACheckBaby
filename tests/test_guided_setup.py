"""The setup asks what is there and then only for what belongs to it."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_mqtt_message

from custom_components.checkbaby.const import CONF_NOTIFY_SERVICES, CONF_TOPIC_PREFIX, DOMAIN, SUBENTRY_PLACE
from custom_components.checkbaby.discovery import find_radars, frigate_cameras

from .conftest import PARENT_A, PARENT_B, make_entry, setup

Pushes = dict[str, list[ServiceCall]]
CHILD = {"child_name": "Testkind", "birth_date": "2027-02-14"}
CHECKBABY_RADAR = ("Vital Status", "Heartbeat", "Breathing Rate", "Heart Rate", "Distance", "Illuminance")
SEEED_KIT = ("Real-time respiratory rate", "Real-time heart rate", "Distance to detection object", "Heartbeat")


def _device(hass: HomeAssistant, name: str, entities: tuple[str, ...], platform: str = "esphome") -> str:
    entry = MockConfigEntry(domain=platform, title=name)
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(platform, name)}, name=name
    )
    for original in entities:
        er.async_get(hass).async_get_or_create(
            "sensor", platform, f"{name}-{original}", original_name=original, device_id=device.id,
            config_entry=entry, suggested_object_id=f"{name} {original}",
        )  # fmt: skip
    return device.id


def _frigate(hass: HomeAssistant, *cameras: str) -> None:
    entry = MockConfigEntry(domain="frigate", title="Frigate", entry_id="abc")
    entry.add_to_hass(hass)
    for name in cameras:
        er.async_get(hass).async_get_or_create(
            "camera", "frigate", f"abc:camera:{name}", suggested_object_id=name, config_entry=entry
        )
    # Other entities of Frigate carry other kinds of ids.
    er.async_get(hass).async_get_or_create("sensor", "frigate", "abc:sensor_fps:detection", config_entry=entry)


async def _start(hass: HomeAssistant) -> Any:
    for flow in hass.config_entries.flow.async_progress():
        hass.config_entries.flow.async_abort(flow["flow_id"])  # closing the dialog does this
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    return await _next(hass, result, CHILD)


async def _next(hass: HomeAssistant, result: Any, user_input: dict[str, Any]) -> Any:
    return await hass.config_entries.flow.async_configure(result["flow_id"], user_input)


def _suggested(result: Any) -> dict[str, Any]:
    return {
        str(key): key.description["suggested_value"]
        for key in result["data_schema"].schema
        if key.description and "suggested_value" in key.description
    }


async def test_a_found_camera_and_radar_leave_nothing_to_type(hass: HomeAssistant, pushes: Pushes) -> None:
    _frigate(hass, "nursery", "birdseye")
    radar = _device(hass, "Radar", CHECKBABY_RADAR)
    result = await _start(hass)
    assert _suggested(result) == {"equipment": ["frigate", "radar"]}

    result = await _next(hass, result, {"equipment": ["frigate", "radar", "room"]})
    known = {"name": "Crib", "frigate_camera": "nursery", "radar_device": radar}
    assert (result["step_id"], _suggested(result)) == ("place", known)
    # One field per thing the family owns: the picture belongs to the camera.
    assert {str(key) for key in result["data_schema"].schema} == set(known)

    result = await _next(hass, result, known)
    assert result["step_id"] == "room"
    result = await _next(hass, result, {"temperature_entity": "sensor.room", "presence_entity": "binary_sensor.mat"})
    result = await _next(hass, result, {CONF_NOTIFY_SERVICES: [PARENT_A]})
    result = await _next(hass, result, {"next_step_id": "test_done"})
    assert result["step_id"] == "ai"
    result = await _next(hass, result, {})
    result = await _next(hass, result, {"acknowledged": True})
    (place,) = result["result"].subentries.values()
    assert (place.title, dict(place.data)) == (
        "Crib",
        {
            "frigate_camera": "nursery",
            "camera_entity": "camera.nursery",
            # The radar decides itself whether someone is in its zone: no distance is needed.
            "vital_status_entity": "sensor.radar_vital_status",
            "vital_heartbeat_entity": "sensor.radar_heartbeat",
            "breath_rate_entity": "sensor.radar_breathing_rate",
            "heart_rate_entity": "sensor.radar_heart_rate",
            "temperature_entity": "sensor.room",
            "presence_entity": "binary_sensor.mat",
        },
    )


async def test_radar_with_its_original_firmware(hass: HomeAssistant) -> None:
    _device(hass, "Kit", SEEED_KIT)
    _device(hass, "Watch", ("Heart Rate", "Heartbeat"))
    _device(hass, "Garage", ("Distance",))
    _device(hass, "Child", ("Breathing rate", "Distance"), DOMAIN)
    (radar,) = find_radars(hass)
    assert (radar.name, dict(radar.fields)) == (
        "Kit",
        {
            "breath_rate_entity": "sensor.kit_real_time_respiratory_rate",
            "heart_rate_entity": "sensor.kit_real_time_heart_rate",
            "distance_entity": "sensor.kit_distance_to_detection_object",
        },
    )


async def test_radar_only_skips_the_page_about_pictures(hass: HomeAssistant, pushes: Pushes) -> None:
    result = await _start(hass)
    result = await _next(hass, result, {"equipment": ["radar"]})
    # Nothing found: the sensors can still be picked by hand.
    assert {"vital_status_entity", "breath_rate_entity"} <= {str(key) for key in result["data_schema"].schema}
    result = await _next(hass, result, {"name": "Crib", "vital_status_entity": "sensor.radar"})
    result = await _next(hass, result, {CONF_NOTIFY_SERVICES: [], "local_alarm_entities": ["siren.bedroom"]})
    # No phone, nothing to test; no camera, nothing for an AI to look at.
    assert result["step_id"] == "disclaimer"


async def test_another_camera_needs_something_that_hears_crying(hass: HomeAssistant) -> None:
    result = await _start(hass)
    result = await _next(hass, result, {"equipment": ["camera", "frigate"]})
    assert {str(key) for key in result["data_schema"].schema} == {"name", "frigate_camera", "camera_entity", "cry_entity"}
    result = await _start(hass)
    result = await _next(hass, result, {"equipment": ["camera"]})
    result = await _next(hass, result, {"name": "Crib", "camera_entity": "camera.cheap"})
    assert result["errors"] == {"base": "no_sound_source"}
    result = await _next(hass, result, {"name": "Crib", "camera_entity": "camera.cheap", "cry_entity": "binary_sensor.cry"})
    assert result["step_id"] == "notify"


async def test_sensors_of_the_room_watch_over_nobody(hass: HomeAssistant) -> None:
    result = await _start(hass)
    result = await _next(hass, result, {"equipment": ["room"]})
    assert (result["step_id"], result["errors"]) == ("equipment", {"equipment": "choose_equipment"})
    assert _suggested(result) == {"equipment": ["room"]}


async def test_every_field_starts_with_what_was_found(hass: HomeAssistant) -> None:
    _device(hass, "Kit", SEEED_KIT)
    result = await _start(hass)
    result = await _next(hass, result, {"equipment": ["radar", "everything"]})
    assert result["step_id"] == "everything"
    groups = {str(key): value for key, value in result["data_schema"].schema.items()}
    assert not groups["radar"].options["collapsed"]
    assert groups["camera"].options["collapsed"]
    assert {str(key) for key in groups["radar"].schema.schema if key.description} == {
        "breath_rate_entity", "heart_rate_entity", "distance_entity",
    }  # fmt: skip


# The periodic timer belongs to Home Assistant's own MQTT client.
@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_camera_names_come_from_the_broker_without_the_integration(hass: HomeAssistant, mqtt_mock: Any) -> None:
    hass.states.async_set("camera.nursery", "idle")

    async def broker_answers(_: float) -> None:
        for camera in ("nursery", "garden"):
            async_fire_mqtt_message(hass, f"frigate/{camera}/detect/state", "ON", retain=True)

    with patch("custom_components.checkbaby.discovery.asyncio.sleep", broker_answers):
        result = await _start(hass)
    assert _suggested(result) == {"equipment": ["frigate"]}
    result = await _next(hass, result, {"equipment": ["frigate"]})
    options = {str(key): value for key, value in result["data_schema"].schema.items()}
    assert options["frigate_camera"].config["options"] == ["garden", "nursery"]
    # The garden has no picture yet, so it is asked for.
    assert "camera_entity" in options
    result = await _next(hass, result, {"name": "Crib", "frigate_camera": "nursery"})
    assert result["step_id"] == "notify"
    with patch("homeassistant.components.mqtt.is_connected", return_value=False):
        result = await _start(hass)
    assert _suggested(result) == {"equipment": []}


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_the_camera_is_found_however_frigate_writes_its_name(hass: HomeAssistant, mqtt_mock: Any) -> None:
    hass.states.async_set("camera.nursery", "idle")
    hass.states.async_set("camera.baby_room", "idle")

    async def broker_answers(_: float) -> None:
        for camera in ("Nursery", "baby-room", "Garden"):
            async_fire_mqtt_message(hass, f"cams/frigate/{camera}/detect/state", "ON", retain=True)

    with patch("custom_components.checkbaby.discovery.asyncio.sleep", broker_answers):
        found = await frigate_cameras(hass, "cams/frigate")
    assert found == {"Garden": None, "Nursery": "camera.nursery", "baby-room": "camera.baby_room"}


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_a_further_sleep_place_asks_the_broker_where_frigate_publishes(
    hass: HomeAssistant, mqtt_mock: Any, pushes: Pushes
) -> None:
    entry = make_entry(options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_TOPIC_PREFIX: "/cams/"})
    await setup(hass, entry)

    async def broker_answers(_: float) -> None:
        async_fire_mqtt_message(hass, "cams/travel/detect/state", "ON", retain=True)

    with patch("custom_components.checkbaby.discovery.asyncio.sleep", broker_answers):
        result = await hass.config_entries.subentries.async_init(
            (entry.entry_id, "sleep_place"), context={"source": SOURCE_USER}
        )
    assert _suggested(result) == {"equipment": ["frigate"]}


async def test_the_setup_does_not_go_on_before_the_test_was_seen(hass: HomeAssistant, pushes: Pushes) -> None:
    async def broken(call: ServiceCall) -> None:
        raise HomeAssistantError("offline")

    hass.services.async_register("notify", "mobile_app_broken", broken)
    result = await _start(hass)
    result = await _next(hass, result, {"equipment": ["radar"]})
    result = await _next(hass, result, {"name": "Crib", "vital_status_entity": "sensor.radar"})
    result = await _next(hass, result, {CONF_NOTIFY_SERVICES: [PARENT_A, PARENT_B, "mobile_app_broken"]})
    assert (result["type"], result["step_id"]) == (FlowResultType.MENU, "test")
    assert result["description_placeholders"] == {"sent": "Parent A, Parent B", "failed": "Broken"}
    (push,) = pushes[PARENT_A]
    assert push.data["title"] == "ALARM · Testkind"
    # As loud as a real alarm, but without buttons that nobody would answer.
    assert push.data["data"]["push"]["sound"]["critical"] == 1
    assert "actions" not in push.data["data"]

    result = await _next(hass, result, {"next_step_id": "test_help"})
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "test_help")
    result = await _next(hass, result, {})
    assert (result["step_id"], len(pushes[PARENT_A])) == ("test", 2)
    result = await _next(hass, result, {"next_step_id": "notify"})
    assert _suggested(result)[CONF_NOTIFY_SERVICES] == [PARENT_A, PARENT_B, "mobile_app_broken"]
    result = await _next(hass, result, {CONF_NOTIFY_SERVICES: [PARENT_A]})
    assert result["description_placeholders"] == {"sent": "Parent A", "failed": "–"}
    result = await _next(hass, result, {"next_step_id": "test_later"})
    assert result["step_id"] == "disclaimer"


async def test_a_further_sleep_place_is_guided_too(
    hass: HomeAssistant, config_entry: MockConfigEntry, pushes: Pushes
) -> None:
    await setup(hass, config_entry)
    _frigate(hass, "nursery", "grandma")
    flows = hass.config_entries.subentries
    result = await flows.async_init((config_entry.entry_id, SUBENTRY_PLACE), context={"source": SOURCE_USER})
    result = await flows.async_configure(result["flow_id"], {"equipment": ["room"]})
    assert result["errors"] == {"equipment": "choose_equipment"}
    result = await flows.async_configure(result["flow_id"], {"equipment": ["frigate", "room"]})
    result = await flows.async_configure(result["flow_id"], {"name": "crib", "frigate_camera": "grandma"})
    assert (result["step_id"], result["errors"]) == ("place", {"name": "duplicate_place"})
    result = await flows.async_configure(result["flow_id"], {"name": "Grandma", "frigate_camera": "grandma"})
    assert result["step_id"] == "room"
    result = await flows.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    place = next(item for item in config_entry.subentries.values() if item.title == "Grandma")
    assert dict(place.data) == {"frigate_camera": "grandma", "camera_entity": "camera.grandma"}

    result = await flows.async_init((config_entry.entry_id, SUBENTRY_PLACE), context={"source": SOURCE_USER})
    result = await flows.async_configure(result["flow_id"], {"equipment": ["frigate"]})
    result = await flows.async_configure(result["flow_id"], {"name": "Attic", "frigate_camera": "nursery"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
