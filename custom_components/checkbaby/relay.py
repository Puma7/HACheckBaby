"""Plays the room's sound on the parents' speaker, and never forgets to stop it."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
import logging
import time
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

_CALL_SECONDS = 10.0
_RETRY_SECONDS = 30.0
# A speaker that stays away this long has lost the stream. After that somebody
# may be using it for something else.
_GIVE_UP_SECONDS = 600.0


def stored_player(stored: Any) -> str | None:
    """The speaker a stored state still has to stop."""
    player = stored.get("relay_player") if isinstance(stored, dict) else None
    return player if isinstance(player, str) and player.startswith("media_player.") else None


async def async_stop_player(hass: HomeAssistant, player: str) -> bool:
    """Stop one speaker. Bounded, so that unloading or deleting an entry never hangs on it."""
    try:
        async with asyncio.timeout(_CALL_SECONDS):
            await hass.services.async_call("media_player", "media_stop", {"entity_id": player}, blocking=True)
    except Exception:  # noqa: BLE001 - a failing helper device must not stop monitoring
        _LOGGER.warning("Stopping the audio relay on %s failed", player)
        return False
    return True


class AudioRelay:
    """The speaker this child's sound was started on. Any other speaker is left alone."""

    def __init__(self, hass: HomeAssistant, changed: Callable[[], None]) -> None:
        """`changed` is called when there is something new to store."""
        self._hass = hass
        self._changed = changed
        self._lock = asyncio.Lock()
        self._closed = False
        self._stop_since: float | None = None
        self._retry_at = 0.0
        # Stored, so that a relay left on by a crash can still be stopped.
        self.player: str | None = None

    def restore(self, stored: Any) -> bool:
        """Take over a relay from before a restart. Returns True if there was one."""
        self.player = stored_player(stored)
        return self.player is not None

    async def async_start(self, player: str, url: str) -> None:
        """Play the stream."""
        async with self._lock:
            if self._closed:
                return
            self.player, self._stop_since = player, None
            self._changed()
            try:
                async with asyncio.timeout(_CALL_SECONDS):
                    await self._hass.services.async_call(
                        "media_player",
                        "play_media",
                        {"entity_id": player, "media_content_id": url, "media_content_type": "music"},
                        blocking=True,
                    )
            except TimeoutError:
                # It may still begin to play, so it stays ours to stop.
                _LOGGER.warning("Starting the audio relay on %s timed out", player)
            except Exception:  # noqa: BLE001 - a failing helper device must not stop monitoring
                _LOGGER.warning("Starting the audio relay on %s failed", player)
                self.player = None
                self._changed()

    def request_stop(self) -> None:
        """The relay is no longer wanted; `due` says when to act on it."""
        if self.player is not None:
            self._stop_since, self._retry_at = time.monotonic(), 0.0

    def due(self) -> Coroutine[Any, Any, None] | None:
        """The stop that is still to be carried out, if the speaker can be reached now."""
        if self.player is None or self._stop_since is None or self._lock.locked():
            return None
        now = time.monotonic()
        if now - self._stop_since > _GIVE_UP_SECONDS:
            self.player = self._stop_since = None
            self._changed()
            return None
        state = self._hass.states.get(self.player)
        if (
            now < self._retry_at
            or not self._hass.services.has_service("media_player", "media_stop")
            or (state is not None and state.state == STATE_UNAVAILABLE)
        ):
            return None
        self._retry_at = now + _RETRY_SECONDS
        return self._async_stop()

    async def _async_stop(self) -> None:
        async with self._lock:
            # A start that came in between wins.
            if self.player is None or (self._stop_since is None and not self._closed):
                return
            if await async_stop_player(self._hass, self.player):
                self.player = self._stop_since = None
                self._changed()

    async def async_release(self) -> None:
        """The entry stops: so does its relay. One that cannot be stopped now is stopped after the next start."""
        self._closed = True
        try:
            async with asyncio.timeout(2 * _CALL_SECONDS):
                await self._async_stop()
        except TimeoutError:
            _LOGGER.warning("Stopping the audio relay on %s timed out", self.player)
