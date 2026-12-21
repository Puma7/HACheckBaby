"""The switch the soothing blueprint sets (#99)."""

from __future__ import annotations

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import MqttMockHAClient

from .conftest import entity_id, state_of
from .test_monitoring import Pushes, _sound, _start


async def test_soothing_switch_masks_the_room_level(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory, pushes: Pushes,
) -> None:
    await _start(hass, config_entry, freezer)
    await _sound(hass, freezer, 60)
    switch = entity_id(hass, config_entry, "switch", "soothing")
    assert state_of(hass, config_entry, "switch", "soothing") == "off"
    await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    assert state_of(hass, config_entry, "switch", "soothing") == "on"
    await _sound(hass, freezer, 20, level=-20.0)
    co = config_entry.runtime_data.coordinator
    assert not co.monitor.signals.loud.active and co.soothing
    await hass.services.async_call("switch", "turn_off", {"entity_id": switch}, blocking=True)
    assert state_of(hass, config_entry, "switch", "soothing") == "off"
    await _sound(hass, freezer, 40, level=-20.0)  # after the tail the level counts again
    assert co.monitor.signals.loud.active
