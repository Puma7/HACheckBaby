"""Runtime data of a CheckBaby config entry."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry

from .const import (
    CONF_AUDIO_URL,
    CONF_BED_DISTANCE_MAX,
    CONF_BED_DISTANCE_MIN,
    CONF_BED_ZONE,
    CONF_BREATH_RATE_ENTITY,
    CONF_CAREGIVER_STATES,
    CONF_CAMERA_ENTITY,
    CONF_CRY_ENTITY,
    CONF_DISTANCE_ENTITY,
    CONF_DOOR_ENTITY,
    CONF_EMPTY_STATES,
    CONF_ENGINE_ID,
    CONF_FRIGATE_CAMERA,
    CONF_HEART_RATE_ENTITY,
    CONF_HUMIDITY_ENTITY,
    CONF_IN_BED_STATES,
    CONF_LEVEL_ENTITY,
    CONF_MOTION_ENTITY,
    CONF_PERSON_IS_CAREGIVER,
    CONF_PRESENCE_ENTITY,
    CONF_TALK_ENTITY,
    CONF_TEMPERATURE_ENTITY,
    CONF_VITAL_HEARTBEAT_ENTITY,
    CONF_VITAL_STATUS_ENTITY,
    DEFAULT_BED_DISTANCE_MAX,
    DEFAULT_BED_DISTANCE_MIN,
)

if TYPE_CHECKING:
    from .coordinator import CheckBabyCoordinator


def _float(data: Mapping[str, Any], key: str, default: float) -> float:
    try:
        return float(data.get(key, default))
    except (TypeError, ValueError):
        return default


def parse_states(value: Any) -> tuple[str, ...]:
    """Comma-separated state names, compared without case."""
    return tuple(part.strip().lower() for part in str(value or "").split(",") if part.strip())


def _text(data: Mapping[str, Any], key: str) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    text = str(value).strip()
    return text or None


@dataclass(frozen=True, slots=True)
class SleepPlace:
    """One place where the child sleeps, with its camera and sensors."""

    place_id: str
    name: str
    frigate_camera: str | None = None
    camera_entity: str | None = None
    bed_zone: str | None = None
    person_is_caregiver: bool = False
    presence_entity: str | None = None
    door_entity: str | None = None
    temperature_entity: str | None = None
    humidity_entity: str | None = None
    breath_rate_entity: str | None = None
    heart_rate_entity: str | None = None
    vital_status_entity: str | None = None
    vital_heartbeat_entity: str | None = None
    engine_id: str | None = None
    audio_url: str | None = None
    cry_entity: str | None = None
    motion_entity: str | None = None
    level_entity: str | None = None
    distance_entity: str | None = None
    talk_entity: str | None = None
    bed_distance_min_cm: float = DEFAULT_BED_DISTANCE_MIN
    bed_distance_max_cm: float = DEFAULT_BED_DISTANCE_MAX
    in_bed_states: tuple[str, ...] = ()
    empty_states: tuple[str, ...] = ()
    caregiver_states: tuple[str, ...] = ()

    @classmethod
    def from_data(cls, place_id: str, name: str, data: Mapping[str, Any]) -> SleepPlace:
        """Build a sleep place from sub-entry data."""
        return cls(
            place_id=place_id,
            name=name,
            frigate_camera=_text(data, CONF_FRIGATE_CAMERA),
            camera_entity=_text(data, CONF_CAMERA_ENTITY),
            bed_zone=_text(data, CONF_BED_ZONE),
            person_is_caregiver=bool(data.get(CONF_PERSON_IS_CAREGIVER, False)),
            presence_entity=_text(data, CONF_PRESENCE_ENTITY),
            door_entity=_text(data, CONF_DOOR_ENTITY),
            temperature_entity=_text(data, CONF_TEMPERATURE_ENTITY),
            humidity_entity=_text(data, CONF_HUMIDITY_ENTITY),
            breath_rate_entity=_text(data, CONF_BREATH_RATE_ENTITY),
            heart_rate_entity=_text(data, CONF_HEART_RATE_ENTITY),
            vital_status_entity=_text(data, CONF_VITAL_STATUS_ENTITY),
            vital_heartbeat_entity=_text(data, CONF_VITAL_HEARTBEAT_ENTITY),
            engine_id=_text(data, CONF_ENGINE_ID),
            audio_url=_text(data, CONF_AUDIO_URL),
            cry_entity=_text(data, CONF_CRY_ENTITY),
            motion_entity=_text(data, CONF_MOTION_ENTITY),
            level_entity=_text(data, CONF_LEVEL_ENTITY),
            distance_entity=_text(data, CONF_DISTANCE_ENTITY),
            talk_entity=_text(data, CONF_TALK_ENTITY),
            bed_distance_min_cm=_float(data, CONF_BED_DISTANCE_MIN, DEFAULT_BED_DISTANCE_MIN),
            bed_distance_max_cm=_float(data, CONF_BED_DISTANCE_MAX, DEFAULT_BED_DISTANCE_MAX),
            in_bed_states=parse_states(data.get(CONF_IN_BED_STATES)),
            empty_states=parse_states(data.get(CONF_EMPTY_STATES)),
            caregiver_states=parse_states(data.get(CONF_CAREGIVER_STATES)),
        )


@dataclass(slots=True)
class CheckBabyData:
    """What one config entry (one child) holds at runtime."""

    child_name: str
    birth_date: date
    coordinator: CheckBabyCoordinator


type CheckBabyConfigEntry = ConfigEntry[CheckBabyData]
