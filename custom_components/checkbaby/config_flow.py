"""Config flow for CheckBaby: the child, its sleep places and who is told."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
import logging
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
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util import slugify

from .const import (
    CONF_ACKNOWLEDGED,
    CONF_AI_BUDGET,
    CONF_AI_CONSENT,
    CONF_AI_ENTITIES,
    CONF_BABYSITTER_SERVICE,
    CONF_BIRTH_DATE,
    CONF_CAMERA_ENTITY,
    CONF_CHILD_NAME,
    CONF_CRITICAL_TTS_SERVICES,
    CONF_DASHBOARD_PATH,
    CONF_DECISION_KEY,
    CONF_HEARTBEAT_BUTTONS,
    CONF_INTERNET_ENTITY,
    CONF_LOCAL_ALARM,
    CONF_NOTIFY_SERVICES,
    CONF_PLACE_NAME,
    CONF_PUSH_CLIP,
    CONF_PUSH_IMAGE,
    CONF_SMOKE_ENTITIES,
    CONF_TOPIC_PREFIX,
    CONF_VOX_PLAYER,
    DEFAULT_AI_BUDGET,
    DEFAULT_DASHBOARD_PATH,
    DEFAULT_TOPIC_PREFIX,
    DOMAIN,
    SUBENTRY_PLACE,
)
from .notifier import as_list
from .openrouter import async_key_refused
from .push import build_setup_test
from .schema_compat import vol
from .setup_pages import (
    MQTT_LEVEL,
    PlaceWizard,
    entity,
    everything_schema,
    grouped,
    validate_everything,
)

_LOGGER = logging.getLogger(__name__)
# A phone that does not take the test within this time counts as not reached.
TEST_TIMEOUT_S = 10.0

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_CHILD_NAME): TextSelector(),
        vol.Required(CONF_BIRTH_DATE): DateSelector(),
    }
)
DISCLAIMER_SCHEMA = vol.Schema({vol.Required(CONF_ACKNOWLEDGED, default=False): BooleanSelector()})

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
        vol.Optional(CONF_LOCAL_ALARM, default=[]): entity(["siren", "light", "switch"], multiple=True),
    }


def _ai_fields() -> dict[Any, Any]:
    return {
        vol.Optional(CONF_DECISION_KEY): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
        vol.Optional(CONF_AI_ENTITIES, default=[]): entity("ai_task", multiple=True),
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
            vol.Optional(CONF_PUSH_CLIP, default=False): BooleanSelector(),
            vol.Optional(CONF_CRITICAL_TTS_SERVICES, default=[]): _targets(
                hass, as_list(options.get(CONF_CRITICAL_TTS_SERVICES))
            ),
            vol.Optional(CONF_HEARTBEAT_BUTTONS, default=[]): entity(["button", "input_button"], multiple=True),
        }
    if section == "ai":
        return {
            **_ai_fields(),
            vol.Optional(CONF_AI_BUDGET, default=DEFAULT_AI_BUDGET): NumberSelector(
                NumberSelectorConfig(min=1, max=120, step=1, mode=NumberSelectorMode.BOX)
            ),
        }
    return {
        vol.Optional(CONF_SMOKE_ENTITIES, default=[]): entity("binary_sensor", multiple=True),
        vol.Optional(CONF_INTERNET_ENTITY): entity("binary_sensor"),
        vol.Optional(CONF_VOX_PLAYER): entity("media_player"),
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
        CONF_PUSH_CLIP,
        CONF_CRITICAL_TTS_SERVICES,
        CONF_HEARTBEAT_BUTTONS,
    ),
    "ai": (CONF_DECISION_KEY, CONF_AI_ENTITIES, CONF_AI_CONSENT, CONF_AI_BUDGET),
    "devices": (CONF_SMOKE_ENTITIES, CONF_INTERNET_ENTITY, CONF_VOX_PLAYER, CONF_TOPIC_PREFIX, CONF_DASHBOARD_PATH),
}


def topic_prefix(options: Mapping[str, Any]) -> str:
    """Where Frigate publishes."""
    return str(options.get(CONF_TOPIC_PREFIX, DEFAULT_TOPIC_PREFIX)).strip().strip("/")


def validate_targets(user_input: dict[str, Any]) -> dict[str, str]:
    """Report input that would leave the monitor unable to alert anyone."""
    if user_input.get(CONF_NOTIFY_SERVICES) or user_input.get(CONF_LOCAL_ALARM):
        return {}
    # A phone ticked only under "babysitter" is told in babysitter mode and at no other time.
    return {"base": "only_babysitter" if user_input.get(CONF_BABYSITTER_SERVICE) else "no_alert_target"}


def validate_devices(user_input: dict[str, Any]) -> dict[str, str]:
    """Report a Frigate topic prefix that would subscribe to wildcards or to nothing."""
    if all(MQTT_LEVEL.fullmatch(level) for level in topic_prefix(user_input).split("/")):
        return {}
    return {CONF_TOPIC_PREFIX: "bad_topic_prefix"}


def validate_ai(user_input: dict[str, Any]) -> dict[str, str]:
    """Report an AI chosen without the consent to send it pictures."""
    if (user_input.get(CONF_AI_ENTITIES) or user_input.get(CONF_DECISION_KEY)) and not user_input.get(CONF_AI_CONSENT):
        return {CONF_AI_CONSENT: "ai_consent_required"}
    return {}


def cleaned_ai(user_input: dict[str, Any]) -> dict[str, Any]:
    """The answers without spaces around the key; a key of nothing but spaces is none."""
    rest = {key: value for key, value in user_input.items() if key != CONF_DECISION_KEY}
    key = str(user_input.get(CONF_DECISION_KEY) or "").strip()
    return {**rest, CONF_DECISION_KEY: key} if key else rest


async def async_validate_ai(hass: HomeAssistant, user_input: dict[str, Any]) -> dict[str, str]:
    """Also ask OpenRouter about the key; no picture is sent for that.

    Only a clear no is an error: without internet the setup still has to work.
    """
    errors = validate_ai(user_input)
    key = user_input.get(CONF_DECISION_KEY)
    if errors or not key:
        return errors
    return {CONF_DECISION_KEY: "openrouter_key_refused"} if await async_key_refused(hass, key) else {}


class CheckBabyConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up one child: name, first sleep place, who is told, intended-use notice."""

    VERSION = 1

    def __init__(self) -> None:
        """Start with nothing collected."""
        self._data: dict[str, Any] = {}
        self._wizard: PlaceWizard | None = None
        self._place: tuple[str, dict[str, Any]] = ("", {})
        self._options: dict[str, Any] = {}
        self._tested: tuple[list[str], list[str]] = ([], [])

    @property
    def wizard(self) -> PlaceWizard:
        """The pages about the first sleep place."""
        if self._wizard is None:
            self._wizard = PlaceWizard(self.hass)
        return self._wizard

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
                return await self.async_step_equipment()

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Correct the name or the birth date; everything that was recorded stays."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            name = str(user_input[CONF_CHILD_NAME]).strip()
            others = [one for one in self._async_current_entries() if one.entry_id != entry.entry_id]
            if not name:
                errors[CONF_CHILD_NAME] = "name_required"
            elif slugify(name) in {one.unique_id for one in others}:
                errors[CONF_CHILD_NAME] = "name_taken"
            else:
                # The entry restarts by itself when it changes.
                self.hass.config_entries.async_update_entry(
                    entry,
                    title=name,
                    unique_id=slugify(name),
                    data={**entry.data, CONF_CHILD_NAME: name, CONF_BIRTH_DATE: user_input[CONF_BIRTH_DATE]},
                )
                return self.async_abort(reason="reconfigure_successful")

        current = {CONF_CHILD_NAME: entry.title, CONF_BIRTH_DATE: entry.data.get(CONF_BIRTH_DATE)}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input or current),
            errors=errors,
        )

    async def async_step_equipment(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask what there is to watch with; the next pages only show what belongs to it."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self.wizard.set_equipment(user_input)
            if not errors:
                return await (self.async_step_everything() if self.wizard.wants_everything else self.async_step_place())

        schema, found = await self.wizard.async_equipment_schema()
        return self.async_show_form(
            step_id="equipment", data_schema=self.add_suggested_values_to_schema(schema, found), errors=errors
        )

    async def async_step_place(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the first sleep place."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self.wizard.set_place(user_input)
            if not errors:
                if self.wizard.wants_room:
                    return await self.async_step_room()
                return await self._place_done()

        suggested = user_input if user_input is not None else self.wizard.suggestions()
        schema = self.add_suggested_values_to_schema(self.wizard.place_schema(), suggested)
        return self.async_show_form(step_id="place", data_schema=schema, errors=errors)

    async def async_step_everything(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The same with every field, for those who know what they are looking for."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self.wizard.set_everything(user_input)
            if not errors:
                return await self._place_done()

        values = self.wizard.suggestions()
        schema = self.add_suggested_values_to_schema(everything_schema(values), grouped(values))
        return self.async_show_form(step_id="everything", data_schema=schema, errors=errors)

    async def async_step_room(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The sensors around the bed. Leaving the page empty is fine."""
        if user_input is not None:
            return await self._place_done(user_input)
        return self.async_show_form(step_id="room", data_schema=self.wizard.room_schema())

    async def _place_done(self, room: dict[str, Any] | None = None) -> ConfigFlowResult:
        self._place = self.wizard.result(room)
        return await self.async_step_notify()

    async def async_step_notify(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask who is told and how."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = validate_targets(user_input)
            if not errors:
                self._options = dict(user_input)
                return await self.async_step_test_again()

        schema = vol.Schema(_notify_fields(self.hass, []))
        suggested = user_input if user_input is not None else self._options
        return self.async_show_form(
            step_id="notify",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
        )

    async def async_step_test_again(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Send a test to every chosen phone, then ask whether it arrived."""
        phones = as_list(self._options.get(CONF_NOTIFY_SERVICES))
        if not phones:
            return await self.async_step_test_done()
        push = build_setup_test(self.hass.config.language, self._data[CONF_CHILD_NAME], self.flow_id)

        async def send(name: str) -> bool:
            try:
                async with asyncio.timeout(TEST_TIMEOUT_S):
                    await self.hass.services.async_call("notify", name, push, blocking=True)
            except Exception:  # noqa: BLE001 - any failure is the answer the test is after
                _LOGGER.warning("The setup test could not be sent to notify.%s", name)
                return False
            return True

        arrived = await asyncio.gather(*(send(name) for name in phones))
        labels = {option["value"]: option["label"] for option in notify_options(self.hass, phones)}
        self._tested = (
            [labels[name] for name, sent in zip(phones, arrived, strict=True) if sent],
            [labels[name] for name, sent in zip(phones, arrived, strict=True) if not sent],
        )
        return await self.async_step_test()

    async def async_step_test(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Only the person holding the phone knows whether the test arrived."""
        sent, failed = (", ".join(names) or "–" for names in self._tested)
        return self.async_show_menu(
            step_id="test",
            menu_options=["test_done", "test_again", "test_help", "notify", "test_later"],
            description_placeholders={"sent": sent, "failed": failed},
        )

    async def async_step_test_help(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """What to check when nothing arrived; sending the page tries again."""
        if user_input is not None:
            return await self.async_step_test_again()
        return self.async_show_form(step_id="test_help", data_schema=vol.Schema({}))

    async def async_step_test_later(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The phone is not at hand."""
        return await self.async_step_test_done()

    async def async_step_test_done(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Go on; the page about the AI only makes sense with a picture to look at."""
        if self._place[1].get(CONF_CAMERA_ENTITY):
            return await self.async_step_ai()
        return await self.async_step_disclaimer()

    async def async_step_ai(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Offer the AI assessment. Leaving the page empty skips it."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = cleaned_ai(user_input)
            errors = await async_validate_ai(self.hass, user_input)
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
                place_name, place = self._place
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
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = cleaned_ai(user_input)
            errors = await async_validate_ai(self.hass, user_input)
        return self._section("ai", user_input, lambda _: errors)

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

    def __init__(self) -> None:
        """Start with nothing collected."""
        self._wizard: PlaceWizard | None = None

    @property
    def wizard(self) -> PlaceWizard:
        """The pages about the new sleep place."""
        if self._wizard is None:
            self._wizard = PlaceWizard(self.hass, topic_prefix(self._get_entry().options))
        return self._wizard

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Add a sleep place: first what there is to watch with."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self.wizard.set_equipment(user_input)
            if not errors:
                return await (self.async_step_everything() if self.wizard.wants_everything else self.async_step_place())

        schema, found = await self.wizard.async_equipment_schema()
        return self.async_show_form(
            step_id="user", data_schema=self.add_suggested_values_to_schema(schema, found), errors=errors
        )

    async def async_step_place(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Only the fields of the chosen equipment."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self.wizard.set_place(user_input)
            if self._duplicate(self.wizard.data):
                errors[CONF_PLACE_NAME] = "duplicate_place"
            if not errors:
                return await self.async_step_room() if self.wizard.wants_room else self._create()

        suggested = user_input if user_input is not None else self.wizard.suggestions()
        schema = self.add_suggested_values_to_schema(self.wizard.place_schema(), suggested)
        return self.async_show_form(step_id="place", data_schema=schema, errors=errors)

    async def async_step_everything(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Every field on one page."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self.wizard.set_everything(user_input)
            if self._duplicate(self.wizard.data):
                errors[CONF_PLACE_NAME] = "duplicate_place"
            if not errors:
                return self._create()

        values = self.wizard.suggestions()
        schema = self.add_suggested_values_to_schema(everything_schema(values), grouped(values))
        return self.async_show_form(step_id="everything", data_schema=schema, errors=errors)

    async def async_step_room(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """The sensors around the bed. Leaving the page empty is fine."""
        if user_input is not None:
            return self._create(user_input)
        return self.async_show_form(step_id="room", data_schema=self.wizard.room_schema())

    def _create(self, room: dict[str, Any] | None = None) -> SubentryFlowResult:
        title, data = self.wizard.result(room)
        return self.async_create_entry(title=title, data=data)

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
            data, errors = validate_everything(user_input)
            if self._duplicate(data, subentry.subentry_id):
                errors[CONF_PLACE_NAME] = "duplicate_place"
            if not errors:
                return self.async_update_and_abort(
                    self._get_entry(), subentry, title=str(data.pop(CONF_PLACE_NAME)), data=data
                )
        else:
            data = {CONF_PLACE_NAME: subentry.title, **subentry.data}

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(everything_schema(data), grouped(data)),
            errors=errors,
        )
