"""Monitoring switches by itself in Home Assistant: entities, notes and restarts."""

from __future__ import annotations

from datetime import datetime, time
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
import pytest

from custom_components.checkbaby.const import CONF_CRY_ENTITY, CONF_PRESENCE_ENTITY

from .conftest import PARENT_A, PARENT_B, advance, entity_id, make_entry, setup, state_of, turn_on

Pushes = dict[str, list[ServiceCall]]
CRY, BED = "binary_sensor.cry", "binary_sensor.bed"


async def _start(hass: HomeAssistant, freezer: FrozenDateTimeFactory, at: str, *, bed: bool = True) -> Any:
    freezer.move_to(datetime.fromisoformat(at).replace(tzinfo=dt_util.get_default_time_zone()))
    hass.states.async_set(CRY, "off")
    hass.states.async_set(BED, "off")
    entry = make_entry(place={CONF_CRY_ENTITY: CRY, **({CONF_PRESENCE_ENTITY: BED} if bed else {})})
    await setup(hass, entry)
    return entry


async def _choose(hass: HomeAssistant, entry: Any, option: str) -> None:
    target = {"entity_id": entity_id(hass, entry, "select", "auto_arm"), "option": option}
    await hass.services.async_call("select", "select_option", target, blocking=True)
    await hass.async_block_till_done()


def _messages(pushes: Pushes, phone: str = PARENT_A) -> list[str]:
    return [call.data["message"] for call in pushes[phone] if "auto_arm" in call.data["data"].get("tag", "")]


async def test_schedule_from_the_evening_to_the_morning(
    hass: HomeAssistant, pushes: Pushes, freezer: FrozenDateTimeFactory
) -> None:
    entry = await _start(hass, freezer, "2027-03-01 20:29:00")
    until = {"entity_id": entity_id(hass, entry, "time", "auto_arm_to"), "time": time(6, 15)}
    since = {"entity_id": entity_id(hass, entry, "time", "auto_arm_from"), "time": time(20, 30)}
    for data in (since, until):
        await hass.services.async_call("time", "set_value", data, blocking=True)
    assert state_of(hass, entry, "time", "auto_arm_from") == "20:30:00"
    assert state_of(hass, entry, "time", "auto_arm_to") == "06:15:00"
    await _choose(hass, entry, "schedule")
    assert state_of(hass, entry, "switch", "monitoring") == "off"

    await advance(hass, freezer, 70)
    assert state_of(hass, entry, "switch", "monitoring") == "on"
    assert _messages(pushes) == _messages(pushes, PARENT_B) == ["Monitoring of Testkind is on (schedule)."]

    # The decision outlives a restart, also over the end of the scheduled time.
    assert await hass.config_entries.async_unload(entry.entry_id)
    freezer.move_to(datetime(2027, 3, 2, 6, 20, tzinfo=dt_util.get_default_time_zone()))
    assert await hass.config_entries.async_setup(entry.entry_id)
    await advance(hass, freezer, 700, step=10)
    assert state_of(hass, entry, "sensor", "state") == "empty"
    entry.runtime_data.coordinator.acknowledge()  # the interruption
    await advance(hass, freezer, 10)
    assert state_of(hass, entry, "switch", "monitoring") == "off"
    assert _messages(pushes)[-1] == "Monitoring of Testkind is off: the scheduled time is over and Testkind is up."


async def test_switching_off_by_hand_is_respected(
    hass: HomeAssistant, pushes: Pushes, freezer: FrozenDateTimeFactory
) -> None:
    entry = await _start(hass, freezer, "2027-03-01 21:00:00")
    await _choose(hass, entry, "schedule")  # the default times: 19:00 to 7:00
    assert state_of(hass, entry, "switch", "monitoring") == "on"
    switch = {"entity_id": entity_id(hass, entry, "switch", "monitoring")}
    await hass.services.async_call("switch", "turn_off", switch, blocking=True)
    await advance(hass, freezer, 60)
    assert state_of(hass, entry, "switch", "monitoring") == "off"
    assert len(_messages(pushes)) == 1


async def test_in_bed_switches_on(hass: HomeAssistant, pushes: Pushes, freezer: FrozenDateTimeFactory) -> None:
    entry = await _start(hass, freezer, "2027-03-01 13:00:00")
    await _choose(hass, entry, "in_bed")
    await advance(hass, freezer, 60)
    assert state_of(hass, entry, "switch", "monitoring") == "off"
    hass.states.async_set(BED, "on")
    await advance(hass, freezer, 130)
    assert state_of(hass, entry, "switch", "monitoring") == "on"
    assert _messages(pushes) == ["Monitoring of Testkind is on: in bed."]


async def test_privacy_mode_is_never_mistaken_for_monitoring(
    hass: HomeAssistant, pushes: Pushes, freezer: FrozenDateTimeFactory
) -> None:
    entry = await _start(hass, freezer, "2027-03-01 21:00:00")
    await turn_on(hass, entry, "privacy_mode")
    await _choose(hass, entry, "schedule")
    assert "NOTHING is being monitored" in _messages(pushes)[0]
    assert state_of(hass, entry, "switch", "privacy_mode") == "on"  # the family's choice stays


async def test_in_bed_needs_a_bed_sensor(hass: HomeAssistant, pushes: Pushes, freezer: FrozenDateTimeFactory) -> None:
    entry = await _start(hass, freezer, "2027-03-01 13:00:00", bed=False)
    with pytest.raises(HomeAssistantError, match="no sensor that tells"):
        await _choose(hass, entry, "in_bed")
    assert state_of(hass, entry, "select", "auto_arm") == "off"


async def test_the_schedule_cannot_be_empty(hass: HomeAssistant, pushes: Pushes, freezer: FrozenDateTimeFactory) -> None:
    entry = await _start(hass, freezer, "2027-03-01 13:00:00")
    data = {"entity_id": entity_id(hass, entry, "time", "auto_arm_to"), "time": time(19, 0)}
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("time", "set_value", data, blocking=True)
    assert state_of(hass, entry, "time", "auto_arm_to") == "07:00:00"


async def test_a_source_lost_at_the_last_moment_keeps_monitoring_on(
    hass: HomeAssistant, pushes: Pushes, freezer: FrozenDateTimeFactory
) -> None:
    entry = await _start(hass, freezer, "2027-03-02 06:49:00")
    await _choose(hass, entry, "schedule")
    # Up since well before seven: the next look after the end of the schedule may switch off.
    await advance(hass, freezer, 11 * 60 - 2, step=2)
    assert state_of(hass, entry, "switch", "monitoring") == "on"
    hass.states.async_set(CRY, "unavailable")
    await advance(hass, freezer, 60)
    assert state_of(hass, entry, "sensor", "state") == "unknown"
    assert state_of(hass, entry, "switch", "monitoring") == "on"
