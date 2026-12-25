"""The automation blueprints, run against simulated sensors.

These load each blueprint into a real automation and drive it with states set
by hand. They prove that the files are valid and that the rules in them hold
for these sequences; they say nothing about how a real radar behaves.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path
import asyncio
import shutil
import struct
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components import automation
from homeassistant.components.blueprint import BLUEPRINT_SCHEMA
from homeassistant.exceptions import HomeAssistantError
from homeassistant.core import CoreState, HomeAssistant, ServiceCall
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.color import GamutType, XYPoint, color_RGB_to_xy, color_xy_to_RGB
from homeassistant.util.yaml import load_yaml
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service


BLUEPRINTS = Path(__file__).parent.parent / "blueprints" / "automation" / "checkbaby"
RATE = "sensor.bed_radar_breathing_rate"
PRESENCE = "binary_sensor.bed_radar_target_present"
MOTION = "binary_sensor.nursery_motion"
PHONE = "mobile_app_parent_a"


@pytest.mark.parametrize("path", sorted(BLUEPRINTS.glob("*.yaml")), ids=lambda p: p.name)
def test_blueprint_schema(path: Path) -> None:
    """Every blueprint file passes Home Assistant's blueprint schema."""
    BLUEPRINT_SCHEMA(load_yaml(path))


@pytest.fixture
async def calls(hass: HomeAssistant, tmp_path: Path) -> AsyncGenerator[dict[str, list[ServiceCall]]]:
    """A config folder holding the blueprints, and mocked notify and logbook services."""
    hass.config.config_dir = str(tmp_path)
    target = tmp_path / "blueprints" / "automation" / "checkbaby"
    target.mkdir(parents=True)
    for path in BLUEPRINTS.glob("*.yaml"):
        shutil.copy(path, target / path.name)
    yield {
        "push": async_mock_service(hass, "notify", PHONE),
        "log": async_mock_service(hass, "logbook", "log"),
        "siren": async_mock_service(hass, "siren", "turn_on"),
    }
    # Stop runs that still wait and the template triggers that check once a
    # minute, so that no timer outlives the test.
    if hass.services.has_service(automation.DOMAIN, "turn_off"):
        await hass.services.async_call(automation.DOMAIN, "turn_off", {"entity_id": "all"}, blocking=True)
    await settle()


async def use(hass: HomeAssistant, name: str, inputs: dict[str, Any]) -> None:
    """Set up one automation from a blueprint."""
    assert await async_setup_component(
        hass,
        automation.DOMAIN,
        {
            automation.DOMAIN: {
                "id": "radar",
                "alias": "radar",
                "use_blueprint": {"path": f"checkbaby/{name}", "input": inputs},
            }
        },
    )
    await hass.async_block_till_done()
    assert hass.states.get("automation.radar") is not None, "automation not created"


async def settle() -> None:
    """Let callbacks and short tasks run.

    async_block_till_done would wait for the automation run itself, which sits
    in a wait for as long as an alarm lasts.
    """
    for _ in range(20):
        await asyncio.sleep(0)


async def advance(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float, step: float = 1.0) -> None:
    """Let time pass in steps; timers of the event loop that are due run too."""
    remaining = seconds
    while remaining > 0:
        delta = min(step, remaining)
        freezer.tick(delta)
        async_fire_time_changed(hass, dt_util.utcnow())
        await settle()
        remaining -= delta


def alarms(calls: list[ServiceCall]) -> list[ServiceCall]:
    return [c for c in calls if c.data.get("message") != "clear_notification" and "title" in c.data]


def clears(calls: list[ServiceCall]) -> list[ServiceCall]:
    return [c for c in calls if c.data.get("message") == "clear_notification"]


async def breathe(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float, rate: str = "32") -> None:
    """The radar keeps reporting a rate (the same value again counts as a report)."""
    remaining = seconds
    while remaining > 0:
        hass.states.async_set(RATE, rate)
        await advance(hass, freezer, 2)
        remaining -= 2


NO_BREATHING = {
    "breathing_rate": RATE,
    "presence": PRESENCE,
    "signs_of_life": [MOTION],
    "record_only": False,
    "notify_targets": [f"notify.{PHONE}"],
    "extra_actions": [{"action": "siren.turn_on", "target": {"entity_id": "siren.bedroom"}}],
}


async def test_no_breathing_alarm_repeats_and_ends(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """Rate drops to 0 after breathing, child in bed: critical push, repeat, clear when breathing returns."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_no_breathing.yaml", NO_BREATHING)
    await breathe(hass, freezer, 30)

    await breathe(hass, freezer, 18, rate="0")
    assert alarms(calls["push"]) == []
    await breathe(hass, freezer, 4, rate="0")
    pushed = alarms(calls["push"])
    assert len(pushed) == 1
    assert pushed[0].data["data"]["push"]["sound"]["critical"] == 1
    assert "Kein Medizinprodukt" in pushed[0].data["message"]
    assert len(calls["siren"]) == 1

    await breathe(hass, freezer, 32, rate="0")
    assert len(alarms(calls["push"])) == 2
    assert len(calls["siren"]) == 1

    hass.states.async_set(RATE, "28")
    await advance(hass, freezer, 2)
    assert len(clears(calls["push"])) == 1
    assert "wieder eine Atemrate" in calls["push"][-1].data["message"]


async def test_no_breathing_unavailable_does_not_end_alarm(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """A radar that drops out during the alarm keeps it going."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_no_breathing.yaml", NO_BREATHING)
    await breathe(hass, freezer, 30)
    await breathe(hass, freezer, 22, rate="0")
    hass.states.async_set(RATE, "unavailable")
    await advance(hass, freezer, 32)
    assert len(alarms(calls["push"])) == 2
    assert clears(calls["push"]) == []


@pytest.mark.parametrize(
    "scenario",
    ["from_unavailable", "bed_empty", "presence_just_came", "motion_just_ended", "motion_on"],
)
async def test_no_breathing_stays_silent(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]], scenario: str
) -> None:
    """The cases that must never count as 'no breathing movement'."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_no_breathing.yaml", NO_BREATHING)
    await breathe(hass, freezer, 30)

    if scenario == "from_unavailable":
        hass.states.async_set(RATE, "unavailable")
        await advance(hass, freezer, 10)
    elif scenario == "bed_empty":
        hass.states.async_set(PRESENCE, "off")
    elif scenario == "presence_just_came":
        hass.states.async_set(PRESENCE, "off")
        await advance(hass, freezer, 4)
        hass.states.async_set(PRESENCE, "on")
        await breathe(hass, freezer, 4)
    elif scenario == "motion_just_ended":
        hass.states.async_set(MOTION, "on")
        await breathe(hass, freezer, 4)
        hass.states.async_set(MOTION, "off")
        await breathe(hass, freezer, 4)
    elif scenario == "motion_on":
        hass.states.async_set(MOTION, "on")
    await breathe(hass, freezer, 60, rate="0")
    assert alarms(calls["push"]) == []
    assert calls["log"] == []


async def test_no_breathing_record_only(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """In record-only mode the logbook gets the entry and nobody is told."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_no_breathing.yaml", {**NO_BREATHING, "record_only": True})
    await breathe(hass, freezer, 30)
    await breathe(hass, freezer, 22, rate="0")
    assert calls["push"] == []
    assert calls["siren"] == []
    assert len(calls["log"]) == 1
    hass.states.async_set(PRESENCE, "off")
    await advance(hass, freezer, 2)
    assert len(calls["log"]) == 2


async def test_no_breathing_ignores_mr60bha2_one_artefact(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """With low_rate_counts enabled, MR60BHA2's 1.0 counts as silence and never clears an alarm."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_no_breathing.yaml", {**NO_BREATHING, "low_rate_counts": True})
    await breathe(hass, freezer, 30)

    # Dropping from 30 to 1.0 starts the alarm after silence_time and keeps repeating on 1.0.
    await breathe(hass, freezer, 22, rate="1.0")
    assert len(alarms(calls["push"])) == 1
    await breathe(hass, freezer, 32, rate="1.0")
    assert len(alarms(calls["push"])) == 2
    assert clears(calls["push"]) == []

    # Only a plausible rate (>= 5/min) ends it.
    hass.states.async_set(RATE, "28")
    await advance(hass, freezer, 2)
    assert len(clears(calls["push"])) == 1


READING = {
    "breathing_rate": RATE,
    "presence": PRESENCE,
    "record_only": False,
    "notify_targets": [PHONE],
    "low": 20,
    "high": 60,
    "range_time": 60,
    "missing_time": 120,
}


async def test_range_is_debounced(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """Short excursions do not count; a long one sends one hint, cleared when back in range."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", READING)
    await breathe(hass, freezer, 10)

    await breathe(hass, freezer, 40, rate="75")
    await breathe(hass, freezer, 4, rate="40")
    await breathe(hass, freezer, 40, rate="75")
    assert alarms(calls["push"]) == []

    await breathe(hass, freezer, 30, rate="75")
    assert len(alarms(calls["push"])) == 1
    assert "außerhalb" in alarms(calls["push"])[0].data["title"]
    await breathe(hass, freezer, 120, rate="76")
    assert len(alarms(calls["push"])) == 1

    await breathe(hass, freezer, 4, rate="40")
    assert len(clears(calls["push"])) == 1


async def test_range_ignores_zero_and_empty_bed(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """0 belongs to the other blueprint; with nobody in bed the range is not checked."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", READING)
    await breathe(hass, freezer, 90, rate="0")
    hass.states.async_set(PRESENCE, "off")
    await breathe(hass, freezer, 90, rate="10")
    assert alarms(calls["push"]) == []


async def test_missing_reading(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """Unavailable, and a sensor that stops reporting, are both reported, and cleared when it measures again."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", READING)
    await breathe(hass, freezer, 10)

    hass.states.async_set(RATE, "unavailable")
    await advance(hass, freezer, 100)
    assert alarms(calls["push"]) == []
    await advance(hass, freezer, 90)
    assert len(alarms(calls["push"])) == 1
    assert "ohne Messwert" in alarms(calls["push"])[0].data["title"]

    await breathe(hass, freezer, 4)
    assert len(clears(calls["push"])) == 1

    # Stuck on one value without reporting it again.
    hass.states.async_set(RATE, "31")
    await advance(hass, freezer, 200)
    assert len(alarms(calls["push"])) == 2


async def test_missing_at_start(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """A radar that is already silent when Home Assistant starts is reported too."""
    hass.set_state(CoreState.not_running)
    hass.states.async_set(RATE, "unavailable")
    await use(hass, "radar_reading_check.yaml", READING)
    await hass.async_start()
    await advance(hass, freezer, 100)
    assert alarms(calls["push"]) == []
    await advance(hass, freezer, 30)
    assert len(alarms(calls["push"])) == 1


async def test_missing_after_reload(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """Reloading automations while the radar is silent reports it too."""
    hass.states.async_set(RATE, "unavailable")
    await use(hass, "radar_reading_check.yaml", READING)
    await advance(hass, freezer, 200)
    assert alarms(calls["push"]) == []
    hass.bus.async_fire("automation_reloaded")
    await advance(hass, freezer, 130)
    assert len(alarms(calls["push"])) == 1


PRESENCE_INPUTS = {
    "presence": PRESENCE,
    "notify_targets": [PHONE],
    "notify_enter": True,
    "leave_actions": [{"action": "siren.turn_on", "target": {"entity_id": "siren.bedroom"}}],
}


async def test_presence_debounced(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """Only changes that hold for the set time count; unavailable never counts."""
    hass.states.async_set(PRESENCE, "off")
    await use(hass, "radar_bed_presence.yaml", PRESENCE_INPUTS)

    hass.states.async_set(PRESENCE, "on")
    await advance(hass, freezer, 10)
    hass.states.async_set(PRESENCE, "off")
    await advance(hass, freezer, 10)
    hass.states.async_set(PRESENCE, "on")
    await advance(hass, freezer, 32)
    assert [c.data["message"] for c in calls["push"]] == ["Radar: jemand liegt im Bett."]

    hass.states.async_set(PRESENCE, "unavailable")
    await advance(hass, freezer, 60)
    hass.states.async_set(PRESENCE, "on")
    await advance(hass, freezer, 60)
    assert len(calls["push"]) == 1

    hass.states.async_set(PRESENCE, "off")
    await advance(hass, freezer, 32)
    assert calls["push"][-1].data["message"] == "Radar: das Bett ist leer."
    assert len(calls["siren"]) == 1


async def test_no_breathing_cleared_after_repeat_cap(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """After the last notification the run still waits, and clears the alarm when it ends."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_no_breathing.yaml", {**NO_BREATHING, "max_repeats": 2})
    await breathe(hass, freezer, 30)
    await breathe(hass, freezer, 22 + 30 * 5, rate="0")
    assert len(alarms(calls["push"])) == 2
    hass.states.async_set(PRESENCE, "off")
    await advance(hass, freezer, 2)
    assert len(clears(calls["push"])) == 1


async def test_range_not_ended_by_lost_reading(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """A radar that drops out during a range hint does not report the rate back in range."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", READING)
    await breathe(hass, freezer, 70, rate="75")
    assert len(alarms(calls["push"])) == 1
    hass.states.async_set(RATE, "unavailable")
    await advance(hass, freezer, 60)
    assert clears(calls["push"]) == []
    await breathe(hass, freezer, 4, rate="40")
    assert len(clears(calls["push"])) >= 1


async def test_missing_while_flapping_between_invalid_states(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """Flipping between unknown and unavailable does not restart the count."""
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", READING)
    await breathe(hass, freezer, 4)
    for state in ["unavailable", "unknown"] * 3:
        hass.states.async_set(RATE, state)
        await advance(hass, freezer, 30)
    assert len(alarms(calls["push"])) == 1


async def test_missing_reported_when_enabled(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """A radar that failed while the enable switch was off is reported once it turns on."""
    hass.states.async_set("input_boolean.baby_monitor", "off")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", {**READING, "enable_entity": "input_boolean.baby_monitor"})
    await breathe(hass, freezer, 4)
    hass.states.async_set(RATE, "unavailable")
    await advance(hass, freezer, 200)
    assert alarms(calls["push"]) == []
    hass.states.async_set("input_boolean.baby_monitor", "on")
    await advance(hass, freezer, 2)
    assert len(alarms(calls["push"])) == 1
    assert "ohne Messwert" in alarms(calls["push"])[0].data["title"]


async def test_no_breathing_survives_bad_target_and_failing_action(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """A notify service that does not exist and a local action that fails do not stop the alarm."""

    async def broken(call: ServiceCall) -> None:
        raise HomeAssistantError("lamp unreachable")

    hass.services.async_register("light", "turn_on", broken)
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    inputs = {
        **NO_BREATHING,
        "notify_targets": ["notify.mobile_app_typo", PHONE],
        "extra_actions": [{"action": "light.turn_on", "target": {"entity_id": "light.lamp"}}],
    }
    await use(hass, "radar_no_breathing.yaml", inputs)
    await breathe(hass, freezer, 30)
    await breathe(hass, freezer, 22 + 30, rate="0")
    assert len(alarms(calls["push"])) == 2
    hass.states.async_set(RATE, "30")
    await advance(hass, freezer, 2)
    assert len(clears(calls["push"])) == 1


async def test_no_breathing_low_rate_counts_when_switched_on(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """Switched on, the kit's 1.0 for the set time is no breathing; a shorter dip is not, and 1.0 ends nothing."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "20")
    await use(hass, "radar_no_breathing.yaml", {**NO_BREATHING, "low_rate_counts": True, "silence_time": 30})
    await breathe(hass, freezer, 30, rate="20")

    # A dip of some seconds while breathing.
    await breathe(hass, freezer, 14, rate="1.0")
    await breathe(hass, freezer, 10, rate="21")
    assert alarms(calls["push"]) == []

    await breathe(hass, freezer, 28, rate="1.0")
    assert alarms(calls["push"]) == []
    await breathe(hass, freezer, 4, rate="1.0")
    assert len(alarms(calls["push"])) == 1

    # The 1.0 that keeps coming is no breathing: the alarm goes on.
    await breathe(hass, freezer, 30, rate="1.0")
    assert len(alarms(calls["push"])) == 2
    assert clears(calls["push"]) == []

    await breathe(hass, freezer, 2, rate="22")
    assert len(clears(calls["push"])) == 1
    assert "wieder eine Atemrate" in calls["push"][-1].data["message"]


async def test_no_breathing_low_rate_before_zero_is_not_breathing(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """Switched on, a 0 after 1.0 is not silence after breathing, and does not start a second alarm."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "unknown")
    await use(hass, "radar_no_breathing.yaml", {**NO_BREATHING, "low_rate_counts": True, "silence_time": 30})
    await breathe(hass, freezer, 10, rate="1.0")
    await breathe(hass, freezer, 40, rate="0")
    assert alarms(calls["push"]) == []

    await breathe(hass, freezer, 20, rate="20")
    await breathe(hass, freezer, 32, rate="1.0")
    assert len(alarms(calls["push"])) == 1
    await breathe(hass, freezer, 34, rate="0")
    # The repetition of the one alarm, not a second alarm.
    assert len(alarms(calls["push"])) == 2
    await breathe(hass, freezer, 2, rate="22")
    assert len(clears(calls["push"])) == 1


@pytest.mark.parametrize("reported_s", [2, 20])
async def test_no_breathing_low_rate_that_falls_silent_alarms_once(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]], reported_s: int
) -> None:
    """A 1.0 that stops being reported still raises exactly one alarm, early or late in the time."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "20")
    await use(hass, "radar_no_breathing.yaml", {**NO_BREATHING, "low_rate_counts": True, "silence_time": 30})
    await breathe(hass, freezer, 30, rate="20")
    await breathe(hass, freezer, reported_s, rate="1.0")
    await advance(hass, freezer, 60)
    assert len(calls["siren"]) == 1


async def test_no_breathing_silence_from_before_monitoring_does_not_count(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """Silence that began while monitoring was off raises nothing once it is switched on."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set("input_boolean.baby_monitor", "off")
    hass.states.async_set(RATE, "20")
    inputs = {**NO_BREATHING, "low_rate_counts": True, "silence_time": 30, "enable_entity": "input_boolean.baby_monitor"}
    await use(hass, "radar_no_breathing.yaml", inputs)
    await breathe(hass, freezer, 30, rate="20")
    await breathe(hass, freezer, 4, rate="1.0")
    hass.states.async_set("input_boolean.baby_monitor", "on")
    # Even if 1.0 reports briefly after enabling and then goes silent (stale path), it must not alarm.
    await breathe(hass, freezer, 2, rate="1.0")
    await advance(hass, freezer, 40)
    assert alarms(calls["push"]) == []

    # Same on the live low-rate path: enabling during 1.0 must not alarm.
    hass.states.async_set("input_boolean.baby_monitor", "off")
    await breathe(hass, freezer, 20, rate="20")
    await breathe(hass, freezer, 10, rate="1.0")
    hass.states.async_set("input_boolean.baby_monitor", "on")
    await breathe(hass, freezer, 40, rate="1.0")
    assert alarms(calls["push"]) == []

    # Breathing seen while on, then silence: that counts.
    await breathe(hass, freezer, 20, rate="20")
    await breathe(hass, freezer, 32, rate="1.0")
    assert len(alarms(calls["push"])) == 1


async def test_no_breathing_low_rate_ignored_when_switched_off(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """Off (the default), 1.0 raises no alarm by itself, yet never counts as breathing or ends an alarm."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "20")
    await use(hass, "radar_no_breathing.yaml", NO_BREATHING)
    await breathe(hass, freezer, 30, rate="20")
    await breathe(hass, freezer, 60, rate="1.0")
    assert alarms(calls["push"]) == []

    # Real breathing followed by 0 triggers the alarm; a 1.0 artefact must not clear it.
    await breathe(hass, freezer, 20, rate="20")
    await breathe(hass, freezer, 24, rate="0")
    assert len(alarms(calls["push"])) == 1
    await breathe(hass, freezer, 6, rate="1.0")
    assert clears(calls["push"]) == []
    await breathe(hass, freezer, 4, rate="22")
    assert len(clears(calls["push"])) == 1


async def test_no_breathing_ignores_a_zero_that_is_not_reported_again(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """A radar that went silent on 0 is a missing reading, not a child without breathing movement."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_no_breathing.yaml", NO_BREATHING)
    await breathe(hass, freezer, 30)
    hass.states.async_set(RATE, "0")
    await advance(hass, freezer, 60)
    assert alarms(calls["push"]) == []


async def test_no_breathing_needs_breathing_after_sign_of_life(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """A rate last reported before a movement does not count as breathing seen after it."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_no_breathing.yaml", NO_BREATHING)
    await breathe(hass, freezer, 30)
    hass.states.async_set(MOTION, "on")
    await advance(hass, freezer, 4)
    hass.states.async_set(MOTION, "off")
    await advance(hass, freezer, 20)
    await breathe(hass, freezer, 60, rate="0")
    assert alarms(calls["push"]) == []


async def test_range_hint_at_start_and_when_bed_occupied(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """A rate that is already outside the range is reported after a start, and when someone gets into bed."""
    hass.set_state(CoreState.not_running)
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "75")
    await use(hass, "radar_reading_check.yaml", READING)
    await hass.async_start()
    await breathe(hass, freezer, 130, rate="75")
    assert len(alarms(calls["push"])) == 1
    hass.states.async_set(PRESENCE, "off")
    await breathe(hass, freezer, 4, rate="75")
    assert len(clears(calls["push"])) == 1
    hass.states.async_set(PRESENCE, "on")
    await breathe(hass, freezer, 4, rate="75")
    assert len(alarms(calls["push"])) == 2


async def test_missing_at_start_is_reported_once(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """A radar that fails during the start delay is reported by its own trigger only."""
    hass.set_state(CoreState.not_running)
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", READING)
    await hass.async_start()
    await breathe(hass, freezer, 4)
    hass.states.async_set(RATE, "unavailable")
    await advance(hass, freezer, 200)
    assert len(alarms(calls["push"])) == 1


async def test_hint_cleared_when_monitoring_switched_off(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """Switching the enable switch off ends an open hint and clears it."""
    hass.states.async_set("input_boolean.baby_monitor", "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", {**READING, "enable_entity": "input_boolean.baby_monitor"})
    await breathe(hass, freezer, 4)
    hass.states.async_set(RATE, "unavailable")
    await advance(hass, freezer, 130)
    assert len(alarms(calls["push"])) == 1
    hass.states.async_set("input_boolean.baby_monitor", "off")
    await advance(hass, freezer, 2)
    assert len(clears(calls["push"])) == 1


async def test_range_off_when_limits_are_swapped(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """A lowest rate above the highest switches the range check off instead of flagging every rate."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", {**READING, "low": 60, "high": 20})
    await breathe(hass, freezer, 120, rate="40")
    assert alarms(calls["push"]) == []


async def test_presence_with_bad_target(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """A notify service that does not exist does not keep the others or the actions from running."""
    hass.states.async_set(PRESENCE, "on")
    await use(hass, "radar_bed_presence.yaml", {**PRESENCE_INPUTS, "notify_targets": ["notify.typo", PHONE]})
    hass.states.async_set(PRESENCE, "off")
    await advance(hass, freezer, 32)
    assert [c.data["message"] for c in calls["push"]] == ["Radar: das Bett ist leer."]
    assert len(calls["siren"]) == 1


async def test_no_breathing_when_rate_is_not_reported_again(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """The MR60BHA2 drops a rate of 0 and leaves the last value: no new report while in bed is the alarm."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_no_breathing.yaml", NO_BREATHING)
    await breathe(hass, freezer, 30)
    await advance(hass, freezer, 15)
    assert alarms(calls["push"]) == []
    await advance(hass, freezer, 10)
    assert len(alarms(calls["push"])) == 1
    await advance(hass, freezer, 60)
    assert len(calls["siren"]) == 1, "one silence starts one alarm"
    assert len(alarms(calls["push"])) == 3
    await breathe(hass, freezer, 32)
    assert len(clears(calls["push"])) == 1
    assert "wieder eine Atemrate" in calls["push"][-1].data["message"]


async def test_no_breathing_silent_when_bed_empty_and_rate_stands(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """The component publishes 0 with "no target"; with presence off nothing counts."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_no_breathing.yaml", NO_BREATHING)
    await breathe(hass, freezer, 30)
    hass.states.async_set(PRESENCE, "off")
    hass.states.async_set(RATE, "0")
    await advance(hass, freezer, 120)
    assert alarms(calls["push"]) == []
    assert calls["log"] == []


async def test_standing_zero_with_empty_bed_is_not_missing(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """The MR60BHA2 publishes 0 with "no target" and may not repeat it: an empty bed is no fault."""
    hass.states.async_set(PRESENCE, "off")
    hass.states.async_set(RATE, "0")
    await use(hass, "radar_reading_check.yaml", READING)
    await advance(hass, freezer, 400)
    assert alarms(calls["push"]) == []


async def test_standing_rate_in_bed_says_it_may_be_no_breathing(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, calls: dict[str, list[ServiceCall]]
) -> None:
    """A rate that stands while someone is in bed is reported, and the text names both causes."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", READING)
    await breathe(hass, freezer, 4)
    await advance(hass, freezer, 200)
    pushed = alarms(calls["push"])
    assert len(pushed) == 1
    assert "keine Atmung mehr" in pushed[0].data["message"]


# -- gentle soothing ----------------------------------------------------

STATE = "sensor.testkind_state"


async def soothe_advance(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float, step: float = 2.0) -> None:
    """Let time pass for the soothing blueprint, in larger steps."""
    remaining = seconds
    while remaining > 0:
        freezer.tick(min(step, remaining))
        async_fire_time_changed(hass, dt_util.utcnow())
        for _ in range(20):
            await asyncio.sleep(0)
        remaining -= step


async def _soothing(hass: HomeAssistant, tmp_path: Path, initial: str = "asleep", **inputs: object) -> None:
    target = tmp_path / "blueprints" / "automation" / "checkbaby"
    target.mkdir(parents=True)
    shutil.copy(BLUEPRINTS / "gentle_soothing.yaml", target)
    hass.config.config_dir = str(tmp_path)
    hass.states.async_set(STATE, initial)
    if hass.states.get("media_player.nursery") is None:
        hass.states.async_set("media_player.nursery", "idle", {"volume_level": 0.15})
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
    await soothe_advance(hass, freezer, 28)
    assert play == []
    await soothe_advance(hass, freezer, 4)
    assert [call.data["media_content_id"] for call in play] == ["/local/white_noise.mp3"]
    assert volume[0].data["volume_level"] == 0.15
    assert light_on[0].data["brightness_pct"] == 5

    if end != "restless":
        hass.states.async_set(STATE, end)
    await soothe_advance(hass, freezer, wait, step=30)
    assert len(stop) == 1
    assert len(light_off) == 1


async def test_soothing_without_devices_does_nothing(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, tmp_path: Path
) -> None:
    play = async_mock_service(hass, "media_player", "play_media")
    light_on = async_mock_service(hass, "light", "turn_on")
    await _soothing(hass, tmp_path, speaker=["media_player.nursery"])
    hass.states.async_set(STATE, "restless")
    await soothe_advance(hass, freezer, 40)
    hass.states.async_set(STATE, "crying")
    await soothe_advance(hass, freezer, 4)
    assert play == []
    assert light_on == []


DEVICES = {"speaker": ["media_player.nursery"], "sound": "/local/white_noise.mp3", "night_light": ["light.nursery"]}


async def test_crying_while_the_devices_start_is_not_missed(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, tmp_path: Path
) -> None:
    stop = async_mock_service(hass, "media_player", "media_stop")
    light_off = async_mock_service(hass, "light", "turn_off")
    async_mock_service(hass, "media_player", "volume_set")
    async_mock_service(hass, "light", "turn_on")

    async def play(call: ServiceCall) -> None:
        hass.states.async_set(STATE, "crying")

    hass.services.async_register("media_player", "play_media", play)
    await _soothing(hass, tmp_path, **DEVICES)
    hass.states.async_set(STATE, "restless")
    await soothe_advance(hass, freezer, 34)
    assert len(stop) == 1
    assert len(light_off) == 1


async def test_a_failing_light_does_not_keep_the_speaker_on(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, tmp_path: Path
) -> None:
    play = async_mock_service(hass, "media_player", "play_media")
    stop = async_mock_service(hass, "media_player", "media_stop")
    async_mock_service(hass, "media_player", "volume_set")
    async_mock_service(hass, "light", "turn_off")

    async def broken(call: ServiceCall) -> None:
        raise HomeAssistantError("light unreachable")

    hass.services.async_register("light", "turn_on", broken)
    await _soothing(hass, tmp_path, **DEVICES)
    hass.states.async_set(STATE, "restless")
    await soothe_advance(hass, freezer, 34)
    assert len(play) == 1
    hass.states.async_set(STATE, "crying")
    await soothe_advance(hass, freezer, 4)
    assert len(stop) == 1


@pytest.mark.parametrize(("still", "started"), [("restless", True), ("asleep", False)])
async def test_a_child_already_restless_on_reload_is_soothed(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, tmp_path: Path, still: str, started: bool
) -> None:
    play = async_mock_service(hass, "media_player", "play_media")
    async_mock_service(hass, "media_player", "volume_set")
    async_mock_service(hass, "light", "turn_on")
    await _soothing(hass, tmp_path, initial="restless", **DEVICES)
    await soothe_advance(hass, freezer, 40)
    # Restless from before the automation was set up: no change, no start.
    assert play == []
    if still != "restless":
        hass.states.async_set(STATE, still)
    hass.bus.async_fire("automation_reloaded")
    await soothe_advance(hass, freezer, 34)
    assert (len(play) == 1) is started


async def test_a_speaker_that_rounds_the_volume_plays(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, tmp_path: Path
) -> None:
    """#207: ESPHome and Google Cast report 15 % as a 32-bit number, a hair above 0.15."""
    play = async_mock_service(hass, "media_player", "play_media")
    async_mock_service(hass, "media_player", "volume_set")
    [rounded] = struct.unpack("f", struct.pack("f", 0.15))
    assert rounded > 0.15
    hass.states.async_set("media_player.nursery", "idle", {"volume_level": rounded})
    hass.states.async_set("media_player.loud", "idle", {"volume_level": 0.16})
    await _soothing(hass, tmp_path, speaker=["media_player.nursery", "media_player.loud"], sound="/local/a.mp3")
    hass.states.async_set(STATE, "restless")
    await soothe_advance(hass, freezer, 40)
    assert [call.data["entity_id"] for call in play] == [["media_player.nursery"]]


async def test_the_light_stays_off_if_the_child_is_calm_before_it_is_its_turn(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, tmp_path: Path
) -> None:
    """#207: no light in the face of a child that fell asleep while the speaker started."""
    light_on = async_mock_service(hass, "light", "turn_on")

    async def set_volume(call: ServiceCall) -> None:
        hass.states.async_set(STATE, "asleep")

    hass.services.async_register("media_player", "volume_set", set_volume)
    await _soothing(
        hass, tmp_path, speaker=["media_player.nursery"], sound="/local/a.mp3", night_light=["light.nursery"]
    )
    hass.states.async_set(STATE, "restless")
    await soothe_advance(hass, freezer, 40)
    assert hass.states.get(STATE).state == "asleep"
    assert light_on == []


@pytest.mark.parametrize(("state", "wait"), [("crying", 2), ("asleep", 2), ("awake", 15 * 60)])
async def test_a_reload_while_the_sound_plays_still_stops_it(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, tmp_path: Path, state: str, wait: float
) -> None:
    """#207: the reload ended the run that would have stopped the speaker."""
    play = async_mock_service(hass, "media_player", "play_media")
    stop = async_mock_service(hass, "media_player", "media_stop")
    light_on = async_mock_service(hass, "light", "turn_on")
    light_off = async_mock_service(hass, "light", "turn_off")
    switch_off = async_mock_service(hass, "switch", "turn_off")
    hass.states.async_set("switch.soothing", "on")
    await _soothing(
        hass, tmp_path, initial=state, speaker=["media_player.nursery"], sound="/local/a.mp3",
        night_light=["light.nursery"], soothing_switch="switch.soothing",
    )  # fmt: skip
    hass.bus.async_fire("automation_reloaded")
    if wait > 60:
        await soothe_advance(hass, freezer, wait - 60, step=30)
        assert stop == []
    await soothe_advance(hass, freezer, 90 if wait > 60 else wait, step=30 if wait > 60 else 2)
    assert (len(stop), len(light_off), len(switch_off)) == (1, 1, 1)
    assert play == light_on == []


async def test_soothing_tells_checkbaby_while_the_sound_plays(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, tmp_path: Path
) -> None:
    """#99: the switch is on before the sound starts and off after it stopped."""
    order: list[str] = []

    async def record(call: ServiceCall) -> None:
        order.append(f"{call.domain}.{call.service}")

    for domain, service in (("media_player", "play_media"), ("media_player", "media_stop"),
                            ("switch", "turn_on"), ("switch", "turn_off")):
        hass.services.async_register(domain, service, record)
    async_mock_service(hass, "media_player", "volume_set")
    await _soothing(hass, tmp_path, soothing_switch="switch.test_soothing_sound_playing",
                    speaker=["media_player.nursery"], sound="/local/white_noise.mp3")
    hass.states.async_set(STATE, "restless")
    await soothe_advance(hass, freezer, 34)
    hass.states.async_set(STATE, "asleep")
    await soothe_advance(hass, freezer, 4)
    assert order == ["switch.turn_on", "media_player.play_media", "media_player.media_stop", "switch.turn_off"]


@pytest.mark.parametrize(
    ("speakers", "plays", "masked"),
    [
        ({"media_player.nursery": "unavailable"}, [], 0),
        ({"media_player.nursery": "refuses"}, [], 0),
        ({"media_player.nursery": "too loud"}, [], 0),
        ({"media_player.nursery": "refuses", "media_player.second": "ok"}, ["media_player.second"], 1),
        ({"media_player.nursery": "ok", "media_player.second": "refuses"}, ["media_player.nursery"], 1),
    ],
)
async def test_the_room_level_counts_again_if_no_speaker_plays(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, tmp_path: Path,
    speakers: dict[str, str], plays: list[str], masked: int,
) -> None:
    played: list[str] = []
    mask: list[str] = []

    async def play(call: ServiceCall) -> None:
        [speaker] = call.data["entity_id"]
        if speakers[speaker] == "refuses":
            raise HomeAssistantError("no")
        played.append(speaker)

    async def switch(call: ServiceCall) -> None:
        mask.append(call.service)

    hass.services.async_register("media_player", "play_media", play)
    for service in ("turn_on", "turn_off"):
        hass.services.async_register("switch", service, switch)
    async_mock_service(hass, "media_player", "volume_set")
    async_mock_service(hass, "media_player", "media_stop")
    for speaker, how in speakers.items():
        hass.states.async_set(
            speaker, "unavailable" if how == "unavailable" else "idle",
            {"volume_level": 0.9 if how == "too loud" else 0.15},
        )
    await _soothing(hass, tmp_path, soothing_switch="switch.test_soothing_sound_playing",
                    speaker=list(speakers), sound="/local/white_noise.mp3")
    hass.states.async_set(STATE, "restless")
    await soothe_advance(hass, freezer, 40)
    assert played == plays
    # Still restless, and the run still waits for the end.
    assert mask.count("turn_on") - mask.count("turn_off") == masked
    hass.states.async_set(STATE, "crying")
    await soothe_advance(hass, freezer, 4)
    assert mask[-1] == "turn_off"


# -- Cross-source and delayed-dispatch regressions -----------------------


async def test_stale_low_after_unavailable_never_arms(hass, freezer, calls):
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "unavailable")
    await use(
        hass, "radar_no_breathing.yaml", {**NO_BREATHING, "low_rate_counts": True}
    )
    await advance(hass, freezer, 30)
    hass.states.async_set(RATE, "1")
    await advance(hass, freezer, 29)
    assert not calls["push"]
    assert not calls["siren"]


@pytest.mark.parametrize("first, second", [("1", "0"), ("0", "1")])
async def test_one_continuous_low_episode(hass, freezer, calls, first, second):
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "30")
    await use(
        hass, "radar_no_breathing.yaml", {**NO_BREATHING, "low_rate_counts": True}
    )
    await breathe(hass, freezer, 30)
    await breathe(hass, freezer, 10, first)
    await breathe(hass, freezer, 12, second)
    assert len(alarms(calls["push"])) == 1
    await breathe(hass, freezer, 70, second)
    assert len(calls["siren"]) == 1
    await breathe(hass, freezer, 4)
    assert len(clears(calls["push"])) == 1


async def test_stale_resolves_by_presence_without_claiming_recovery(hass, freezer, calls):
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_no_breathing.yaml", NO_BREATHING)
    await breathe(hass, freezer, 30)
    await advance(hass, freezer, 28)
    assert len(alarms(calls["push"])) == 1
    hass.states.async_set(PRESENCE, "off")
    await advance(hass, freezer, 2)
    assert len(clears(calls["push"])) == 1
    assert "niemanden mehr" in calls["push"][-1].data["message"]


async def test_delayed_tick_catches_stale_once(hass, freezer, calls):
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_no_breathing.yaml", NO_BREATHING)
    await breathe(hass, freezer, 30)
    await advance(hass, freezer, 14)
    await advance(hass, freezer, 16, step=16)
    await advance(hass, freezer, 60)
    assert len(alarms(calls["push"])) >= 1
    assert "Atembewegung unbekannt" in calls["push"][0].data["message"]
    assert len(calls["siren"]) == 1


async def test_implausible_rate_neither_arms_nor_clears(hass, freezer, calls):
    """The standalone blueprint uses the same upper limit as the integration."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "unavailable")
    await use(hass, "radar_no_breathing.yaml", NO_BREATHING)
    await breathe(hass, freezer, 30, "9999")
    await advance(hass, freezer, 30)  # A stalled invalid rate cannot qualify.
    await breathe(hass, freezer, 30, "9999")
    await breathe(hass, freezer, 30, "0")
    assert not calls["push"] and not calls["siren"]

    await breathe(hass, freezer, 30, "120")
    await breathe(hass, freezer, 24, "0")
    assert len(alarms(calls["push"])) == 1
    await breathe(hass, freezer, 8, "120.01")
    assert not clears(calls["push"])
    await breathe(hass, freezer, 4, "5")
    assert len(clears(calls["push"])) == 1


async def test_same_sample_live_recovery_before_next_outage(hass, freezer, calls):
    """Avoid two open incidents if the repeat interval exceeds the silence time."""
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_no_breathing.yaml", {**NO_BREATHING, "repeat_interval": 120})
    await breathe(hass, freezer, 30, "30")
    await advance(hass, freezer, 27)
    assert len(alarms(calls["push"])) == 1
    await breathe(hass, freezer, 8, "30")
    assert len(clears(calls["push"])) == 1
    await advance(hass, freezer, 26)
    assert len(calls["siren"]) == 2
    await breathe(hass, freezer, 8, "30")
    assert len(clears(calls["push"])) == 2


async def test_shadow_recovers_on_identical_reports(hass, freezer, calls):
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_no_breathing.yaml", {**NO_BREATHING, "record_only": True})
    await breathe(hass, freezer, 30, "30")
    for episode in (1, 2):
        await advance(hass, freezer, 30)
        assert len(calls["log"]) == 2 * episode - 1
        await breathe(hass, freezer, 10, "30")
        assert len(calls["log"]) == 2 * episode
    assert not calls["push"] and not calls["siren"]


@pytest.mark.parametrize("gap", ["unavailable", "unknown", "0"])
async def test_one_range_hint_until_actual_resolution(hass, freezer, calls, gap):
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", READING)
    await breathe(hass, freezer, 70, "75")
    assert len(alarms(calls["push"])) == 1
    for value in (gap, "0", "unavailable"):
        await breathe(hass, freezer, 8, value)
        await breathe(hass, freezer, 70, "75")
    assert not clears(calls["push"])
    assert len(alarms(calls["push"])) == 1
    await breathe(hass, freezer, 6, "30")
    assert len(clears(calls["push"])) == 1
    await breathe(hass, freezer, 70, "75")
    assert len(alarms(calls["push"])) == 2


async def test_range_hold_restarts_after_interruption(hass, freezer, calls):
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", READING)
    for value in ("unknown", "0", "unavailable"):
        await breathe(hass, freezer, 50, "75")
        await breathe(hass, freezer, 4, value)
    await breathe(hass, freezer, 36, "75")
    assert not calls["push"]
    await breathe(hass, freezer, 30, "76")
    assert len(alarms(calls["push"])) == 1


async def test_range_hint_survives_stalled_then_identical_reports(hass, freezer, calls):
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", READING)
    await breathe(hass, freezer, 70, "75")
    await advance(hass, freezer, 190)
    assert len(alarms(calls["push"])) == 2  # Range and missing data.
    await breathe(hass, freezer, 80, "75")
    assert len(clears(calls["push"])) == 1
    assert len(alarms(calls["push"])) == 2
    await breathe(hass, freezer, 4, "35")
    assert len(clears(calls["push"])) == 2


async def test_in_range_reload_leaves_no_pending_run(hass, freezer, calls):
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", READING)
    hass.bus.async_fire("automation_reloaded")
    await advance(hass, freezer, 4)
    assert hass.states.get("automation.radar").attributes["current"] == 0
    await breathe(hass, freezer, 66, "75")
    assert len(alarms(calls["push"])) == 1


@pytest.mark.parametrize("elapsed", [10, 70])
async def test_reload_does_not_duplicate_pending_or_open_hint(hass, freezer, calls, elapsed):
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", READING)
    await breathe(hass, freezer, elapsed, "75")
    hass.bus.async_fire("automation_reloaded")
    await breathe(hass, freezer, 70, "75")
    await breathe(hass, freezer, 10, "30")
    assert len(alarms(calls["push"])) == len(clears(calls["push"])) == 1


async def test_reload_can_track_both_missing_and_range(hass, freezer, calls):
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "unavailable")
    await use(hass, "radar_reading_check.yaml", READING)
    hass.bus.async_fire("automation_reloaded")
    await advance(hass, freezer, 130)
    assert len(alarms(calls["push"])) == 1
    await breathe(hass, freezer, 66, "75")
    assert len(alarms(calls["push"])) == 2
    await breathe(hass, freezer, 10, "30")
    assert len(clears(calls["push"])) == 2


def range_hints(calls):
    return [c for c in alarms(calls["push"]) if "außerhalb" in c.data["title"]]


async def test_range_hold_detects_expiry_between_minute_ticks(hass, freezer, calls):
    # The report expires four seconds after a minute tick. The next
    # identical value arrives six seconds later without a state change.
    freezer.tick((4 - dt_util.utcnow().second) % 60)
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", {**READING, "missing_time": 60, "range_time": 120})
    hass.states.async_set(RATE, "75")
    await advance(hass, freezer, 66)
    await breathe(hass, freezer, 62, "75")
    assert not range_hints(calls)
    await breathe(hass, freezer, 66, "75")
    assert len(range_hints(calls)) == 1


async def test_identical_recovery_starts_range_hold_before_next_minute(hass, freezer, calls):
    freezer.tick((55 - dt_util.utcnow().second) % 60)
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(RATE, "75")
    await advance(hass, freezer, 70)
    await use(hass, "radar_reading_check.yaml", {**READING, "missing_time": 60, "range_time": 30})
    hass.bus.async_fire("automation_reloaded")
    await advance(hass, freezer, 2)
    await breathe(hass, freezer, 26, "75")
    assert not range_hints(calls)
    await breathe(hass, freezer, 12, "75")
    assert len(range_hints(calls)) == 1


async def test_bed_entry_does_not_bypass_range_hold(hass, freezer, calls):
    hass.states.async_set(PRESENCE, "off")
    hass.states.async_set(RATE, "30")
    await use(hass, "radar_reading_check.yaml", READING)
    await breathe(hass, freezer, 10)
    await breathe(hass, freezer, 2, "75")
    hass.states.async_set(PRESENCE, "on")
    await breathe(hass, freezer, 2, "75")
    assert not calls["push"]
    await breathe(hass, freezer, 60, "75")
    assert len(alarms(calls["push"])) == 1
    await breathe(hass, freezer, 2)
    assert len(clears(calls["push"])) == 1


async def test_reload_keeps_continuous_outage_across_invalid_states(hass, freezer, calls):
    hass.states.async_set(RATE, "unavailable")
    await use(hass, "radar_reading_check.yaml", READING)
    hass.bus.async_fire("automation_reloaded")
    await advance(hass, freezer, 10)
    hass.states.async_set(RATE, "unknown")
    await advance(hass, freezer, 190)
    assert len(alarms(calls["push"])) == 1


async def test_disabled_during_startup_hold(hass, freezer, calls):
    enable = "input_boolean.monitor"
    hass.states.async_set(enable, "on")
    hass.states.async_set(RATE, "unavailable")
    await use(hass, "radar_reading_check.yaml", {**READING, "enable_entity": enable})
    hass.bus.async_fire("automation_reloaded")
    await advance(hass, freezer, 10)
    hass.states.async_set(enable, "off")
    await advance(hass, freezer, 190)
    assert not calls["push"]


@pytest.mark.parametrize("raise_error", [True, False])
async def test_volume_failure_isolated_per_speaker(hass, freezer, tmp_path, raise_error):
    play = async_mock_service(hass, "media_player", "play_media")
    async_mock_service(hass, "media_player", "media_stop")
    async_mock_service(hass, "light", "turn_on")
    async_mock_service(hass, "light", "turn_off")

    bad = "media_player.unconfirmed"
    hass.states.async_set(bad, "idle", {"volume_level": 0.9})

    async def broken(call):
        if raise_error and bad in call.data["entity_id"]:
            raise HomeAssistantError("failed volume")

    hass.services.async_register("media_player", "volume_set", broken)
    await _soothing(hass, tmp_path, **{**DEVICES, "speaker": [bad, "media_player.nursery"]})
    hass.states.async_set(STATE, "restless")
    await soothe_advance(hass, freezer, 34)
    assert len(play) == 1 and "media_player.nursery" in play[0].data["entity_id"]
    hass.states.async_set(STATE, "crying")
    await soothe_advance(hass, freezer, 4)


async def test_bed_action_does_not_block_push(hass, freezer, calls):
    hass.states.async_set(PRESENCE, "on")
    await use(
        hass,
        "radar_bed_presence.yaml",
        {**PRESENCE_INPUTS, "leave_actions": [{"delay": {"seconds": 120}}]},
    )
    hass.states.async_set(PRESENCE, "off")
    await advance(hass, freezer, 40)
    assert len(calls["push"]) == 1
    await advance(hass, freezer, 120)
    assert len(calls["push"]) == 1


async def test_critical_dispatch_independent_of_actions_and_other_phones(hass, freezer, calls):
    hass.states.async_set(PRESENCE, "on")
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(RATE, "30")
    release = asyncio.Event()
    entered = asyncio.Event()

    async def slow(call):
        entered.set()
        await release.wait()

    hass.services.async_register("notify", "slow_phone", slow)
    await use(
        hass,
        "radar_no_breathing.yaml",
        {**NO_BREATHING, "notify_targets": ["slow_phone", PHONE], "extra_actions": [{"delay": {"seconds": 120}}]},
    )
    await breathe(hass, freezer, 30)
    await breathe(hass, freezer, 30, "0")
    assert len(alarms(calls["push"])) == 1
    assert entered.is_set()
    await breathe(hass, freezer, 10, "30")
    assert len(clears(calls["push"])) == 1
    release.set()
    await breathe(hass, freezer, 120, "30")
    assert len(calls["push"]) == 3  # Alarm, clear, reason. No late repeat.


async def test_light_follows_highest_outstanding_level_and_reload(hass, freezer, calls):
    turn_on = async_mock_service(hass, "light", "turn_on")
    turn_off = async_mock_service(hass, "light", "turn_off")
    unanswered = "binary_sensor.test_unanswered"
    alert = "event.test_alert"
    hass.states.async_set(unanswered, "off")
    hass.states.async_set(alert, "unknown")
    await use(
        hass,
        "alert_light.yaml",
        {
            "light": ["light.nursery"],
            "alert_event": alert,
            "unanswered_alert": unanswered,
        },
    )
    hass.states.async_set(unanswered, "on", {"level": "critical"})
    hass.states.async_set(alert, "2026-03-01T04:05:06", {"level": "critical"})
    await advance(hass, freezer, 2)
    assert turn_on[-1].data["rgb_color"] == [255, 0, 0]
    hass.states.async_set(alert, "2026-03-01T04:05:08", {"level": "warning"})
    await advance(hass, freezer, 2)
    assert turn_on[-1].data["rgb_color"] == [255, 0, 0]
    hass.bus.async_fire("automation_reloaded")
    await advance(hass, freezer, 2)
    assert len(turn_on) == 2 and turn_on[-1].data["rgb_color"] == [255, 0, 0]
    hass.states.async_set(unanswered, "on", {"level": "warning"})
    await advance(hass, freezer, 2)
    assert turn_on[-1].data["rgb_color"] == [255, 170, 0]
    assert not turn_off
    hass.states.async_set(unanswered, "off", {"level": "none"})
    await advance(hass, freezer, 2)
    assert len(turn_off) == 1


async def test_buzzer_reconnect_and_physical_hold(hass, freezer, calls):
    monitoring = "switch.monitoring"
    armed = "switch.buzzer_armed"
    hold = "switch.buzzer_manual_hold"
    presses = async_mock_service(hass, "switch", "turn_on")
    noticed = async_mock_service(hass, "persistent_notification", "create")
    dismissed = async_mock_service(hass, "persistent_notification", "dismiss")
    hass.states.async_set(monitoring, "off")
    hass.states.async_set(armed, "unavailable")
    hass.states.async_set(hold, "unavailable")
    await use(hass, "outage_buzzer.yaml", {"monitoring": monitoring, "armed": armed, "manual_hold": hold})
    hass.states.async_set(monitoring, "on")
    await advance(hass, freezer, 1)
    assert noticed and not presses
    # #95: one language, and the three states are still listed.
    message = noticed[0].data["message"]
    assert message.startswith("Buzzer state unconfirmed. Check the buzzer's Armed and Manual Hold switches.")
    assert "prüfen" not in message
    assert f"{armed} = unavailable" in message and f"{hold} = unavailable" in message and monitoring in message
    hass.states.async_set(armed, "off")
    hass.states.async_set(hold, "off")
    await advance(hass, freezer, 1)
    assert presses
    hass.states.async_set(armed, "on")
    await advance(hass, freezer, 1)
    assert dismissed
    before = len(presses)
    hass.states.async_set(hold, "on")
    hass.states.async_set(armed, "off")
    hass.bus.async_fire("automation_reloaded")
    await advance(hass, freezer, 35)
    assert len(presses) == before
    assert len(noticed) >= 2
    hass.states.async_set(hold, "off")
    await advance(hass, freezer, 1)
    assert len(presses) > before


def _stock_numeric_entities() -> dict[str, Any]:
    import yaml

    class ConfigLoader(yaml.SafeLoader):
        pass

    ConfigLoader.add_constructor("!secret", lambda loader, node: "placeholder")
    path = BLUEPRINTS.parents[2] / "docs/examples/esphome-mr60bha2.yaml"
    return yaml.load(path.read_text(encoding="utf-8"), Loader=ConfigLoader)["sensor"][0]


def test_stock_radar_requires_repeated_readings():
    entities = _stock_numeric_entities()
    for name in ("breath_rate", "heart_rate", "distance"):
        assert entities[name]["force_update"] is True


async def test_equal_packets_through_esphome_adapter(hass, freezer):
    """Use HA's real duplicate filter when ESPHome platform requirements are installed."""
    from collections import defaultdict
    from types import SimpleNamespace

    pytest.importorskip("aioesphomeapi")
    from aioesphomeapi import SensorInfo, SensorState
    from homeassistant.components.esphome.entry_data import RuntimeEntryData

    config = _stock_numeric_entities()
    for key, name in enumerate(("breath_rate", "heart_rate", "distance"), start=1):
        info = SensorInfo(key=key, force_update=config[name]["force_update"])
        report = SensorState(key=key, state=30.0)
        data = SimpleNamespace(
            stale_state=set(),
            state=defaultdict(dict),
            info={SensorInfo: {(report.device_id, key): info}},
            state_subscriptions={(SensorState, report.device_id, key): lambda: hass.states.async_set(RATE, "30")},
        )
        for _ in range(66):
            RuntimeEntryData.async_update_state(data, report)
            assert hass.states.get(RATE).last_reported == dt_util.utcnow()
            freezer.tick(2)


async def _alert_light(hass: HomeAssistant, unanswered: str) -> tuple[list[ServiceCall], list[ServiceCall]]:
    turn_on = async_mock_service(hass, "light", "turn_on")
    turn_off = async_mock_service(hass, "light", "turn_off")
    await use(hass, "alert_light.yaml", {"light": ["light.nursery", "light.reading"], "unanswered_alert": unanswered})
    return turn_on, turn_off


async def test_light_goes_off_when_the_alert_ended_during_a_reload(hass, freezer, calls):
    """#92: on -> unavailable -> off must turn the light off."""
    unanswered = "binary_sensor.test_unanswered"
    hass.states.async_set(unanswered, "off")
    turn_on, turn_off = await _alert_light(hass, unanswered)
    hass.states.async_set(unanswered, "on", {"level": "critical"})
    await advance(hass, freezer, 2)
    assert turn_on
    hass.states.async_set(unanswered, "unavailable")
    await advance(hass, freezer, 2)
    assert not turn_off
    hass.states.async_set(unanswered, "off", {"level": "none"})
    await advance(hass, freezer, 2)
    assert len(turn_off) == 1 and turn_off[0].data["entity_id"] == ["light.nursery", "light.reading"]


@pytest.mark.parametrize("trigger", ["start", "reload"])
async def test_light_left_in_an_alert_colour_is_turned_off_on_start(hass, freezer, calls, trigger):
    """#92: after a restart with no alert, a light still showing an alert colour goes off."""
    unanswered = "binary_sensor.test_unanswered"
    hass.states.async_set(unanswered, "off")
    hass.states.async_set("light.nursery", "on", {"rgb_color": [254, 2, 0]})  # rounded by the lamp
    hass.states.async_set("light.reading", "on", {"rgb_color": [255, 230, 200]})  # someone reads
    if trigger == "start":
        hass.set_state(CoreState.not_running)
    _, turn_off = await _alert_light(hass, unanswered)
    if trigger == "start":
        await hass.async_start()
    else:
        hass.bus.async_fire("automation_reloaded")
    await advance(hass, freezer, 2)
    assert [call.data["entity_id"] for call in turn_off] == [["light.nursery"]]

    turn_off.clear()
    hass.states.async_set("light.nursery", "off")
    hass.bus.async_fire("automation_reloaded")
    await advance(hass, freezer, 2)
    assert turn_off == []


@pytest.mark.parametrize("gamut", ["B", "C"])
async def test_light_shows_an_alert_colour_as_far_as_the_lamp_can(hass, freezer, calls, gamut):
    """#208: a Philips Hue lamp reports the nearest colour it can show, which looks far off in RGB."""
    corners = {
        "B": ((0.675, 0.322), (0.409, 0.518), (0.167, 0.04)),
        "C": ((0.6915, 0.3083), (0.17, 0.7), (0.1532, 0.0475)),
    }[gamut]
    hue = GamutType(*(XYPoint(*corner) for corner in corners))
    unanswered = "binary_sensor.test_unanswered"
    hass.states.async_set(unanswered, "off")

    def shine(light: str, xy: tuple[float, float], mode: str = "xy") -> None:
        hass.states.async_set(
            light, "on", {"color_mode": mode, "xy_color": xy, "rgb_color": color_xy_to_RGB(*xy)}
        )

    _, turn_off = await _alert_light(hass, unanswered)
    shine("light.nursery", color_RGB_to_xy(255, 0, 0, hue))
    shine("light.reading", color_RGB_to_xy(255, 170, 0, hue))
    hass.bus.async_fire("automation_reloaded")
    await advance(hass, freezer, 2)
    assert [call.data["entity_id"] for call in turn_off] == [["light.nursery", "light.reading"]]

    # Other colours stay on, and so does warm white (2400 K), which is close to amber.
    turn_off.clear()
    for first, second in [((255, 230, 200), (255, 140, 0)), ((255, 85, 0), (255, 200, 0)), ((255, 0, 90), (0, 0, 255))]:
        shine("light.nursery", color_RGB_to_xy(*first, hue))
        shine("light.reading", color_RGB_to_xy(*second, hue))
        hass.bus.async_fire("automation_reloaded")
        await advance(hass, freezer, 2)
    shine("light.nursery", color_RGB_to_xy(255, 156, 63), "color_temp")
    shine("light.reading", (0.0, 0.0))
    hass.bus.async_fire("automation_reloaded")
    await advance(hass, freezer, 2)
    assert turn_off == []


QUIET = "binary_sensor.test_quiet_time"


async def _quiet_house(hass: HomeAssistant, delay_s: int = 60) -> tuple[list[ServiceCall], list[ServiceCall]]:
    muted = async_mock_service(hass, "switch", "turn_off")
    unmuted = async_mock_service(hass, "switch", "turn_on")
    await use(hass, "quiet_house.yaml", {
        "quiet_time": QUIET,
        "start_actions": [{"action": "switch.turn_off", "target": {"entity_id": "switch.doorbell"}}],
        "end_actions": [{"action": "switch.turn_on", "target": {"entity_id": "switch.doorbell"}}],
        "end_delay": {"seconds": delay_s},
    })
    return muted, unmuted


async def test_quiet_house_undoes_its_actions_after_a_reload(hass, freezer, calls):
    """#93: quiet time on, CheckBaby reloads, the child is awake afterwards."""
    hass.states.async_set(QUIET, "off")
    muted, unmuted = await _quiet_house(hass)
    hass.states.async_set(QUIET, "on")
    await advance(hass, freezer, 2)
    assert len(muted) == 1
    hass.states.async_set(QUIET, "unavailable")
    await advance(hass, freezer, 5)
    hass.states.async_set(QUIET, "off")
    await advance(hass, freezer, 30)
    assert unmuted == []  # still within the delay
    await advance(hass, freezer, 40)
    assert len(unmuted) == 1
    # A short look-in during quiet time still waits for the delay.
    hass.states.async_set(QUIET, "on")
    await advance(hass, freezer, 2)
    hass.states.async_set(QUIET, "off")
    await advance(hass, freezer, 10)
    hass.states.async_set(QUIET, "on")
    await advance(hass, freezer, 70)
    assert len(unmuted) == 1


async def test_quiet_house_undoes_its_actions_after_a_restart(hass, freezer, calls):
    """#93: Home Assistant restarts during quiet time and the sensor comes up off."""
    hass.set_state(CoreState.not_running)
    hass.states.async_set(QUIET, "off")
    _, unmuted = await _quiet_house(hass)
    await hass.async_start()
    await advance(hass, freezer, 70)
    assert len(unmuted) == 1


async def test_quiet_house_keeps_the_end_across_a_reload_of_automations(hass, freezer, calls):
    """#209: the reload throws the running delay away, and the sensor does not change any more."""
    hass.states.async_set(QUIET, "off")
    _, unmuted = await _quiet_house(hass)
    hass.bus.async_fire("automation_reloaded")
    await advance(hass, freezer, 50)
    assert unmuted == []
    await advance(hass, freezer, 20)
    assert len(unmuted) == 1


@pytest.mark.parametrize("before", ["unavailable", "unknown"])
async def test_quiet_house_starts_when_checkbaby_comes_back_into_quiet_time(hass, freezer, calls, before):
    """#209: the child fell asleep while CheckBaby was away."""
    hass.states.async_set(QUIET, before)
    muted, unmuted = await _quiet_house(hass)
    hass.states.async_set(QUIET, "on")
    await advance(hass, freezer, 2)
    assert (len(muted), len(unmuted)) == (1, 0)


async def test_quiet_house_reload_does_not_cut_the_start_actions_short(hass, freezer, calls):
    hass.states.async_set(QUIET, "off")
    muted = async_mock_service(hass, "switch", "turn_off")
    await use(hass, "quiet_house.yaml", {
        "quiet_time": QUIET,
        "start_actions": [{"delay": 20}, {"action": "switch.turn_off", "target": {"entity_id": "switch.doorbell"}}],
    })
    hass.states.async_set(QUIET, "on")
    await advance(hass, freezer, 5)
    hass.bus.async_fire("automation_reloaded")
    await advance(hass, freezer, 20)
    assert len(muted) == 1


async def test_quiet_house_restart_into_quiet_time_runs_no_end(hass, freezer, calls):
    hass.set_state(CoreState.not_running)
    hass.states.async_set(QUIET, "off")
    _, unmuted = await _quiet_house(hass)
    await hass.async_start()
    await advance(hass, freezer, 10)
    hass.states.async_set(QUIET, "on")
    await advance(hass, freezer, 70)
    assert unmuted == []


@pytest.mark.parametrize("flip", ["on_then_off", "unavailable_then_off"])
async def test_quiet_house_start_needs_the_full_delay_off(hass, freezer, calls, flip):
    """Review of #93: no end actions after less than the delay off."""
    hass.set_state(CoreState.not_running)
    hass.states.async_set(QUIET, "on" if flip == "on_then_off" else "off")
    _, unmuted = await _quiet_house(hass)
    await hass.async_start()
    await advance(hass, freezer, 20)
    if flip == "unavailable_then_off":
        hass.states.async_set(QUIET, "unavailable")
        await advance(hass, freezer, 20)
    hass.states.async_set(QUIET, "off")
    await advance(hass, freezer, 30)
    assert unmuted == []  # only 30 s off of 60
    await advance(hass, freezer, 40)
    assert len(unmuted) == 1
