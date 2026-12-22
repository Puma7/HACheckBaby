"""Who may see a child: whoever may read its state in Home Assistant."""

from __future__ import annotations

from homeassistant.auth.models import User
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .models import CheckBabyConfigEntry


def readable_entry(hass: HomeAssistant, user: User, entry_id: str) -> CheckBabyConfigEntry | None:
    """The running child with this id, if the user may see it."""
    return permitted_entry(hass, user, entry_id, POLICY_READ)


def permitted_entry(hass: HomeAssistant, user: User, entry_id: str, policy: str) -> CheckBabyConfigEntry | None:
    """The running child with this id, if the user has this right to its state."""
    entry: CheckBabyConfigEntry | None = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
        return None
    state = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry_id}_state")
    return entry if state is not None and user.permissions.check_entity(state, policy) else None
