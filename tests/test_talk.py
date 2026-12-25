"""Talking to the child: from the card to the speaker in the room."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import timedelta
import io
from typing import Any
import wave

from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    MockUser,
    async_fire_time_changed,
    async_mock_service,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator, WebSocketGenerator

from custom_components.checkbaby import talk
from custom_components.checkbaby.const import CONF_CRY_ENTITY, CONF_TALK_ENTITY, DOMAIN

from .conftest import make_entry, setup

SPEAKER = "media_player.nursery"


def _sound(seconds: float = 1.0, width: int = 2) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(width)
        sound.setframerate(16000)
        sound.writeframes(bytes(round(16000 * seconds) * width))
    return out.getvalue()


async def _start(hass: HomeAssistant, speaker: str | None = SPEAKER) -> MockConfigEntry:
    assert await async_setup_component(hass, "http", {})
    await hass.config.async_update(internal_url="http://homeassistant.local:8123")
    hass.states.async_set("binary_sensor.cry", "off")
    hass.states.async_set(SPEAKER, "idle", {"supported_features": MediaPlayerEntityFeature.MEDIA_ANNOUNCE})
    entry = make_entry(place={CONF_CRY_ENTITY: "binary_sensor.cry"} | ({CONF_TALK_ENTITY: speaker} if speaker else {}))
    await setup(hass, entry)
    return entry


async def test_the_speaker_plays_what_was_said(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    hass_client_no_auth: ClientSessionGenerator,
    hass_admin_user: MockUser,
    pushes: Any,
) -> None:
    entry = await _start(hass)
    calls = async_mock_service(hass, "media_player", "play_media")
    said = _sound()
    response = await (await hass_client()).post(f"/api/checkbaby/talk/{entry.entry_id}", data=said)
    assert response.status == 204
    [call] = calls
    assert (call.data["entity_id"], call.data["announce"]) == (SPEAKER, True)
    assert call.context.user_id == hass_admin_user.id
    base, path = call.data["media_content_id"].split("8123")
    assert base == "http://homeassistant.local:"
    # A speaker has no login: the signature in the address is enough, and nothing less.
    speaker = await hass_client_no_auth()
    fetched = await speaker.get(path)
    assert (fetched.status, await fetched.read()) == (200, said)
    assert (await speaker.get(path.split("?")[0])).status == 401
    # Some speakers ask for type and length first (#223).
    asked = await speaker.head(path)
    assert (asked.status, asked.content_type, asked.content_length) == (200, "audio/wav", len(said))
    assert (await speaker.head(path.split("?")[0])).status == 401
    # A minute later it is gone.
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=talk.KEEP_SECONDS + 1))
    await hass.async_block_till_done()
    assert (await (await hass_client()).get(path.split("?")[0])).status == 404
    assert (await speaker.head(path)).status == 404


async def test_a_speaker_that_cannot_announce(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, pushes: Any
) -> None:
    entry = await _start(hass)
    calls = async_mock_service(hass, "media_player", "play_media")
    hass.states.async_set(SPEAKER, "idle", {})
    browser = await hass_client()
    url = f"/api/checkbaby/talk/{entry.entry_id}"
    assert (await browser.post(url, data=_sound())).status == 204
    assert "announce" not in calls[0].data
    # Success is never claimed for a speaker that is not there.
    hass.states.async_set(SPEAKER, "unavailable")
    assert (await browser.post(url, data=_sound())).status == 502
    hass.states.async_remove(SPEAKER)
    assert (await browser.post(url, data=_sound())).status == 502
    assert len(calls) == 1
    # What could not be played is not kept (#213): only the first recording is.
    assert len(hass.data[f"{DOMAIN}_talk"]) == 1


async def test_only_the_last_recordings_are_kept(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, pushes: Any
) -> None:
    entry = await _start(hass)
    calls = async_mock_service(hass, "media_player", "play_media")
    browser = await hass_client()
    for _ in range(talk.MAX_KEPT + 2):
        assert (await browser.post(f"/api/checkbaby/talk/{entry.entry_id}", data=_sound())).status == 204
    kept = hass.data[f"{DOMAIN}_talk"]
    assert len(kept) == talk.MAX_KEPT
    assert all(any(name in call.data["media_content_id"] for call in calls[2:]) for name in kept)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=talk.KEEP_SECONDS + 1))
    await hass.async_block_till_done()
    assert not kept


async def test_an_upload_without_a_length_is_cut_off(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, pushes: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry = await _start(hass)

    async def chunks() -> AsyncGenerator[bytes]:
        yield _sound()

    monkeypatch.setattr(talk, "MAX_BYTES", 100)
    browser = await hass_client()
    assert (await browser.post(f"/api/checkbaby/talk/{entry.entry_id}", data=chunks())).status == 413


@pytest.mark.parametrize("data", [b"", b"RIFF", _sound(0), _sound(talk.MAX_SECONDS + 1), _sound(width=1)])
async def test_only_a_short_recording_is_played(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, pushes: Any, data: bytes
) -> None:
    entry = await _start(hass)
    calls = async_mock_service(hass, "media_player", "play_media")
    assert (await (await hass_client()).post(f"/api/checkbaby/talk/{entry.entry_id}", data=data)).status == 400
    assert calls == []


async def test_who_may_talk(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    hass_admin_user: MockUser,
    pushes: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry = await _start(hass)
    browser = await hass_client()
    url = f"/api/checkbaby/talk/{entry.entry_id}"
    assert (await browser.post("/api/checkbaby/talk/unknown", data=_sound())).status == 404
    monkeypatch.setattr(talk, "MAX_BYTES", 100)
    assert (await browser.post(url, data=_sound())).status == 413
    # Looking is not talking.
    hass_admin_user.groups = []
    hass_admin_user.mock_policy({"entities": {"all": {"read": True}}})
    assert (await browser.post(url, data=_sound())).status == 403


async def test_the_card_knows_the_speaker(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, hass_ws_client: WebSocketGenerator, pushes: Any
) -> None:
    entry = await _start(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "checkbaby/view"})
    await client.receive_json()
    [child] = (await client.receive_json())["event"]["children"]
    assert child["talk"] == SPEAKER
    place = entry.runtime_data.coordinator.active_place
    assert place is not None
    assert place.talk_entity == SPEAKER


async def test_without_a_speaker(hass: HomeAssistant, hass_client: ClientSessionGenerator, pushes: Any) -> None:
    entry = await _start(hass, speaker=None)
    assert (await (await hass_client()).post(f"/api/checkbaby/talk/{entry.entry_id}", data=_sound())).status == 404
