"""Alerts across dropouts and reloads, through the coordinator (#116, #117, #126)."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_mqtt_message,
    async_mock_service,
)
from pytest_homeassistant_custom_component.typing import MqttMockHAClient

from custom_components.checkbaby.alerts import Alert
from custom_components.checkbaby.const import CONF_CRY_ENTITY, CONF_FRIGATE_CAMERA, CONF_VITAL_STATUS_ENTITY, DOMAIN
from custom_components.checkbaby.types import AlertKind, AlertLevel

from .conftest import CAMERA, PARENT_A, PARENT_B, SIREN, advance, make_entry, setup, state_of, turn_on
from .test_monitoring import BASE, Pushes, _sound, _start

CRY = "binary_sensor.cry"


def _alert(entry: MockConfigEntry, kind: AlertKind) -> Alert | None:
    return entry.runtime_data.coordinator.monitor.alerts.active.get(kind)


def _siren_on(hass: HomeAssistant) -> bool:
    state = hass.states.get(SIREN)
    return state is not None and state.state == "on"


async def test_short_mqtt_dropout_does_not_silence_a_crying_alert(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes,
    local_alarm: Pushes,
) -> None:
    entry = make_entry(place={CONF_FRIGATE_CAMERA: CAMERA})
    await _start(hass, entry, freezer)
    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")
    await _sound(hass, freezer, 240)
    assert _siren_on(hass)
    with patch.object(entry.runtime_data.coordinator, "_mqtt_connected", return_value=False):
        await advance(hass, freezer, 4)
    async_fire_mqtt_message(hass, "frigate/available", "online")
    await _sound(hass, freezer, 120, level=-18)
    crying = _alert(entry, AlertKind.CRYING)
    assert crying is not None and crying.level is AlertLevel.CRITICAL and _siren_on(hass)

    # The end that Frigate reports still ends it after the usual quiet minute.
    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "OFF")
    await _sound(hass, freezer, 64)
    assert _alert(entry, AlertKind.CRYING) is None and not _siren_on(hass)


async def test_crying_sensor_dropout_continues_the_incident(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes, local_alarm: Pushes
) -> None:
    entry = make_entry(place={CONF_CRY_ENTITY: "binary_sensor.cry"})
    hass.states.async_set("binary_sensor.cry", "off")
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    hass.states.async_set("binary_sensor.cry", "on")
    await advance(hass, freezer, 240)
    hass.states.async_set("binary_sensor.cry", "unavailable")
    await advance(hass, freezer, 20)
    assert not entry.runtime_data.coordinator.monitor.signals.crying.active
    assert _alert(entry, AlertKind.CRYING) is not None and _siren_on(hass)
    hass.states.async_set("binary_sensor.cry", "on")
    await advance(hass, freezer, 4)
    crying = _alert(entry, AlertKind.CRYING)
    assert crying is not None and crying.level is AlertLevel.CRITICAL and _siren_on(hass)
    hass.states.async_set("binary_sensor.cry", "off")
    await advance(hass, freezer, 64)
    assert _alert(entry, AlertKind.CRYING) is None


async def test_frigate_failing_after_an_acknowledged_radar_failure_is_told(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes,
    local_alarm: Pushes,
) -> None:
    entry = make_entry(place={CONF_FRIGATE_CAMERA: CAMERA, CONF_VITAL_STATUS_ENTITY: "sensor.radar"})
    hass.states.async_set("sensor.radar", "periodic")
    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "breathing_alert")
    hass.states.async_set("sensor.radar", "unavailable")
    await _sound(hass, freezer, 320)
    entry.runtime_data.coordinator.acknowledge()
    await _sound(hass, freezer, 4)
    before = len(pushes[PARENT_A])
    async_fire_mqtt_message(hass, "frigate/available", "offline")
    await advance(hass, freezer, 4)
    assert "Frigate" in pushes[PARENT_A][before].data["message"]
    assert state_of(hass, entry, "binary_sensor", "alert_active") == "on"


async def test_reload_does_not_alarm_again_for_an_acknowledged_failure(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes,
    local_alarm: Pushes,
) -> None:
    entry = make_entry(place={CONF_FRIGATE_CAMERA: CAMERA})
    await _start(hass, entry, freezer)
    async_fire_mqtt_message(hass, "frigate/available", "offline")
    await advance(hass, freezer, 310)
    entry.runtime_data.coordinator.acknowledge()
    await advance(hass, freezer, 4)
    before = len(pushes[PARENT_A])
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await advance(hass, freezer, 20)
    async_fire_mqtt_message(hass, "frigate/available", "offline")
    await advance(hass, freezer, 400)
    failure = _alert(entry, AlertKind.MONITORING_FAILURE)
    assert failure is not None and failure.acked and failure.level is AlertLevel.CRITICAL
    assert not [call for call in pushes[PARENT_A][before:] if call.data["message"] != "clear_notification"]


async def test_a_warning_reaches_the_other_phone_when_the_one_on_duty_is_gone(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """A phone that was renamed in the app keeps "on duty", but its service has a new name."""
    hass.states.async_set(CRY, "off")
    entry = make_entry(place={CONF_CRY_ENTITY: CRY})
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    await entry.runtime_data.coordinator.async_set_setting("on_duty", PARENT_A)
    hass.services.async_remove("notify", PARENT_A)
    hass.states.async_set(CRY, "on")
    await advance(hass, freezer, 40)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert any("crying" in call.data["message"] for call in pushes[PARENT_B])


async def test_a_warning_from_the_start_reaches_a_phone_that_comes_later(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, hass_storage: dict[str, Any]
) -> None:
    """The companion app loads after CheckBaby; "was interrupted" is raised before that."""
    hass.states.async_set(CRY, "off")
    entry = make_entry(place={CONF_CRY_ENTITY: CRY})
    key = f"{DOMAIN}.{entry.entry_id}"
    hass_storage[key] = {
        "version": 1, "minor_version": 1, "key": key,
        "data": {"settings": {"armed": True}, "last_alive": dt_util.utcnow().timestamp() - 7200},
    }
    hass.set_state(CoreState.starting)
    await setup(hass, entry)
    await hass.async_block_till_done(wait_background_tasks=True)
    phone = async_mock_service(hass, "notify", PARENT_A)
    async_mock_service(hass, "notify", PARENT_B)
    hass.set_state(CoreState.running)
    await advance(hass, freezer, 10)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(phone) == 1
