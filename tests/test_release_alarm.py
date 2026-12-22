"""A local alarm CheckBaby switched on is switched off when its child stops (#98)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState, ConfigSubentryData
from homeassistant.core import HomeAssistant, ServiceCall
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import MqttMockHAClient

from custom_components.checkbaby import notifier
from custom_components.checkbaby.const import (
    CONF_CHILD_NAME, CONF_FRIGATE_CAMERA, CONF_HEARTBEAT_BUTTONS, CONF_LOCAL_ALARM, CONF_NOTIFY_SERVICES, DOMAIN, SUBENTRY_PLACE,
)

from .conftest import PARENT_A, SIREN, make_entry
from .test_monitoring import Pushes, _sound, _start


def _siren(hass: HomeAssistant) -> str | None:
    state = hass.states.get(SIREN)
    return state.state if state is not None else None


async def _sounding(hass: HomeAssistant, entry: MockConfigEntry, freezer: FrozenDateTimeFactory) -> None:
    await _start(hass, entry, freezer)
    entry.runtime_data.coordinator.test_alert()
    await _sound(hass, freezer, 80)
    assert _siren(hass) == "on"


async def test_disabling_the_child_switches_the_alarm_off(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory, pushes: Pushes, local_alarm: Pushes, hass_storage: dict[str, Any],
) -> None:
    await _sounding(hass, config_entry, freezer)
    assert await hass.config_entries.async_set_disabled_by(config_entry.entry_id, ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    assert _siren(hass) == "off"
    assert hass_storage[f"{DOMAIN}.{config_entry.entry_id}"]["data"]["pending_outputs"] == []


async def test_deleting_the_child_switches_the_alarm_off(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory, pushes: Pushes, local_alarm: Pushes,
) -> None:
    await _sounding(hass, config_entry, freezer)
    await hass.config_entries.async_remove(config_entry.entry_id)
    await hass.async_block_till_done()
    assert _siren(hass) == "off"


async def test_a_reload_that_fails_leaves_no_alarm_on(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory, pushes: Pushes, local_alarm: Pushes,
) -> None:
    await _sounding(hass, config_entry, freezer)
    with patch("custom_components.checkbaby.CheckBabyCoordinator.async_start", side_effect=RuntimeError):
        await hass.config_entries.async_reload(config_entry.entry_id)
        await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    assert _siren(hass) == "off"


async def test_an_alarm_that_could_not_be_switched_off_is_retried(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory, pushes: Pushes, local_alarm: Pushes, hass_storage: dict[str, Any],
) -> None:
    await _sounding(hass, config_entry, freezer)

    async def broken(call: ServiceCall) -> None:
        raise TimeoutError

    hass.services.async_register("homeassistant", "turn_off", broken)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert _siren(hass) == "on"
    # Remembered, so that the next start or the deletion can still switch it off.
    assert hass_storage[f"{DOMAIN}.{config_entry.entry_id}"]["data"]["pending_outputs"] == [SIREN]

    async def works(call: ServiceCall) -> None:
        hass.states.async_set(SIREN, "off")

    hass.services.async_register("homeassistant", "turn_off", works)
    await hass.config_entries.async_remove(config_entry.entry_id)
    await hass.async_block_till_done()
    assert _siren(hass) == "off"


async def test_a_siren_another_child_still_wants_stays_on(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory,
    pushes: Pushes, local_alarm: Pushes,
) -> None:
    options = {CONF_NOTIFY_SERVICES: [PARENT_A], CONF_LOCAL_ALARM: [SIREN]}
    first = make_entry(options=options)
    second = MockConfigEntry(
        domain=DOMAIN, title="Zweitkind", unique_id="zweitkind",
        data={**first.data, CONF_CHILD_NAME: "Zweitkind"}, options=options,
        subentries_data=[ConfigSubentryData(
            data={CONF_FRIGATE_CAMERA: "zimmer2"}, subentry_type=SUBENTRY_PLACE, title="Bett", unique_id=None,
        )],
    )
    await _start(hass, first, freezer)
    await _start(hass, second, freezer)
    first.runtime_data.coordinator.test_alert()
    second.runtime_data.coordinator.test_alert()
    await _sound(hass, freezer, 80)
    assert _siren(hass) == "on"

    await hass.config_entries.async_remove(first.entry_id)
    await hass.async_block_till_done()
    await _sound(hass, freezer, 4)
    assert _siren(hass) == "on"

    second.runtime_data.coordinator.acknowledge()
    await _sound(hass, freezer, 4)
    assert _siren(hass) == "off"


async def test_switching_off_never_hangs_the_unload() -> None:
    """A device that never answers must not hold up unloading or deleting the entry."""
    async def hang(*args: Any, **kwargs: Any) -> None:
        await asyncio.Event().wait()

    hass = SimpleNamespace(
        data={}, states={SIREN: SimpleNamespace(state="on")}, services=SimpleNamespace(async_call=hang)
    )
    bus = hass.data.setdefault(f"{DOMAIN}_outputs", notifier._Outputs())
    bus.channels[SIREN] = notifier._Channel(managed=True)
    with patch.object(notifier, "_RELEASE_SECONDS", 0.01):
        await notifier.async_switch_off_unwanted(hass, [SIREN, "siren.unknown"])  # type: ignore[arg-type]
    assert bus.channels[SIREN].managed


async def test_an_unloaded_child_still_vetoes_the_shared_heartbeat(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory,
    pushes: Pushes, local_alarm: Pushes,
) -> None:
    """Releasing the alarm must not release the heartbeat veto of a child that is not monitored."""
    options = {CONF_NOTIFY_SERVICES: [PARENT_A], CONF_LOCAL_ALARM: [SIREN], CONF_HEARTBEAT_BUTTONS: ["button.buzzer"]}
    first = make_entry(options=options)
    second = MockConfigEntry(
        domain=DOMAIN, title="Zweitkind", unique_id="zweitkind",
        data={**first.data, CONF_CHILD_NAME: "Zweitkind"}, options=options,
        subentries_data=[ConfigSubentryData(
            data={CONF_FRIGATE_CAMERA: "zimmer2"}, subentry_type=SUBENTRY_PLACE, title="Bett", unique_id=None,
        )],
    )
    await _start(hass, first, freezer)
    await _start(hass, second, freezer)
    await _sound(hass, freezer, 4)
    assert await hass.config_entries.async_unload(first.entry_id)
    assert second.runtime_data.coordinator.notifier.heartbeat_targets(True, True) == []


async def test_an_alarm_somebody_already_switched_off_is_no_longer_ours(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory, pushes: Pushes, local_alarm: Pushes, hass_storage: dict[str, Any],
) -> None:
    await _sounding(hass, config_entry, freezer)
    hass.states.async_set(SIREN, "off")
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert hass_storage[f"{DOMAIN}.{config_entry.entry_id}"]["data"]["pending_outputs"] == []
    # Somebody uses it for something else.
    hass.states.async_set(SIREN, "on")
    await hass.config_entries.async_remove(config_entry.entry_id)
    await hass.async_block_till_done()
    assert _siren(hass) == "on"


async def test_off_does_not_settle_a_switch_on_that_was_never_confirmed(hass: HomeAssistant) -> None:
    """The siren may still be about to report "on"."""
    calls: list[str] = []

    async def record(call: ServiceCall) -> None:
        calls.append(call.service)

    hass.services.async_register("homeassistant", "turn_off", record)
    hass.states.async_set(SIREN, "off")
    bus = hass.data.setdefault(f"{DOMAIN}_outputs", notifier._Outputs())
    bus.channels[SIREN] = notifier._Channel(managed=True, failed=True)
    await notifier.async_switch_off_unwanted(hass, [SIREN])
    assert calls == ["turn_off"]
    assert not bus.channels[SIREN].managed


async def test_two_children_that_stop_at_once_ask_a_failing_siren_only_once(hass: HomeAssistant) -> None:
    calls: list[ServiceCall] = []

    async def record(call: ServiceCall) -> None:
        calls.append(call)
        await asyncio.sleep(0)

    hass.services.async_register("homeassistant", "turn_off", record)
    hass.states.async_set(SIREN, "on")
    bus = hass.data.setdefault(f"{DOMAIN}_outputs", notifier._Outputs())
    bus.channels[SIREN] = notifier._Channel(managed=True)
    await asyncio.gather(*(notifier.async_switch_off_unwanted(hass, [SIREN]) for _ in range(2)))
    assert len(calls) == 1
    assert bus.channels[SIREN].managed
