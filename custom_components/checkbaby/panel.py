"""The parents' view in the sidebar and as a card, and the live connection behind it."""

from __future__ import annotations

from datetime import datetime
from http import HTTPStatus
from pathlib import Path
from typing import Any

from aiohttp import web
from homeassistant.auth.models import User
from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.loader import async_get_integration

from .access import readable_entry
from .clips import ClipView
from .const import DOMAIN, PANEL_PATH, VIEW_KEEPALIVE
from .models import CheckBabyConfigEntry
from .nights import nights_csv, nights_report, nights_view
from .overview import stopped_overview, view_labels
from .schema_compat import vol
from .talk import RecordingView, TalkView
from .types import AutoArmMode

SIGNAL_VIEW = f"{DOMAIN}_view"
STATIC_PATH = f"/{DOMAIN}_static"
CARD_FILE = "checkbaby.js"
_CARD_URL = f"{DOMAIN}_card_url"

# The entities the view works with: role in the card, platform and key of the entity.
# Pressing and switching goes through them, so Home Assistant's own permissions apply.
_ENTITIES = {
    "state": ("sensor", "state"),
    "seen": ("button", "acknowledge"),
    "quiet": ("button", "snooze"),
    "function_test": ("button", "function_test"),
    "monitoring": ("switch", "monitoring"),
    "privacy": ("switch", "privacy_mode"),
    "auto_arm": ("select", "auto_arm"),
}
# Settings a family changes now and then; everything else is on the device page.
_SETTINGS = (
    ("select", "auto_arm"),
    ("time", "auto_arm_from"),
    ("time", "auto_arm_to"),
    ("select", "on_duty"),
    ("select", "sensitivity"),
    ("select", "active_place"),
)


async def async_show_panel(hass: HomeAssistant) -> None:
    """Offer the card on every dashboard and the view in the sidebar.

    Without the frontend (a headless Home Assistant) everything else still works.
    """
    if not {"http", "frontend"} <= hass.config.components:
        return
    from homeassistant.components import frontend  # noqa: PLC0415 - only with the frontend
    from homeassistant.components.http import StaticPathConfig  # noqa: PLC0415

    if _CARD_URL not in hass.data:
        integration = await async_get_integration(hass, DOMAIN)
        # Asked again after the wait: a second child may have set up meanwhile.
        if _CARD_URL not in hass.data:
            hass.data[_CARD_URL] = f"{STATIC_PATH}/{CARD_FILE}?v={integration.version}"
            folder = Path(__file__).parent / "frontend"
            # Browsers ask again whether the file changed; an update must not leave an old view behind.
            await hass.http.async_register_static_paths(
                [StaticPathConfig(STATIC_PATH, str(folder), cache_headers=False)]
            )
            frontend.add_extra_js_url(hass, hass.data[_CARD_URL])
    panel = {
        "name": "checkbaby-panel", "module_url": hass.data[_CARD_URL], "embed_iframe": False, "trust_external": False,
    }
    frontend.async_register_built_in_panel(
        hass,
        "custom",
        sidebar_title="CheckBaby",
        sidebar_icon="mdi:baby-face-outline",
        frontend_url_path=PANEL_PATH,
        config={"_panel_custom": panel},
        update=True,
    )


@callback
def async_hide_panel(hass: HomeAssistant) -> None:
    """The last child was removed: nothing is left to show."""
    if _CARD_URL in hass.data and not hass.config_entries.async_entries(DOMAIN):
        from homeassistant.components import frontend  # noqa: PLC0415 - only with the frontend

        frontend.async_remove_panel(hass, PANEL_PATH, warn_if_unknown=False)


@callback
def async_register_view(hass: HomeAssistant) -> None:
    """Register what the card uses: the live view, the last nights and talking to the child."""
    websocket_api.async_register_command(hass, _subscribe)
    websocket_api.async_register_command(hass, _nights)
    if "http" in hass.config.components:
        for view in (ClipView, NightsView, RecordingView, TalkView):
            hass.http.register_view(view)


@callback
def async_view_changed(hass: HomeAssistant) -> None:
    """Something a view may show has changed."""
    async_dispatcher_send(hass, SIGNAL_VIEW)


def _child(hass: HomeAssistant, entry: CheckBabyConfigEntry, language: str, user: User) -> dict[str, Any]:
    """One child as the card shows it to this user."""
    registry = er.async_get(hass)

    def find(platform: str, key: str) -> str | None:
        entity_id = registry.async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")
        known = registry.async_get(entity_id) if entity_id else None
        # A press on an entity that is switched off reports success and does nothing. The state is
        # never pressed; it decides who may see the child, and must do so even when it is off.
        if known is None or (known.disabled_by is not None and key != "state"):
            return None
        return known.entity_id

    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    device = next((one for one in devices if (DOMAIN, entry.entry_id) in one.identifiers), None)
    child: dict[str, Any] = {
        "entry_id": entry.entry_id,
        "name": entry.title,
        "device_id": device.id if device else None,
        "entities": {role: find(*target) for role, target in _ENTITIES.items()},
        "settings": [],
        "camera": None,
        "talk": None,
    }
    coordinator = entry.runtime_data.coordinator if entry.state is ConfigEntryState.LOADED else None
    if coordinator is None or coordinator.stalled:
        # Its entities do nothing now; a switch that only looks alive would mislead.
        child["entities"] = {"state": child["entities"]["state"]}
        return {**child, **stopped_overview(language, entry.title)}
    # Only what has an effect: times without a schedule or a choice of one place would just confuse.
    hidden = set[str]()
    if len(coordinator.places) < 2:
        hidden.add("active_place")
    if coordinator.settings.auto_arm is not AutoArmMode.SCHEDULE:
        hidden |= {"auto_arm_from", "auto_arm_to"}
    child["settings"] = [
        entity_id for platform, key in _SETTINGS if key not in hidden and (entity_id := find(platform, key))
    ]
    place = coordinator.active_place
    if place is not None:
        # Who may not use the speaker is not asked to record something first.
        if place.talk_entity and user.permissions.check_entity(place.talk_entity, POLICY_CONTROL):
            child["talk"] = place.talk_entity
        if not coordinator.settings.privacy:
            child["camera"] = place.camera_entity
    return {**child, **coordinator.overview(language)}


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/view", vol.Optional("language", default="en"): str}
)
@callback
def _subscribe(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Send the view of every child the user may see, now and on every change.

    It is sent at least every VIEW_KEEPALIVE, so that the card can tell a quiet
    night from a connection that no longer delivers anything.
    """
    language = str(msg["language"])
    labels = view_labels(language)
    last: list[dict[str, Any]] | None = None

    def children() -> list[dict[str, Any]]:
        user = connection.user
        views = [_child(hass, entry, language, user) for entry in hass.config_entries.async_entries(DOMAIN)]
        # A child that never ran has no state to ask about; then only who may read everything sees it.
        return [
            view for view in views
            if (
                user.permissions.check_entity(state, POLICY_READ)
                if (state := view["entities"]["state"])
                else user.permissions.access_all_entities(POLICY_READ)
            )
        ]

    @callback
    def send(*, always: bool = False) -> None:
        nonlocal last
        views = children()
        if always or views != last:
            last = views
            connection.send_event(msg["id"], {"labels": labels, "children": views})

    @callback
    def keep_alive(_: datetime) -> None:
        send(always=True)

    unsubscribe: list[CALLBACK_TYPE] = [
        async_dispatcher_connect(hass, SIGNAL_VIEW, send),
        async_track_time_interval(hass, keep_alive, VIEW_KEEPALIVE),
    ]

    @callback
    def stop() -> None:
        for unsub in unsubscribe:
            unsub()

    connection.subscriptions[msg["id"]] = stop
    connection.send_result(msg["id"])
    send(always=True)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/nights",
        vol.Required("entry_id"): str,
        vol.Optional("language", default="en"): str,
    }
)
@callback
def _nights(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """The last two weeks of one child."""
    entry = readable_entry(hass, connection.user, msg["entry_id"])
    if entry is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Unknown child")
        return
    connection.send_result(msg["id"], nights_view(msg["language"], entry.runtime_data.coordinator.nights()))


class NightsView(HomeAssistantView):
    """The nights as a page to print and as a table. The card asks for a signed address."""

    url = f"/api/{DOMAIN}/nights/{{entry_id}}/{{name}}"
    name = f"api:{DOMAIN}:nights"

    async def get(self, request: web.Request, entry_id: str, name: str) -> web.Response:
        """Return report.html or nights.csv in the language asked for."""
        entry = readable_entry(request.app[KEY_HASS], request[KEY_HASS_USER], entry_id)
        if entry is None or name not in ("report.html", "nights.csv"):
            return web.Response(status=HTTPStatus.NOT_FOUND)
        language = request.query.get("language", "en")
        data = entry.runtime_data
        nights = data.coordinator.nights()
        headers = {"Cache-Control": "no-store"}
        if name == "nights.csv":
            headers["Content-Disposition"] = 'attachment; filename="checkbaby-nights.csv"'
            return web.Response(text=nights_csv(language, nights), content_type="text/csv", charset="utf-8", headers=headers)
        # The page has no script and loads nothing; make sure of it.
        headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
        page = nights_report(language, data.child_name, data.birth_date, nights)
        return web.Response(text=page, content_type="text/html", charset="utf-8", headers=headers)
