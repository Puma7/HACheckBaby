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
# A speaker may first show the address it was given and then its own version of it.
_SETTLE_SECONDS = 10.0


def stored_player(stored: Any) -> str | None:
    """The speaker a stored state still has to stop."""
    player = stored.get("relay_player") if isinstance(stored, dict) else None
    return player if isinstance(player, str) and player.startswith("media_player.") else None


def stored_stream(stored: Any) -> str | None:
    """The address that speaker showed while it played the relay."""
    stream = stored.get("relay_stream") if isinstance(stored, dict) else None
    return stream if isinstance(stream, str) else None


def _reachable(hass: HomeAssistant, player: str) -> bool:
    """False if Home Assistant would drop an action for this speaker and still report success."""
    state = hass.states.get(player)
    return state is not None and state.state != STATE_UNAVAILABLE


def _showing(hass: HomeAssistant, player: str) -> Any:
    state = hass.states.get(player)
    return state.attributes.get("media_content_id") if state is not None else None


async def async_stop_player(hass: HomeAssistant, player: str, stream: str | None) -> bool:
    """Stop the relay on one speaker. True once it no longer plays there.

    A speaker that showed `stream` and now shows something else was taken over
    by somebody and is left alone. One that never showed it, or shows nothing,
    cannot be told apart and is stopped: the child's room must not stay audible.

    Bounded, so that unloading or deleting an entry never hangs on it.
    """
    showing = _showing(hass, player)
    if stream is not None and showing and showing != stream:
        _LOGGER.debug("%s plays something else by now and is left alone", player)
        return True
    if not _reachable(hass, player):
        return False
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
        # Counts what was asked for, so that a start still waiting for the lock
        # is dropped when a stop was asked for after it.
        self._request = 0
        self._url = ""
        self._started_at = 0.0
        # Stored, so that a relay left on by a crash can still be stopped.
        self.player: str | None = None
        # The address the speaker shows for the relay, once it has shown it.
        self.stream: str | None = None

    def restore(self, stored: Any) -> bool:
        """Take over a relay from before a restart. Returns True if there was one."""
        self.player, self.stream = stored_player(stored), stored_stream(stored)
        return self.player is not None

    async def async_start(self, player: str, url: str) -> bool:
        """Play the stream, unless a stop is asked for before it is this start's turn.

        False if the speaker cannot be playing it.
        """
        self._request += 1
        request = self._request
        async with self._lock:
            if self._closed or request != self._request:
                return True  # no longer wanted, so nothing failed
            if not _reachable(self._hass, player):
                return False
            if self.player not in (None, player):
                # Only one speaker is remembered, so the old one has to be silent first.
                # Until it is, `due` keeps trying to stop it.
                if not await async_stop_player(self._hass, self.player, self.stream):
                    return False
                self.player = self._stop_since = None
                self._changed()
                if self._closed or request != self._request:
                    return True
            before = self.player, self.stream, self._url, self._started_at
            self.player, self.stream, self._stop_since = player, None, None
            self._url, self._started_at = url, time.monotonic()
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
                # A relay whose stop had failed before may still play there.
                self.player, self.stream, self._url, self._started_at = before
                self._changed()
                return False
            return True

    def request_stop(self) -> None:
        """The relay is no longer wanted; `due` says when to act on it."""
        self._request += 1
        # One that already waits keeps its time: a start that fails again and again must
        # not postpone the moment at which a speaker that stays away is given up.
        if self.player is not None and self._stop_since is None:
            self._stop_since, self._retry_at = time.monotonic(), 0.0

    def due(self) -> Coroutine[Any, Any, None] | None:
        """The stop that is still to be carried out, if the speaker can be reached now."""
        if self.player is None or self._lock.locked():
            return None
        now = time.monotonic()
        if (
            self.stream is None
            and self._url
            and now - self._started_at >= _SETTLE_SECONDS
            and _showing(self._hass, self.player) == self._url
        ):
            self.stream = self._url
            self._changed()
        if self._stop_since is None:
            return None
        if now - self._stop_since > _GIVE_UP_SECONDS:
            self.player = self._stop_since = None
            self._changed()
            return None
        if (
            now < self._retry_at
            or not self._hass.services.has_service("media_player", "media_stop")
            or not _reachable(self._hass, self.player)
        ):
            return None
        self._retry_at = now + _RETRY_SECONDS
        return self._async_stop()

    async def _async_stop(self) -> None:
        async with self._lock:
            # A start that came in between wins.
            if self.player is None or (self._stop_since is None and not self._closed):
                return
            if await async_stop_player(self._hass, self.player, self.stream):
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
