"""A few seconds of video for a warning. Kept only while an alert is active."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
import shutil
from uuid import uuid4

from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# Companion apps show very short videos badly; a longer one arrives too late.
CLIP_SECONDS = 10
# Starting the camera's stream takes a few seconds on top.
_RECORD_TIMEOUT_S = CLIP_SECONDS + 20


class AlertClips:
    """Records with Home Assistant's own camera action into the media folder.

    The phone fetches the file from there with the login of its user. There is
    at most one per child, and it goes when the last alert has ended.
    """

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Nothing is recorded or created until the first warning."""
        self._hass = hass
        self._entry_id = entry_id
        self._recording = False

    def _folder(self) -> tuple[Path, str] | None:
        """Where the files go, and the address of that folder."""
        dirs = self._hass.config.media_dirs
        if not dirs:
            return None
        name = "local" if "local" in dirs else next(iter(dirs))
        return Path(dirs[name]) / DOMAIN / self._entry_id, f"/media/{name}/{DOMAIN}/{self._entry_id}"

    async def async_record(self, camera_entity: str) -> str | None:
        """Record now; return the address of the clip, or None if there is none."""
        place = self._folder()
        if place is None or self._recording:
            return None
        folder, address = place
        # A new name each time, so that no phone shows an earlier clip from its cache.
        file = folder / f"{uuid4().hex}.mp4"

        def prepare() -> None:
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True)

        self._recording = True
        try:
            await self._hass.async_add_executor_job(prepare)
            async with asyncio.timeout(_RECORD_TIMEOUT_S):
                await self._hass.services.async_call(
                    "camera",
                    "record",
                    {"entity_id": camera_entity, "filename": str(file), "duration": CLIP_SECONDS, "lookback": 0},
                    blocking=True,
                )
            recorded = await self._hass.async_add_executor_job(lambda: file.is_file() and file.stat().st_size > 0)
        except Exception as err:  # noqa: BLE001 - the alert itself has long been sent
            _LOGGER.warning("No clip from %s: %s", camera_entity, err or type(err).__name__)
            return None
        finally:
            self._recording = False
        return f"{address}/{file.name}" if recorded else None

    async def async_discard(self) -> None:
        """Delete what was recorded, also what an earlier run left behind."""
        place = self._folder()
        if place is not None:
            await self._hass.async_add_executor_job(lambda: shutil.rmtree(place[0], ignore_errors=True))
