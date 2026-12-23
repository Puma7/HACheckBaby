"""Phones and sensors whose battery runs out are mentioned while somebody can still act."""

from __future__ import annotations

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.checkbaby.batteries import find_phones, low_sensors
from custom_components.checkbaby.const import (
    CONF_BABYSITTER_SERVICE,
    CONF_CRY_ENTITY,
    CONF_DOOR_ENTITY,
    CONF_NOTIFY_SERVICES,
    CONF_SMOKE_ENTITIES,
)
from custom_components.checkbaby.types import Mode

from .conftest import PARENT_A, PARENT_B, advance, make_entry, setup, turn_on
from .test_monitoring import Pushes


def _phone(hass: HomeAssistant, name: str, level: str, state: str = "discharging") -> None:
    """A phone as the companion app registers it."""
    entry = hass.config_entries.async_entries("mobile_app")
    known = next((one for one in entry if one.title == name), None)
    if known is None:
        known = MockConfigEntry(domain="mobile_app", title=name, data={"device_name": name, "webhook_id": f"hook-{name}"})
        known.add_to_hass(hass)
    registry = er.async_get(hass)
    for key, value in (("battery_level", level), ("battery_state", state), ("watch-battery_level", "3")):
        entity = registry.async_get_or_create(
            "sensor", "mobile_app", f"hook-{name}_{key}", config_entry=known, suggested_object_id=f"{name}_{key}",
        )
        hass.states.async_set(entity.entity_id, value)


def _device_sensor(hass: HomeAssistant, name: str, *batteries: tuple[str, str, str]) -> str:
    """A device with a sensor that is used, and its battery entities: domain, device class, state."""
    entry = MockConfigEntry(domain="zha", title=name)
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={("zha", name)})
    registry = er.async_get(hass)
    used = registry.async_get_or_create("binary_sensor", "zha", f"{name}-main", device_id=device.id, suggested_object_id=name)
    hass.states.async_set(used.entity_id, "off", {"friendly_name": name.title()})
    for number, (domain, device_class, state) in enumerate(batteries):
        battery = registry.async_get_or_create(
            domain, "zha", f"{name}-{number}", device_id=device.id, original_device_class=device_class,
        )
        if state:
            hass.states.async_set(battery.entity_id, state)
    return used.entity_id


def _notes(pushes: Pushes, phone: str) -> list[str]:
    return [call.data["message"] for call in pushes[phone] if "%" in call.data["message"]]


async def test_a_phone_on_duty_that_runs_low_is_told_once(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    _phone(hass, "Parent A", "19")
    _phone(hass, "Parent B", "80")
    entry = make_entry()
    await setup(hass, entry)
    await advance(hass, freezer, 4)
    coordinator = entry.runtime_data.coordinator
    assert _notes(pushes, PARENT_A) == []  # nothing is being monitored
    assert [item["text"] for item in coordinator.overview("en")["todo"] if item["key"] == "charge"] == [
        "Parent A has 19 % left. Once it is empty, no alert reaches it."
    ]

    await turn_on(hass, entry, "monitoring")
    await advance(hass, freezer, 4)
    assert _notes(pushes, PARENT_A) == [
        "This phone has 19 % battery left. Charge it, so that alerts for Testkind reach you."
    ]
    _phone(hass, "Parent A", "12")
    await advance(hass, freezer, 180)
    assert len(_notes(pushes, PARENT_A)) == 1 and _notes(pushes, PARENT_B) == []

    # On the charger it is no topic any more; the next time it is a new one.
    _phone(hass, "Parent A", "15", "Charging")
    await advance(hass, freezer, 62)
    assert not coordinator.phone_watch.low
    _phone(hass, "Parent A", "18", "Not Charging")
    await advance(hass, freezer, 62)
    assert len(_notes(pushes, PARENT_A)) == 2


async def test_only_the_phone_on_duty_is_told_and_nobody_in_privacy_mode(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    _phone(hass, "Parent A", "10")
    _phone(hass, "Parent B", "10")
    entry = make_entry()
    await setup(hass, entry)
    entry.runtime_data.coordinator.settings.on_duty = PARENT_B
    entry.runtime_data.coordinator.settings.privacy = True
    await turn_on(hass, entry, "monitoring")
    await advance(hass, freezer, 62)
    assert _notes(pushes, PARENT_A) == _notes(pushes, PARENT_B) == []
    entry.runtime_data.coordinator.settings.privacy = False
    await advance(hass, freezer, 4)
    assert _notes(pushes, PARENT_A) == [] and len(_notes(pushes, PARENT_B)) == 1


async def test_a_level_around_the_limit_is_one_topic(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry()
    _phone(hass, "Parent A", "20")
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    for level in ("21", "20", "25", "19"):
        _phone(hass, "Parent A", level)
        await advance(hass, freezer, 62)
    assert len(_notes(pushes, PARENT_A)) == 1


async def test_a_phone_that_reports_nothing_for_a_while_is_not_told_again(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """Its app reloads, or Home Assistant waits for its next report."""
    _phone(hass, "Parent A", "18")
    entry = make_entry()
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    for level in ("18", "unavailable", "25", "unknown", "17"):
        _phone(hass, "Parent A", level)
        await advance(hass, freezer, 62)
        assert bool(entry.runtime_data.coordinator.phone_watch.low) is level.isdigit()
    assert len(_notes(pushes, PARENT_A)) == 1
    for level in ("80", "17"):
        _phone(hass, "Parent A", level)
        await advance(hass, freezer, 62)
    assert len(_notes(pushes, PARENT_A)) == 2


async def test_the_babysitter_is_told_as_well(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    _phone(hass, "Parent B", "15")
    entry = make_entry(options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_BABYSITTER_SERVICE: [PARENT_B]})
    await setup(hass, entry)
    coordinator = entry.runtime_data.coordinator
    coordinator.settings.on_duty = PARENT_A
    await turn_on(hass, entry, "monitoring")
    await advance(hass, freezer, 62)
    assert _notes(pushes, PARENT_B) == []
    await coordinator.async_set_setting("mode", Mode.BABYSITTER)
    await advance(hass, freezer, 62)
    assert len(_notes(pushes, PARENT_B)) == 1


async def test_a_note_that_did_not_arrive_is_sent_again(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """The app's service is briefly missing, for example while it reloads."""
    _phone(hass, "Parent A", "19")
    entry = make_entry()
    await setup(hass, entry)
    hass.services.async_remove("notify", PARENT_A)
    await turn_on(hass, entry, "monitoring")
    await advance(hass, freezer, 4)
    pushes[PARENT_A] = async_mock_service(hass, "notify", PARENT_A)
    await advance(hass, freezer, 240)
    assert _notes(pushes, PARENT_A) == []  # not every two seconds
    _phone(hass, "Parent A", "15")
    await advance(hass, freezer, 120)
    assert _notes(pushes, PARENT_A) == [
        "This phone has 15 % battery left. Charge it, so that alerts for Testkind reach you."
    ]
    await advance(hass, freezer, 700)
    assert len(_notes(pushes, PARENT_A)) == 1


@pytest.mark.parametrize("level", ["unknown", "unavailable", "-1", "nan", "250"])
async def test_a_phone_without_a_level_is_not_judged(hass: HomeAssistant, level: str) -> None:
    _phone(hass, "Parent A", level)
    MockConfigEntry(domain="mobile_app", title="Parent B", data={"device_name": "Parent B"}).add_to_hass(hass)
    assert find_phones(hass, [PARENT_A, PARENT_B, "parents"]) == {}


async def test_phones_that_get_no_alerts_are_left_out(hass: HomeAssistant) -> None:
    _phone(hass, "Parent A", "50")
    _phone(hass, "Old tablet", "5")
    assert list(find_phones(hass, [PARENT_A])) == [PARENT_A]


async def test_sensors_with_an_almost_empty_battery(hass: HomeAssistant) -> None:
    used = [
        _device_sensor(hass, "door", ("sensor", "battery", "8")),
        _device_sensor(hass, "thermometer", ("binary_sensor", "battery", "on"), ("sensor", "battery", "50")),
        _device_sensor(hass, "bed", ("sensor", "battery", "11"), ("sensor", "temperature", "5")),
        _device_sensor(hass, "smoke", ("sensor", "battery", "unknown"), ("binary_sensor", "battery", "off")),
        _device_sensor(hass, "radar", ("sensor", "battery", ""), ("select", "battery", "3")),
        "binary_sensor.not_registered",
    ]
    assert low_sensors(hass, used) == ["Door", "Thermometer"]
    hass.states.async_remove(used[0])
    assert low_sensors(hass, used) == [used[0], "Thermometer"]


async def test_the_page_names_sensors_of_the_place_and_smoke_detectors(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    door = _device_sensor(hass, "door", ("sensor", "battery", "4"))
    smoke = _device_sensor(hass, "smoke", ("binary_sensor", "battery", "on"))
    _device_sensor(hass, "kitchen", ("sensor", "battery", "1"))
    entry = make_entry(place={CONF_DOOR_ENTITY: door}, options={CONF_SMOKE_ENTITIES: [smoke]})
    await setup(hass, entry)
    await advance(hass, freezer, 4)
    todo = entry.runtime_data.coordinator.overview("de")["todo"]
    assert [item["text"] for item in todo if item["key"] == "batteries"] == ["Fast leer: Door, Smoke."]


async def test_another_sleep_place_shows_its_own_sensors_at_once(hass: HomeAssistant, pushes: Pushes) -> None:
    door = _device_sensor(hass, "door", ("sensor", "battery", "4"))
    entry = make_entry(places=[("Crib", {CONF_DOOR_ENTITY: door}), ("Pram", {CONF_CRY_ENTITY: "binary_sensor.cry"})])
    await setup(hass, entry)
    coordinator = entry.runtime_data.coordinator
    assert coordinator.low_sensors == ["Door"]
    await coordinator.async_set_setting("active_place", list(coordinator.places)[1])
    assert coordinator.low_sensors == []
