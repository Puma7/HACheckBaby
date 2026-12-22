"""Builds the payload of a push notification. Pure, no Home Assistant imports.

One payload carries the keys of both companion apps; each app ignores the keys
it does not know.
"""

from __future__ import annotations

from typing import Any

from .const import ACTION_ACK, ACTION_SNOOZE
from .texts import alert_message, alert_title, text
from .types import AlertKind, AlertLevel


def notification_tag(entry_id: str, kind: AlertKind) -> str:
    """The tag that lets a later message replace or clear this one."""
    return f"checkbaby_{entry_id}_{kind.value}"


def _loud() -> dict[str, Any]:
    """What makes a phone sound although it is muted."""
    return {
        # iOS critical alert: sounds through silent mode and Do Not Disturb.
        "push": {"sound": {"name": "default", "critical": 1, "volume": 1.0}},
        # Android: the alarm stream ignores the ringer volume.
        "channel": "alarm_stream",
        "importance": "high",
    }


def build_setup_test(language: str, child: str, flow_id: str) -> dict[str, Any]:
    """A test during the setup, as loud as a critical alert. Nothing exists yet that could take "Seen"."""
    return {
        "title": alert_title(language, child, AlertLevel.CRITICAL),
        "message": text(language, "setup_test"),
        "data": {"tag": f"checkbaby_{flow_id}_setup", "ttl": 0, "priority": "high", **_loud()},
    }


def build_push(
    *,
    language: str,
    child: str,
    entry_id: str,
    kind: AlertKind,
    level: AlertLevel,
    detail: dict[str, Any],
    camera_entity: str | None,
    dashboard_path: str,
    include_image: bool = True,
    action_id: str = "",
    clip: str | None = None,
) -> dict[str, Any]:
    """Return the service data for notify.mobile_app_*.

    With a clip it is the quiet second message of a warning: it takes the place
    of the first one without sounding again.
    """
    action_target = f"{entry_id}_{action_id}" if action_id else entry_id
    actions = [
        {"action": f"{ACTION_ACK}_{action_target}", "title": text(language, "action_ack")},
        {"action": "URI", "title": text(language, "action_live"), "uri": dashboard_path},
    ]
    if level is not AlertLevel.CRITICAL:
        # A critical alert cannot be held back. A button that does nothing would
        # let someone half asleep believe that they have reacted.
        actions.insert(1, {"action": f"{ACTION_SNOOZE}_{action_target}", "title": text(language, "action_snooze")})
    data: dict[str, Any] = {
        "tag": notification_tag(entry_id, kind),
        "group": f"checkbaby_{entry_id}",
        "url": dashboard_path,
        "clickAction": dashboard_path,
        "actions": actions,
        # Deliver now or not at all, and wake the phone.
        "ttl": 0,
        "priority": "high",
    }
    if camera_entity and include_image:
        data["entity_id"] = camera_entity
        data["image"] = f"/api/camera_proxy/{camera_entity}"
    if level is AlertLevel.CRITICAL:
        data |= _loud()
    else:
        data["push"] = {"interruption-level": "time-sensitive"}
        data["channel"] = "CheckBaby"
        data["importance"] = "high"
    if clip is not None:
        # Android would show only one of the two; iOS would open the live camera instead of the clip.
        data.pop("image", None)
        data.pop("entity_id", None)
        data["video"] = clip
        data["alert_once"] = True
        data["push"] = {"sound": "none", "interruption-level": "active"}
    return {
        "title": alert_title(language, child, level),
        "message": alert_message(language, child, kind, level, detail),
        "data": data,
    }


def build_critical_tts(
    *,
    language: str,
    child: str,
    kind: AlertKind,
    level: AlertLevel,
    detail: dict[str, Any],
) -> dict[str, Any]:
    """Return the Android Companion App TTS payload that speaks over max alarm stream."""
    return {
        "message": "TTS",
        "data": {
            "tts_text": alert_message(language, child, kind, level, detail),
            "media_stream": "alarm_stream_max",
            "ttl": 0,
            "priority": "high",
        },
    }


def build_clear(entry_id: str, kind: AlertKind) -> dict[str, Any]:
    """Return the service data that removes the notification from the phone."""
    return {"message": "clear_notification", "data": {"tag": notification_tag(entry_id, kind)}}
