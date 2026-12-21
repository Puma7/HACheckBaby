"""A crying, scream, pet or cough ON whose OFF was lost must not outlive its source (#96)."""

from __future__ import annotations

from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import async_fire_mqtt_message
from pytest_homeassistant_custom_component.typing import MqttMockHAClient

from custom_components.checkbaby.const import CONF_BED_ZONE, CONF_CRY_ENTITY, CONF_FRIGATE_CAMERA

from .conftest import CAMERA, advance, make_entry, setup, turn_on
from .test_monitoring import BASE, Pushes, _sound, _start


def _raise_everything(hass: HomeAssistant) -> None:
    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")
    async_fire_mqtt_message(hass, f"{BASE}/audio/yell", "ON")
    async_fire_mqtt_message(hass, f"{BASE}/audio/scream", "ON")
    async_fire_mqtt_message(hass, f"{BASE}/audio/cough", "ON")
    async_fire_mqtt_message(hass, "frigate/crib/cat", "1")


@pytest.mark.parametrize("loss", ["frigate_offline", "mqtt_disconnect"])
async def test_lost_source_forgets_crying_scream_pet_and_cough(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes, loss: str
) -> None:
    entry = make_entry(place={CONF_FRIGATE_CAMERA: CAMERA, CONF_BED_ZONE: "crib"})
    await _start(hass, entry, freezer)
    co = entry.runtime_data.coordinator
    signals = co.monitor.signals
    _raise_everything(hass)
    await _sound(hass, freezer, 2)
    assert signals.crying.active and signals.scream.active and signals.pet_in_bed.active
    assert co.monitor._cough_on_at is not None

    if loss == "frigate_offline":
        async_fire_mqtt_message(hass, "frigate/available", "offline")
        await advance(hass, freezer, 2)
    else:
        with patch.object(co, "_mqtt_connected", return_value=False):
            await advance(hass, freezer, 2)
    assert not (signals.crying.active or signals.scream.active or signals.pet_in_bed.active)
    assert co.monitor._cough_on_at is None

    # Back online: one remembered label must not bring the scream back on its own.
    async_fire_mqtt_message(hass, "frigate/available", "online")
    async_fire_mqtt_message(hass, f"{BASE}/audio/scream", "OFF")
    async_fire_mqtt_message(hass, "frigate/crib/dog", "0")
    await _sound(hass, freezer, 2)
    assert not signals.scream.active and not signals.pet_in_bed.active


async def test_unavailable_cry_sensor_is_not_crying(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={CONF_CRY_ENTITY: "binary_sensor.cam_cry"})
    hass.states.async_set("binary_sensor.cam_cry", "on")
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    await advance(hass, freezer, 4)
    signals = entry.runtime_data.coordinator.monitor.signals
    assert signals.crying.active
    hass.states.async_set("binary_sensor.cam_cry", "unavailable")
    await advance(hass, freezer, 2)
    assert not signals.crying.active
    assert "cry_sensor" in entry.runtime_data.coordinator.data.problems


async def test_crying_reported_for_half_an_hour_needs_confirmation(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={CONF_FRIGATE_CAMERA: CAMERA})
    await _start(hass, entry, freezer)
    co = entry.runtime_data.coordinator
    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")
    await _sound(hass, freezer, 1798)
    assert "crying_stale" not in co.data.problems
    await _sound(hass, freezer, 4)
    assert "crying_stale" in co.data.problems
    assert co.monitor.watchdog.minor("crying_stale")
    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "OFF")
    await _sound(hass, freezer, 2)
    assert "crying_stale" not in co.data.problems
