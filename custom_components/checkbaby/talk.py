"""Talk to the child: the card records a sentence, the speaker in the room plays it.

The recording stays in memory, for a minute, under an address nobody can guess.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from http import HTTPStatus
import io
import logging
import secrets
from typing import Any
import wave

from aiohttp import web
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.components.media_player import MediaPlayerEntityFeature, async_process_play_media_url
from homeassistant.const import ATTR_SUPPORTED_FEATURES, STATE_UNAVAILABLE
from homeassistant.core import Context, HassJob, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later

from .access import readable_entry
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# The card stops at 15 s by itself.
MAX_SECONDS = 20
MAX_BYTES = 2_000_000
KEEP_SECONDS = 60.0
# More than one child, or two sentences in a row. The oldest makes room.
MAX_KEPT = 4
_PLAY_TIMEOUT_S = 15.0
_RECORDINGS = f"{DOMAIN}_talk"


def usable_recording(data: bytes) -> bool:
    """True for a short WAV file with 16 bits per sample, which every speaker can play."""
    try:
        with wave.open(io.BytesIO(data)) as sound:
            seconds: float = sound.getnframes() / sound.getframerate()
            return bool(sound.getsampwidth() == 2 and 0 < seconds <= MAX_SECONDS)
    except (wave.Error, EOFError, ZeroDivisionError):
        return False


class TalkView(HomeAssistantView):
    """Takes a recording from the card and plays it in the child's room."""

    url = f"/api/{DOMAIN}/talk/{{entry_id}}"
    name = f"api:{DOMAIN}:talk"

    async def post(self, request: web.Request, entry_id: str) -> web.Response:
        """Play it once; 200 means that the speaker has accepted it."""
        hass, user = request.app[KEY_HASS], request[KEY_HASS_USER]
        entry = readable_entry(hass, user, entry_id)
        place = entry.runtime_data.coordinator.active_place if entry is not None else None
        player = place.talk_entity if place is not None else None
        if player is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        if not user.permissions.check_entity(player, POLICY_CONTROL):
            return web.Response(status=HTTPStatus.FORBIDDEN)
        if (request.content_length or 0) > MAX_BYTES:
            return web.Response(status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        # A chunked upload does not tell its size: stop reading once it is too much.
        body = bytearray()
        async for chunk in request.content.iter_any():
            body += chunk
            if len(body) > MAX_BYTES:
                return web.Response(status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        data = bytes(body)
        if not usable_recording(data):
            return web.Response(status=HTTPStatus.BAD_REQUEST)
        name = _keep(hass, data)
        try:
            await _async_play(hass, player, f"/api/{DOMAIN}/recording/{name}", Context(user_id=user.id))
        except Exception:  # noqa: BLE001 - whatever the speaker's integration raises, the parents must know
            _LOGGER.exception("Talking through %s failed", player)
            _recordings(hass).pop(name, None)
            return web.Response(status=HTTPStatus.BAD_GATEWAY)
        return web.Response(status=HTTPStatus.NO_CONTENT)


class RecordingView(HomeAssistantView):
    """Hands the recording to the speaker, which gets a signed address."""

    url = f"/api/{DOMAIN}/recording/{{name}}"
    name = f"api:{DOMAIN}:recording"

    async def get(self, request: web.Request, name: str) -> web.Response:
        """Return the sound while it is kept."""
        data = _recordings(request.app[KEY_HASS]).get(name)
        if data is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        return web.Response(body=data, content_type="audio/wav", headers={"Cache-Control": "no-store"})

    async def head(self, request: web.Request, name: str) -> web.Response:
        """Tell type and length only. Some speakers (DLNA) ask for them before they fetch the sound."""
        return await self.get(request, name)


@callback
def _recordings(hass: HomeAssistant) -> dict[str, bytes]:
    recordings: dict[str, bytes] = hass.data.setdefault(_RECORDINGS, {})
    return recordings


@callback
def _keep(hass: HomeAssistant, data: bytes) -> str:
    """Hold the recording for as long as a speaker may need to fetch it; return its name."""
    recordings = _recordings(hass)
    while len(recordings) >= MAX_KEPT:
        del recordings[next(iter(recordings))]
    name = f"{secrets.token_urlsafe(24)}.wav"
    recordings[name] = data

    @callback
    def forget(_: datetime) -> None:
        recordings.pop(name, None)

    async_call_later(hass, KEEP_SECONDS, HassJob(forget, cancel_on_shutdown=True))
    return name


async def _async_play(hass: HomeAssistant, player: str, path: str, context: Context) -> None:
    state = hass.states.get(player)
    if state is None or state.state == STATE_UNAVAILABLE:
        # The action would only log this and report success.
        raise HomeAssistantError("The speaker is not available")
    media: dict[str, Any] = {
        "entity_id": player,
        "media_content_id": async_process_play_media_url(hass, path),
        "media_content_type": "music",
    }
    if state.attributes.get(ATTR_SUPPORTED_FEATURES, 0) & MediaPlayerEntityFeature.MEDIA_ANNOUNCE:
        # Whatever is playing, a lullaby for example, goes on afterwards.
        media["announce"] = True
    async with asyncio.timeout(_PLAY_TIMEOUT_S):
        await hass.services.async_call("media_player", "play_media", media, blocking=True, context=context)
