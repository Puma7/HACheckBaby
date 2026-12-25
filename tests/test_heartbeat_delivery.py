"""Outage buzzer service delivery remains independent of the monitor watchdog."""

import asyncio

from homeassistant.core import HomeAssistant, ServiceCall
import pytest

from custom_components.checkbaby import coordinator
from custom_components.checkbaby.const import (
    CONF_CRY_ENTITY, CONF_HEARTBEAT_BUTTONS, CONF_NOTIFY_SERVICES, HEARTBEAT_SECONDS,
)

from .conftest import PARENT_A, advance, make_entry, notices, setup, turn_on

TARGETS = ["button.deadman", "input_button.outage"]


async def _entry(hass: HomeAssistant):
    entry = make_entry(
        place={CONF_CRY_ENTITY: "binary_sensor.cry"},
        options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_HEARTBEAT_BUTTONS: TARGETS},
    )
    hass.states.async_set("binary_sensor.cry", "off")
    for name in TARGETS:
        hass.states.async_set(name, "unknown")  # never pressed yet
    await setup(hass, entry)
    return entry


async def test_heartbeat_failures_retry_and_recover_per_domain(hass, freezer, pushes):
    entry = await _entry(hass)
    failed = {"button", "input_button"}
    calls = {"button": [], "input_button": []}

    async def press(call: ServiceCall) -> None:
        calls[call.domain].append(call.data["entity_id"])
        if call.domain in failed:
            raise RuntimeError("private device response")

    for domain in calls:
        hass.services.async_register(domain, "press", press)
    await turn_on(hass, entry, "monitoring")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert calls == {"button": [[TARGETS[0]]], "input_button": [[TARGETS[1]]]}
    messages = notices(hass)
    for domain in calls:
        message = messages[f"heartbeat_{domain}"]
        assert f"{domain}.press" in message and "private device response" not in message
    assert "Ausfallsummer" in coordinator._heartbeat_failure("de-DE", "button")

    failed.remove("button")
    await advance(hass, freezer, HEARTBEAT_SECONDS + 2)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert "heartbeat_button" not in notices(hass)
    assert "heartbeat_input_button" in notices(hass)
    failed.clear()
    await advance(hass, freezer, HEARTBEAT_SECONDS + 2)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert "heartbeat_input_button" not in notices(hass)
    assert len(calls["button"]) == len(calls["input_button"]) == 3


@pytest.mark.parametrize("gone", ["unavailable", None])
async def test_an_absent_buzzer_is_reported(hass, freezer, pushes, gone):
    """#187: Home Assistant skips an absent button and reports no error."""
    entry = await _entry(hass)
    failing = [False]

    async def press(call: ServiceCall) -> None:
        if failing[0]:
            raise RuntimeError

    async def beat() -> bool:
        await advance(hass, freezer, HEARTBEAT_SECONDS + 2)
        await hass.async_block_till_done(wait_background_tasks=True)
        return "heartbeat_button" in notices(hass)

    def lose() -> None:
        if gone is None:
            hass.states.async_remove(TARGETS[0])
        else:
            hass.states.async_set(TARGETS[0], gone)

    for domain in ("button", "input_button"):
        hass.services.async_register(domain, "press", press)
    await turn_on(hass, entry, "monitoring")
    assert not await beat()
    lose()
    assert not await beat()  # may only be restarting
    assert await beat()
    assert "heartbeat_input_button" not in notices(hass)
    hass.states.async_set(TARGETS[0], "2026-01-01T00:00:00+00:00")
    assert not await beat()
    # A failure that was reported is not taken back because the button is gone now.
    failing[0] = True
    assert await beat()
    failing[0] = False
    lose()
    assert await beat()
    assert await beat()
    hass.states.async_set(TARGETS[0], "2026-01-01T00:00:00+00:00")
    assert not await beat()


async def test_hung_press_times_out_without_blocking_the_other_domain(hass, pushes, monkeypatch):
    # Use the real event loop clock for the deadline.
    entry = await _entry(hass)
    co = entry.runtime_data.coordinator
    monkeypatch.setattr(coordinator, "_HEARTBEAT_PRESS_TIMEOUT_S", 0.1)
    release = asyncio.Event()
    order = []

    async def stall(call: ServiceCall) -> None:
        try:
            await release.wait()
        finally:
            order.append("button finished")

    async def accept(call: ServiceCall) -> None:
        order.append("helper accepted")

    hass.services.async_register("button", "press", stall)
    hass.services.async_register("input_button", "press", accept)
    co._heartbeat(TARGETS)
    try:
        await asyncio.wait_for(hass.async_block_till_done(wait_background_tasks=True), 3)
        assert order == ["helper accepted", "button finished"]
        assert "heartbeat_button" in notices(hass)
        assert "heartbeat_input_button" not in notices(hass)
    finally:
        release.set()
    co._heartbeat(TARGETS)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert "heartbeat_button" not in notices(hass)


@pytest.mark.parametrize("propagate", [False, True])
async def test_delayed_cancellation_cannot_override_recovery(hass, pushes, monkeypatch, propagate):
    entry = await _entry(hass)
    co = entry.runtime_data.coordinator
    monkeypatch.setattr(coordinator, "_HEARTBEAT_PRESS_TIMEOUT_S", 0.1)
    cancelled = asyncio.Event()
    release = asyncio.Event()

    async def delayed(call: ServiceCall) -> None:
        if not cancelled.is_set():
            try:
                await release.wait()
            except asyncio.CancelledError:
                cancelled.set()
                await release.wait()
                if propagate:
                    raise
                raise RuntimeError

    hass.services.async_register("button", "press", delayed)
    first = asyncio.create_task(co._async_heartbeat("button", [TARGETS[0]]))
    try:
        await asyncio.wait_for(cancelled.wait(), 2)
        assert "heartbeat_button" in notices(hass)
        await co._async_heartbeat("button", [TARGETS[0]])
        assert "heartbeat_button" not in notices(hass)
    finally:
        release.set()
        await first
    assert "heartbeat_button" not in notices(hass)


async def test_unload_removes_heartbeat_notice_and_ignores_late_failure(hass, pushes):
    entry = await _entry(hass)
    co = entry.runtime_data.coordinator
    started = asyncio.Event()
    release = asyncio.Event()

    async def fail(call: ServiceCall) -> None:
        if call.domain == "input_button":
            started.set()
            await release.wait()
        raise RuntimeError

    for domain in ("button", "input_button"):
        hass.services.async_register(domain, "press", fail)
    await co._async_heartbeat("button", [TARGETS[0]])
    assert "heartbeat_button" in notices(hass)
    late = asyncio.create_task(co._async_heartbeat("input_button", [TARGETS[1]]))
    try:
        await asyncio.wait_for(started.wait(), 2)
        assert await hass.config_entries.async_unload(entry.entry_id)
    finally:
        release.set()
        await late
    assert not any(key.startswith("heartbeat_") for key in notices(hass))
