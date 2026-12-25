"""CheckBaby: a smart baby monitor built on Frigate."""

from __future__ import annotations

from datetime import date
from functools import partial

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .clips import AlertClips
from .const import CONF_BIRTH_DATE, DOMAIN, PLATFORMS
from .coordinator import CheckBabyCoordinator
from .models import CheckBabyConfigEntry, CheckBabyData
from .notifier import async_forget_alerts, async_switch_off_unwanted, detach_outputs, restore_channels
from .panel import async_hide_panel, async_register_view, async_show_panel, async_view_changed
from .relay import async_stop_player, stored_player, stored_stream
from .services import async_register_services

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions and the view's command once, independent of any entry."""
    async_register_services(hass)
    async_register_view(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: CheckBabyConfigEntry) -> bool:
    """Set up one child."""
    raw_birth_date = entry.data[CONF_BIRTH_DATE]
    try:
        birth_date = date.fromisoformat(raw_birth_date)
    except (TypeError, ValueError) as err:
        raise ConfigEntryError(f"Invalid birth date: {raw_birth_date!r}") from err

    # The title is what Home Assistant lets people rename.
    child_name = entry.title
    coordinator = CheckBabyCoordinator(hass, entry, child_name, birth_date)
    entry.runtime_data = CheckBabyData(child_name=child_name, birth_date=birth_date, coordinator=coordinator)
    try:
        await coordinator.async_start()
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        await async_show_panel(hass)
    except Exception:
        # Home Assistant does not unload what was never set up: without this the clock and
        # the subscriptions would go on. What is stored may be all there is, so it stays.
        await coordinator.async_stop(save=False)
        raise
    changed = partial(async_view_changed, hass)
    entry.async_on_unload(coordinator.async_add_listener(changed))
    entry.async_on_unload(entry.async_on_state_change(changed))
    # Options and sleep places are read at start, so any change restarts the entry.
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: CheckBabyConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: CheckBabyConfigEntry) -> bool:
    """Unload one child."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.coordinator.async_stop()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: CheckBabyConfigEntry) -> None:
    """Delete what the entry stored."""
    detach_outputs(hass, entry.entry_id)
    store = Store[dict[str, object]](hass, 1, f"{DOMAIN}.{entry.entry_id}")
    stored = await store.async_load()
    # Normally done on unload; repeat it for an alarm that could not be switched off then,
    # also if this child has not run since the last start.
    restore_channels(hass, stored.get("pending_outputs") if isinstance(stored, dict) else None)
    await async_switch_off_unwanted(hass)
    await AlertClips(hass, entry.entry_id).async_discard()
    player = stored_player(stored)
    if player is not None:
        await async_stop_player(hass, player, stored_stream(stored))
    await async_forget_alerts(hass, entry.entry_id, stored.get("reached") if isinstance(stored, dict) else None)
    await store.async_remove()
    for key in ("no_alert_target", "no_sleep_place", "choose_sleep_place", "mqtt_missing", "function_test_due"):
        ir.async_delete_issue(hass, DOMAIN, f"{key}_{entry.entry_id}")
    async_hide_panel(hass)
    async_view_changed(hass)
