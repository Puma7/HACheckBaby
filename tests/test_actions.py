"""Entities that change settings, buttons, actions, the AI assessment, diagnostics."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import json
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_mqtt_message,
    async_mock_service,
)
from pytest_homeassistant_custom_component.typing import MqttMockHAClient

from custom_components.checkbaby import coordinator as coordinator_module
from custom_components.checkbaby.const import (
    CONF_AI_BUDGET,
    CONF_AI_CONSENT,
    CONF_AI_ENTITIES,
    CONF_BABYSITTER_SERVICE,
    CONF_BIRTH_DATE,
    CONF_CAMERA_ENTITY,
    CONF_CHILD_NAME,
    CONF_CRY_ENTITY,
    CONF_NOTIFY_SERVICES,
    DOMAIN,
)
from custom_components.checkbaby.diagnostics import async_get_config_entry_diagnostics
from custom_components.checkbaby.sleep_log import SleepSession
from custom_components.checkbaby.types import AlertKind, AlertLevel

from .conftest import (
    CAMERA,
    PARENT_A,
    PARENT_B,
    advance,
    entity_id,
    make_entry,
    notices,
    setup,
    state_of,
    turn_on,
)
from .test_monitoring import _engine_frame, _radar_reports, _real, _sound, _start

Pushes = dict[str, list[ServiceCall]]

GOOD_ANSWER = {
    "presence": "in_bed",
    "position": "supine",
    "face_visible": True,
    "airway_risk": "none",
    "state": "asleep",
    "hazards": "",
    "view_ok": True,
    "assessment": "ok",
    "confidence": 0.9,
    "reason": "Sleeping on the back.",
}
AI_OPTIONS = {
    CONF_NOTIFY_SERVICES: [PARENT_A, PARENT_B],
    CONF_AI_ENTITIES: ["ai_task.cloud", "ai_task.local"],
    CONF_AI_CONSENT: True,
}


# A sleep place that needs no MQTT, for tests that run on real time.
ENTITY_PLACE = {CONF_CRY_ENTITY: "binary_sensor.cam_cry", CONF_CAMERA_ENTITY: "camera.nursery"}


class FakeAI:
    """Stands in for ai_task.generate_data."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.calls: list[dict[str, Any]] = []
        self.answers: dict[str, Any] = {}
        hass.services.async_register(
            "ai_task", "generate_data", self._handle, supports_response=SupportsResponse.ONLY
        )

    async def _handle(self, call: ServiceCall) -> ServiceResponse:
        self.calls.append(dict(call.data))
        answer = self.answers.get(call.data["entity_id"], GOOD_ANSWER)
        if isinstance(answer, Exception):
            raise answer
        if answer == "slow":
            await asyncio.sleep(0.3)
            answer = GOOD_ANSWER
        return {"conversation_id": "x", "data": answer}


async def _call(hass: HomeAssistant, service: str, data: dict[str, Any] | None = None) -> Any:
    responds = service in ("assess_now", "quick_check", "night_report")
    return await hass.services.async_call(DOMAIN, service, data or {}, blocking=True, return_response=responds)


# -- settings entities -----------------------------------------------------


async def test_switches_numbers_and_selects_change_settings(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, config_entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    await _start(hass, config_entry, freezer, armed=False)
    settings = config_entry.runtime_data.coordinator.settings
    assert state_of(hass, config_entry, "switch", "monitoring") == "off"
    assert state_of(hass, config_entry, "binary_sensor", "quiet_time") == "off"

    for key in ("monitoring", "privacy_mode", "ai_assessment_enabled", "breathing_alert", "audio_relay_enabled"):
        await turn_on(hass, config_entry, key)
    assert (settings.armed, settings.privacy, settings.ai_enabled, settings.breathing_alert, settings.vox_enabled) == (
        True, True, True, True, True,
    )  # fmt: skip
    assert state_of(hass, config_entry, "sensor", "state") == "unknown"  # privacy mode
    privacy = entity_id(hass, config_entry, "switch", "privacy_mode")
    await hass.services.async_call("switch", "turn_off", {"entity_id": privacy}, blocking=True)
    await _sound(hass, freezer, 2)
    assert settings.privacy is False
    assert state_of(hass, config_entry, "binary_sensor", "quiet_time") == "on"

    for key, value, field in (
        ("cry_critical_s", 240, "cry_critical_s"),
        ("noise_margin_db", 12, "noise_margin_db"),
        ("no_breathing_s", 25, "no_breathing_s"),
        ("ai_interval_min", 5, "ai_interval_min"),
        ("temp_min", 17, "temp_min"),
        ("temp_max", 23.5, "temp_max"),
    ):
        number = entity_id(hass, config_entry, "number", key)
        await hass.services.async_call("number", "set_value", {"entity_id": number, "value": value}, blocking=True)
        assert getattr(settings, field) == value
    lowest = hass.states.get(entity_id(hass, config_entry, "number", "no_breathing_s"))
    assert lowest is not None
    assert lowest.attributes["min"] == 20  # never below normal newborn breathing pauses

    for key, option in (("mode", "babysitter"), ("sensitivity", "high"), ("vital_fusion", "any")):
        select = entity_id(hass, config_entry, "select", key)
        await hass.services.async_call("select", "select_option", {"entity_id": select, "option": option}, blocking=True)
        assert state_of(hass, config_entry, "select", key) == option
    assert (settings.mode.value, settings.sensitivity.value, settings.vital_fusion.value) == (
        "babysitter", "high", "any",
    )  # fmt: skip

    on_duty = hass.states.get(entity_id(hass, config_entry, "select", "on_duty"))
    assert on_duty is not None
    assert (on_duty.state, on_duty.attributes["options"]) == ("all", ["all", PARENT_A, PARENT_B])
    settings.on_duty = "mobile_app_gone"
    await _sound(hass, freezer, 2)
    assert state_of(hass, config_entry, "select", "on_duty") == "all"
    assert state_of(hass, config_entry, "sensor", "age_profile") == "newborn"


async def test_babysitter_gets_alerts_only_in_babysitter_mode(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_BABYSITTER_SERVICE: PARENT_B})
    await _start(hass, entry, freezer)
    await _call(hass, "test_alert", {"level": "warning"})
    await _sound(hass, freezer, 2)
    assert (len(_real(pushes[PARENT_A])), len(_real(pushes[PARENT_B]))) == (1, 0)
    await _call(hass, "acknowledge")

    select = entity_id(hass, entry, "select", "mode")
    await hass.services.async_call("select", "select_option", {"entity_id": select, "option": "babysitter"}, blocking=True)
    await _call(hass, "test_alert", {"level": "warning"})
    await _sound(hass, freezer, 2)
    assert len(_real(pushes[PARENT_B])) == 1


async def test_several_babysitters_are_told(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    granny = async_mock_service(hass, "notify", "mobile_app_granny")
    entry = make_entry(
        options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_BABYSITTER_SERVICE: [PARENT_B, "mobile_app_granny", PARENT_A]}
    )
    await _start(hass, entry, freezer)
    select = entity_id(hass, entry, "select", "mode")
    await hass.services.async_call("select", "select_option", {"entity_id": select, "option": "babysitter"}, blocking=True)
    await _call(hass, "test_alert", {"level": "warning"})
    await _sound(hass, freezer, 2)
    # Everyone once, also the parent who is listed twice.
    assert (len(_real(pushes[PARENT_A])), len(_real(pushes[PARENT_B])), len(_real(granny))) == (1, 1, 1)


# -- buttons and actions ---------------------------------------------------


async def test_buttons(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
) -> None:
    await _start(hass, config_entry, freezer)

    async def press(key: str) -> None:
        button = entity_id(hass, config_entry, "button", key)
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
        await _sound(hass, freezer, 2)

    await press("test_alert")
    assert state_of(hass, config_entry, "sensor", "alert_reason") == "test"
    assert _real(pushes[PARENT_A])[-1]["data"]["push"]["sound"]["critical"] == 1
    await press("acknowledge")
    assert state_of(hass, config_entry, "sensor", "alert_reason") == "none"

    await press("snooze")
    settings = config_entry.runtime_data.coordinator.settings
    assert settings.snooze_until > 0

    # Every button shows what it did, on the phone and in Home Assistant's notifications.
    await press("quick_check")
    assert "Testkind: asleep." in _real(pushes[PARENT_A])[-1]["message"]
    assert notices(hass)["quick_check"].startswith("Testkind: asleep.")
    await press("night_report")
    assert "Testkind" in _real(pushes[PARENT_B])[-1]["message"]
    assert notices(hass)["night_report"].startswith("Testkind")
    await press("assess_now")  # no AI configured: it says so
    assert state_of(hass, config_entry, "sensor", "ai_assessment") == "unknown"
    assert notices(hass)["ai_check"].startswith("No AI check: no AI is set up.")
    assert _real(pushes[PARENT_A])[-1]["data"]["tag"].endswith("_ai_check")


async def test_actions_return_data(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
) -> None:
    await _start(hass, config_entry, freezer)
    await _sound(hass, freezer, 60)

    check = await _call(hass, "quick_check", {"notify": True})
    assert (check["state"], check["alert_level"], check["alert"]) == ("asleep", "none", None)
    assert check["asleep_minutes"] == 1
    assert check["summary"].startswith("Testkind: asleep.")
    assert _real(pushes[PARENT_A])[-1]["message"] == check["summary"]

    await _call(hass, "end_sleep", {"config_entry_id": config_entry.entry_id})
    assert state_of(hass, config_entry, "sensor", "state") == "awake"
    await _call(hass, "start_sleep")
    assert state_of(hass, config_entry, "sensor", "state") == "asleep"

    report = await _call(hass, "night_report", {"notify": True})
    assert report["wakeups"] == 1
    assert report["sleep_phases"] == 1
    assert report["slept_seconds"] > 0
    assert _real(pushes[PARENT_A])[-1]["message"] == report["summary"]

    await _call(hass, "snooze", {"minutes": 10})
    snoozed = config_entry.runtime_data.coordinator.settings.snooze_until
    assert snoozed == pytest.approx(coordinator_module.dt_util.utcnow().timestamp() + 600, abs=3)
    assert await _call(hass, "assess_now") == {"assessment": None}


async def test_actions_need_an_unambiguous_child(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    with pytest.raises(ServiceValidationError):
        await _call(hass, "acknowledge")  # nothing is set up

    await setup(hass, config_entry)
    second = MockConfigEntry(
        domain=DOMAIN, title="Zwei", unique_id="zwei", data={CONF_CHILD_NAME: "Zwei", CONF_BIRTH_DATE: "2027-02-14"},
        options={CONF_NOTIFY_SERVICES: [PARENT_A]},
    )  # fmt: skip
    await setup(hass, second)

    with pytest.raises(ServiceValidationError):
        await _call(hass, "acknowledge")
    with pytest.raises(ServiceValidationError):
        await _call(hass, "acknowledge", {"config_entry_id": "nope"})
    await _call(hass, "test_alert", {"config_entry_id": second.entry_id})
    assert state_of(hass, second, "sensor", "alert_reason") == "test"
    assert state_of(hass, config_entry, "sensor", "alert_reason") == "none"


# -- AI assessment -----------------------------------------------------------


async def test_ai_assessment_end_to_end(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(options=AI_OPTIONS)
    ai = FakeAI(hass)
    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "ai_assessment_enabled")

    result = await _call(hass, "assess_now")
    await hass.async_block_till_done()

    assert result["assessment"]["position"] == "supine"
    call = ai.calls[0]
    assert call["entity_id"] == "ai_task.cloud"
    assert call["attachments"][0]["media_content_id"] == "media-source://camera/camera.nursery"
    assert set(call["structure"]) >= {"position", "airway_risk", "confidence"}
    assert "newborn" in call["instructions"]
    assert state_of(hass, entry, "sensor", "ai_assessment") == "ok"
    assert state_of(hass, entry, "sensor", "position") == "supine"
    assert state_of(hass, entry, "binary_sensor", "ai_available") == "on"
    assert state_of(hass, entry, "sensor", "ai_calls_last_hour") == "1"
    attributes = hass.states.get(entity_id(hass, entry, "sensor", "ai_assessment"))
    assert attributes is not None
    assert attributes.attributes["reason"] == "Sleeping on the back."


@pytest.mark.parametrize("changed", [True, False])
async def test_ai_warning_is_rechecked_and_only_then_critical(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes,
    changed: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from homeassistant.components import camera

    frames = iter((b"first", b"second" if changed else b"first"))

    async def picture(*args: Any, **kwargs: Any) -> camera.Image:
        return camera.Image(content_type="image/jpeg", content=next(frames))

    monkeypatch.setattr(camera, "async_get_image", picture)
    entry = make_entry(options=AI_OPTIONS)
    ai = FakeAI(hass)
    ai.answers["ai_task.cloud"] = {**GOOD_ANSWER, "airway_risk": "likely", "assessment": "critical"}
    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "ai_assessment_enabled")

    await _call(hass, "assess_now")
    await _sound(hass, freezer, 2)
    assert state_of(hass, entry, "sensor", "alert_reason") == "airway_risk"
    assert state_of(hass, entry, "sensor", "alert_level") == "warning"
    assert len(ai.calls) == 1

    await _sound(hass, freezer, 18)  # the second look happens by itself
    assert len(ai.calls) == 2
    if not changed:
        assert state_of(hass, entry, "sensor", "alert_level") == "warning"
        return
    assert state_of(hass, entry, "sensor", "alert_level") == "critical"
    assert _real(pushes[PARENT_B])[-1]["title"].startswith("ALARM")


async def test_ai_falls_back_to_the_next_task_and_reports_total_failure(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(options=AI_OPTIONS)
    ai = FakeAI(hass)
    ai.answers["ai_task.cloud"] = HomeAssistantError("quota exceeded")
    await _start(hass, entry, freezer)

    result = await _call(hass, "quick_check", {"with_ai": True})
    assert [call["entity_id"] for call in ai.calls] == ["ai_task.cloud", "ai_task.local"]
    assert result["assessment"] == "ok"
    assert result["assessment_reason"] == "Sleeping on the back."

    ai.answers["ai_task.local"] = {"nonsense": True}
    assert await _call(hass, "assess_now") == {"assessment": None}
    await hass.async_block_till_done()
    assert state_of(hass, entry, "binary_sensor", "ai_available") == "off"
    # A failed AI is not an alert and changes nothing else.
    assert state_of(hass, entry, "sensor", "alert_level") == "none"


async def test_ai_timeout_counts_as_no_answer(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch) -> None:
    # No frozen clock here: the timeout has to run on real time.
    monkeypatch.setattr(coordinator_module, "AI_TIMEOUT_SECONDS", 0.01)
    entry = make_entry(place=ENTITY_PLACE, options={**AI_OPTIONS, CONF_AI_ENTITIES: ["ai_task.cloud"]})
    ai = FakeAI(hass)
    ai.answers["ai_task.cloud"] = "slow"
    await setup(hass, entry)

    assert await _call(hass, "assess_now") == {"assessment": None}
    assert entry.runtime_data.coordinator.monitor.ai_available is False
    await asyncio.sleep(0.35)  # let the abandoned call finish


async def test_assessment_is_refused_while_one_runs_or_the_budget_is_spent(hass: HomeAssistant) -> None:
    entry = make_entry(place=ENTITY_PLACE, options={**AI_OPTIONS, CONF_AI_BUDGET: 1})
    ai = FakeAI(hass)
    ai.answers["ai_task.cloud"] = "slow"
    await setup(hass, entry)
    coordinator = entry.runtime_data.coordinator

    running = hass.async_create_task(coordinator.async_assess("routine"))
    await asyncio.sleep(0.05)
    assert await coordinator.async_assess("manual", manual=True) is None  # one at a time
    assert await running is not None
    assert await coordinator.async_assess("routine") is None  # budget of one per hour is spent
    assert len(ai.calls) == 1


async def test_routine_ai_checks_respect_switch_consent_and_budget(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(options={**AI_OPTIONS, CONF_AI_BUDGET: 2})
    ai = FakeAI(hass)
    await _start(hass, entry, freezer)
    number = entity_id(hass, entry, "number", "ai_interval_min")
    await hass.services.async_call("number", "set_value", {"entity_id": number, "value": 2}, blocking=True)

    switch = entity_id(hass, entry, "switch", "ai_assessment_enabled")
    assert state_of(hass, entry, "switch", "ai_assessment_enabled") == "on"  # on unless paused
    await hass.services.async_call("switch", "turn_off", {"entity_id": switch}, blocking=True)
    await _sound(hass, freezer, 130)
    assert ai.calls == []  # paused

    await turn_on(hass, entry, "ai_assessment_enabled")
    await _sound(hass, freezer, 400)
    assert len(ai.calls) == 2  # the hourly budget stops the third


async def test_privacy_mode_blocks_even_a_manual_ai_check(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory
) -> None:
    entry = make_entry(options=AI_OPTIONS)
    ai = FakeAI(hass)
    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "privacy_mode")

    assert await _call(hass, "assess_now") == {"assessment": None}
    await _call(hass, "quick_check", {"with_ai": True})
    button = entity_id(hass, entry, "button", "assess_now")
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    assert ai.calls == []  # no image leaves the house
    assert "privacy mode is on" in notices(hass)["ai_check"]


async def test_ai_check_button_shows_the_answer_or_why_there_is_none(hass: HomeAssistant, pushes: Pushes) -> None:
    entry = make_entry(place=ENTITY_PLACE, options=AI_OPTIONS)
    ai = FakeAI(hass)
    await setup(hass, entry)
    coordinator = entry.runtime_data.coordinator
    button = entity_id(hass, entry, "button", "assess_now")

    async def press() -> str:
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
        return notices(hass)["ai_check"]

    assert await press() == "Looks fine (90 % sure). Sleeping on the back."
    assert _real(pushes[PARENT_A])[-1]["message"] == "Looks fine (90 % sure). Sleeping on the back."

    ai.answers = {"ai_task.cloud": HomeAssistantError("quota exceeded"), "ai_task.local": {"nonsense": True}}
    assert await press() == "The AI gave no usable answer: ai_task.local: unusable answer"

    ai.answers = {"ai_task.cloud": "slow"}
    running = hass.async_create_task(coordinator.async_assess("manual", manual=True))
    await asyncio.sleep(0.05)
    assert await press() == "An AI check is already running."
    await running


@pytest.mark.parametrize(
    ("place", "options", "said"),
    [
        (ENTITY_PLACE, {**AI_OPTIONS, CONF_AI_CONSENT: False}, "sending pictures is not confirmed"),
        ({CONF_CRY_ENTITY: "binary_sensor.cam_cry"}, AI_OPTIONS, "no camera entity"),
    ],
)
async def test_ai_check_button_names_what_is_missing(
    hass: HomeAssistant, pushes: Pushes, place: dict[str, Any], options: dict[str, Any], said: str
) -> None:
    entry = make_entry(place=place, options=options)
    FakeAI(hass)
    await setup(hass, entry)
    button = entity_id(hass, entry, "button", "assess_now")
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    assert said in notices(hass)["ai_check"]


async def test_no_ai_calls_without_consent(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory
) -> None:
    entry = make_entry(options={**AI_OPTIONS, CONF_AI_CONSENT: False})
    ai = FakeAI(hass)
    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "ai_assessment_enabled")
    await _sound(hass, freezer, 700)
    assert await _call(hass, "assess_now") == {"assessment": None}
    assert ai.calls == []


# -- setup, unload, diagnostics ----------------------------------------------


async def test_unload_and_invalid_birth_date(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    await setup(hass, config_entry)
    coordinator = config_entry.runtime_data.coordinator
    snapshot = coordinator.data
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED
    coordinator.async_refresh_now()  # a late callback after unload does nothing
    assert coordinator.data is snapshot

    broken = make_entry(birth_date="not-a-date")
    broken = MockConfigEntry(domain=DOMAIN, title="Kaputt", data=dict(broken.data))
    broken.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(broken.entry_id)
    assert broken.state is ConfigEntryState.SETUP_ERROR


@pytest.mark.parametrize(("today", "expected"), [("2027-03-01", "newborn"), ("2027-06-01", "infant"), ("2028-03-01", "toddler")])
async def test_age_profile_follows_the_date(
    hass: HomeAssistant, config_entry: MockConfigEntry, freezer: FrozenDateTimeFactory, today: str, expected: str
) -> None:
    freezer.move_to(f"{today} 12:00:00")
    await setup(hass, config_entry)
    assert state_of(hass, config_entry, "sensor", "age_profile") == expected


async def test_age_profile_changes_overnight(
    hass: HomeAssistant, config_entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2027-05-15 23:59:00+00:00")  # born 2027-02-14; day 91 is 2027-05-16
    await setup(hass, config_entry)
    assert state_of(hass, config_entry, "sensor", "age_profile") == "newborn"
    await advance(hass, freezer, 122, step=61)
    assert state_of(hass, config_entry, "sensor", "age_profile") == "infant"


async def test_diagnostics_leave_out_the_childs_details(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
) -> None:
    await _start(hass, config_entry, freezer)
    async_fire_mqtt_message(hass, f"frigate/{CAMERA}/audio/crying", "ON")
    await _sound(hass, freezer, 20)

    data = await async_get_config_entry_diagnostics(hass, config_entry)

    assert data["entry"] == {CONF_CHILD_NAME: "**REDACTED**", CONF_BIRTH_DATE: "**REDACTED**"}
    assert "Testkind" not in str(data)
    assert data["snapshot"]["state"] == "crying"
    assert data["snapshot"]["alert_kind"] == "crying"
    assert data["snapshot"]["level"] == data["snapshot"]["alert_level"] == "warning"
    assert data["settings"]["armed"] is True
    assert any(event["type"] == "alert" for event in data["events"])
    assert data["places"][0]["frigate_camera"] == "redacted_4"
    assert data["places"][0]["camera_entity"] == "camera.redacted_5"
    assert data["options"][CONF_NOTIFY_SERVICES] == ["redacted_1", "redacted_2"]
    assert CAMERA not in str(data) and "parent_a" not in str(data)


async def test_diagnostics_leave_out_names_of_phones_rooms_and_devices(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """#102: notify names and entity IDs often carry a person's or a room's name."""
    names = {
        "notify_services": ["mobile_app_annas_iphone", "mobile_app_bens_pixel"],
        "babysitter_service": ["mobile_app_oma_erika"],
        "critical_tts_services": ["mobile_app_annas_iphone"],
        "local_alarm_entities": ["siren.schlafzimmer_anna"],
        "heartbeat_buttons": ["input_button.mias_deadman"],
        "smoke_entities": ["binary_sensor.mias_zimmer_rauch"],
        "internet_entity": "binary_sensor.fritzbox_mueller",
        "vox_media_player": "media_player.mias_zimmer",
        "ai_task_entities": ["ai_task.mueller_gemini"],
        "dashboard_path": "/lovelace-mia",
    }
    place = {
        "frigate_camera": "mias_zimmer", "bed_zone": "mia.bett", "camera_entity": "camera.mias_zimmer",
        "door_entity": "binary_sensor.tuer_mia", "temperature_entity": "sensor.mia_temp",
        "presence_entity": "binary_sensor.mia_bett", "engine_id": "mia-engine",
    }
    entry = make_entry(options=names, place=place)
    await setup(hass, entry)
    await hass.services.async_call(
        "select", "select_option",
        {"entity_id": entity_id(hass, entry, "select", "on_duty"), "option": "mobile_app_bens_pixel"}, blocking=True,
    )
    entry.runtime_data.coordinator.monitor.ai_failed(
        0.0, "ai_task.mueller_gemini: Entity camera.mias_zimmer of AI_Task.Mueller_Gemini timed out after 3.5 s"
    )
    data = await async_get_config_entry_diagnostics(hass, entry)
    dump = str(data).lower()
    for word in ("anna", "ben", "erika", "mia", "mueller", "schlafzimmer", "lovelace"):
        assert word not in dump, word
    options = data["options"]
    # The same phone gets the same token everywhere in the file; entity IDs keep their domain.
    assert options["notify_services"][0] == options["critical_tts_services"][0]
    assert data["settings"]["on_duty"] == options["notify_services"][1]
    assert options["local_alarm_entities"][0].startswith("siren.redacted_")
    assert data["places"][0]["door_entity"].startswith("binary_sensor.redacted_")
    assert data["places"][0]["bed_zone"].startswith("redacted_")  # a dot in a name is no domain
    # An error keeps its words and names the entity by the same token.
    task, picture = options["ai_task_entities"][0], data["places"][0]["camera_entity"]
    assert data["events"][-1]["error"] == f"{task}: Entity {picture} of {task} timed out after 3.5 s"


async def test_function_test_end_to_end_and_its_reminder(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
) -> None:
    await _start(hass, config_entry, freezer)
    issue_id = f"function_test_due_{config_entry.entry_id}"
    registry = ir.async_get(hass)
    assert registry.async_get_issue(DOMAIN, issue_id) is None

    async def press(key: str) -> None:
        button = entity_id(hass, config_entry, "button", key)
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
        await _sound(hass, freezer, 2)

    async def run_passing_test() -> None:
        await press("function_test")
        assert notices(hass)["function_test"].startswith("Function test running for 5 min.")
        assert state_of(hass, config_entry, "sensor", "alert_reason") == "test"
        assert config_entry.runtime_data.coordinator.monitor.alerts.active[AlertKind.TEST].level is AlertLevel.CRITICAL
        async_fire_mqtt_message(hass, f"frigate/{CAMERA}/audio/crying", "ON")
        await _sound(hass, freezer, 4)  # the level changes: sound arrives
        # "Seen" on the phone.
        hass.bus.async_fire("mobile_app_notification_action", {"action": _real(pushes[PARENT_A])[-1]["data"]["actions"][0]["action"]})
        async_fire_mqtt_message(hass, f"frigate/{CAMERA}/audio/crying", "OFF")
        await _sound(hass, freezer, 2)
        assert notices(hass)["function_test"].startswith("Testkind: function test passed.")

    await run_passing_test()
    passed_at = state_of(hass, config_entry, "sensor", "last_function_test")
    assert passed_at not in ("unknown", "unavailable")

    # 30 days later the reminder appears; a failed test does not remove it, nor move the time.
    await _sound(hass, freezer, 2)
    freezer.tick(31 * 86400)
    await _sound(hass, freezer, 2)
    assert registry.async_get_issue(DOMAIN, issue_id) is not None
    await press("function_test")
    await _sound(hass, freezer, 302)
    assert "NOT passed" in notices(hass)["function_test"]
    assert registry.async_get_issue(DOMAIN, issue_id) is not None
    assert state_of(hass, config_entry, "sensor", "last_function_test") == passed_at

    # A passed test removes it.
    await run_passing_test()
    await _sound(hass, freezer, 2)
    assert registry.async_get_issue(DOMAIN, issue_id) is None
    assert state_of(hass, config_entry, "sensor", "last_function_test") != passed_at

    # With the reminder off it does not come back.
    freezer.tick(31 * 86400)

    number = entity_id(hass, config_entry, "number", "function_test_days")
    await hass.services.async_call("number", "set_value", {"entity_id": number, "value": 0}, blocking=True)
    await _sound(hass, freezer, 2)
    assert registry.async_get_issue(DOMAIN, issue_id) is None


async def _at_local(freezer: FrozenDateTimeFactory, hour: float) -> None:
    start = dt_util.start_of_local_day(dt_util.now()) + timedelta(hours=hour)
    freezer.move_to(start)


async def test_morning_report_is_sent_once_at_its_hour(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: dict[str, list[ServiceCall]]
) -> None:
    await _at_local(freezer, 6.0)
    entry = make_entry()
    await _start(hass, entry, freezer)
    number = entity_id(hass, entry, "number", "morning_report_hour")
    await hass.services.async_call("number", "set_value", {"entity_id": number, "value": 6.5}, blocking=True)
    await _sound(hass, freezer, 20 * 60)
    assert state_of(hass, entry, "sensor", "state") == "asleep"
    assert "morning_report" not in notices(hass)

    await _sound(hass, freezer, 12 * 60)
    message = notices(hass)["morning_report"]
    assert message.startswith(("Good morning.", "Guten Morgen."))
    sent = [push for push in _real(pushes[PARENT_A]) if push["message"] == message]
    assert len(sent) == 1
    history = entry.runtime_data.coordinator.monitor.night_history
    # The report does not end the night: it is recorded at noon (#100).
    assert history.nights == [] and history.reported is not None

    await _sound(hass, freezer, 60)
    assert [push for push in _real(pushes[PARENT_A]) if push["message"] == message] == sent
    await _at_local(freezer, 12.0)
    await _sound(hass, freezer, 4)
    assert len(history.nights) == 1
    assert [push for push in _real(pushes[PARENT_A]) if push["message"] == message] == sent


@pytest.mark.parametrize("report_hour", [0.25, 5.5, 7.0])
async def test_an_early_report_hour_keeps_the_rest_of_the_night(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    freezer: FrozenDateTimeFactory,
    pushes: dict[str, list[ServiceCall]],
    report_hour: float,
) -> None:
    await _at_local(freezer, 22.0)
    entry = make_entry()
    await _start(hass, entry, freezer)
    number = entity_id(hass, entry, "number", "morning_report_hour")
    await hass.services.async_call("number", "set_value", {"entity_id": number, "value": report_hour}, blocking=True)
    await _sound(hass, freezer, 20 * 60)
    assert state_of(hass, entry, "sensor", "state") == "asleep"
    history = entry.runtime_data.coordinator.monitor.night_history

    await _at_local(freezer, 24 + report_hour)
    await _sound(hass, freezer, 4)
    assert "morning_report" in notices(hass)
    assert history.nights == []
    at_report = entry.runtime_data.coordinator.night_report()["slept_seconds"]

    await _at_local(freezer, 7.5)  # the child sleeps on until 07:30
    await _sound(hass, freezer, 4)
    await _at_local(freezer, 12.0)
    await _sound(hass, freezer, 4)
    assert len(history.nights) == 1
    assert history.nights[0]["slept_s"] >= at_report + 3600 * (7.5 - report_hour) - 60


async def test_a_night_still_open_when_the_next_begins_is_recorded(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory
) -> None:
    """Home Assistant was down from the night until after 18:00 the next day."""
    await _at_local(freezer, 22.0)
    entry = make_entry()
    await _start(hass, entry, freezer)
    await _sound(hass, freezer, 20 * 60)
    history = entry.runtime_data.coordinator.monitor.night_history
    assert history.open_night is not None and history.nights == []

    await _at_local(freezer, 24 + 19.0)
    await _sound(hass, freezer, 4)
    assert [record["night"] for record in history.nights] == [history.nights[0]["night"]]
    assert history.nights[0]["slept_s"] > 0


@pytest.mark.parametrize("report_hour", [0.0, 7.0])
async def test_without_a_report_the_night_is_recorded_at_noon(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, report_hour: float
) -> None:
    # 10:00 is too late for a report at 07:00 (Home Assistant was down); 0 switches it off.
    await _at_local(freezer, 10.0)
    entry = make_entry()
    await _start(hass, entry, freezer)
    number = entity_id(hass, entry, "number", "morning_report_hour")
    await hass.services.async_call("number", "set_value", {"entity_id": number, "value": report_hour}, blocking=True)
    history = entry.runtime_data.coordinator.monitor.night_history
    await _sound(hass, freezer, 60)
    assert history.nights == []

    await _at_local(freezer, 11.99)
    await _sound(hass, freezer, 60)
    assert len(history.nights) == 1
    assert "morning_report" not in notices(hass)
    report = entry.runtime_data.coordinator.night_report()
    assert {"breath_rate_mean", "heart_rate_mean"} <= report.keys()

    # From 18:00 a new night runs; it is not closed before the next morning.
    await _at_local(freezer, 18.5)
    await _sound(hass, freezer, 60)
    assert len(history.nights) == 1


@pytest.mark.parametrize("switched_on", [True, False])
async def test_gentle_notes_when_switched_on(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    freezer: FrozenDateTimeFactory,
    pushes: dict[str, list[ServiceCall]],
    monkeypatch: pytest.MonkeyPatch,
    switched_on: bool,
) -> None:
    entry = make_entry()
    await _start(hass, entry, freezer)
    if switched_on:
        await turn_on(hass, entry, "tired_note")
    coordinator = entry.runtime_data.coordinator
    calm = iter([True])
    monkeypatch.setattr(coordinator.monitor, "take_awake_note", lambda: next(calm, False))
    assert coordinator.monitor.wake_window is not None
    low, high = coordinator.monitor.wake_window
    now = float(round(dt_util.utcnow().timestamp()))
    coordinator.monitor.sleep_log.sessions.append(SleepSession(start=now - 7200, end=now - low - 30))
    await _sound(hass, freezer, 4)

    window = hass.states.get(entity_id(hass, entry, "sensor", "tired_window"))
    assert window is not None
    assert dt_util.parse_datetime(window.state) == dt_util.utc_from_timestamp(now - 30)
    assert window.attributes["window_end"] == dt_util.utc_from_timestamp(now - low - 30 + high)
    assert ("tired" in notices(hass)) is switched_on
    assert "awake" in notices(hass)
    count = len(_real(pushes[PARENT_A]))
    await _sound(hass, freezer, 10)
    assert len(_real(pushes[PARENT_A])) == count


def test_the_monitor_names_the_sound_source_like_the_coordinator() -> None:
    from custom_components.checkbaby.const import SOURCE_AUDIO  # noqa: PLC0415
    from custom_components.checkbaby.monitor import AUDIO  # noqa: PLC0415

    assert AUDIO == SOURCE_AUDIO


async def test_priority_ai_bypasses_exhausted_budget_and_includes_context(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    from custom_components.checkbaby.const import (  # noqa: PLC0415
        CONF_FRIGATE_CAMERA,
        CONF_TEMPERATURE_ENTITY,
        CONF_VITAL_STATUS_ENTITY,
    )

    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: CAMERA,
            CONF_CAMERA_ENTITY: "camera.nursery",
            CONF_TEMPERATURE_ENTITY: "sensor.nursery_temp",
            CONF_VITAL_STATUS_ENTITY: "sensor.radar_status",
        },
        options={**AI_OPTIONS, CONF_AI_BUDGET: 1},
    )
    hass.states.async_set("sensor.nursery_temp", "20.5")
    hass.states.async_set("sensor.radar_status", "periodic")
    ai = FakeAI(hass)
    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "ai_assessment_enabled")
    await turn_on(hass, entry, "breathing_alert")

    # Exhaust the hourly budget with one manual call.
    await _call(hass, "assess_now")
    assert len(ai.calls) == 1
    assert "room temperature 20.5 C" in ai.calls[0]["instructions"]
    assert "English" in ai.calls[0]["instructions"]

    # A no_breathing alert must still get its priority AI check even with budget exhausted,
    # and its result is pushed as a cross-modal follow-up to ALL parents without clearing NO_BREATHING.
    select = entity_id(hass, entry, "select", "on_duty")
    await hass.services.async_call("select", "select_option", {"entity_id": select, "option": PARENT_A}, blocking=True)
    await _radar_reports(hass, freezer, "sensor.radar_status", "periodic", 16)
    await _radar_reports(hass, freezer, "sensor.radar_status", "no_motion", 26)
    assert len(ai.calls) == 2
    assert "Priority check" in ai.calls[1]["instructions"]
    assert state_of(hass, entry, "sensor", "alert_reason") == "no_breathing"
    assert state_of(hass, entry, "sensor", "alert_level") == "critical"
    assert notices(hass)["no_breathing_ai"].startswith("Looks fine")
    assert any(msg["data"].get("tag", "").endswith("_no_breathing_ai") for msg in _real(pushes[PARENT_B]))

    # Re-run no_breathing follow-up with a warning verdict too.
    ai.answers["ai_task.cloud"] = {**GOOD_ANSWER, "assessment": "warning", "airway_risk": "likely", "reason": "Face covered."}
    await entry.runtime_data.coordinator.async_assess("no_breathing", manual=True)
    assert notices(hass)["no_breathing_ai"].startswith("Please check")
    assert state_of(hass, entry, "sensor", "alert_reason") == "no_breathing"


async def test_shadow_no_breathing_does_not_send_ai_followup_push(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
) -> None:
    from custom_components.checkbaby.const import (  # noqa: PLC0415
        CONF_CAMERA_ENTITY,
        CONF_FRIGATE_CAMERA,
        CONF_VITAL_STATUS_ENTITY,
    )

    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: "nursery",
            CONF_CAMERA_ENTITY: "camera.nursery",
            CONF_VITAL_STATUS_ENTITY: "sensor.shadow_radar_status",
        },
        options={
            CONF_NOTIFY_SERVICES: [PARENT_A, PARENT_B],
            CONF_AI_ENTITIES: ["ai_task.cloud"],
            CONF_AI_CONSENT: True,
        },
    )
    hass.states.async_set("sensor.shadow_radar_status", "periodic")
    ai = FakeAI(hass)
    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "ai_assessment_enabled")
    # breathing_alert stays OFF (default shadow / record-only mode).

    await _radar_reports(hass, freezer, "sensor.shadow_radar_status", "periodic", 16)
    await _radar_reports(hass, freezer, "sensor.shadow_radar_status", "no_motion", 26)

    assert len(ai.calls) == 1
    assert "no_breathing_ai" not in notices(hass)
    assert not any(msg["data"].get("tag", "").endswith("_no_breathing_ai") for msg in _real(pushes[PARENT_A]))
    assert not any(msg["data"].get("tag", "").endswith("_no_breathing_ai") for msg in _real(pushes[PARENT_B]))


async def test_priority_ai_is_capped_and_deduplicated_on_flapping_vital_sensor(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
) -> None:
    from custom_components.checkbaby.ai_policy import PRIORITY_PER_HOUR  # noqa: PLC0415
    from custom_components.checkbaby.const import CONF_ENGINE_ID, CONF_FRIGATE_CAMERA  # noqa: PLC0415

    entry = make_entry(
        place={
            CONF_FRIGATE_CAMERA: CAMERA,
            CONF_CAMERA_ENTITY: "camera.nursery",
            CONF_ENGINE_ID: "crib",
        },
        options={**AI_OPTIONS, CONF_AI_BUDGET: 1},
    )
    ai = FakeAI(hass)
    await _start(hass, entry, freezer)
    await turn_on(hass, entry, "ai_assessment_enabled")
    await turn_on(hass, entry, "breathing_alert")

    async_fire_mqtt_message(hass, "checkbaby/engine/crib/availability", "online")
    # Exhaust routine hourly budget of 1.
    await _call(hass, "assess_now")
    assert len(ai.calls) == 1

    async def trigger_cycle(wait_before_s: int) -> None:
        for _ in range(max(1, wait_before_s // 2)):
            async_fire_mqtt_message(
                hass, "checkbaby/engine/crib/state", _engine_frame("periodic", 38.0)
            )
            await _sound(hass, freezer, 2)
        for _ in range(12):
            async_fire_mqtt_message(
                hass, "checkbaby/engine/crib/state", _engine_frame("no_motion", None)
            )
            await _sound(hass, freezer, 2)
        async_fire_mqtt_message(
            hass, "checkbaby/engine/crib/state", _engine_frame("periodic", 38.0)
        )
        await _sound(hass, freezer, 2)

    # Rapid flapping (4 cycles within 112 s): per-reason cooldown allows only 1 post-limit call!
    for _ in range(4):
        await trigger_cycle(2)
    assert len(ai.calls) == 2

    # Direct priority call while still inside the 120 s cooldown is also refused by async_assess().
    assert await entry.runtime_data.coordinator.async_assess("no_breathing", priority=True) is None

    # Even spacing flaps beyond the 120 s cooldown hits the hard hourly emergency cap (PRIORITY_PER_HOUR).
    for _ in range(PRIORITY_PER_HOUR + 2):
        await trigger_cycle(130)
    assert len(ai.calls) == 1 + PRIORITY_PER_HOUR


async def test_shutdown_saves_first_and_handles_notification_timeout(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Real time (no freezer) so asyncio.timeout fires cleanly.
    entry = make_entry(place=ENTITY_PLACE)
    await setup(hass, entry)
    coordinator = entry.runtime_data.coordinator
    coordinator.settings.armed = True
    events: list[str] = []

    async def fake_save(data: Any) -> None:
        events.append("saved")

    async def slow_send(*args: Any, **kwargs: Any) -> None:
        events.append("notify_started")
        await asyncio.sleep(1.0)

    monkeypatch.setattr(coordinator._store, "async_save", fake_save)
    monkeypatch.setattr(coordinator.notifier, "async_send_text", slow_send)
    orig_timeout = asyncio.timeout
    monkeypatch.setattr(coordinator_module.asyncio, "timeout", lambda _: orig_timeout(0.02))

    await coordinator._handle_stop(None)  # type: ignore[arg-type]
    assert events == ["saved", "notify_started"]


async def test_disarmed_idle_ticks_do_not_reschedule_saves(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory
) -> None:
    entry = make_entry()
    await _start(hass, entry, freezer, armed=False)
    coordinator = entry.runtime_data.coordinator
    # Flush the initial save from start.
    await coordinator._store.async_save(coordinator._data_to_save())
    assert coordinator._save_scheduled is False

    # Idle tick while disarmed with unchanged snapshot must not schedule another SD-card write.
    await _sound(hass, freezer, 5)
    assert coordinator._save_scheduled is False
