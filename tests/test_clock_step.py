"""A wall clock stepped after the start must not skew totals, shown times or the AI budget (#97)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import MqttMockHAClient

from custom_components.checkbaby.ai_policy import Budget
from custom_components.checkbaby.const import DOMAIN

from .conftest import entity_id
from .test_monitoring import Pushes, _sound, _start

STEP = 2 * 3600.0


async def _at_local(freezer: FrozenDateTimeFactory, hour: float) -> None:
    freezer.move_to(dt_util.start_of_local_day(dt_util.now()) + timedelta(hours=hour))


def _step_wall_clock_forward(entry: MockConfigEntry, freezer: FrozenDateTimeFactory) -> None:
    """NTP corrects a clock that was two hours behind when the entry started.

    The test clock moves wall and monotonic time together; the runtime clock
    only counts elapsed time, so take the jump back out of it.
    """
    freezer.tick(STEP)
    entry.runtime_data.coordinator._epoch -= STEP


async def test_shown_times_and_night_totals_follow_the_wall_clock(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory, pushes: Pushes,
) -> None:
    await _at_local(freezer, 19.0)
    await _start(hass, config_entry, freezer)
    co = config_entry.runtime_data.coordinator
    await _sound(hass, freezer, 20 * 60)
    asleep = hass.states.get(entity_id(hass, config_entry, "sensor", "asleep_since"))
    assert asleep is not None
    before_report = co.night_report()["slept_seconds"]

    _step_wall_clock_forward(config_entry, freezer)
    await _sound(hass, freezer, 4)
    shown = hass.states.get(entity_id(hass, config_entry, "sensor", "asleep_since"))
    # The child fell asleep at the same moment; on the corrected wall clock that is two hours later.
    assert shown is not None
    assert dt_util.parse_datetime(shown.state) == dt_util.parse_datetime(asleep.state) + timedelta(seconds=STEP)
    # The night still began at 18:00 on the clock the sleep log uses.
    assert co.night_report()["slept_seconds"] == before_report + 4
    _, evening = co._day_and_night_start()
    assert evening == co._wall_day_and_night()[1] - STEP


async def test_a_reload_after_a_clock_step_is_no_interruption(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory, pushes: Pushes, hass_storage: dict[str, Any],
) -> None:
    await _start(hass, config_entry, freezer)
    _step_wall_clock_forward(config_entry, freezer)
    await _sound(hass, freezer, 4)
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    await _sound(hass, freezer, 4)
    co = config_entry.runtime_data.coordinator
    assert not any(event["type"] == "interruption" for event in co.monitor.events)
    assert hass_storage[f"{DOMAIN}.{config_entry.entry_id}"]["data"]["clock_offset"] == STEP
    # The new run continues the old clock; shown times still use the wall clock.
    assert co.to_wall(co.runtime_now()) == dt_util.utcnow().timestamp()


async def test_a_corrupt_stored_offset_is_ignored(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory, pushes: Pushes, hass_storage: dict[str, Any],
) -> None:
    hass_storage[f"{DOMAIN}.{config_entry.entry_id}"] = {
        "version": 1, "key": f"{DOMAIN}.{config_entry.entry_id}", "data": {"clock_offset": 1e12},
    }
    await _start(hass, config_entry, freezer)
    co = config_entry.runtime_data.coordinator
    assert co.runtime_now() == dt_util.utcnow().timestamp()


def test_reading_the_budget_does_not_free_calls() -> None:
    budget = Budget(per_hour=2)
    budget.record(1000.0)
    budget.record(1100.0)
    # A reader ahead of the runtime clock (the old wall-clock sensor) saw none...
    assert budget.used(1000.0 + 3600.0 + STEP) == 0
    # ...but must not have dropped them: the budget is still spent.
    assert not budget.allow(1200.0)
    assert budget.used(1200.0) == 2
