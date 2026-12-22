"""The short video that follows a warning, and that it never outlives the alert."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.checkbaby.const import CONF_CAMERA_ENTITY, CONF_CRY_ENTITY, CONF_NOTIFY_SERVICES, CONF_PUSH_CLIP
from custom_components.checkbaby.types import AlertLevel

from .conftest import PARENT_A, make_entry, setup, turn_on

PLACE = {CONF_CRY_ENTITY: "binary_sensor.cry", CONF_CAMERA_ENTITY: "camera.nursery"}

Record = Callable[[ServiceCall], Awaitable[None]]


class Camera:
    """Stands in for camera.record; `during` runs while it is recording."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.during: Callable[[], None] = lambda: None
        self.fails = False

    async def record(self, call: ServiceCall) -> None:
        self.calls.append(dict(call.data))
        self.during()
        await asyncio.sleep(0)
        if self.fails:
            raise HomeAssistantError("no stream")
        Path(call.data["filename"]).write_bytes(b"video")


@pytest.fixture
def camera(hass: HomeAssistant, tmp_path: Path) -> Camera:
    """A camera and an empty media folder."""
    hass.config.media_dirs = {"local": str(tmp_path)}
    stand_in = Camera()
    hass.services.async_register("camera", "record", stand_in.record)
    return stand_in


async def _start(hass: HomeAssistant, *, clip: bool = True) -> MockConfigEntry:
    hass.states.async_set("binary_sensor.cry", "off")
    entry = make_entry(place=PLACE, options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_PUSH_CLIP: clip})
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    return entry


async def _warn(hass: HomeAssistant, entry: MockConfigEntry, level: AlertLevel = AlertLevel.WARNING) -> None:
    entry.runtime_data.coordinator.test_alert(level)
    await hass.async_block_till_done(wait_background_tasks=True)


def _files(tmp_path: Path) -> list[Path]:
    return [path for path in tmp_path.rglob("*") if path.is_file()]


async def test_a_silent_second_message_brings_the_clip(
    hass: HomeAssistant, camera: Camera, pushes: Any, tmp_path: Path
) -> None:
    entry = await _start(hass)
    await _warn(hass, entry)
    first, second = [call.data for call in pushes[PARENT_A]]
    assert "video" not in first["data"]
    assert first["data"]["image"] == "/api/camera_proxy/camera.nursery"
    assert (second["title"], second["message"]) == (first["title"], first["message"])
    # The same tag replaces the first one, without sounding again.
    assert second["data"]["tag"] == first["data"]["tag"]
    assert second["data"]["alert_once"] is True
    assert second["data"]["push"]["sound"] == "none"
    assert not {"image", "entity_id"} & second["data"].keys()
    [file] = _files(tmp_path)
    assert second["data"]["video"] == f"/media/local/checkbaby/{entry.entry_id}/{file.name}"
    assert camera.calls[0]["entity_id"] == "camera.nursery"
    # It goes with the alert.
    coordinator = entry.runtime_data.coordinator
    coordinator.monitor.alerts.active.clear()
    await coordinator.notifier._async_discard_clip()  # noqa: SLF001
    assert _files(tmp_path) == []


@pytest.mark.parametrize("case", ["switched off", "critical", "privacy"])
async def test_when_nothing_is_recorded(hass: HomeAssistant, camera: Camera, pushes: Any, case: str) -> None:
    entry = await _start(hass, clip=case != "switched off")
    if case == "privacy":
        entry.runtime_data.coordinator.settings.privacy = True
    await _warn(hass, entry, AlertLevel.CRITICAL if case == "critical" else AlertLevel.WARNING)
    assert camera.calls == []
    assert pushes[PARENT_A]


@pytest.mark.parametrize("case", ["ended", "seen", "critical", "privacy"])
async def test_what_changed_meanwhile_decides(
    hass: HomeAssistant, camera: Camera, pushes: Any, tmp_path: Path, case: str
) -> None:
    entry = await _start(hass)
    coordinator = entry.runtime_data.coordinator
    active = coordinator.monitor.alerts.active

    def change() -> None:
        [alert] = active.values()
        if case == "ended":
            active.clear()
        elif case == "seen":
            alert.acked = True
        elif case == "critical":
            alert.level = AlertLevel.CRITICAL
        else:
            coordinator.settings.privacy = True

    camera.during = change
    await _warn(hass, entry)
    assert len(camera.calls) == 1
    assert not any("video" in call.data["data"] for call in pushes[PARENT_A])
    if case == "ended":
        assert _files(tmp_path) == []


async def test_a_camera_that_cannot_record_costs_nothing(
    hass: HomeAssistant, camera: Camera, pushes: Any, caplog: pytest.LogCaptureFixture
) -> None:
    entry = await _start(hass)
    camera.fails = True
    await _warn(hass, entry)
    assert len(pushes[PARENT_A]) == 1
    assert "No clip from camera.nursery: no stream" in caplog.text
    # Without a media folder there is nowhere to put one.
    clips = entry.runtime_data.coordinator.notifier.clips
    hass.config.media_dirs = {}
    assert await clips.async_record("camera.nursery") is None
    await clips.async_discard()


async def test_nothing_is_left_behind(hass: HomeAssistant, camera: Camera, pushes: Any, tmp_path: Path) -> None:
    entry = await _start(hass)
    await _warn(hass, entry)
    assert _files(tmp_path)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert _files(tmp_path) == []
    # After a crash the next start removes it.
    left = tmp_path / "checkbaby" / entry.entry_id / "left.mp4"
    left.parent.mkdir(parents=True)
    left.write_bytes(b"video")
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert _files(tmp_path) == []
