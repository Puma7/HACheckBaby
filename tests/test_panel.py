"""The live connection behind the parents' view, and the page in the sidebar."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, MockUser
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator, WebSocketGenerator

from custom_components.checkbaby.const import (
    CONF_CAMERA_ENTITY,
    CONF_CHILD_NAME,
    CONF_BIRTH_DATE,
    CONF_CRY_ENTITY,
    CONF_DASHBOARD_PATH,
    CONF_NOTIFY_SERVICES,
    DOMAIN,
)
from custom_components.checkbaby.types import AutoArmMode

from .conftest import PARENT_A, advance, entity_id, make_entry, setup, turn_on

PLACE = {CONF_CRY_ENTITY: "binary_sensor.cry", CONF_CAMERA_ENTITY: "camera.nursery"}


async def _view(client: Any, **extra: Any) -> dict[str, Any]:
    """Subscribe; the first message arrives without anything having changed."""
    await client.send_json_auto_id({"type": "checkbaby/view", **extra})
    assert (await client.receive_json())["success"]
    return (await client.receive_json())["event"]


async def _start(hass: HomeAssistant) -> MockConfigEntry:
    hass.states.async_set("binary_sensor.cry", "off")
    entry = make_entry(place=PLACE)
    await setup(hass, entry)
    return entry


async def test_the_view_follows_the_child(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator, pushes: Any, freezer: FrozenDateTimeFactory
) -> None:
    entry = await _start(hass)
    client = await hass_ws_client(hass)
    event = await _view(client, language="de")
    assert event["labels"]["seen"] == "Gesehen"
    [child] = event["children"]
    assert (child["name"], child["headline"], child["camera"]) == (
        "Testkind", "Die Überwachung ist aus", "camera.nursery",
    )
    # The card presses and switches Home Assistant's own entities.
    assert child["entities"]["seen"] == entity_id(hass, entry, "button", "acknowledge")
    assert child["entities"]["monitoring"] == entity_id(hass, entry, "switch", "monitoring")
    assert child["device_id"]
    # Times without a schedule and a choice of one place would only confuse.
    assert child["settings"] == [
        entity_id(hass, entry, "select", key) for key in ("auto_arm", "on_duty", "sensitivity")
    ]

    await turn_on(hass, entry, "monitoring")
    [child] = (await client.receive_json())["event"]["children"]
    assert child["monitoring"] is True

    await turn_on(hass, entry, "privacy_mode")
    [child] = (await client.receive_json())["event"]["children"]
    assert (child["headline"], child["camera"]) == ("Der Privatmodus ist an", None)


async def test_it_reports_regularly_even_if_nothing_changes(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator, pushes: Any, freezer: FrozenDateTimeFactory
) -> None:
    await _start(hass)
    client = await hass_ws_client(hass)
    first = await _view(client)
    assert first["children"][0]["headline"] == "Monitoring is off"
    await advance(hass, freezer, 24, step=12)
    assert (await client.receive_json())["event"]["children"][0]["headline"] == "Monitoring is off"
    # Nothing is sent to a card that is gone.
    await client.send_json_auto_id({"type": "unsubscribe_events", "subscription": 1})
    assert (await client.receive_json())["success"]
    await advance(hass, freezer, 24, step=12)
    await client.send_json_auto_id({"type": "ping"})
    assert (await client.receive_json())["type"] == "pong"


async def test_a_schedule_and_a_second_place_bring_their_settings(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator, pushes: Any
) -> None:
    hass.states.async_set("binary_sensor.cry", "off")
    entry = make_entry(places=[("Crib", PLACE), ("Pram", {CONF_CRY_ENTITY: "binary_sensor.cry"})])
    await setup(hass, entry)
    await entry.runtime_data.coordinator.async_set_setting("auto_arm", AutoArmMode.SCHEDULE)
    [child] = (await _view(await hass_ws_client(hass)))["children"]
    assert child["settings"] == [
        entity_id(hass, entry, *target)
        for target in (
            ("select", "auto_arm"), ("time", "auto_arm_from"), ("time", "auto_arm_to"),
            ("select", "on_duty"), ("select", "sensitivity"), ("select", "active_place"),
        )
    ]


async def test_a_child_that_is_not_monitored_stays_visible(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator, pushes: Any
) -> None:
    entry = await _start(hass)
    client = await hass_ws_client(hass)
    await _view(client)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    [child] = (await client.receive_json())["event"]["children"]
    assert child["headline"] == "CheckBaby is not running for Testkind"
    assert list(child["entities"]) == ["state"]
    assert child["camera"] is None


async def test_a_standing_clock_is_not_a_quiet_night(
    hass: HomeAssistant, pushes: Any, freezer: FrozenDateTimeFactory
) -> None:
    entry = await _start(hass)
    coordinator = entry.runtime_data.coordinator
    await turn_on(hass, entry, "monitoring")
    assert coordinator.overview("en")["headline"] != "CheckBaby is not running for Testkind"
    freezer.tick(200)  # nobody evaluates anything meanwhile
    assert coordinator.overview("en")["headline"] == "CheckBaby is not running for Testkind"


async def test_only_children_the_user_may_see(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator, hass_admin_user: MockUser, pushes: Any
) -> None:
    await _start(hass)
    hass_admin_user.groups = []
    hass_admin_user.mock_policy({"entities": {"domains": {"light": True}}})
    assert (await _view(await hass_ws_client(hass)))["children"] == []


@pytest.fixture
def frontend(hass: HomeAssistant) -> Generator[dict[str, Any]]:
    """The two calls into the frontend; its package is not part of the test environment."""
    hass.config.components.add("frontend")
    base = "homeassistant.components.frontend."
    with (
        patch(base + "add_extra_js_url") as script,
        patch(base + "async_register_built_in_panel") as panel,
        patch(base + "async_remove_panel") as removed,
    ):
        yield {"script": script, "panel": panel, "removed": removed}


async def test_page_and_card_come_with_the_integration(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, frontend: dict[str, Any], pushes: Any
) -> None:
    assert await async_setup_component(hass, "http", {})
    first = await _start(hass)
    second = MockConfigEntry(
        domain=DOMAIN, title="Geschwister", data={CONF_CHILD_NAME: "Geschwister", CONF_BIRTH_DATE: "2026-01-01"}
    )
    await setup(hass, second)
    frontend["script"].assert_called_once()
    url = frontend["script"].call_args.args[1]
    panel = frontend["panel"].call_args
    assert panel.kwargs["frontend_url_path"] == "checkbaby"
    assert panel.kwargs["config"]["_panel_custom"]["module_url"] == url
    response = await (await hass_client()).get(url)
    assert response.status == 200
    assert 'customElements.define("checkbaby-panel"' in await response.text()

    await hass.config_entries.async_remove(first.entry_id)
    frontend["removed"].assert_not_called()
    await hass.config_entries.async_remove(second.entry_id)
    frontend["removed"].assert_called_once()


async def test_two_children_at_once_register_the_card_once(
    hass: HomeAssistant, frontend: dict[str, Any], pushes: Any
) -> None:
    import asyncio  # noqa: PLC0415

    from custom_components.checkbaby.panel import async_show_panel  # noqa: PLC0415

    assert await async_setup_component(hass, "http", {})
    await asyncio.gather(async_show_panel(hass), async_show_panel(hass))
    frontend["script"].assert_called_once()


@pytest.mark.parametrize(
    ("chosen", "opened"),
    [(None, "/checkbaby"), ("/lovelace", "/checkbaby"), ("/dashboard-baby/0", "/dashboard-baby/0")],
)
async def test_a_notification_opens_the_view(
    hass: HomeAssistant, pushes: Any, chosen: str | None, opened: str
) -> None:
    """`/lovelace` was filled in by earlier versions without anybody choosing it."""
    hass.states.async_set("binary_sensor.cry", "off")
    options = {CONF_NOTIFY_SERVICES: [PARENT_A], **({CONF_DASHBOARD_PATH: chosen} if chosen else {})}
    entry = make_entry(place=PLACE, options=options)
    await setup(hass, entry)
    entry.runtime_data.coordinator.test_alert()
    await hass.async_block_till_done()
    assert pushes[PARENT_A][-1].data["data"]["url"] == opened
