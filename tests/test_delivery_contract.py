"""Stateful output, outage, phone action and privacy regressions."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from homeassistant.core import CoreState, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from custom_components.checkbaby.alerts import AlertManager, Notification
from custom_components.checkbaby.setup_pages import validate_place
from custom_components.checkbaby.const import (
    CONF_AI_CONSENT, CONF_AI_ENTITIES, CONF_CAMERA_ENTITY, CONF_CRY_ENTITY, CONF_ENGINE_ID,
    CONF_CRITICAL_TTS_SERVICES, CONF_HEARTBEAT_BUTTONS, CONF_LOCAL_ALARM, CONF_NOTIFY_SERVICES, CONF_PLACE_NAME, DOMAIN,
)
from custom_components.checkbaby.coordinator import CheckBabyCoordinator
from custom_components.checkbaby.notifier import Notifier
from custom_components.checkbaby.types import AlertKind as K, AlertLevel as L, Audience, Stage

from .conftest import PARENT_A, PARENT_B, SIREN, advance, make_entry, setup, turn_on
from .test_actions import GOOD_ANSWER

PLACE = {CONF_CRY_ENTITY: "binary_sensor.test_cry", CONF_CAMERA_ENTITY: "camera.nursery"}


def test_engine_id_is_one_mqtt_topic_segment():
    for value in ("a/b", "#", "a+", "a" * 65):
        _, errors = validate_place({CONF_PLACE_NAME: "Crib", CONF_ENGINE_ID: value})
        assert errors == {CONF_ENGINE_ID: "bad_engine_id"}


def test_stored_limits_match_the_number_entities():
    from custom_components.checkbaby.number import NUMBERS
    from custom_components.checkbaby.settings import LIMITS
    from custom_components.checkbaby.time import TIMES
    numbers = {d.key: (d.native_min_value, d.native_max_value) for d in NUMBERS}
    assert LIMITS == {**numbers, **dict.fromkeys(TIMES, (0, 1439))}


def owner(hass, name):
    co = SimpleNamespace(
        config_entry=SimpleNamespace(entry_id=name, options={
            CONF_LOCAL_ALARM: [SIREN], CONF_HEARTBEAT_BUTTONS: ["input_button.deadman"],
        }),
        _schedule_save=Mock(),
    )
    return Notifier(hass, co)


async def test_two_children_reconcile_the_same_alarm_and_heartbeat():
    states = {SIREN: SimpleNamespace(state="off")}
    hass = SimpleNamespace(data={}, states=states, services=SimpleNamespace(async_call=AsyncMock()))
    a, b = owner(hass, "one"), owner(hass, "two")
    with patch("custom_components.checkbaby.notifier.time") as clock:
        clock.monotonic.return_value = 10
        assert b.heartbeat_targets(True, True)
        assert a.heartbeat_targets(True, True)
        clock.monotonic.return_value = 20
        assert not a.heartbeat_targets(True, True)
        assert b.heartbeat_targets(True, True)
    assert a.heartbeat_targets(True, False) == []
    assert b.heartbeat_targets(True, True) == []
    assert a.heartbeat_targets(True, True) == ["input_button.deadman"]
    a.heartbeat_targets(True, False)
    assert b.heartbeat_targets(True, True) == []
    a.detach()
    assert b.heartbeat_targets(True, True) == ["input_button.deadman"]

    async def perform(domain, service, payload, **kwargs):
        states[SIREN].state = service.removeprefix("turn_")

    call = hass.services.async_call
    call.side_effect = TimeoutError()
    with patch("custom_components.checkbaby.notifier.time") as clock:
        clock.monotonic.return_value = 100
        await a.local_change(True)
        assert not a.local_on and a.local_alarm_unavailable() == [SIREN]
        assert a.local_change(True) is None and not a.local_on
    call.side_effect = perform
    # Stay on the patched clock past ``retry_at`` (101): the host's real
    # monotonic clock may be below that on a freshly started machine.
    with patch("custom_components.checkbaby.notifier.time") as clock:
        clock.monotonic.return_value = 200
        await a.local_change(True)
        assert a.local_on and call.await_count == 2
        assert b.local_change(True) is None and b.local_on
        assert a.local_change(False) is None and not a.local_on
        assert states[SIREN].state == "on"
        states[SIREN].state = "off"  # manual change during the second incident
        await b.local_change(True)
        assert states[SIREN].state == "on"
        await b.local_change(False)
        assert not b.local_on and states[SIREN].state == "off"


async def test_partial_siren_group_restart_and_failed_stop():
    second = "siren.second"
    states = {name: SimpleNamespace(state="off") for name in (SIREN, second)}
    hass = SimpleNamespace(data={}, states=states, services=SimpleNamespace(async_call=AsyncMock()))

    async def perform(domain, service, payload, **kwargs):
        entity = payload["entity_id"][0]
        if entity == second or service == "turn_off":
            raise TimeoutError
        states[entity].state = "on"

    def restart():
        hass.data = {}
        notifier = owner(hass, "one")
        notifier._coordinator.config_entry.options[CONF_LOCAL_ALARM] = [SIREN, second]
        return notifier

    first = restart()
    hass.services.async_call.side_effect = perform
    await first.local_change(True)
    assert first.local_alarm_unavailable() == [second] and not first.local_on
    assert states[SIREN].state == "on"
    data = {"pending_outputs": first.pending_outputs(), "local_alarm_on": first.local_on}
    restored = restart()
    restored.restore_outputs(data)
    assert not restored.local_on
    await restored.local_change(False)
    assert restored.pending_outputs() == [SIREN]
    restored_again = restart()
    restored_again.restore_outputs({"pending_outputs": restored.pending_outputs()})
    states[second].state = "on"  # unrelated switch after a confirmed stop

    async def stop(domain, service, payload, **kwargs):
        assert payload["entity_id"] == [SIREN] and service == "turn_off"
        states[SIREN].state = "off"

    hass.services.async_call.side_effect = stop
    await restored_again.local_change(False)
    assert states[second].state == "on" and restored_again.pending_outputs() == []
    legacy = restart()
    legacy.restore_outputs({"local_alarm_on": True})
    assert legacy.pending_outputs() == [SIREN, second]


async def test_cancel_while_switching_and_recheck_after_lock():
    states = {SIREN: SimpleNamespace(state="off")}
    hass = SimpleNamespace(data={}, states=states, services=SimpleNamespace(async_call=AsyncMock()))
    a, b = owner(hass, "one"), owner(hass, "two")
    started = asyncio.Event()
    release = asyncio.Event()

    async def perform(domain, service, payload, **kwargs):
        started.set()
        await release.wait()
        states[SIREN].state = service.removeprefix("turn_")

    hass.services.async_call.side_effect = perform
    first = asyncio.create_task(a.local_change(True))
    await started.wait()
    second = asyncio.create_task(b.local_change(True))
    assert a.local_change(False) is None
    release.set()
    await asyncio.gather(first, second)
    assert states[SIREN].state == "on" and hass.services.async_call.await_count == 1
    await b.local_change(False)
    assert states[SIREN].state == "off"


async def test_local_only_and_inaccessible_phone_paths(hass, freezer, local_alarm):
    hass.states.async_set(PLACE[CONF_CRY_ENTITY], "off")
    entry = make_entry(place=PLACE, options={CONF_LOCAL_ALARM: [SIREN]})
    await setup(hass, entry)
    c = entry.runtime_data.coordinator
    c.test_alert()
    await advance(hass, freezer, 2)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.notifier.local_on and len(local_alarm["on"]) == 1
    c.acknowledge()
    await advance(hass, freezer, 2)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not c.notifier.local_on


async def test_critical_push_failure_requests_local_without_waiting(hass, freezer, local_alarm):
    async def fail(call):
        raise RuntimeError("offline")

    hass.services.async_register("notify", PARENT_A, fail)
    entry = make_entry(place=PLACE, options={CONF_NOTIFY_SERVICES: [PARENT_A], CONF_LOCAL_ALARM: [SIREN]})
    await setup(hass, entry)
    c = entry.runtime_data.coordinator
    c.test_alert()
    await advance(hass, freezer, 4)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.notifier.local_on and local_alarm["on"]


async def test_delayed_phone_actions_are_not_global(hass, freezer, pushes):
    entry = make_entry(place=PLACE)
    await setup(hass, entry)
    c = entry.runtime_data.coordinator
    c.test_alert()
    await advance(hass, freezer, 2)
    first = pushes[PARENT_A][-1].data["data"]["actions"][0]["action"]
    c.start_function_test()
    await advance(hass, freezer, 2)
    second = next(call.data["data"]["actions"][0]["action"] for call in reversed(pushes[PARENT_A])
                  if "actions" in call.data.get("data", {}))
    c.monitor.alerts.raise_alert(K.SMOKE, L.CRITICAL, {}, c._now())
    c._handle_action(SimpleNamespace(data={"action": first}))
    assert not c.monitor.function_test.steps["push_seen"]
    with patch.object(c, "async_refresh_now"):
        c._handle_action(SimpleNamespace(data={"action": second}))
        assert c.monitor.function_test.steps["push_seen"]
        assert not c.monitor.alerts.active[K.SMOKE].acked
        c._handle_action(SimpleNamespace(data={"action": second}))
        assert not c.monitor.alerts.active[K.SMOKE].acked
        c.monitor.alerts.acknowledge(c._now())
        c._handle_action(SimpleNamespace(data={"action": first}))


async def test_seen_on_a_critical_push_still_works_at_warning_level(hass, pushes, local_alarm):
    hass.states.async_set(PLACE[CONF_CRY_ENTITY], "off")
    entry = make_entry(place=PLACE)
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    c = entry.runtime_data.coordinator
    c.monitor.alerts.raise_alert(K.AIRWAY_RISK, L.CRITICAL, {}, c._now())
    c.async_refresh_now()
    await hass.async_block_till_done(wait_background_tasks=True)
    seen = pushes[PARENT_A][-1].data["data"]["actions"][0]["action"]
    c.monitor.alerts.raise_alert(K.AIRWAY_RISK, L.WARNING, {}, c._now())
    c._handle_action(SimpleNamespace(data={"action": seen}))
    assert c.monitor.alerts.active[K.AIRWAY_RISK].acked
    await hass.async_block_till_done(wait_background_tasks=True)


@pytest.mark.parametrize("starting", [False, True])
async def test_restored_warning_gets_working_buttons_once_ha_is_ready(
    hass, freezer, pushes, local_alarm, hass_storage, starting
):
    hass.states.async_set(PLACE[CONF_CRY_ENTITY], "off")
    entry = make_entry(place=PLACE)
    key = f"{DOMAIN}.{entry.entry_id}"
    now = dt_util.utcnow().timestamp()
    alerts = AlertManager()
    alerts.raise_alert(K.AIRWAY_RISK, L.WARNING, {}, now - 181)
    alerts.tick(now)
    old_id = alerts.active[K.AIRWAY_RISK].action_id
    hass_storage[key] = {
        "version": 1, "minor_version": 1, "key": key,
        "data": {"settings": {"armed": True}, "alerts": alerts.to_dict()},
    }
    if starting:
        hass.set_state(CoreState.starting)
    await setup(hass, entry)
    c: CheckBabyCoordinator = entry.runtime_data.coordinator
    await hass.async_block_till_done(wait_background_tasks=True)
    if starting:
        assert not pushes[PARENT_A] and not pushes[PARENT_B]
        hass.set_state(CoreState.running)
    await advance(hass, freezer, 4)
    await hass.async_block_till_done(wait_background_tasks=True)
    incident = c.monitor.alerts.active[K.AIRWAY_RISK]
    assert incident.action_id != old_id and c.notifier.local_on
    assert len(pushes[PARENT_A]) == len(pushes[PARENT_B]) == 1
    seen = pushes[PARENT_A][0].data["data"]["actions"][0]["action"]
    assert seen.endswith(incident.action_id)
    stale = seen.replace(incident.action_id, old_id)
    c._handle_action(SimpleNamespace(data={"action": stale}))
    assert not incident.acked
    c._handle_action(SimpleNamespace(data={"action": seen}))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert incident.acked and not c.notifier.local_on


@pytest.mark.parametrize("speech", [True, False])
async def test_clear_cannot_overtake_a_critical_push(hass, pushes, speech):
    entry = make_entry(place=PLACE, options={
        CONF_NOTIFY_SERVICES: [PARENT_A, PARENT_B],
        CONF_CRITICAL_TTS_SERVICES: [PARENT_A] if speech else [],
    })
    await setup(hass, entry)
    notifier = entry.runtime_data.coordinator.notifier
    for phone in pushes.values():
        phone.clear()
    await asyncio.gather(*(
        notifier.async_handle(Notification(K.NO_BREATHING, L.CRITICAL, stage, Audience.ALL))
        for stage in (Stage.FIRST, Stage.ACKNOWLEDGED)
    ))
    for name in (PARENT_A, PARENT_B):
        messages = [call.data["message"] for call in pushes[name]]
        assert messages.count("TTS") == int(speech and name == PARENT_A)
        tagged = [msg for msg in messages if msg != "TTS"]
        assert len(tagged) == 2 and tagged[0] != "clear_notification"
        assert tagged[-1] == "clear_notification"


async def test_clear_skips_queued_repeats_but_waits_for_inflight_push(hass, pushes):
    entry = make_entry(place=PLACE, options={
        CONF_NOTIFY_SERVICES: [PARENT_A], CONF_CRITICAL_TTS_SERVICES: [PARENT_A],
    })
    await setup(hass, entry)
    notifier = entry.runtime_data.coordinator.notifier
    started, release = asyncio.Event(), asyncio.Event()
    tagged = []

    async def blocked(call):
        if call.data["message"] != "TTS":
            tagged.append(call.data["message"])
            started.set()
            await release.wait()

    hass.services.async_register("notify", PARENT_A, blocked)

    def send(stage):
        return notifier.async_handle(Notification(K.NO_BREATHING, L.CRITICAL, stage, Audience.ALL))

    first = asyncio.create_task(send(Stage.FIRST))
    try:
        await asyncio.wait_for(started.wait(), 2)
        following = asyncio.gather(*(send(Stage.REPEAT) for _ in range(4)), send(Stage.ACKNOWLEDGED))
        for _ in range(5):
            await asyncio.sleep(0)
        assert len(tagged) == 1 and not following.done()
    finally:
        release.set()
        await first
    await following
    assert len(tagged) == 2 and tagged[-1] == "clear_notification"


async def test_same_tag_queue_has_a_shared_time_budget(hass, pushes, monkeypatch):
    entry = make_entry(place=PLACE)
    await setup(hass, entry)
    notifier = entry.runtime_data.coordinator.notifier
    monkeypatch.setattr("custom_components.checkbaby.notifier._DELIVERY_SECONDS", 0.1)
    calls = []

    async def stalled(*args, **kwargs):
        calls.append(args)
        await asyncio.Event().wait()

    payload = {"message": "test", "data": {"tag": "same"}}
    with patch.object(type(hass.services), "async_call", stalled):
        results = await asyncio.wait_for(asyncio.gather(*(
            notifier._async_notify([PARENT_A], payload) for _ in range(8)
        )), 2)
    assert results == [([], [PARENT_A])] * 8
    # Two stalled calls use up the budget of all eight. At its very end a third may still get its turn.
    assert 1 <= len(calls) <= 3
    # A real delivery on a busy machine may take longer than the tiny budget above.
    monkeypatch.setattr("custom_components.checkbaby.notifier._DELIVERY_SECONDS", 5.0)
    assert await notifier._async_notify([PARENT_A], payload) == ([PARENT_A], [])


async def test_one_stalled_phone_does_not_block_the_other(hass, pushes):
    wait = asyncio.Event()
    started = asyncio.Event()

    async def stall(call):
        started.set()
        await wait.wait()

    hass.services.async_register("notify", PARENT_A, stall)
    entry = make_entry(place=PLACE)
    await setup(hass, entry)
    c = entry.runtime_data.coordinator
    c.monitor.test_alert(c._now())
    note = c.monitor.drain_notifications()[-1]
    task = asyncio.create_task(c.notifier.async_handle(note))
    try:
        await asyncio.wait_for(started.wait(), 2)
        for _ in range(10):
            if pushes[PARENT_B]:
                break
            await asyncio.sleep(0)
        assert pushes[PARENT_B] and not task.done()
    finally:
        wait.set()
        await task


@pytest.mark.parametrize("outcome", ["answer", "fail", "last_fail", "during_preview"])
async def test_privacy_invalidates_inflight_assessment(hass, outcome, pushes):
    providers = ["ai_task.a"] if outcome == "last_fail" else ["ai_task.a", "ai_task.b"]
    entry = make_entry(place=PLACE, options={
        CONF_AI_ENTITIES: providers, CONF_AI_CONSENT: True, CONF_NOTIFY_SERVICES: [PARENT_A],
    })
    await setup(hass, entry)
    c = entry.runtime_data.coordinator
    calls = []

    async def ask(call):
        calls.append(call.data["entity_id"])
        await c.async_set_setting("privacy", True)
        await c.async_set_setting("privacy", False)
        if outcome != "answer":
            raise TimeoutError
        return {"data": GOOD_ANSWER}

    hass.services.async_register("ai_task", "generate_data", ask, supports_response=SupportsResponse.ONLY)
    if outcome == "during_preview":
        async def change_privacy(*args, **kwargs):
            await c.async_set_setting("privacy", True)
            await c.async_set_setting("privacy", False)
            return SimpleNamespace(content=b"preview")

        with patch("custom_components.checkbaby.coordinator.camera.async_get_image", change_privacy):
            assert await c.async_assess("manual", manual=True) is None
        assert not calls
    else:
        assert await c.async_assess("manual", manual=True) is None
        assert calls == ["ai_task.a"]
    assert c.quick_check()["assessment"] is None
    assert c.monitor.assessment is None
    await c.async_set_setting("privacy", True)
    await c.notifier.async_send_text("do not send", topic="morning_report")
    assert not pushes[PARENT_A]
    c.monitor.test_alert(c._now())
    await c.notifier.async_handle(c.monitor.drain_notifications()[-1])
    payload = pushes[PARENT_A][-1].data["data"]
    assert "image" not in payload and "entity_id" not in payload


async def test_clock_corrections_and_config_limits(hass, pushes, freezer):
    entry = make_entry(place=PLACE)
    await setup(hass, entry)
    c = entry.runtime_data.coordinator
    before = c._now()
    with patch("custom_components.checkbaby.coordinator.dt_util.utcnow") as wall:
        wall.return_value.timestamp.return_value = before - 100
        assert before <= c._now() < before + 2
    for name, value in (("temp_max", float("inf")), ("humidity_min", 90.0), ("active_place", "missing"),
                        ("no_breathing_s", 120), ("escalate_s", False), ("temp_min", "warm")):
        with pytest.raises(HomeAssistantError):
            await c.async_set_setting(name, value)
    assert c.settings.humidity_min == 35
    assert c.active_place is not None
    assert c._sample_time("sensor.missing", before, 5) is None
    hass.states.async_set("sensor.clock_test", "32")
    stamp = hass.states.get("sensor.clock_test").last_reported
    with patch("custom_components.checkbaby.coordinator.dt_util.utcnow", return_value=stamp - timedelta(seconds=30)):
        assert c._sample_time("sensor.clock_test", before, 5) is None
    assert c._sample_time("sensor.clock_test", before, 5) is None
    freezer.tick(1)
    hass.states.async_set("sensor.clock_test", "33", force_update=True)
    assert c._sample_time("sensor.clock_test", c._now(), 5) is not None


async def test_existing_duplicate_place_names_are_distinguishable(hass, pushes):
    entry = make_entry(places=[("Crib", PLACE), ("Crib", PLACE)])
    await setup(hass, entry)
    from custom_components.checkbaby.select import SleepPlaceSelect
    selector = SleepPlaceSelect(entry.runtime_data.coordinator)
    assert len(set(selector.options)) == 2
    assert selector.current_option == selector.options[0]

