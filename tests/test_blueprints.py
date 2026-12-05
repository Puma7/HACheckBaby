"""The automation blueprints run in Home Assistant with simulated devices."""

from __future__ import annotations

import asyncio
from pathlib import Path
import shutil

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
import pytest
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

BLUEPRINTS = Path(__file__).parent.parent / "blueprints" / "automation" / "checkbaby"
STATE = "sensor.testkind_state"


async def advance(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float, step: float = 2.0) -> None:
    """Let time pass without waiting for the automation's own wait to finish."""
    remaining = seconds
    while remaining > 0:
        freezer.tick(min(step, remaining))
        async_fire_time_changed(hass, dt_util.utcnow())
        for _ in range(20):
            await asyncio.sleep(0)
        remaining -= step


async def _soothing(hass: HomeAssistant, tmp_path: Path, **inputs: object) -> None:
    target = tmp_path / "blueprints" / "automation" / "checkbaby"
    target.mkdir(parents=True)
    shutil.copy(BLUEPRINTS / "gentle_soothing.yaml", target)
    hass.config.config_dir = str(tmp_path)
    hass.states.async_set(STATE, "asleep")
    config = {
        "automation": {
            "use_blueprint": {
                "path": "checkbaby/gentle_soothing.yaml",
                "input": {"state_sensor": STATE, **inputs},
            }
        }
    }
    assert await async_setup_component(hass, "automation", config)
    await hass.async_block_till_done()
    hass.states.async_set(STATE, "asleep")


@pytest.mark.parametrize(("end", "wait"), [("crying", 60), ("asleep", 60), ("restless", 15 * 60)])
async def test_soothing_starts_on_fussing_and_stops(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, tmp_path: Path, end: str, wait: float
) -> None:
    play = async_mock_service(hass, "media_player", "play_media")
    volume = async_mock_service(hass, "media_player", "volume_set")
    stop = async_mock_service(hass, "media_player", "media_stop")
    light_on = async_mock_service(hass, "light", "turn_on")
    light_off = async_mock_service(hass, "light", "turn_off")
    await _soothing(
        hass, tmp_path, speaker=["media_player.nursery"], sound="/local/white_noise.mp3",
        night_light=["light.nursery"],
    )  # fmt: skip

    hass.states.async_set(STATE, "restless")
    await advance(hass, freezer, 20)
    assert play == []
    await advance(hass, freezer, 12)
    assert [call.data["media_content_id"] for call in play] == ["/local/white_noise.mp3"]
    assert volume[0].data["volume_level"] == 0.15
    assert light_on[0].data["brightness_pct"] == 5

    if end != "restless":
        hass.states.async_set(STATE, end)
    await advance(hass, freezer, wait, step=30)
    assert len(stop) == 1
    assert len(light_off) == 1


async def test_soothing_without_devices_does_nothing(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, tmp_path: Path
) -> None:
    play = async_mock_service(hass, "media_player", "play_media")
    light_on = async_mock_service(hass, "light", "turn_on")
    await _soothing(hass, tmp_path, speaker=["media_player.nursery"])
    hass.states.async_set(STATE, "restless")
    await advance(hass, freezer, 40)
    hass.states.async_set(STATE, "crying")
    await advance(hass, freezer, 4)
    assert play == []
    assert light_on == []
