"""Diagnostics for CheckBaby."""

from __future__ import annotations

from dataclasses import asdict
import re
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import (
    CONF_AI_ENTITIES,
    CONF_AUDIO_URL,
    CONF_BABYSITTER_SERVICE,
    CONF_BED_ZONE,
    CONF_BIRTH_DATE,
    CONF_CAMERA_ENTITY,
    CONF_CAREGIVER_STATES,
    CONF_CHILD_NAME,
    CONF_CRITICAL_TTS_SERVICES,
    CONF_CRY_ENTITY,
    CONF_DASHBOARD_PATH,
    CONF_DECISION_KEY,
    CONF_DISTANCE_ENTITY,
    CONF_DOOR_ENTITY,
    CONF_EMPTY_STATES,
    CONF_ENGINE_ID,
    CONF_FRIGATE_CAMERA,
    CONF_HEART_RATE_ENTITY,
    CONF_HEARTBEAT_BUTTONS,
    CONF_HUMIDITY_ENTITY,
    CONF_IN_BED_STATES,
    CONF_INTERNET_ENTITY,
    CONF_LEVEL_ENTITY,
    CONF_LOCAL_ALARM,
    CONF_MOTION_ENTITY,
    CONF_NOTIFY_SERVICES,
    CONF_PRESENCE_ENTITY,
    CONF_SMOKE_ENTITIES,
    CONF_TALK_ENTITY,
    CONF_TEMPERATURE_ENTITY,
    CONF_VITAL_HEARTBEAT_ENTITY,
    CONF_VITAL_STATUS_ENTITY,
    CONF_VOX_PLAYER,
    CONF_BREATH_RATE_ENTITY,
)
from .models import CheckBabyConfigEntry
from .types import ON_DUTY_ALL

_DOMAIN = re.compile(r"[a-z0-9_]+")
# An entity ID inside a sentence, such as the error of an AI task.
_ENTITY_ID = re.compile(rf"\b(?:{'|'.join(sorted(Platform))})\.[a-z0-9_]+", re.IGNORECASE)

TO_REDACT = {
    CONF_DECISION_KEY, CONF_CHILD_NAME, CONF_BIRTH_DATE, CONF_AUDIO_URL, "audio_url", "name", "title", "reason", CONF_DASHBOARD_PATH,
}

# Names that often carry a person's, the child's or a room's name: phones
# ("mobile_app_annas_iphone"), sirens, sensors, Frigate cameras and zones.
# They are replaced by a token that is stable within one file, so a decision
# can still be followed, and entity IDs keep their domain.
PSEUDONYMISE = frozenset({
    CONF_NOTIFY_SERVICES, CONF_BABYSITTER_SERVICE, CONF_CRITICAL_TTS_SERVICES, CONF_LOCAL_ALARM,
    CONF_HEARTBEAT_BUTTONS, CONF_AI_ENTITIES, CONF_VOX_PLAYER, CONF_INTERNET_ENTITY, CONF_SMOKE_ENTITIES,
    CONF_FRIGATE_CAMERA, CONF_CAMERA_ENTITY, CONF_BED_ZONE, CONF_PRESENCE_ENTITY, CONF_DOOR_ENTITY,
    CONF_TEMPERATURE_ENTITY, CONF_HUMIDITY_ENTITY, CONF_BREATH_RATE_ENTITY, CONF_HEART_RATE_ENTITY,
    CONF_VITAL_STATUS_ENTITY, CONF_VITAL_HEARTBEAT_ENTITY, CONF_ENGINE_ID, CONF_CRY_ENTITY, CONF_MOTION_ENTITY,
    CONF_LEVEL_ENTITY, CONF_DISTANCE_ENTITY, CONF_TALK_ENTITY,
    CONF_IN_BED_STATES, CONF_EMPTY_STATES, CONF_CAREGIVER_STATES,
})
# Plain names, not entity IDs: a dot in them carries no domain.
NAMES = frozenset({
    CONF_NOTIFY_SERVICES, CONF_BABYSITTER_SERVICE, CONF_CRITICAL_TTS_SERVICES, CONF_FRIGATE_CAMERA, CONF_BED_ZONE,
    CONF_ENGINE_ID, CONF_IN_BED_STATES, CONF_EMPTY_STATES, CONF_CAREGIVER_STATES,
})


class _Pseudonyms:
    """Replace each distinct name by the same token everywhere in one dump."""

    def __init__(self) -> None:
        self._tokens: dict[str, str] = {}

    def name(self, value: str, *, entity: bool = False) -> str:
        token = self._tokens.setdefault(value, f"redacted_{len(self._tokens) + 1}")
        domain, dot, _ = value.partition(".")
        # Only an entity ID keeps its domain, and only a real one ("siren").
        return f"{domain}.{token}" if entity and dot and _DOMAIN.fullmatch(domain) else token

    def value(self, value: Any, *, entity: bool) -> Any:
        if isinstance(value, str) and value:
            return self.name(value, entity=entity)
        if isinstance(value, (list, tuple)):
            return [self.value(item, entity=entity) for item in value]
        return value

    def sentence(self, text: str) -> str:
        """Replace the entity IDs in a message by the tokens they have elsewhere."""
        return _ENTITY_ID.sub(lambda found: self.name(found[0].lower(), entity=True), text)

    def event(self, event: dict[str, Any]) -> dict[str, Any]:
        """Errors come from other integrations, which often name the entity they are about."""
        return {**event, "error": self.sentence(str(event["error"]))} if "error" in event else event

    def mapping(self, data: dict[str, Any]) -> dict[str, Any]:
        return {
            key: self.value(value, entity=key not in NAMES) if key in PSEUDONYMISE else value
            for key, value in data.items()
        }


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: CheckBabyConfigEntry) -> dict[str, Any]:
    """Return what helps to understand a decision, without the child's or the family's details."""
    coordinator = entry.runtime_data.coordinator
    monitor = coordinator.monitor
    snapshot = asdict(coordinator.data)
    snapshot["state"] = coordinator.data.state.value
    snapshot["level"] = coordinator.data.level.name.lower()
    snapshot["alert_level"] = coordinator.data.alert_level.name.lower()
    snapshot["alert_kind"] = coordinator.data.alert_kind.value if coordinator.data.alert_kind else None
    names = _Pseudonyms()
    settings = coordinator.settings.to_dict()
    if settings.get("on_duty") not in (None, ON_DUTY_ALL):
        settings["on_duty"] = names.name(str(settings["on_duty"]))
    payload = {
        "entry": dict(entry.data),
        "options": names.mapping(dict(entry.options)),
        "places": [names.mapping(asdict(place)) for place in coordinator.places.values()],
        "settings": settings,
        "profile": coordinator.profile.value,
        "snapshot": snapshot,
        "problems": list(monitor.problems),
        "events": [names.event(event) for event in monitor.events],
        "ai_calls_last_hour": coordinator.budget.used(coordinator.runtime_now()),
    }
    redacted: dict[str, Any] = async_redact_data(payload, TO_REDACT)
    return redacted
