"""A few seconds of video for a warning. Kept only while a warning waits for an answer."""

from __future__ import annotations

import asyncio
from http import HTTPStatus
import logging
from pathlib import Path
import shutil
from uuid import uuid4

from aiohttp import web
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.core import HomeAssistant

from .access import readable_entry
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# Companion apps show very short videos badly; a longer one arrives too late.
CLIP_SECONDS = 10
# Starting the camera's stream takes a few seconds on top.
_RECORD_TIMEOUT_S = CLIP_SECONDS + 20


class AlertClips:
    """Records with Home Assistant's own camera action.

    The action writes only to folders that Home Assistant allows, which is the
    media folder. Everybody who is signed in can open what lies there, so the
    file carries no video ending while it is written: Home Assistant neither
    lists nor hands out such a file. The finished clip moves to a folder of
    its own, and ClipView gives it only to those who may see the child. There
    is at most one per child, and it goes when no warning waits for an answer any more.
    """

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Nothing is recorded or created until the first warning."""
        self._hass = hass
        self._entry_id = entry_id
        self._recording = False
        # Counts the deletions, so that a recording notices one that came while it ran.
        self._discards = 0
        self.file: Path | None = None

    def _kept(self) -> Path:
        """Where the finished clip lies; not part of backups."""
        return Path(self._hass.config.path(".cache", DOMAIN, self._entry_id))

    def _written(self) -> Path | None:
        """Where the camera may write."""
        dirs = self._hass.config.media_dirs
        if not dirs:
            return None
        return Path(dirs["local"] if "local" in dirs else next(iter(dirs.values()))) / DOMAIN / self._entry_id

    async def async_record(self, camera_entity: str) -> str | None:
        """Record now; return the address of the clip, or None if there is none.

        A clip that was to be deleted while it was being recorded is not kept.
        """
        folder = self._written()
        if folder is None or self._recording:
            return None
        # A new name each time, so that no phone shows an earlier clip from its cache.
        name = uuid4().hex
        written, kept = folder / f"{name}.part", self._kept() / f"{name}.mp4"

        def keep() -> bool:
            if not written.is_file() or not written.stat().st_size:
                return False
            kept.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(written, kept)
            return True

        self._recording = True
        try:
            await self.async_discard()
            discards, there = self._discards, False
            try:
                await self._hass.async_add_executor_job(lambda: folder.mkdir(parents=True, exist_ok=True))
                async with asyncio.timeout(_RECORD_TIMEOUT_S):
                    await self._hass.services.async_call(
                        "camera",
                        "record",
                        {"entity_id": camera_entity, "filename": str(written), "duration": CLIP_SECONDS, "lookback": 0},
                        blocking=True,
                    )
                there = await self._hass.async_add_executor_job(keep)
            except Exception as err:  # noqa: BLE001 - the alert itself has long been sent
                _LOGGER.warning("No clip from %s: %s", camera_entity, err or type(err).__name__)
            if discards != self._discards or not there:
                # Not wanted any more, or cut short: nothing of it stays.
                await self.async_discard()
                there = False
        finally:
            self._recording = False
        if not there:
            return None
        self.file = kept
        return f"/api/{DOMAIN}/clip/{self._entry_id}/{kept.name}"

    async def async_discard(self) -> None:
        """Delete what was recorded, also what an earlier run left behind."""
        self.file = None
        self._discards += 1
        folders = [folder for folder in (self._kept(), self._written()) if folder is not None]

        def delete() -> None:
            for folder in folders:
                shutil.rmtree(folder, ignore_errors=True)

        await self._hass.async_add_executor_job(delete)


class ClipView(HomeAssistantView):
    """Hands the clip to those who may see the child."""

    url = f"/api/{DOMAIN}/clip/{{entry_id}}/{{name}}"
    name = f"api:{DOMAIN}:clip"

    async def get(self, request: web.Request, entry_id: str, name: str) -> web.StreamResponse:
        """Return the clip of the alert that is active."""
        entry = readable_entry(request.app[KEY_HASS], request[KEY_HASS_USER], entry_id)
        coordinator = entry.runtime_data.coordinator if entry is not None else None
        file = coordinator.notifier.clips.file if coordinator is not None and not coordinator.settings.privacy else None
        if file is None or file.name != name:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        return web.FileResponse(file, headers={"Cache-Control": "no-store", "Content-Type": "video/mp4"})
