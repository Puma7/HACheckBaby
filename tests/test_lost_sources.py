"""Every configured entity that drops out is named, and its last word is not taken back (#119, #120)."""

from __future__ import annotations

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_mqtt_message
from pytest_homeassistant_custom_component.typing import MqttMockHAClient

from custom_components.checkbaby.const import (
    CONF_CRY_ENTITY,
    CONF_ENGINE_ID,
    CONF_FRIGATE_CAMERA,
    CONF_HUMIDITY_ENTITY,
    CONF_INTERNET_ENTITY,
    CONF_MOTION_ENTITY,
    CONF_NOTIFY_SERVICES,
    CONF_PRESENCE_ENTITY,
    CONF_SMOKE_ENTITIES,
    CONF_TEMPERATURE_ENTITY,
)
from custom_components.checkbaby.monitor import Monitor
from custom_components.checkbaby.types import AlertKind

from .conftest import CAMERA, PARENT_A, advance, entity_id, make_entry, setup, state_of, turn_on
from .test_monitoring import Pushes, _engine_frame, _sound, _start

CRY = "binary_sensor.cry"
SMOKE = ["binary_sensor.smoke_hall", "binary_sensor.smoke_room"]
# Entity, a value of a room where nothing is wrong, and the name of the problem.
SOURCES = {
    "sensor.temperature": ("20.5", "temperature_sensor"),
    "sensor.humidity": ("48", "humidity_sensor"),
    "binary_sensor.bed": ("on", "presence_sensor"),
    "binary_sensor.motion": ("off", "motion_sensor"),
    "binary_sensor.internet": ("on", "internet_sensor"),
}


def _entry() -> MockConfigEntry:
    return make_entry(
        place={
            CONF_CRY_ENTITY: CRY,
            CONF_TEMPERATURE_ENTITY: "sensor.temperature",
            CONF_HUMIDITY_ENTITY: "sensor.humidity",
            CONF_PRESENCE_ENTITY: "binary_sensor.bed",
            CONF_MOTION_ENTITY: "binary_sensor.motion",
        },
        options={
            CONF_NOTIFY_SERVICES: [PARENT_A],
            CONF_INTERNET_ENTITY: "binary_sensor.internet",
            CONF_SMOKE_ENTITIES: SMOKE,
        },
    )


def _report(hass: HomeAssistant, **values: str) -> None:
    """All sources report; `values` names the exceptions by object ID."""
    hass.states.async_set(CRY, "off")
    for detector in SMOKE:
        hass.states.async_set(detector, "off")
    for source, (value, _) in SOURCES.items():
        hass.states.async_set(source, values.get(source.partition(".")[2], value))


async def _watch(hass: HomeAssistant, entry: MockConfigEntry) -> Monitor:
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    monitor: Monitor = entry.runtime_data.coordinator.monitor
    return monitor


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("how", ["unavailable", "unknown", "removed"])
async def test_a_lost_entity_is_a_minor_problem_until_it_is_back(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes, source: str, how: str
) -> None:
    _report(hass)
    monitor = await _watch(hass, _entry())
    await advance(hass, freezer, 4)
    assert monitor.problems == [] and monitor.watchdog.ready(monitor.state_since + 10)
    value, problem = SOURCES[source]
    if how == "removed":
        hass.states.async_remove(source)
    else:
        hass.states.async_set(source, how)
    await advance(hass, freezer, 4)
    assert monitor.problems == [problem]
    assert monitor.serious_problems() == []
    hass.states.async_set(source, value)
    await advance(hass, freezer, 4)
    assert monitor.problems == []


async def test_the_function_test_does_not_pass_with_a_lost_entity(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    _report(hass, temperature="unavailable")
    entry = _entry()
    monitor = await _watch(hass, entry)
    await hass.services.async_call(
        "button", "press", {"entity_id": entity_id(hass, entry, "button", "function_test")}, blocking=True
    )
    await advance(hass, freezer, 310)
    assert monitor.function_test.last_run is not None
    assert monitor.function_test.last_steps["no_problems"] is False


async def test_an_entity_that_is_still_unknown_after_the_start_is_no_problem_yet(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    _report(hass, **dict.fromkeys((source.partition(".")[2] for source in SOURCES), "unknown"))
    monitor = await _watch(hass, _entry())
    await advance(hass, freezer, 60)
    assert monitor.problems == []
    await advance(hass, freezer, 90)
    assert monitor.problems == sorted(problem for _, problem in SOURCES.values())


async def test_losing_everything_clears_no_alert_and_lets_nobody_fall_asleep(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """The replay of #119."""
    _report(hass, temperature="30", internet="off", motion="on")
    entry = _entry()
    monitor = await _watch(hass, entry)
    await advance(hass, freezer, 700, step=5)
    assert state_of(hass, entry, "sensor", "state") == "awake"
    assert {AlertKind.CLIMATE, AlertKind.INTERNET_DOWN} <= monitor.alerts.active.keys()
    for source in SOURCES:
        hass.states.async_set(source, "unavailable")
    await advance(hass, freezer, 3600, step=10)
    assert state_of(hass, entry, "sensor", "state") == "awake"
    assert state_of(hass, entry, "binary_sensor", "motion") == "off"
    assert {AlertKind.CLIMATE, AlertKind.INTERNET_DOWN} <= monitor.alerts.active.keys()
    assert monitor.problems == sorted(problem for _, problem in SOURCES.values())
    _report(hass)
    await advance(hass, freezer, 320)
    assert state_of(hass, entry, "sensor", "state") == "asleep"
    assert monitor.alerts.active == {} and monitor.problems == []


async def test_a_smoke_alarm_does_not_end_because_the_detector_is_gone(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    _report(hass)
    entry = _entry()
    monitor = await _watch(hass, entry)
    hass.states.async_set(SMOKE[0], "on")
    await advance(hass, freezer, 2)
    hass.states.async_set(SMOKE[0], "unavailable")
    await advance(hass, freezer, 60)
    assert AlertKind.SMOKE in monitor.alerts.active

    # Nor does a restart end it: any detector that does not answer may be the one.
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    monitor = entry.runtime_data.coordinator.monitor
    await advance(hass, freezer, 60)
    assert AlertKind.SMOKE in monitor.alerts.active
    hass.states.async_set(SMOKE[0], "off")
    await advance(hass, freezer, 2)
    assert AlertKind.SMOKE not in monitor.alerts.active
    # The other one was silent only after its last word was "off".
    hass.states.async_set(SMOKE[1], "unavailable")
    await advance(hass, freezer, 4)
    assert AlertKind.SMOKE not in monitor.alerts.active


async def test_the_engine_stands_in_for_a_lost_movement_sensor(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    hass.states.async_set(CRY, "off")
    hass.states.async_set("binary_sensor.motion", "off")
    entry = make_entry(
        place={CONF_CRY_ENTITY: CRY, CONF_MOTION_ENTITY: "binary_sensor.motion", CONF_ENGINE_ID: "crib"},
        options={CONF_NOTIFY_SERVICES: [PARENT_A]},
    )
    monitor = await _watch(hass, entry)
    async_fire_mqtt_message(hass, "checkbaby/engine/crib/availability", "online")

    async def engine(status: str) -> None:
        async_fire_mqtt_message(hass, "checkbaby/engine/crib/state", _engine_frame(status))
        await advance(hass, freezer, 2)

    await engine("gross_motion")
    # The sensor made for it decides as long as it reports.
    assert monitor.signals.motion.active is False
    hass.states.async_set("binary_sensor.motion", "unavailable")
    await engine("gross_motion")
    assert monitor.signals.motion.active is True
    await engine("no_motion")
    assert monitor.signals.motion.active is False and not monitor.signals.motion.lost
    async_fire_mqtt_message(hass, "checkbaby/engine/crib/availability", "offline")
    await advance(hass, freezer, 2)
    assert monitor.signals.motion.lost


async def test_an_engine_that_only_sees_large_movement_is_a_problem_of_the_breathing_alert(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """The replay of #120: 10 minutes of gross_motion, then no_motion."""
    entry = make_entry(place={CONF_FRIGATE_CAMERA: CAMERA, CONF_ENGINE_ID: "crib"})
    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "breathing_alert")
    monitor: Monitor = entry.runtime_data.coordinator.monitor
    async_fire_mqtt_message(hass, "checkbaby/engine/crib/availability", "online")

    async def engine(status: str, seconds: int) -> None:
        for _ in range(0, seconds, 4):
            rate = 40.0 if status == "periodic" else None
            async_fire_mqtt_message(hass, "checkbaby/engine/crib/state", _engine_frame(status, rate))
            await _sound(hass, freezer, 4)

    await engine("gross_motion", 580)
    assert "breathing_unjudged" not in monitor.problems
    await engine("gross_motion", 40)
    assert monitor.serious_problems() == ["breathing_unjudged"]
    await engine("no_motion", 60)
    assert monitor.serious_problems() == ["breathing_unjudged"]
    assert AlertKind.MONITORING_FAILURE in monitor.alerts.active
    await engine("periodic", 20)
    assert monitor.problems == []
