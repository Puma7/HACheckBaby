"""Times for CheckBaby: the daily schedule of Monitoring."""

from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import CheckBabyCoordinator
from .entity import CheckBabyEntity
from .models import CheckBabyConfigEntry

# The key is the Settings field, in minutes after midnight.
TIMES: tuple[str, ...] = ("auto_arm_from", "auto_arm_to")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CheckBabyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the times of one child."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(CheckBabyTime(coordinator, field) for field in TIMES)


class CheckBabyTime(CheckBabyEntity, TimeEntity):
    """One time of day, to the minute."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: CheckBabyCoordinator, field: str) -> None:
        """Bind the time to a Settings field."""
        super().__init__(coordinator, field)
        self._field = field

    @property
    def native_value(self) -> time:
        """Return the setting."""
        hour, minute = divmod(int(getattr(self.coordinator.settings, self._field)), 60)
        return time(hour, minute)

    async def async_set_value(self, value: time) -> None:
        """Change the setting."""
        await self.coordinator.async_set_setting(self._field, float(value.hour * 60 + value.minute))
        self.async_write_ha_state()
