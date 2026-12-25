"""The setup pages of a sleep place: first what is there, then only its fields."""

from __future__ import annotations

from collections.abc import Mapping
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    CONF_AUDIO_URL,
    CONF_BED_DISTANCE_MAX,
    CONF_BED_DISTANCE_MIN,
    CONF_BED_ZONE,
    CONF_BREATH_RATE_ENTITY,
    CONF_CAMERA_ENTITY,
    CONF_CAREGIVER_STATES,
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
    CONF_PLACE_NAME,
    CONF_PRESENCE_ENTITY,
    CONF_TALK_ENTITY,
    CONF_TEMPERATURE_ENTITY,
    CONF_VITAL_HEARTBEAT_ENTITY,
    CONF_VITAL_STATUS_ENTITY,
    DEFAULT_BED_DISTANCE_MAX,
    DEFAULT_BED_DISTANCE_MIN,
    DEFAULT_TOPIC_PREFIX,
)
from .discovery import Radar, find_radars, frigate_cameras, frigate_present
from .models import parse_states
from .schema_compat import vol
from .texts import text

# Questions of the setup that are not stored themselves.
CONF_EQUIPMENT = "equipment"
CONF_RADAR_DEVICE = "radar_device"

FRIGATE, CAMERA, RADAR, ROOM, EVERYTHING = "frigate", "camera", "radar", "room", "everything"
EQUIPMENT = (FRIGATE, CAMERA, RADAR, ROOM, EVERYTHING)


def entity(domain: str | list[str], *, multiple: bool = False, device_class: str | None = None) -> Any:
    """An entity picker."""
    config = EntitySelectorConfig(domain=domain, multiple=multiple)
    if device_class is not None:
        config["device_class"] = device_class
    return EntitySelector(config)


def _centimetres() -> Any:
    return NumberSelector(
        NumberSelectorConfig(min=0, max=400, step=5, unit_of_measurement="cm", mode=NumberSelectorMode.BOX)
    )


_ROOM_FIELDS: dict[Any, Any] = {
    vol.Optional(CONF_TEMPERATURE_ENTITY): entity("sensor", device_class="temperature"),
    vol.Optional(CONF_HUMIDITY_ENTITY): entity("sensor", device_class="humidity"),
    vol.Optional(CONF_DOOR_ENTITY): entity("binary_sensor"),
    vol.Optional(CONF_TALK_ENTITY): entity("media_player"),
}
_RADAR_FIELDS: dict[Any, Any] = {
    vol.Optional(CONF_VITAL_STATUS_ENTITY): entity("sensor"),
    vol.Optional(CONF_VITAL_HEARTBEAT_ENTITY): entity("sensor"),
    vol.Optional(CONF_BREATH_RATE_ENTITY): entity("sensor"),
    vol.Optional(CONF_HEART_RATE_ENTITY): entity("sensor"),
    vol.Optional(CONF_DISTANCE_ENTITY): entity("sensor"),
}
# Every field, grouped; the groups are folded unless they hold something.
SECTIONS: dict[str, dict[Any, Any]] = {
    "camera": {
        vol.Optional(CONF_FRIGATE_CAMERA): TextSelector(),
        vol.Optional(CONF_CAMERA_ENTITY): entity("camera"),
        vol.Optional(CONF_BED_ZONE): TextSelector(),
        vol.Optional(CONF_PERSON_IS_CAREGIVER, default=False): BooleanSelector(),
        vol.Optional(CONF_AUDIO_URL): TextSelector(),
        vol.Optional(CONF_ENGINE_ID): TextSelector(),
    },
    "sound": {
        vol.Optional(CONF_CRY_ENTITY): entity("binary_sensor"),
        vol.Optional(CONF_LEVEL_ENTITY): entity("sensor"),
        vol.Optional(CONF_MOTION_ENTITY): entity("binary_sensor"),
    },
    "radar": {
        **_RADAR_FIELDS,
        vol.Optional(CONF_BED_DISTANCE_MIN, default=DEFAULT_BED_DISTANCE_MIN): _centimetres(),
        vol.Optional(CONF_BED_DISTANCE_MAX, default=DEFAULT_BED_DISTANCE_MAX): _centimetres(),
    },
    "room": {
        **_ROOM_FIELDS,
        vol.Optional(CONF_PRESENCE_ENTITY): entity(["binary_sensor", "sensor"]),
        vol.Optional(CONF_IN_BED_STATES): TextSelector(),
        vol.Optional(CONF_EMPTY_STATES): TextSelector(),
        vol.Optional(CONF_CAREGIVER_STATES): TextSelector(),
    },
}
# These always hold a value, which says nothing about whether the group is used.
_ALWAYS_SET = frozenset({CONF_BED_DISTANCE_MIN, CONF_BED_DISTANCE_MAX, CONF_PERSON_IS_CAREGIVER})


def everything_schema(values: Mapping[str, Any]) -> Any:
    """All fields in groups; a group in use is unfolded."""
    fields: dict[Any, Any] = {vol.Required(CONF_PLACE_NAME): TextSelector()}
    for name, group in SECTIONS.items():
        used = any(values.get(str(key)) for key in group if str(key) not in _ALWAYS_SET)
        fields[vol.Required(name)] = section(vol.Schema(group), {"collapsed": not used})
    return vol.Schema(fields)


def grouped(values: Mapping[str, Any]) -> dict[str, Any]:
    """Stored values the way the grouped page takes its suggestions."""
    keys = {str(key): name for name, group in SECTIONS.items() for key in group}
    result: dict[str, Any] = {name: {} for name in SECTIONS}
    for key, value in values.items():
        if key in keys:
            result[keys[key]][key] = value
        else:
            result[key] = value
    return result


def flat(user_input: Mapping[str, Any]) -> dict[str, Any]:
    """What the grouped page returned, without the groups."""
    result: dict[str, Any] = {}
    for key, value in user_input.items():
        if isinstance(value, Mapping):
            result.update(value)
        else:
            result[key] = value
    return result


def _overlap(data: Mapping[str, Any]) -> bool:
    """True if one state is in two of the lists."""
    lists = [set(parse_states(data.get(key))) for key in (CONF_IN_BED_STATES, CONF_EMPTY_STATES, CONF_CAREGIVER_STATES)]
    return any(lists[i] & lists[j] for i in range(3) for j in range(i + 1, 3))


# One level of an MQTT topic that is safe to subscribe to: not empty, no
# wildcard, no separator and no whitespace.
MQTT_LEVEL = re.compile(r"[^\s/+#]+")


def validate_place(user_input: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    """Clean sleep place input and report what is missing."""
    stripped = {key: value.strip() if isinstance(value, str) else value for key, value in user_input.items()}
    data = {key: value for key, value in stripped.items() if value not in (None, "")}
    errors: dict[str, str] = {}
    if not str(data.get(CONF_PLACE_NAME, "")).strip():
        errors[CONF_PLACE_NAME] = "name_required"
    if data.get(CONF_ENGINE_ID) and not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", str(data[CONF_ENGINE_ID])):
        errors[CONF_ENGINE_ID] = "bad_engine_id"
    for key in (CONF_FRIGATE_CAMERA, CONF_BED_ZONE):
        # Both become one level of an MQTT topic: a wildcard would listen to every camera.
        if key in data and not MQTT_LEVEL.fullmatch(str(data[key])):
            errors[key] = "bad_mqtt_name"
    has_source = any(
        data.get(key)
        for key in (
            CONF_FRIGATE_CAMERA,
            CONF_CRY_ENTITY,
            CONF_BREATH_RATE_ENTITY,
            CONF_VITAL_STATUS_ENTITY,
            CONF_ENGINE_ID,
        )
    )
    if not has_source:
        # At least one sound or vital source is needed so the monitor watches something.
        errors["base"] = "no_sound_source"
    elif data.get(CONF_DISTANCE_ENTITY) and float(data.get(CONF_BED_DISTANCE_MIN, DEFAULT_BED_DISTANCE_MIN)) >= float(
        data.get(CONF_BED_DISTANCE_MAX, DEFAULT_BED_DISTANCE_MAX)
    ):
        errors[CONF_BED_DISTANCE_MAX] = "bad_distance_window"
    elif str(data.get(CONF_PRESENCE_ENTITY, "")).startswith("sensor.") and not (
        parse_states(data.get(CONF_IN_BED_STATES)) and parse_states(data.get(CONF_EMPTY_STATES))
    ):
        # A sensor has no "on": without both lists every state would mean "unknown".
        errors[CONF_IN_BED_STATES] = "states_required"
    elif _overlap(data):
        errors[CONF_EMPTY_STATES] = "states_overlap"
    elif parse_states(data.get(CONF_CAREGIVER_STATES)) and not str(data.get(CONF_PRESENCE_ENTITY, "")).startswith(
        "sensor."
    ):
        # A binary sensor only knows on and off; "on" as an adult would hide the child in bed.
        errors[CONF_CAREGIVER_STATES] = "caregiver_needs_sensor"
    return data, errors


def validate_everything(user_input: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    """Like `validate_place`, for the grouped page: a folded group cannot show an error, the page can."""
    data, errors = validate_place(flat(user_input))
    shown = {key: error for key, error in errors.items() if key in (CONF_PLACE_NAME, "base")}
    hidden = [error for key, error in errors.items() if key not in shown]
    if hidden:
        # What was typed wrongly comes before what is missing because of it.
        shown["base"] = hidden[0]
    return data, shown


class PlaceWizard:
    """Collects one sleep place over a few short pages."""

    def __init__(self, hass: HomeAssistant, prefix: str = DEFAULT_TOPIC_PREFIX) -> None:
        """Start with nothing known but where Frigate publishes."""
        self._hass = hass
        self._prefix = prefix
        self._equipment: list[str] = []
        self._cameras: dict[str, str | None] | None = None
        self._radars: list[Radar] = []
        self.data: dict[str, Any] = {}

    async def async_equipment_schema(self) -> tuple[Any, dict[str, Any]]:
        """Ask what is there, with what was found already ticked."""
        if self._cameras is None:
            self._cameras = await frigate_cameras(self._hass, self._prefix)
        self._radars = find_radars(self._hass)
        found = {FRIGATE: self._cameras or frigate_present(self._hass), RADAR: self._radars}
        chosen = self._equipment or [name for name, present in found.items() if present]
        options = SelectSelectorConfig(
            options=list(EQUIPMENT), multiple=True, mode=SelectSelectorMode.LIST, translation_key=CONF_EQUIPMENT
        )
        return vol.Schema({vol.Required(CONF_EQUIPMENT, default=[]): SelectSelector(options)}), {CONF_EQUIPMENT: chosen}

    def set_equipment(self, user_input: Mapping[str, Any]) -> dict[str, str]:
        """Take the answer; report if there is nothing to watch with."""
        self._equipment = list(user_input[CONF_EQUIPMENT])
        if not {FRIGATE, CAMERA, RADAR, EVERYTHING}.intersection(self._equipment):
            return {CONF_EQUIPMENT: "choose_equipment"}
        return {}

    @property
    def wants_everything(self) -> bool:
        """True if every field should be shown on one page."""
        return EVERYTHING in self._equipment

    @property
    def wants_room(self) -> bool:
        """True if a page for the sensors of the room follows."""
        return ROOM in self._equipment and not self.wants_everything

    def suggestions(self) -> dict[str, Any]:
        """What was entered already, otherwise what can be known without asking."""
        if self.data:
            return dict(self.data)
        known: dict[str, Any] = {CONF_PLACE_NAME: text(self._hass.config.language, "default_place")}
        if FRIGATE in self._equipment and self._cameras and len(self._cameras) == 1:
            name, camera_entity = next(iter(self._cameras.items()))
            known |= {CONF_FRIGATE_CAMERA: name, CONF_CAMERA_ENTITY: camera_entity}
        if RADAR in self._equipment and len(self._radars) == 1:
            known |= {CONF_RADAR_DEVICE: self._radars[0].device_id}
            if self.wants_everything:
                known |= self._radars[0].fields
        return {key: value for key, value in known.items() if value is not None}

    def place_schema(self) -> Any:
        """Only the fields of the chosen equipment."""
        fields: dict[Any, Any] = {vol.Required(CONF_PLACE_NAME): TextSelector()}
        if FRIGATE in self._equipment:
            fields[vol.Required(CONF_FRIGATE_CAMERA)] = (
                SelectSelector(SelectSelectorConfig(options=list(self._cameras), mode=SelectSelectorMode.LIST))
                if self._cameras
                else TextSelector()
            )
            if not self._cameras or None in self._cameras.values():
                fields[vol.Optional(CONF_CAMERA_ENTITY)] = entity("camera")
        if CAMERA in self._equipment:
            fields.pop(vol.Optional(CONF_CAMERA_ENTITY), None)
            fields[vol.Required(CONF_CAMERA_ENTITY)] = entity("camera")
            fields[vol.Optional(CONF_CRY_ENTITY)] = entity("binary_sensor")
        if RADAR in self._equipment:
            if self._radars:
                options = [SelectOptionDict(value=radar.device_id, label=radar.name) for radar in self._radars]
                fields[vol.Required(CONF_RADAR_DEVICE)] = SelectSelector(
                    SelectSelectorConfig(options=options, mode=SelectSelectorMode.LIST)
                )
            else:
                fields.update(_RADAR_FIELDS)
        return vol.Schema(fields)

    def set_place(self, user_input: Mapping[str, Any]) -> dict[str, str]:
        """Take the short page and fill in what was found."""
        values = dict(user_input)
        chosen = values.get(CONF_RADAR_DEVICE)
        for radar in self._radars:
            if radar.device_id == chosen:
                values |= radar.fields
        camera_entity = (self._cameras or {}).get(values.get(CONF_FRIGATE_CAMERA, ""))
        if camera_entity and not values.get(CONF_CAMERA_ENTITY):
            values[CONF_CAMERA_ENTITY] = camera_entity
        self.data, errors = validate_place(values)
        if FRIGATE in self._equipment and CONF_FRIGATE_CAMERA not in self.data:
            errors = {CONF_FRIGATE_CAMERA: "bad_mqtt_name"}
        return errors

    def set_everything(self, user_input: Mapping[str, Any]) -> dict[str, str]:
        """Take the grouped page."""
        self.data, errors = validate_everything(user_input)
        return errors

    @staticmethod
    def room_schema() -> Any:
        """The sensors around the bed, all optional."""
        return vol.Schema({**_ROOM_FIELDS, vol.Optional(CONF_PRESENCE_ENTITY): entity("binary_sensor")})

    def result(self, room: Mapping[str, Any] | None = None) -> tuple[str, dict[str, Any]]:
        """Name and stored data of the sleep place."""
        data = {**self.data, **(room or {})}
        data.pop(CONF_RADAR_DEVICE, None)
        return str(data.pop(CONF_PLACE_NAME)), data
