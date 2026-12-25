"""Nothing stays behind: sirens, speakers, sleep places, phones and videos after a change of the setup."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import EVENT_HOMEASSISTANT_FINAL_WRITE, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Context, CoreState, HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, Unauthorized, UnknownUser
from homeassistant.helpers import entity_registry as er, issue_registry as ir
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, MockUser, async_mock_service

from custom_components.checkbaby import notifier
from custom_components.checkbaby.const import (
    CONF_AUDIO_URL,
    CONF_CAMERA_ENTITY,
    CONF_CRY_ENTITY,
    CONF_LOCAL_ALARM,
    CONF_NOTIFY_SERVICES,
    CONF_PUSH_CLIP,
    CONF_VOX_PLAYER,
    DOMAIN,
)
from custom_components.checkbaby.diagnostics import async_get_config_entry_diagnostics
from custom_components.checkbaby.discovery import frigate_camera_entities
from custom_components.checkbaby.types import AlertKind, AlertLevel

from .conftest import PARENT_A, PARENT_B, SIREN, advance, entity_id, make_entry, notices, setup, state_of, turn_on
from .test_clips import Camera, _files, camera  # noqa: F401 - the fixture

type Calls = dict[str, list[ServiceCall]]

CRY = "binary_sensor.cry"
OTHER_CRY = "binary_sensor.other_cry"
PLACE = {CONF_CRY_ENTITY: CRY, CONF_CAMERA_ENTITY: "camera.nursery"}
PLAYER = "media_player.bedroom"
pytestmark = pytest.mark.usefixtures("speakers")


@pytest.fixture(autouse=True)
def _quiet(hass: HomeAssistant) -> None:
    hass.states.async_set(CRY, "off")
    hass.states.async_set(OTHER_CRY, "off")


async def _settle(hass: HomeAssistant) -> None:
    await hass.async_block_till_done(wait_background_tasks=True)


async def _armed(hass: HomeAssistant, **kwargs: Any) -> MockConfigEntry:
    entry = make_entry(**{"place": PLACE, **kwargs})
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    return entry


async def _siren_on(hass: HomeAssistant, entry: MockConfigEntry, freezer: FrozenDateTimeFactory) -> None:
    entry.runtime_data.coordinator.test_alert(AlertLevel.CRITICAL)
    await advance(hass, freezer, 70)
    await _settle(hass)


def _state(hass: HomeAssistant, entity: str) -> str | None:
    state = hass.states.get(entity)
    return state.state if state else None


# -- the local alarm ---------------------------------------------------------


async def test_a_siren_taken_out_of_the_options_while_it_sounds_is_switched_off(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Calls, local_alarm: Calls
) -> None:
    entry = await _armed(hass)
    await _siren_on(hass, entry, freezer)
    assert _state(hass, SIREN) == "on"
    hass.config_entries.async_update_entry(entry, options={CONF_NOTIFY_SERVICES: [PARENT_A]})
    await _settle(hass)
    assert _state(hass, SIREN) == "off"


async def test_a_siren_no_longer_configured_is_switched_off_once_it_can_be(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Calls, local_alarm: Calls,
    hass_storage: dict[str, Any],
) -> None:
    """It failed to switch off, then Home Assistant restarted, and its integration loads late."""
    entry = make_entry(place=PLACE, options={CONF_NOTIFY_SERVICES: [PARENT_A]})
    key = f"{DOMAIN}.{entry.entry_id}"
    hass_storage[key] = {
        "version": 1, "minor_version": 1, "key": key, "data": {"pending_outputs": [SIREN, "nonsense", 7]},
    }
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await advance(hass, freezer, 10)
    assert entry.runtime_data.coordinator.notifier.pending_outputs() == [SIREN]
    hass.states.async_set(SIREN, "on")
    await advance(hass, freezer, 6)
    await _settle(hass)
    assert _state(hass, SIREN) == "off"
    assert entry.runtime_data.coordinator.notifier.pending_outputs() == []


async def test_without_a_local_alarm_none_is_reported_as_on(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Calls, local_alarm: Calls
) -> None:
    """The siren, no longer in the options, cannot be switched off at first, and the alert goes on (#162)."""
    entry = await _armed(hass)
    hass.states.async_set(CRY, "on")
    await advance(hass, freezer, 120)
    await _settle(hass)
    assert entry.runtime_data.coordinator.notifier.local_on

    async def refuse(call: ServiceCall) -> None:
        raise HomeAssistantError("not now")

    hass.services.async_register("homeassistant", "turn_off", refuse)
    hass.config_entries.async_update_entry(entry, options={CONF_NOTIFY_SERVICES: [PARENT_A]})
    await _settle(hass)
    coordinator = entry.runtime_data.coordinator
    for _ in range(20):
        await advance(hass, freezer, 2)
        await _settle(hass)
        assert coordinator.monitor.alerts.local_wanted()
        assert not coordinator.notifier.local_on


async def test_a_lamp_that_was_on_before_the_alert_stays_on(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Calls, local_alarm: Calls
) -> None:
    """Whoever walks through the lit hall and taps "Seen" must not stand in the dark."""
    lamp = "light.hall"
    hass.states.async_set(lamp, "on")
    entry = await _armed(hass, options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_LOCAL_ALARM: [lamp]})
    await _siren_on(hass, entry, freezer)
    entry.runtime_data.coordinator.acknowledge()
    await advance(hass, freezer, 6)
    await _settle(hass)
    assert _state(hass, lamp) == "on"


# -- sleep places ------------------------------------------------------------


async def test_the_only_sleep_place_left_takes_over(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Calls
) -> None:
    entry = await _armed(hass, places=[("Crib", PLACE), ("Pram", {CONF_CRY_ENTITY: OTHER_CRY})])
    hass.config_entries.async_remove_subentry(entry, next(iter(entry.subentries)))
    await _settle(hass)
    assert state_of(hass, entry, "select", "active_place") == "Pram"
    hass.states.async_set(OTHER_CRY, "on")
    await advance(hass, freezer, 40)
    assert state_of(hass, entry, "binary_sensor", "crying") == "on"


async def test_among_several_sleep_places_a_person_chooses(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Calls
) -> None:
    entry = await _armed(
        hass, places=[("Crib", PLACE), ("Pram", {CONF_CRY_ENTITY: OTHER_CRY}), ("Cot", {CONF_CRY_ENTITY: OTHER_CRY})]
    )
    hass.config_entries.async_remove_subentry(entry, next(iter(entry.subentries)))
    await _settle(hass)
    registry = ir.async_get(hass)
    assert registry.async_get_issue(DOMAIN, f"choose_sleep_place_{entry.entry_id}") is not None
    assert registry.async_get_issue(DOMAIN, f"no_sleep_place_{entry.entry_id}") is None
    await advance(hass, freezer, 200)
    coordinator = entry.runtime_data.coordinator
    # The alert about it must not keep anybody from ending it.
    assert coordinator.monitor.alerts.needs_attention()
    await coordinator.async_set_setting("active_place", next(iter(coordinator.places)))
    assert registry.async_get_issue(DOMAIN, f"choose_sleep_place_{entry.entry_id}") is None
    assert coordinator.active_place is not None


async def test_the_place_is_not_changed_away_from_an_unanswered_alert(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Calls
) -> None:
    entry = await _armed(hass, places=[("Crib", PLACE), ("Pram", {CONF_CRY_ENTITY: OTHER_CRY})])
    coordinator = entry.runtime_data.coordinator
    coordinator.test_alert(AlertLevel.CRITICAL)
    with pytest.raises(HomeAssistantError, match="Answer the active alert first"):
        await coordinator.async_set_setting("active_place", list(coordinator.places)[1])


# -- the audio relay ---------------------------------------------------------


async def _relaying(hass: HomeAssistant, freezer: FrozenDateTimeFactory, **kwargs: Any) -> MockConfigEntry:
    entry = await _armed(
        hass, options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_VOX_PLAYER: PLAYER},
        **{"place": {**PLACE, CONF_AUDIO_URL: "http://x/crib"}, **kwargs},
    )
    await turn_on(hass, entry, "audio_relay_enabled")
    hass.states.async_set(CRY, "on")
    await advance(hass, freezer, 6)
    await _settle(hass)
    return entry


async def test_the_relay_follows_the_sleep_place(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Calls
) -> None:
    play = async_mock_service(hass, "media_player", "play_media")
    stop = async_mock_service(hass, "media_player", "media_stop")
    entry = await _relaying(hass, freezer, places=[
        ("Crib", {**PLACE, CONF_AUDIO_URL: "http://x/crib"}),
        ("Pram", {CONF_CRY_ENTITY: OTHER_CRY, CONF_AUDIO_URL: "http://x/pram"}),
    ])
    hass.states.async_set(CRY, "off")
    await hass.services.async_call(
        "select", "select_option",
        {"entity_id": entity_id(hass, entry, "select", "active_place"), "option": "Pram"}, blocking=True,
    )
    await advance(hass, freezer, 4)
    await _settle(hass)
    assert len(stop) == 1
    assert state_of(hass, entry, "binary_sensor", "audio_relay") == "off"
    hass.states.async_set(OTHER_CRY, "on")
    await advance(hass, freezer, 6)
    await _settle(hass)
    assert [call.data["media_content_id"] for call in play] == ["http://x/crib", "http://x/pram"]


async def test_a_relay_that_did_not_start_is_shown_as_off_and_tried_again(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Calls
) -> None:
    calls: list[ServiceCall] = []

    async def play(call: ServiceCall) -> None:
        calls.append(call)
        if len(calls) == 1:
            raise HomeAssistantError("the speaker is off")

    hass.services.async_register("media_player", "play_media", play)
    async_mock_service(hass, "media_player", "media_stop")
    entry = await _relaying(hass, freezer)
    assert len(calls) == 1
    assert state_of(hass, entry, "binary_sensor", "audio_relay") == "off"
    await advance(hass, freezer, 34)
    await _settle(hass)
    assert len(calls) == 2
    assert state_of(hass, entry, "binary_sensor", "audio_relay") == "on"


async def test_the_relay_ends_when_home_assistant_stops(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Calls
) -> None:
    async_mock_service(hass, "media_player", "play_media")
    stop = async_mock_service(hass, "media_player", "media_stop")
    await _relaying(hass, freezer)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await _settle(hass)
    assert len(stop) == 1


async def test_a_relay_that_ended_with_home_assistant_is_not_taken_for_playing(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Calls, hass_storage: dict[str, Any]
) -> None:
    """While it stops, Home Assistant writes what is stored only at the very end (#161)."""
    async_mock_service(hass, "media_player", "play_media")
    async_mock_service(hass, "media_player", "media_stop")
    entry = await _relaying(hass, freezer)
    coordinator = entry.runtime_data.coordinator
    assert coordinator.relay.player == PLAYER
    for state, event in (
        (CoreState.stopping, EVENT_HOMEASSISTANT_STOP), (CoreState.final_write, EVENT_HOMEASSISTANT_FINAL_WRITE),
    ):
        hass.set_state(state)
        hass.bus.async_fire(event)
        await _settle(hass)
    assert hass_storage[f"{DOMAIN}.{entry.entry_id}"]["data"]["relay_player"] is None
    hass.set_state(CoreState.running)


async def test_the_speaker_of_a_deleted_sleep_place_is_stopped(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Calls
) -> None:
    """It could not be stopped before, and the place that is left is loud as well."""
    play = async_mock_service(hass, "media_player", "play_media")
    stops: list[ServiceCall] = []

    async def stop(call: ServiceCall) -> None:
        stops.append(call)
        if len(stops) == 1:
            raise HomeAssistantError("not now")

    hass.services.async_register("media_player", "media_stop", stop)
    entry = await _relaying(hass, freezer, places=[
        ("Crib", {**PLACE, CONF_AUDIO_URL: "http://x/crib"}),
        ("Pram", {CONF_CRY_ENTITY: OTHER_CRY, CONF_AUDIO_URL: "http://x/pram"}),
    ])
    hass.states.async_set(OTHER_CRY, "on")
    hass.config_entries.async_remove_subentry(entry, next(iter(entry.subentries)))
    await _settle(hass)
    await advance(hass, freezer, 40)
    await _settle(hass)
    assert [call.data["media_content_id"] for call in play] == ["http://x/crib", "http://x/pram"]


async def test_nobody_is_told_of_a_stop_while_nothing_is_monitored(hass: HomeAssistant, pushes: Calls) -> None:
    await setup(hass, make_entry(place=PLACE))
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await _settle(hass)
    assert pushes[PARENT_A] == []


# -- a deleted child, privacy ------------------------------------------------


async def test_a_deleted_child_takes_its_alerts_along(
    hass: HomeAssistant, pushes: Calls, local_alarm: Calls
) -> None:
    entry = await _armed(hass)
    entry.runtime_data.coordinator.test_alert(AlertLevel.CRITICAL)
    await _settle(hass)
    assert notices(hass)
    assert await hass.config_entries.async_remove(entry.entry_id)
    await _settle(hass)
    assert [pushes[name][-1].data["message"] for name in (PARENT_A, PARENT_B)] == ["clear_notification"] * 2
    assert not notices(hass)


async def test_a_phone_that_hangs_does_not_hold_up_the_deletion(hass: HomeAssistant) -> None:
    async def hang(call: ServiceCall) -> None:
        await asyncio.Event().wait()

    hass.services.async_register("notify", PARENT_A, hang)
    with patch.object(notifier, "_DELIVERY_SECONDS", 0.01):
        await notifier.async_forget_alerts(hass, "child", {AlertKind.CRYING.value: [PARENT_A, "gone", 7]})


async def test_a_video_recorded_into_privacy_mode_is_deleted(
    hass: HomeAssistant, camera: Camera, pushes: Calls, tmp_path: Any  # noqa: F811
) -> None:
    """Also when the alert it belongs to is still active, such as a test alert."""
    entry = await _armed(hass, options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_PUSH_CLIP: True})
    coordinator = entry.runtime_data.coordinator
    camera.during = lambda: hass.async_create_task(coordinator.async_set_setting("privacy", True))
    coordinator.test_alert(AlertLevel.WARNING)
    await _settle(hass)
    assert camera.calls
    assert AlertKind.TEST in coordinator.monitor.alerts.active
    assert not _files(tmp_path)


async def test_privacy_mode_deletes_the_video_of_an_alert_that_goes_on(
    hass: HomeAssistant, camera: Camera, pushes: Calls, tmp_path: Any  # noqa: F811
) -> None:
    entry = await _armed(hass, options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_PUSH_CLIP: True})
    coordinator = entry.runtime_data.coordinator
    coordinator.test_alert(AlertLevel.WARNING)
    await _settle(hass)
    assert _files(tmp_path)
    await turn_on(hass, entry, "privacy_mode")
    assert AlertKind.TEST in coordinator.monitor.alerts.active
    assert not _files(tmp_path)


@pytest.mark.parametrize("fails", [False, True])
async def test_a_video_from_a_short_time_of_privacy_is_deleted(
    hass: HomeAssistant, camera: Camera, pushes: Calls, tmp_path: Any, fails: bool  # noqa: F811
) -> None:
    """Privacy mode is on and off again before the camera has finished."""
    entry = await _armed(hass, options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_PUSH_CLIP: True})
    coordinator = entry.runtime_data.coordinator

    async def record(call: ServiceCall) -> None:
        for privacy in (True, False):
            await coordinator.async_set_setting("privacy", privacy)
        # The camera goes on writing, whatever was deleted meanwhile.
        file = Path(call.data["filename"])
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"video")
        if fails:
            raise HomeAssistantError("the stream broke off")

    hass.services.async_register("camera", "record", record)
    coordinator.test_alert(AlertLevel.WARNING)
    await _settle(hass)
    assert AlertKind.TEST in coordinator.monitor.alerts.active
    assert not _files(tmp_path)
    assert not any("video" in call.data["data"] for call in pushes[PARENT_A])


# -- who may do what ---------------------------------------------------------


@pytest.mark.parametrize(
    ("action", "data", "needs"),
    [
        ("night_report", {}, "read"),
        ("night_report", {"notify": True}, "control"),
        ("quick_check", {}, "read"),
        ("quick_check", {"with_ai": True}, "control"),
        ("acknowledge", {}, "control"),
        ("snooze", {}, "control"),
        ("start_sleep", {}, "control"),
    ],
)
async def test_actions_ask_what_the_person_may_do(
    hass: HomeAssistant, pushes: Calls, action: str, data: dict[str, Any], needs: str
) -> None:
    entry = await _armed(hass)
    state = entity_id(hass, entry, "sensor", "state")

    async def call(user_id: str) -> None:
        await hass.services.async_call(
            DOMAIN, action, data, blocking=True, context=Context(user_id=user_id),
            return_response=action in ("night_report", "quick_check"),
        )

    def guest(allowed: Any) -> str:
        user = MockUser(name="guest").add_to_hass(hass)
        user.mock_policy({"entities": {"entity_ids": {state: allowed, "light.kitchen": True}}})
        return user.id

    with pytest.raises(Unauthorized):
        await call(guest({}))
    if needs == "control":
        with pytest.raises(Unauthorized):
            await call(guest({"read": True}))
        await call(guest({"control": True}))
    else:
        await call(guest({"read": True}))
    with pytest.raises(UnknownUser):
        await call("nobody")


async def test_diagnostics_hide_names_in_the_states_of_a_sensor(hass: HomeAssistant, pushes: Calls) -> None:
    hass.states.async_set("sensor.bed", "none")
    entry = await _armed(hass, place={
        **PLACE, "presence_entity": "sensor.bed",
        "in_bed_states": "Mia", "empty_states": "leer", "caregiver_states": "Anna, Oma Erika",
    })
    dump = str(await async_get_config_entry_diagnostics(hass, entry)).lower()
    assert not [name for name in ("anna", "erika", "'mia'") if name in dump]


async def test_an_integration_with_numbers_as_ids_does_not_break_the_setup(hass: HomeAssistant) -> None:
    registry = er.async_get(hass)
    registry.async_get_or_create("sensor", "someother", 12345)  # type: ignore[arg-type]
    registry.async_get_or_create("camera", "frigate", "abc:camera:nursery", suggested_object_id="nursery")
    assert frigate_camera_entities(hass) == {"nursery": "camera.nursery"}
