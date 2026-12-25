"""Frigate, the broker and Home Assistant restart independently; none of it may hide or invent crying."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
import pytest
from pytest_homeassistant_custom_component.common import async_fire_mqtt_message
from pytest_homeassistant_custom_component.typing import MqttMockHAClient

from custom_components.checkbaby.const import CONF_BED_ZONE, CONF_FRIGATE_CAMERA
from custom_components.checkbaby.types import AlertKind

from .conftest import CAMERA, advance, make_entry
from .test_monitoring import BASE, Pushes, _sound, _start

ASK = "frigate/onConnect"
HEARD = "frigate/audio_detections"


def _asked(mqtt_mock: MqttMockHAClient) -> int:
    """How often Frigate was asked what it hears right now."""
    return sum(call.args[0] == ASK for call in mqtt_mock.async_publish.call_args_list)


def _heard(*labels: str, camera: str = CAMERA) -> str:
    """What Frigate 0.17+ says it hears, in its own format."""
    detections = {label: {"id": "1.0-abc", "score": 0.9, "last_detection": 1.0} for label in labels}
    return json.dumps({"kitchen": {}, camera: detections})


async def _running(hass: HomeAssistant, freezer: FrozenDateTimeFactory, **place: Any) -> Any:
    entry = make_entry(place={CONF_FRIGATE_CAMERA: CAMERA, **place})
    await _start(hass, entry, freezer)
    return entry.runtime_data.coordinator


async def test_clean_frigate_restart_does_not_keep_crying_forever(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """Frigate up to 0.17 disconnects without "offline"; only its next "online" shows that it was gone."""
    co = await _running(hass, freezer, **{CONF_BED_ZONE: "crib"})
    signals = co.monitor.signals
    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")
    async_fire_mqtt_message(hass, "frigate/crib/cat", "1")
    await _sound(hass, freezer, 4)
    assert signals.crying.active and signals.pet_in_bed.active

    async_fire_mqtt_message(hass, "frigate/available", "online", retain=True)  # a resubscription, not a restart
    assert signals.crying.active and signals.pet_in_bed.active

    async_fire_mqtt_message(hass, "frigate/available", "online")
    assert not signals.crying.active and signals.crying.lost
    assert not signals.pet_in_bed.active

    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")
    assert signals.crying.active


async def test_frigate_restart_does_not_answer_a_pet_alert(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """After its start Frigate reports 0 for every animal first, and the cat a moment later (#160)."""
    co = await _running(hass, freezer, **{CONF_BED_ZONE: "crib"})
    active = co.monitor.alerts.active
    async_fire_mqtt_message(hass, "frigate/crib/cat", "1")
    await _sound(hass, freezer, 4)
    incident = active[AlertKind.PET_IN_BED]
    async_fire_mqtt_message(hass, "frigate/available", "online")
    for animal in ("cat", "dog"):
        async_fire_mqtt_message(hass, f"frigate/crib/{animal}", "0")
    await _sound(hass, freezer, 20)
    async_fire_mqtt_message(hass, "frigate/crib/cat", "1")
    await _sound(hass, freezer, 80)
    assert active[AlertKind.PET_IN_BED] is incident and co.monitor.alerts.local_wanted()
    async_fire_mqtt_message(hass, "frigate/crib/cat", "0")
    await _sound(hass, freezer, 4)
    assert AlertKind.PET_IN_BED not in active


async def test_the_other_animal_does_not_speak_for_the_cat(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """Only the connection was lost: Frigate then reports nothing but changes."""
    co = await _running(hass, freezer, **{CONF_BED_ZONE: "crib"})
    active = co.monitor.alerts.active
    for animal in ("cat", "dog"):
        async_fire_mqtt_message(hass, f"frigate/crib/{animal}", "1")
    await _sound(hass, freezer, 4)
    async_fire_mqtt_message(hass, "frigate/available", "online")
    async_fire_mqtt_message(hass, "frigate/crib/dog", "0")
    await _sound(hass, freezer, 90)
    assert AlertKind.PET_IN_BED in active
    async_fire_mqtt_message(hass, "frigate/crib/cat", "0")
    await _sound(hass, freezer, 64)
    assert AlertKind.PET_IN_BED not in active


async def test_unanswered_pet_alert_outlives_a_restart_of_home_assistant(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """Frigate does not repeat that the cat is there: nothing has changed for it."""
    co = await _running(hass, freezer, **{CONF_BED_ZONE: "crib"})
    async_fire_mqtt_message(hass, "frigate/crib/cat", "1")
    await _sound(hass, freezer, 4)
    entry = co.config_entry
    assert await hass.config_entries.async_reload(entry.entry_id)
    await _sound(hass, freezer, 60)
    monitor = entry.runtime_data.coordinator.monitor
    assert AlertKind.PET_IN_BED in monitor.alerts.active
    async_fire_mqtt_message(hass, "frigate/crib/cat", "0")
    await _sound(hass, freezer, 64)
    assert AlertKind.PET_IN_BED not in monitor.alerts.active


@pytest.mark.parametrize("retain", [True, False])
async def test_asks_what_is_heard_whenever_frigate_is_there(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes, retain: bool
) -> None:
    await _running(hass, freezer)
    before = _asked(mqtt_mock)
    async_fire_mqtt_message(hass, "frigate/available", "online", retain=retain)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _asked(mqtt_mock) == before + 1
    async_fire_mqtt_message(hass, "frigate/available", "stopped", retain=retain)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _asked(mqtt_mock) == before + 1


async def test_question_that_cannot_be_sent_is_harmless(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """The broker may be gone again before the question is out; its next connection asks again."""
    co = await _running(hass, freezer)
    with patch("homeassistant.components.mqtt.async_publish", side_effect=HomeAssistantError("gone")) as publish:
        async_fire_mqtt_message(hass, "frigate/available", "online")
        await hass.async_block_till_done(wait_background_tasks=True)
    assert publish.called
    await _sound(hass, freezer, 4)
    assert "frigate" not in co.data.problems


@pytest.mark.parametrize("label", ["crying", "yell", "scream"])
async def test_crying_that_began_while_home_assistant_was_down(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes, label: str
) -> None:
    co = await _running(hass, freezer)
    signals = co.monitor.signals
    flag = signals.crying if label == "crying" else signals.scream
    async_fire_mqtt_message(hass, HEARD, _heard(label, "speech"))
    assert flag.active
    async_fire_mqtt_message(hass, f"{BASE}/audio/{label}", "OFF")
    assert not flag.active


async def test_what_is_not_heard_never_ends_crying(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """A Frigate that has just started hears nothing yet: that is no evidence of quiet."""
    co = await _running(hass, freezer)
    crying = co.monitor.signals.crying
    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")
    for payload in (_heard(), "{}", "[]", "null", "{", "", json.dumps({CAMERA: ["crying"]}), json.dumps({CAMERA: 1})):
        async_fire_mqtt_message(hass, HEARD, payload)
        assert crying.active


async def test_other_rooms_and_old_reports_are_not_crying(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    co = await _running(hass, freezer)
    crying = co.monitor.signals.crying
    async_fire_mqtt_message(hass, HEARD, _heard("crying", camera="living_room"))
    async_fire_mqtt_message(hass, HEARD, _heard("crying"), retain=True)
    assert not crying.active


@pytest.mark.parametrize(("topic", "payload"), [("status/audio", "offline"), ("audio/state", "OFF")])
async def test_sound_that_keeps_coming_outweighs_a_missed_all_clear(
    hass: HomeAssistant,
    mqtt_mock: MqttMockHAClient,
    freezer: FrozenDateTimeFactory,
    pushes: Pushes,
    topic: str,
    payload: str,
) -> None:
    """Frigate says "online" once. Missed, the fault would stay although every sound arrives."""
    co = await _running(hass, freezer)
    async_fire_mqtt_message(hass, f"{BASE}/{topic}", payload)
    await _sound(hass, freezer, 6)
    assert "audio_level" in co.data.problems  # may still be what was under way
    await _sound(hass, freezer, 8)
    assert "audio_level" not in co.data.problems

    # The next fault counts again, and without sound it stays.
    async_fire_mqtt_message(hass, f"{BASE}/{topic}", payload)
    await advance(hass, freezer, 30)
    assert "audio_level" in co.data.problems


async def test_what_the_broker_kept_is_not_heard_now(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """A retained ON would hold back the breathing-movement hint for half an hour (#191)."""
    co = await _running(hass, freezer, **{CONF_BED_ZONE: "crib"})
    signals = co.monitor.signals
    for topic, payload in (
        (f"{BASE}/audio/crying", "ON"), (f"{BASE}/audio/yell", "ON"), (f"{BASE}/audio/scream", "ON"),
        (f"{BASE}/audio/cough", "ON"), ("frigate/crib/cat", "1"), ("frigate/crib/dog", "1"),
    ):
        async_fire_mqtt_message(hass, topic, payload, retain=True)
    await _sound(hass, freezer, 4)
    assert not (signals.crying.active or signals.scream.active or signals.pet_in_bed.active)
    assert not co.monitor.sleep_log.coughs
    # Whether the sound works at all is a state, and stays one.
    async_fire_mqtt_message(hass, f"{BASE}/status/audio", "offline", retain=True)
    assert "audio_level" in co.monitor.watchdog.problems(co._now())
