"""Config flow for CheckBaby: the child, its sleep places and who is told."""

from __future__ import annotations

from collections.abc import Callable
import re
from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    DateSelector,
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
from homeassistant.util import slugify

from .const import (
    CONF_ACKNOWLEDGED,
    CONF_AI_BUDGET,
    CONF_AI_CONSENT,
    CONF_AI_ENTITIES,
    CONF_AUDIO_URL,
    CONF_BABYSITTER_SERVICE,
    CONF_BED_DISTANCE_MAX,
    CONF_BED_DISTANCE_MIN,
    CONF_BED_ZONE,
    CONF_BIRTH_DATE,
    CONF_BREATH_RATE_ENTITY,
    CONF_CAMERA_ENTITY,
    CONF_CAREGIVER_STATES,
    CONF_CHILD_NAME,
    CONF_CRITICAL_TTS_SERVICES,
    CONF_CRY_ENTITY,
    CONF_DASHBOARD_PATH,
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
    CONF_PERSON_IS_CAREGIVER,
    CONF_PLACE_NAME,
    CONF_PRESENCE_ENTITY,
    CONF_PUSH_IMAGE,
    CONF_SMOKE_ENTITIES,
    CONF_TEMPERATURE_ENTITY,
    CONF_TOPIC_PREFIX,
    CONF_VITAL_HEARTBEAT_ENTITY,
    CONF_VITAL_STATUS_ENTITY,
    CONF_VOX_PLAYER,
    DEFAULT_AI_BUDGET,
    DEFAULT_BED_DISTANCE_MAX,
    DEFAULT_BED_DISTANCE_MIN,
    DEFAULT_DASHBOARD_PATH,
    DEFAULT_TOPIC_PREFIX,
    DOMAIN,
    SUBENTRY_PLACE,
)
from .models import parse_states
from .notifier import as_list
from .schema_compat import vol


def _entity(domain: str | list[str], *, multiple: bool = False, device_class: str | None = None) -> Any:
    config = EntitySelectorConfig(domain=domain, multiple=multiple)
    if device_class is not None:
        config["device_class"] = device_class
    return EntitySelector(config)


def _centimetres() -> Any:
    return NumberSelector(
        NumberSelectorConfig(min=0, max=400, step=5, unit_of_measurement="cm", mode=NumberSelectorMode.BOX)
    )


USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_CHILD_NAME): TextSelector(),
        vol.Required(CONF_BIRTH_DATE): DateSelector(),
    }
)
DISCLAIMER_SCHEMA = vol.Schema({vol.Required(CONF_ACKNOWLEDGED, default=False): BooleanSelector()})
PLACE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_PLACE_NAME): TextSelector(),
        vol.Optional(CONF_FRIGATE_CAMERA): TextSelector(),
        vol.Optional(CONF_CAMERA_ENTITY): _entity("camera"),
        vol.Optional(CONF_BED_ZONE): TextSelector(),
        vol.Optional(CONF_DOOR_ENTITY): _entity("binary_sensor"),
        vol.Optional(CONF_PERSON_IS_CAREGIVER, default=False): BooleanSelector(),
        vol.Optional(CONF_PRESENCE_ENTITY): _entity(["binary_sensor", "sensor"]),
        vol.Optional(CONF_IN_BED_STATES): TextSelector(),
        vol.Optional(CONF_EMPTY_STATES): TextSelector(),
        vol.Optional(CONF_CAREGIVER_STATES): TextSelector(),
        vol.Optional(CONF_TEMPERATURE_ENTITY): _entity("sensor", device_class="temperature"),
        vol.Optional(CONF_HUMIDITY_ENTITY): _entity("sensor", device_class="humidity"),
        vol.Optional(CONF_BREATH_RATE_ENTITY): _entity("sensor"),
        vol.Optional(CONF_HEART_RATE_ENTITY): _entity("sensor"),
        vol.Optional(CONF_VITAL_STATUS_ENTITY): _entity("sensor"),
        vol.Optional(CONF_VITAL_HEARTBEAT_ENTITY): _entity("sensor"),
        vol.Optional(CONF_DISTANCE_ENTITY): _entity("sensor"),
        vol.Optional(CONF_BED_DISTANCE_MIN, default=DEFAULT_BED_DISTANCE_MIN): _centimetres(),
        vol.Optional(CONF_BED_DISTANCE_MAX, default=DEFAULT_BED_DISTANCE_MAX): _centimetres(),
        vol.Optional(CONF_ENGINE_ID): TextSelector(),
        vol.Optional(CONF_AUDIO_URL): TextSelector(),
        vol.Optional(CONF_CRY_ENTITY): _entity("binary_sensor"),
        vol.Optional(CONF_MOTION_ENTITY): _entity("binary_sensor"),
        vol.Optional(CONF_LEVEL_ENTITY): _entity("sensor"),
    }
)


# Notify services that are no person's device.
_GENERIC_NOTIFY = frozenset({"notify", "persistent_notification", "send_message"})
_APP_PREFIX = "mobile_app_"


def notify_options(hass: HomeAssistant, chosen: list[str]) -> list[SelectOptionDict]:
    """Everything an alert can be sent to: the phones first, by the name of the device.

    A target that was chosen earlier and no longer exists stays in the list, so
    that it can be seen and removed.
    """
    names = {
        f"{_APP_PREFIX}{slugify(str(entry.data.get('device_name') or entry.title))}": entry.title
        for entry in hass.config_entries.async_entries("mobile_app")
    }
    services = [name for name in hass.services.async_services().get("notify", {}) if name not in _GENERIC_NOTIFY]
    phones = sorted(name for name in services if name.startswith(_APP_PREFIX))
    others = sorted(name for name in services if not name.startswith(_APP_PREFIX))
    options = [
        SelectOptionDict(value=name, label=names.get(name) or name.removeprefix(_APP_PREFIX).replace("_", " ").title())
        for name in phones
    ]
    options += [SelectOptionDict(value=name, label=f"notify.{name}") for name in others]
    options += [SelectOptionDict(value=name, label=f"{name} ?") for name in chosen if name not in services]
    return options


def _targets(hass: HomeAssistant, chosen: list[str]) -> Any:
    """Tick boxes: nothing to type, nothing that can get lost."""
    return SelectSelector(
        SelectSelectorConfig(options=notify_options(hass, chosen), multiple=True, mode=SelectSelectorMode.LIST)
    )


def _notify_fields(hass: HomeAssistant, chosen: list[str]) -> dict[Any, Any]:
    return {
        vol.Optional(CONF_NOTIFY_SERVICES, default=[]): _targets(hass, chosen),
        vol.Optional(CONF_LOCAL_ALARM, default=[]): _entity(["siren", "light", "switch"], multiple=True),
    }


def _ai_fields() -> dict[Any, Any]:
    return {
        vol.Optional(CONF_AI_ENTITIES, default=[]): _entity("ai_task", multiple=True),
        vol.Optional(CONF_AI_CONSENT, default=False): BooleanSelector(),
    }


def _section_fields(hass: HomeAssistant, section: str, options: dict[str, Any]) -> dict[Any, Any]:
    """The fields of one page of the options: who is told, the AI, or the other devices."""
    if section == "notify":
        return {
            **_notify_fields(hass, as_list(options.get(CONF_NOTIFY_SERVICES))),
            vol.Optional(CONF_BABYSITTER_SERVICE, default=[]): _targets(
                hass, as_list(options.get(CONF_BABYSITTER_SERVICE))
            ),
            vol.Optional(CONF_PUSH_IMAGE, default=True): BooleanSelector(),
            vol.Optional(CONF_CRITICAL_TTS_SERVICES, default=[]): _targets(
                hass, as_list(options.get(CONF_CRITICAL_TTS_SERVICES))
            ),
            vol.Optional(CONF_HEARTBEAT_BUTTONS, default=[]): _entity(["button", "input_button"], multiple=True),
        }
    if section == "ai":
        return {
            **_ai_fields(),
            vol.Optional(CONF_AI_BUDGET, default=DEFAULT_AI_BUDGET): NumberSelector(
                NumberSelectorConfig(min=1, max=120, step=1, mode=NumberSelectorMode.BOX)
            ),
        }
    return {
        vol.Optional(CONF_SMOKE_ENTITIES, default=[]): _entity("binary_sensor", multiple=True),
        vol.Optional(CONF_INTERNET_ENTITY): _entity("binary_sensor"),
        vol.Optional(CONF_VOX_PLAYER): _entity("media_player"),
        vol.Optional(CONF_TOPIC_PREFIX, default=DEFAULT_TOPIC_PREFIX): TextSelector(),
        vol.Optional(CONF_DASHBOARD_PATH, default=DEFAULT_DASHBOARD_PATH): TextSelector(),
    }


# The keys each options page owns; saving a page replaces exactly these.
SECTION_KEYS: dict[str, tuple[str, ...]] = {
    "notify": (
        CONF_NOTIFY_SERVICES,
        CONF_LOCAL_ALARM,
        CONF_BABYSITTER_SERVICE,
        CONF_PUSH_IMAGE,
        CONF_CRITICAL_TTS_SERVICES,
        CONF_HEARTBEAT_BUTTONS,
    ),
    "ai": (CONF_AI_ENTITIES, CONF_AI_CONSENT, CONF_AI_BUDGET),
    "devices": (CONF_SMOKE_ENTITIES, CONF_INTERNET_ENTITY, CONF_VOX_PLAYER, CONF_TOPIC_PREFIX, CONF_DASHBOARD_PATH),
}


def _overlap(data: dict[str, Any]) -> bool:
    """True if one state is in two of the lists."""
    lists = [set(parse_states(data.get(key))) for key in (CONF_IN_BED_STATES, CONF_EMPTY_STATES, CONF_CAREGIVER_STATES)]
    return any(lists[i] & lists[j] for i in range(3) for j in range(i + 1, 3))


# One level of an MQTT topic that is safe to subscribe to: not empty, no
# wildcard, no separator and no whitespace.
_MQTT_LEVEL = re.compile(r"[^\s/+#]+")


def validate_place(user_input: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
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
        if key in data and not _MQTT_LEVEL.fullmatch(str(data[key])):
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


def validate_targets(user_input: dict[str, Any]) -> dict[str, str]:
    """Report input that would leave the monitor unable to alert anyone."""
    if user_input.get(CONF_NOTIFY_SERVICES) or user_input.get(CONF_LOCAL_ALARM):
        return {}
    # A phone ticked only under "babysitter" is told in babysitter mode and at no other time.
    return {"base": "only_babysitter" if user_input.get(CONF_BABYSITTER_SERVICE) else "no_alert_target"}


def validate_devices(user_input: dict[str, Any]) -> dict[str, str]:
    """Report a Frigate topic prefix that would subscribe to wildcards or to nothing."""
    levels = str(user_input.get(CONF_TOPIC_PREFIX, DEFAULT_TOPIC_PREFIX)).strip().strip("/").split("/")
    if all(_MQTT_LEVEL.fullmatch(level) for level in levels):
        return {}
    return {CONF_TOPIC_PREFIX: "bad_topic_prefix"}


def validate_ai(user_input: dict[str, Any]) -> dict[str, str]:
    """Report AI tasks chosen without the consent to send them pictures."""
    if user_input.get(CONF_AI_ENTITIES) and not user_input.get(CONF_AI_CONSENT):
        return {CONF_AI_CONSENT: "ai_consent_required"}
    return {}


class CheckBabyConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up one child: name, first sleep place, who is told, intended-use notice."""

    VERSION = 1

    def __init__(self) -> None:
        """Start with nothing collected."""
        self._data: dict[str, Any] = {}
        self._place: dict[str, Any] = {}
        self._options: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return CheckBabyOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry: ConfigEntry) -> dict[str, type[ConfigSubentryFlow]]:
        """Sleep places are sub-entries of a child."""
        return {SUBENTRY_PLACE: SleepPlaceFlow}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the child's name and birth date (or expected due date)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            name = str(user_input[CONF_CHILD_NAME]).strip()
            if not name:
                errors[CONF_CHILD_NAME] = "name_required"
            else:
                await self.async_set_unique_id(slugify(name))
                self._abort_if_unique_id_configured()
                self._data = {CONF_CHILD_NAME: name, CONF_BIRTH_DATE: user_input[CONF_BIRTH_DATE]}
                return await self.async_step_place()

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_place(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the first sleep place."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._place, errors = validate_place(user_input)
            if not errors:
                return await self.async_step_notify()

        return self.async_show_form(
            step_id="place",
            data_schema=self.add_suggested_values_to_schema(PLACE_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_notify(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask who is told and how."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = validate_targets(user_input)
            if not errors:
                self._options = dict(user_input)
                return await self.async_step_ai()

        schema = vol.Schema(_notify_fields(self.hass, []))
        return self.async_show_form(
            step_id="notify",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    async def async_step_ai(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Offer the AI assessment. Leaving the page empty skips it."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = validate_ai(user_input)
            if not errors:
                self._options.update(user_input)
                return await self.async_step_disclaimer()

        schema = vol.Schema(_ai_fields())
        return self.async_show_form(
            step_id="ai",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    async def async_step_disclaimer(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the intended-use notice; the entry exists only once it is confirmed."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get(CONF_ACKNOWLEDGED) is True:
                place = dict(self._place)
                place_name = str(place.pop(CONF_PLACE_NAME))
                return self.async_create_entry(
                    title=self._data[CONF_CHILD_NAME],
                    data=self._data,
                    options=self._options,
                    subentries=[
                        {
                            "subentry_type": SUBENTRY_PLACE,
                            "title": place_name,
                            "data": place,
                            "unique_id": None,
                        }
                    ],
                )
            errors[CONF_ACKNOWLEDGED] = "must_acknowledge"

        return self.async_show_form(step_id="disclaimer", data_schema=DISCLAIMER_SCHEMA, errors=errors)


class CheckBabyOptionsFlow(OptionsFlow):
    """Change who is told, the AI assessment, or what else is connected: one short page each."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Let the user pick what to change."""
        return self.async_show_menu(step_id="init", menu_options=list(SECTION_KEYS))

    async def async_step_notify(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Who is told and how."""
        return self._section("notify", user_input, validate_targets)

    async def async_step_ai(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The AI assessment."""
        return self._section("ai", user_input, validate_ai)

    async def async_step_devices(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Other connected devices and settings."""
        return self._section("devices", user_input, validate_devices)

    def _section(
        self,
        section: str,
        user_input: dict[str, Any] | None,
        validate: Callable[[dict[str, Any]], dict[str, str]],
    ) -> ConfigFlowResult:
        """Show one page; saving replaces that page's settings and keeps the others."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = validate(user_input)
            if not errors:
                kept = {key: value for key, value in self.config_entry.options.items() if key not in SECTION_KEYS[section]}
                return self.async_create_entry(data={**kept, **user_input})

        stored = dict(self.config_entry.options)
        # Earlier versions kept one babysitter phone as a plain name.
        stored[CONF_BABYSITTER_SERVICE] = as_list(stored.get(CONF_BABYSITTER_SERVICE))
        schema = vol.Schema(_section_fields(self.hass, section, stored))
        suggested = user_input if user_input is not None else stored
        return self.async_show_form(
            step_id=section,
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
        )


class SleepPlaceFlow(ConfigSubentryFlow):
    """Add or change a sleep place."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Add a sleep place."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data, errors = validate_place(user_input)
            if self._duplicate(data):
                errors[CONF_PLACE_NAME] = "duplicate_place"
            if not errors:
                return self.async_create_entry(title=str(data.pop(CONF_PLACE_NAME)), data=data)

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(PLACE_SCHEMA, user_input),
            errors=errors,
        )

    def _duplicate(self, data: dict[str, Any], editing: str | None = None) -> bool:
        name = str(data.get(CONF_PLACE_NAME, "")).casefold()
        return any(
            key != editing and item.title.strip().casefold() == name
            for key, item in self._get_entry().subentries.items()
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Change a sleep place."""
        subentry = self._get_reconfigure_subentry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data, errors = validate_place(user_input)
            if self._duplicate(data, subentry.subentry_id):
                errors[CONF_PLACE_NAME] = "duplicate_place"
            if not errors:
                return self.async_update_and_abort(
                    self._get_entry(), subentry, title=str(data.pop(CONF_PLACE_NAME)), data=data
                )

        suggested = user_input if user_input is not None else {CONF_PLACE_NAME: subentry.title, **subentry.data}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(PLACE_SCHEMA, suggested),
            errors=errors,
        )
