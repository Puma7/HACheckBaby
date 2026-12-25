"""Finds cameras and radar sensors that are already in Home Assistant, for the setup.

Everything here only fills in the setup pages. What a sleep place uses is
always the entities stored with it.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import slugify

from .const import (
    CONF_BREATH_RATE_ENTITY,
    CONF_DISTANCE_ENTITY,
    CONF_HEART_RATE_ENTITY,
    CONF_VITAL_HEARTBEAT_ENTITY,
    CONF_VITAL_STATUS_ENTITY,
    DEFAULT_TOPIC_PREFIX,
    DOMAIN,
)

FRIGATE = "frigate"
# Retained topics arrive at once; this is only how long a silent broker is waited for.
MQTT_WAIT_S = 1.5

# The names the firmware gives its sensors: CheckBaby's own, Seeed's, and the
# ESPHome example. A renamed entity keeps its original name in the registry.
_RADAR_NAMES: dict[str, str] = {
    "vital_status": CONF_VITAL_STATUS_ENTITY,
    "heartbeat": CONF_VITAL_HEARTBEAT_ENTITY,
    "breathing_rate": CONF_BREATH_RATE_ENTITY,
    "real_time_respiratory_rate": CONF_BREATH_RATE_ENTITY,
    "heart_rate": CONF_HEART_RATE_ENTITY,
    "real_time_heart_rate": CONF_HEART_RATE_ENTITY,
    "distance": CONF_DISTANCE_ENTITY,
    "distance_to_detection_object": CONF_DISTANCE_ENTITY,
}


@dataclass(frozen=True)
class Radar:
    """A radar device and the sleep place fields its entities belong to."""

    device_id: str
    name: str
    fields: Mapping[str, str]


@callback
def find_radars(hass: HomeAssistant) -> list[Radar]:
    """Devices that report breathing movement, with their entities mapped to the setup fields."""
    found: dict[str, dict[str, str]] = {}
    for entry in er.async_get(hass).entities.values():
        if entry.domain != "sensor" or entry.platform == DOMAIN or entry.disabled or not entry.device_id:
            continue
        field = _RADAR_NAMES.get(slugify(entry.original_name or ""))
        if field is not None:
            found.setdefault(entry.device_id, {})[field] = entry.entity_id
    devices = dr.async_get(hass)
    radars = []
    for device_id, fields in found.items():
        if CONF_VITAL_STATUS_ENTITY in fields:
            # This firmware decides itself whether someone is in the bed zone.
            fields.pop(CONF_DISTANCE_ENTITY, None)
        elif not {CONF_BREATH_RATE_ENTITY, CONF_DISTANCE_ENTITY} <= fields.keys():
            # A heart rate alone is a fitness tracker, a distance alone a parking sensor.
            continue
        else:
            fields.pop(CONF_VITAL_HEARTBEAT_ENTITY, None)
        device = devices.async_get(device_id)
        name = (device.name_by_user or device.name) if device else None
        radars.append(Radar(device_id, name or device_id, fields))
    return sorted(radars, key=lambda radar: radar.name.casefold())


@callback
def frigate_camera_entities(hass: HomeAssistant) -> dict[str, str]:
    """Frigate's own camera names with their camera entity, from the Frigate integration."""
    cameras: dict[str, str] = {}
    for entry in er.async_get(hass).entities.values():
        if entry.platform != FRIGATE:
            # Not even a string everywhere: some integrations use numbers.
            continue
        kind, _, name = entry.unique_id.partition(":")[2].partition(":")
        if kind == "camera" and name and name != "birdseye" and not entry.disabled:
            cameras[name] = entry.entity_id
    return dict(sorted(cameras.items()))


async def frigate_cameras(hass: HomeAssistant, prefix: str = DEFAULT_TOPIC_PREFIX) -> dict[str, str | None]:
    """Camera names Frigate uses, with the camera entity if it is known.

    Without the Frigate integration the names come from the retained messages
    Frigate leaves at the MQTT broker for every camera.
    """
    cameras: dict[str, str | None] = dict(frigate_camera_entities(hass))
    if cameras or not hass.config_entries.async_loaded_entries("mqtt"):
        return cameras
    from homeassistant.components import mqtt  # noqa: PLC0415 - only needed with MQTT

    names: set[str] = set()

    @callback
    def _received(message: Any) -> None:
        names.add(str(message.topic).split("/")[-3])

    if not mqtt.is_connected(hass):
        return cameras
    unsub = await mqtt.async_subscribe(hass, f"{prefix}/+/detect/state", _received)
    try:
        await asyncio.sleep(MQTT_WAIT_S)
    finally:
        unsub()
    # Home Assistant writes the name of an entity its own way: camera.baby_room for "Baby-Room".
    entities = {name: f"camera.{slugify(name)}" for name in sorted(names)}
    return {name: entity_id if hass.states.get(entity_id) else None for name, entity_id in entities.items()}


@callback
def frigate_present(hass: HomeAssistant) -> bool:
    """True if the Frigate integration is set up."""
    return bool(hass.config_entries.async_entries(FRIGATE))
