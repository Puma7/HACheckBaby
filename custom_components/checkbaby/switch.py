"""Switches for CheckBaby: the on/off settings."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import CheckBabyCoordinator
from .entity import CheckBabyEntity
from .models import CheckBabyConfigEntry

# Translation key and the Settings field it switches.
SWITCHES: tuple[tuple[str, str, EntityCategory | None], ...] = (
    ("monitoring", "armed", None),
    ("privacy_mode", "privacy", None),
    ("ai_assessment_enabled", "ai_enabled", EntityCategory.CONFIG),
    ("breathing_alert", "breathing_alert", EntityCategory.CONFIG),
    ("radar_low_rate", "radar_low_rate", EntityCategory.CONFIG),
    ("audio_relay_enabled", "vox_enabled", EntityCategory.CONFIG),
    ("awake_note", "awake_note", EntityCategory.CONFIG),
    ("tired_note", "tired_note", EntityCategory.CONFIG),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CheckBabyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the switches of one child."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities([*(CheckBabySwitch(coordinator, *switch) for switch in SWITCHES), SoothingSwitch(coordinator)])


class CheckBabySwitch(CheckBabyEntity, SwitchEntity):
    """One boolean setting."""

    def __init__(
        self, coordinator: CheckBabyCoordinator, key: str, field: str, category: EntityCategory | None
    ) -> None:
        """Bind the switch to a Settings field."""
        super().__init__(coordinator, key)
        self._field = field
        self._attr_entity_category = category

    @property
    def is_on(self) -> bool:
        """Return the setting."""
        return bool(getattr(self.coordinator.settings, self._field))

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch the setting on."""
        await self.coordinator.async_set_setting(self._field, True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch the setting off."""
        await self.coordinator.async_set_setting(self._field, False)
        self.async_write_ha_state()


class SoothingSwitch(CheckBabyEntity, SwitchEntity):
    """Set by the gentle-soothing blueprint while its sound plays.

    The microphone then hears the sound, not the child: the level does not
    count as noise or a wake-up and the noise floor does not learn it.
    Crying detection is not affected. Off after a restart.
    """

    def __init__(self, coordinator: CheckBabyCoordinator) -> None:
        """Bind to the child."""
        super().__init__(coordinator, "soothing")
        self._attr_entity_category = EntityCategory.CONFIG

    @property
    def is_on(self) -> bool:
        """Return whether the soothing sound is reported as playing."""
        return self.coordinator.soothing

    async def async_turn_on(self, **kwargs: Any) -> None:
        """The soothing sound starts."""
        self.coordinator.set_soothing(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """The soothing sound stopped."""
        self.coordinator.set_soothing(False)
        self.async_write_ha_state()
