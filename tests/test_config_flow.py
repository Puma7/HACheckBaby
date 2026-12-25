"""Config flow, options flow and the sleep place sub-entries."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.data_entry_flow import FlowResultType, InvalidData
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.checkbaby.config_flow import notify_options
from custom_components.checkbaby.setup_pages import EVERYTHING, FRIGATE, grouped

from custom_components.checkbaby.const import (
    CONF_ACKNOWLEDGED,
    CONF_AI_CONSENT,
    CONF_AI_ENTITIES,
    CONF_BABYSITTER_SERVICE,
    CONF_BED_DISTANCE_MAX,
    CONF_BED_DISTANCE_MIN,
    CONF_BIRTH_DATE,
    CONF_CAMERA_ENTITY,
    CONF_CHILD_NAME,
    CONF_CRITICAL_TTS_SERVICES,
    CONF_CRY_ENTITY,
    CONF_DISTANCE_ENTITY,
    CONF_DOOR_ENTITY,
    CONF_EMPTY_STATES,
    CONF_FRIGATE_CAMERA,
    CONF_BED_ZONE,
    CONF_CAREGIVER_STATES,
    CONF_IN_BED_STATES,
    CONF_LOCAL_ALARM,
    CONF_NOTIFY_SERVICES,
    CONF_PLACE_NAME,
    CONF_PRESENCE_ENTITY,
    CONF_PUSH_IMAGE,
    CONF_SMOKE_ENTITIES,
    CONF_TOPIC_PREFIX,
    CONF_VOX_PLAYER,
    DOMAIN,
    SUBENTRY_PLACE,
)

from .conftest import PARENT_A, PARENT_B, entity_id, make_entry, setup

Pushes = dict[str, list[ServiceCall]]

USER_INPUT = {CONF_CHILD_NAME: "  Testkind ", CONF_BIRTH_DATE: "2027-02-14"}
WITH_FRIGATE = {"equipment": [FRIGATE]}
ALL_FIELDS = {"equipment": [EVERYTHING]}
# The camera entity is asked for as well: neither the Frigate integration nor MQTT is there to name it.
PLACE_INPUT = {CONF_PLACE_NAME: " Crib ", CONF_FRIGATE_CAMERA: "nursery", CONF_CAMERA_ENTITY: "camera.nursery"}
TO_NOTIFY = (USER_INPUT, WITH_FRIGATE, PLACE_INPUT)
ARRIVED = {"next_step_id": "test_done"}
NOTIFY_INPUT = {CONF_NOTIFY_SERVICES: [PARENT_A]}


async def _to_step(hass: HomeAssistant, *inputs: dict[str, Any]) -> Any:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    for user_input in inputs:
        result = await hass.config_entries.flow.async_configure(result["flow_id"], user_input)
    return result


async def test_flow_creates_child_with_place_and_targets(hass: HomeAssistant, pushes: Pushes) -> None:
    result = await _to_step(hass)
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "user")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["step_id"] == "equipment"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], WITH_FRIGATE)
    assert result["step_id"] == "place"
    assert {str(key) for key in result["data_schema"].schema} == set(PLACE_INPUT)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], PLACE_INPUT)
    assert result["step_id"] == "notify"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], NOTIFY_INPUT)
    assert (result["type"], result["step_id"]) == (FlowResultType.MENU, "test")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], ARRIVED)
    assert result["step_id"] == "ai"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_AI_ENTITIES: ["ai_task.gemini"], CONF_AI_CONSENT: False}
    )
    assert (result["step_id"], result["errors"]) == ("ai", {CONF_AI_CONSENT: "ai_consent_required"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_AI_ENTITIES: ["ai_task.gemini"], CONF_AI_CONSENT: True}
    )
    assert result["step_id"] == "disclaimer"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_ACKNOWLEDGED: True})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Testkind"
    assert result["data"] == {CONF_CHILD_NAME: "Testkind", CONF_BIRTH_DATE: "2027-02-14"}
    entry = result["result"]
    assert entry.unique_id == "testkind"
    assert entry.options[CONF_NOTIFY_SERVICES] == [PARENT_A]
    assert (entry.options[CONF_AI_ENTITIES], entry.options[CONF_AI_CONSENT]) == (["ai_task.gemini"], True)
    places = list(entry.subentries.values())
    assert [(place.subentry_type, place.title) for place in places] == [(SUBENTRY_PLACE, "Crib")]
    assert places[0].data[CONF_FRIGATE_CAMERA] == "nursery"
    assert CONF_PLACE_NAME not in places[0].data


async def test_no_entry_without_acknowledgement(hass: HomeAssistant, pushes: Pushes) -> None:
    # The AI page is left empty: the assessment is optional.
    result = await _to_step(hass, *TO_NOTIFY, NOTIFY_INPUT, ARRIVED, {}, {CONF_ACKNOWLEDGED: False})

    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "disclaimer")
    assert result["errors"] == {CONF_ACKNOWLEDGED: "must_acknowledge"}
    assert hass.config_entries.async_entries(DOMAIN) == []


async def test_blank_name_is_rejected(hass: HomeAssistant) -> None:
    result = await _to_step(hass, {CONF_CHILD_NAME: "   ", CONF_BIRTH_DATE: "2027-02-14"})
    assert (result["step_id"], result["errors"]) == ("user", {CONF_CHILD_NAME: "name_required"})


async def test_same_child_cannot_be_added_twice(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    config_entry.add_to_hass(hass)
    result = await _to_step(hass, USER_INPUT)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "already_configured")


@pytest.mark.parametrize(
    ("place", "errors"),
    [
        ({CONF_PLACE_NAME: "Crib"}, {"base": "no_sound_source"}),
        ({CONF_PLACE_NAME: "Crib", CONF_FRIGATE_CAMERA: "  "}, {"base": "no_sound_source"}),
        ({CONF_PLACE_NAME: "  ", CONF_FRIGATE_CAMERA: "nursery"}, {CONF_PLACE_NAME: "name_required"}),
        (
            {
                CONF_PLACE_NAME: "Crib",
                CONF_FRIGATE_CAMERA: "nursery",
                CONF_DISTANCE_ENTITY: "sensor.radar_distance",
                CONF_BED_DISTANCE_MIN: 100,
                CONF_BED_DISTANCE_MAX: 100,
            },
            {"base": "bad_distance_window"},
        ),
        (
            {CONF_PLACE_NAME: "Crib", CONF_FRIGATE_CAMERA: "nursery", CONF_PRESENCE_ENTITY: "sensor.crib_state"},
            {"base": "states_required"},
        ),
        (
            {
                CONF_PLACE_NAME: "Crib",
                CONF_FRIGATE_CAMERA: "nursery",
                CONF_PRESENCE_ENTITY: "sensor.crib_state",
                CONF_IN_BED_STATES: "baby",
                CONF_EMPTY_STATES: " , ",
            },
            {"base": "states_required"},
        ),
        (
            {
                CONF_PLACE_NAME: "Crib",
                CONF_FRIGATE_CAMERA: "nursery",
                CONF_PRESENCE_ENTITY: "binary_sensor.crib",
                CONF_IN_BED_STATES: "on, Baby",
                CONF_EMPTY_STATES: "baby",
            },
            {"base": "states_overlap"},
        ),
        (
            {
                CONF_PLACE_NAME: "Crib",
                CONF_FRIGATE_CAMERA: "nursery",
                CONF_PRESENCE_ENTITY: "sensor.crib_state",
                CONF_IN_BED_STATES: "baby",
                CONF_EMPTY_STATES: "empty",
                CONF_CAREGIVER_STATES: "Empty",
            },
            {"base": "states_overlap"},
        ),
        (
            {
                CONF_PLACE_NAME: "Crib",
                CONF_FRIGATE_CAMERA: "nursery",
                CONF_PRESENCE_ENTITY: "binary_sensor.crib",
                CONF_CAREGIVER_STATES: "on",
            },
            {"base": "caregiver_needs_sensor"},
        ),
        (
            {CONF_PLACE_NAME: "Crib", CONF_FRIGATE_CAMERA: "nursery", CONF_CAREGIVER_STATES: "adult"},
            {"base": "caregiver_needs_sensor"},
        ),
    ],
)
async def test_place_needs_a_name_and_a_sound_source(
    hass: HomeAssistant, place: dict[str, Any], errors: dict[str, str]
) -> None:
    result = await _to_step(hass, USER_INPUT, ALL_FIELDS, grouped(place))
    assert (result["step_id"], result["errors"]) == ("everything", errors)


async def test_crying_sensor_is_a_sound_source(hass: HomeAssistant) -> None:
    place = {CONF_PLACE_NAME: "Crib", CONF_CRY_ENTITY: "binary_sensor.camera_cry"}
    result = await _to_step(hass, USER_INPUT, ALL_FIELDS, grouped(place))
    assert result["step_id"] == "notify"


async def test_alerts_need_somewhere_to_go(hass: HomeAssistant) -> None:
    result = await _to_step(hass, *TO_NOTIFY, {CONF_NOTIFY_SERVICES: []})
    assert (result["step_id"], result["errors"]) == ("notify", {"base": "no_alert_target"})

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_LOCAL_ALARM: ["siren.bedroom"]})
    assert result["step_id"] == "ai"


async def test_phones_are_offered_by_the_name_of_the_device(hass: HomeAssistant) -> None:
    for name in ("mobile_app_pixel_8", "mobile_app_old_tablet", "parents", "persistent_notification", "notify"):
        async_mock_service(hass, "notify", name)
    MockConfigEntry(domain="mobile_app", title="Pixel 8 (Mum)", data={"device_name": "Pixel 8"}).add_to_hass(hass)

    options = notify_options(hass, ["mobile_app_gone", "parents"])

    assert [(option["value"], option["label"]) for option in options] == [
        ("mobile_app_old_tablet", "Old Tablet"),  # no entry to ask: the name is made readable
        ("mobile_app_pixel_8", "Pixel 8 (Mum)"),
        ("parents", "notify.parents"),  # any other notify service, here a group
        ("mobile_app_gone", "mobile_app_gone ?"),  # chosen earlier, gone now: shown so it can be removed
    ]


async def test_a_phone_that_does_not_exist_cannot_be_chosen(hass: HomeAssistant, pushes: Pushes) -> None:
    result = await _to_step(hass, *TO_NOTIFY)
    with pytest.raises(InvalidData):
        await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NOTIFY_SERVICES: ["mobile_app_typo"]})


async def _options_page(hass: HomeAssistant, entry: MockConfigEntry, page: str) -> Any:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert (result["type"], result["menu_options"]) == (FlowResultType.MENU, ["notify", "ai", "devices"])
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": page})
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, page)
    return result


async def test_options_page_saves_its_own_settings_and_reloads(
    hass: HomeAssistant, config_entry: MockConfigEntry, pushes: Pushes
) -> None:
    await setup(hass, config_entry)
    first = config_entry.runtime_data.coordinator

    result = await _options_page(hass, config_entry, "notify")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_NOTIFY_SERVICES: [PARENT_A],
            CONF_LOCAL_ALARM: [],
            CONF_PUSH_IMAGE: False,
            CONF_CRITICAL_TTS_SERVICES: [PARENT_A],
        },
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options[CONF_NOTIFY_SERVICES] == [PARENT_A]
    assert config_entry.options[CONF_LOCAL_ALARM] == []
    assert config_entry.options[CONF_PUSH_IMAGE] is False
    assert config_entry.options[CONF_CRITICAL_TTS_SERVICES] == [PARENT_A]
    assert config_entry.runtime_data.coordinator is not first


async def test_options_pages_keep_each_others_settings(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    await setup(hass, config_entry)

    result = await _options_page(hass, config_entry, "ai")
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_AI_ENTITIES: ["ai_task.gemini"]})
    assert result["errors"] == {CONF_AI_CONSENT: "ai_consent_required"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_AI_ENTITIES: ["ai_task.gemini"], CONF_AI_CONSENT: True}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY

    result = await _options_page(hass, config_entry, "devices")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SMOKE_ENTITIES: ["binary_sensor.smoke"], CONF_VOX_PLAYER: "media_player.bedroom"}
    )
    await hass.async_block_till_done()

    options = config_entry.options
    assert options[CONF_NOTIFY_SERVICES] == [PARENT_A, "mobile_app_parent_b"]  # untouched by the other pages
    assert (options[CONF_AI_ENTITIES], options[CONF_AI_CONSENT]) == (["ai_task.gemini"], True)
    assert options[CONF_SMOKE_ENTITIES] == ["binary_sensor.smoke"]

    # Clearing a field on one page removes it and leaves the rest alone.
    result = await _options_page(hass, config_entry, "devices")
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_SMOKE_ENTITIES: []})
    await hass.async_block_till_done()
    assert CONF_VOX_PLAYER not in config_entry.options
    assert config_entry.options[CONF_AI_CONSENT] is True


async def test_options_cannot_remove_the_last_alert_target(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    await setup(hass, config_entry)
    result = await _options_page(hass, config_entry, "notify")
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_NOTIFY_SERVICES: []})
    assert result["errors"] == {"base": "no_alert_target"}


async def test_a_phone_only_under_babysitters_is_not_enough(hass: HomeAssistant, pushes: Pushes) -> None:
    entry = make_entry(options={CONF_NOTIFY_SERVICES: [PARENT_A]})
    await setup(hass, entry)
    result = await _options_page(hass, entry, "notify")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_NOTIFY_SERVICES: [], CONF_BABYSITTER_SERVICE: [PARENT_B]}
    )
    assert result["errors"] == {"base": "only_babysitter"}


async def test_several_babysitter_phones(hass: HomeAssistant, pushes: Pushes) -> None:
    # An earlier version stored one babysitter phone as a plain name.
    entry = make_entry(options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_BABYSITTER_SERVICE: PARENT_B})
    await setup(hass, entry)
    async_mock_service(hass, "notify", "mobile_app_granny")

    result = await _options_page(hass, entry, "notify")
    suggested = {str(key): key.description for key in result["data_schema"].schema}
    assert suggested[CONF_BABYSITTER_SERVICE] == {"suggested_value": [PARENT_B]}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_NOTIFY_SERVICES: [PARENT_A], CONF_BABYSITTER_SERVICE: [PARENT_B, "mobile_app_granny"]},
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_BABYSITTER_SERVICE] == [PARENT_B, "mobile_app_granny"]


async def test_add_and_change_a_sleep_place(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    await setup(hass, config_entry)

    result = await hass.config_entries.subentries.async_init(
        (config_entry.entry_id, SUBENTRY_PLACE), context={"source": SOURCE_USER}
    )
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "user")
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], ALL_FIELDS)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], grouped({CONF_PLACE_NAME: " cRiB ", CONF_FRIGATE_CAMERA: "second"})
    )
    assert result["errors"] == {CONF_PLACE_NAME: "duplicate_place"}
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], grouped({CONF_PLACE_NAME: "Pram"}))
    assert result["errors"] == {"base": "no_sound_source"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], grouped({CONF_PLACE_NAME: "Pram", CONF_FRIGATE_CAMERA: "living_room"})
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    by_title = {place.title: place for place in config_entry.subentries.values()}
    assert set(by_title) == {"Crib", "Pram"}

    pram = by_title["Pram"]
    result = await hass.config_entries.subentries.async_init(
        (config_entry.entry_id, SUBENTRY_PLACE),
        context={"source": SOURCE_RECONFIGURE, "subentry_id": pram.subentry_id},
    )
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "reconfigure")
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], grouped({CONF_PLACE_NAME: "Crib", CONF_FRIGATE_CAMERA: "second"})
    )
    assert result["errors"] == {CONF_PLACE_NAME: "duplicate_place"}
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], grouped({CONF_PLACE_NAME: ""}))
    assert result["errors"] == {CONF_PLACE_NAME: "name_required", "base": "no_sound_source"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        grouped({CONF_PLACE_NAME: "Stroller", CONF_FRIGATE_CAMERA: "hall", CONF_DOOR_ENTITY: "binary_sensor.door"}),
    )
    await hass.async_block_till_done()

    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "reconfigure_successful")
    changed = config_entry.subentries[pram.subentry_id]
    assert changed.title == "Stroller"
    assert changed.data[CONF_FRIGATE_CAMERA] == "hall"
    assert changed.data[CONF_DOOR_ENTITY] == "binary_sensor.door"
    places = config_entry.runtime_data.coordinator.places
    assert {place.name for place in places.values()} == {"Crib", "Stroller"}


async def test_radar_only_sleep_place_is_accepted(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    await setup(hass, config_entry)
    result = await hass.config_entries.subentries.async_init(
        (config_entry.entry_id, SUBENTRY_PLACE), context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], ALL_FIELDS)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        grouped({CONF_PLACE_NAME: "Radar Crib", "vital_status_entity": "sensor.radar_status"}),
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    added = next(p for p in config_entry.runtime_data.coordinator.places.values() if p.name == "Radar Crib")
    assert added.vital_status_entity == "sensor.radar_status"


@pytest.mark.parametrize("name", ["+", "#", "a/b", "/", "nur sery", "cam+"])
@pytest.mark.parametrize("key", [CONF_FRIGATE_CAMERA, CONF_BED_ZONE])
async def test_frigate_names_cannot_widen_the_subscription(hass: HomeAssistant, key: str, name: str) -> None:
    """#101: a wildcard camera or zone would let every camera drive this child."""
    place = {CONF_PLACE_NAME: "Crib", CONF_FRIGATE_CAMERA: "nursery", key: name}
    result = await _to_step(hass, USER_INPUT, ALL_FIELDS, grouped(place))
    assert (result["step_id"], result["errors"]) == ("everything", {"base": "bad_mqtt_name"})


async def test_blank_frigate_camera_is_no_source(hass: HomeAssistant) -> None:
    result = await _to_step(hass, USER_INPUT, WITH_FRIGATE, {CONF_PLACE_NAME: "Crib", CONF_FRIGATE_CAMERA: "   "})
    assert (result["step_id"], result["errors"]) == ("place", {CONF_FRIGATE_CAMERA: "bad_mqtt_name"})


@pytest.mark.parametrize("prefix", ["+", "#", "/", "  ", "", "a//b", "frigate/+", "my prefix"])
async def test_topic_prefix_must_be_a_plain_topic(
    hass: HomeAssistant, config_entry: MockConfigEntry, prefix: str
) -> None:
    await setup(hass, config_entry)
    result = await _options_page(hass, config_entry, "devices")
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_TOPIC_PREFIX: prefix})
    assert result["errors"] == {CONF_TOPIC_PREFIX: "bad_topic_prefix"}
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_TOPIC_PREFIX: " /home/frigate/ "})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def _correct(hass: HomeAssistant, entry: MockConfigEntry, name: str, born: str) -> Any:
    result = await entry.start_reconfigure_flow(hass)
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "reconfigure")
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_CHILD_NAME: name, CONF_BIRTH_DATE: born}
    )


async def test_the_due_date_becomes_the_birth_date(
    hass: HomeAssistant, config_entry: MockConfigEntry, pushes: Pushes
) -> None:
    await setup(hass, config_entry)
    before = config_entry.runtime_data.coordinator
    result = await _correct(hass, config_entry, " Mia ", "2027-02-03")
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "reconfigure_successful")
    await hass.async_block_till_done()
    now = config_entry.runtime_data.coordinator
    assert now is not before
    assert (now.child_name, now.birth_date.isoformat()) == ("Mia", "2027-02-03")
    assert (config_entry.title, config_entry.unique_id, config_entry.data[CONF_CHILD_NAME]) == ("Mia", "mia", "Mia")
    assert len(now.places) == 1


async def test_a_child_cannot_take_the_name_of_another(
    hass: HomeAssistant, config_entry: MockConfigEntry, pushes: Pushes
) -> None:
    await setup(hass, config_entry)
    MockConfigEntry(domain=DOMAIN, title="Ben", unique_id="ben").add_to_hass(hass)
    for name, error in (("Ben", "name_taken"), (" ", "name_required")):
        assert (await _correct(hass, config_entry, name, "2027-02-03"))["errors"] == {CONF_CHILD_NAME: error}
    assert config_entry.title == "Testkind"


async def test_a_group_called_all_is_offered_once(hass: HomeAssistant, pushes: Pushes) -> None:
    hass.services.async_register("notify", "all", lambda _: None)
    entry = make_entry(options={CONF_NOTIFY_SERVICES: ["all", PARENT_A]})
    await setup(hass, entry)
    state = hass.states.get(entity_id(hass, entry, "select", "on_duty"))
    assert state is not None and state.attributes["options"] == ["all", PARENT_A]


def test_saving_who_is_told_promises_no_test() -> None:
    texts = json.loads((Path("custom_components/checkbaby") / "strings.json").read_text(encoding="utf-8"))
    assert "next page" in texts["config"]["step"]["notify"]["description"]
    assert "next page" not in texts["options"]["step"]["notify"]["description"]
