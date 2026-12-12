"""End-to-end restore and repair of typed CheckBaby settings."""

from unittest.mock import patch

from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.checkbaby.const import CONF_CRY_ENTITY, DOMAIN
from custom_components.checkbaby.texts import text

from .conftest import make_entry, setup


async def test_restore_warning_is_private_persistent_and_entry_scoped(hass, hass_storage, pushes):
    entry = make_entry(place={CONF_CRY_ENTITY: "binary_sensor.test_cry"})
    key = f"{DOMAIN}.{entry.entry_id}"
    tag = f"{DOMAIN}_settings_{entry.entry_id}"
    hass_storage[key] = {
        "version": 1, "minor_version": 1, "key": key,
        "data": {
            "settings": {"temp_min": 22, "temp_max": 18, "privacy": "sensitive_value", "humidity_min": 40},
            "settings_review": ["humidity_max", "private_key", []],
        },
    }
    with patch("custom_components.checkbaby.coordinator.persistent_notification.async_create") as create:
        await setup(hass, entry)
        c = entry.runtime_data.coordinator
        notice = next(call for call in create.call_args_list if call.kwargs.get("notification_id") == tag)
        message = notice.args[1]
        assert entry.entry_id[-6:] in notice.kwargs["title"]
        assert "sensitive_value" not in message and "private_key" not in message and "Testkind" not in message
        assert c.settings.privacy and c.settings.humidity_min == 40
        pending = ["humidity_max", "privacy", "temp_max", "temp_min"]
        assert all(name in message for name in pending)
        assert c._data_to_save()["settings_review"] == pending
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        c = entry.runtime_data.coordinator
        assert c.settings.privacy and c._data_to_save()["settings_review"] == pending
        assert sum(call.kwargs.get("notification_id") == tag for call in create.call_args_list) >= 2
        for field, value in (("privacy", 0), ("temp_min", "20"), ("armed", 1), ("humidity_max", False)):
            with pytest.raises(HomeAssistantError):
                await c.async_set_setting(field, value)
        assert c.settings.privacy and c._data_to_save()["settings_review"] == pending
        await c.async_set_setting("temp_max", 19.0)
        with pytest.raises(HomeAssistantError):
            await c.async_set_setting("temp_min", 21.0)
        assert (c.settings.temp_min, c.settings.temp_max) == (16.0, 19.0)
        await c.async_set_setting("temp_min", 19.0)
        await c.async_set_setting("humidity_max", 65.0)
        with patch("custom_components.checkbaby.coordinator.persistent_notification.async_dismiss") as dismiss:
            await c.async_set_setting("privacy", True)
            dismiss.assert_any_call(hass, tag)
        assert not c._data_to_save()["settings_review"]


def test_bilingual_review_instructions():
    assert "Privacy" in text("en", "settings_review", fields="privacy")
    assert "Privatsphäre" in text("de", "settings_review", fields="privacy")
