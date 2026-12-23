"""Batteries that run out at night: the parents' phones and the sensors of the sleep place.

A phone that switches itself off takes no alarm, and nothing in Home Assistant
says so: its notify service stays, and so does its last battery level.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.util import slugify

from .const import DOMAIN

# A phone at this level may not last the night. Above the other one it is no longer mentioned.
PHONE_LOW = 20.0
PHONE_FINE = 30.0
# Coin cells report a coarse level and last for weeks below this.
SENSOR_LOW = 10.0
# A note that did not go out is tried again after this time.
RETRY_S = 300.0


@dataclass(frozen=True)
class Phone:
    """What the companion app reports about its own battery."""

    name: str
    percent: float
    charging: bool


def _percent(hass: HomeAssistant, entity_id: str) -> float | None:
    state = hass.states.get(entity_id)
    try:
        value = float(state.state) if state else -1.0
    except ValueError:
        return None
    return value if 0 <= value <= 100 else None


@callback
def find_phones(hass: HomeAssistant, services: Iterable[str]) -> dict[str, Phone]:
    """The batteries of the phones behind these notify services, as far as their apps report them."""
    wanted = set(services)
    registry = er.async_get(hass)
    found: dict[str, Phone] = {}
    for entry in hass.config_entries.async_entries("mobile_app"):
        service = f"mobile_app_{slugify(str(entry.data.get('device_name') or entry.title))}"
        if service not in wanted:
            continue
        # The app names its sensors; a watch or a headset has a name of its own.
        prefix = f"{entry.data.get('webhook_id')}_"
        ids = {
            str(one.unique_id).removeprefix(prefix): one.entity_id
            for one in er.async_entries_for_config_entry(registry, entry.entry_id)
        }
        percent = _percent(hass, ids["battery_level"]) if "battery_level" in ids else None
        if percent is None:
            continue
        state = hass.states.get(ids.get("battery_state", ""))
        charging = state is not None and state.state.lower() in ("charging", "full")
        found[service] = Phone(entry.title, percent, charging)
    return found


@callback
def low_sensors(hass: HomeAssistant, entity_ids: Iterable[str]) -> list[str]:
    """Names of the devices behind these entities that report a battery close to its end."""
    registry = er.async_get(hass)
    devices = {
        entry.device_id: entity_id
        for entity_id in entity_ids
        if (entry := registry.async_get(entity_id)) and entry.device_id and entry.platform != DOMAIN
    }
    names: set[str] = set()
    for device_id, used in devices.items():
        for entry in er.async_entries_for_device(registry, device_id):
            if (entry.device_class or entry.original_device_class) != "battery":
                continue
            if entry.domain == "binary_sensor":
                low = (state := hass.states.get(entry.entity_id)) is not None and state.state == STATE_ON
            else:
                percent = _percent(hass, entry.entity_id) if entry.domain == "sensor" else None
                low = percent is not None and percent <= SENSOR_LOW
            if low:
                shown = hass.states.get(used)
                names.add(shown.name if shown else used)
                break
    return sorted(names, key=str.casefold)


class PhoneWatch:
    """Which phones run low, and which of them have been told."""

    def __init__(self) -> None:
        """Start with nothing known."""
        self.low: dict[str, Phone] = {}
        self._told: set[str] = set()
        self._failed: dict[str, float] = {}

    def update(self, phones: Mapping[str, Phone]) -> None:
        """Take the latest levels.

        A phone that does not report right now is not shown as low. But only a
        level shows that it was charged: until then it is not told again.
        """
        known = self.low.keys() | self._told | self._failed.keys()
        self.low = {
            service: phone
            for service, phone in phones.items()
            if not phone.charging and phone.percent <= (PHONE_FINE if service in known else PHONE_LOW)
        }
        charged = phones.keys() - self.low.keys()
        self._told -= charged
        self._failed = {name: at for name, at in self._failed.items() if name not in charged}

    def untold(self, services: Iterable[str], now: float) -> dict[str, Phone]:
        """Those among these phones that run low and are to be told now.

        They count as told from here on, until ``failed`` says otherwise.
        """
        fresh = {
            name: self.low[name] for name in services
            if name in self.low and name not in self._told
            and not (name in self._failed and 0 <= now - self._failed[name] < RETRY_S)
        }
        self._told |= fresh.keys()
        return fresh

    def failed(self, service: str, now: float) -> None:
        """The note did not reach this phone's service: it is due again after a while."""
        self._told.discard(service)
        self._failed[service] = now
