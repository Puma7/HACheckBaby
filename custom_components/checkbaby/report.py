"""Night report and quick check summaries. Pure, no Home Assistant imports."""

from __future__ import annotations

from typing import Any

from .monitor import Snapshot
from .sleep_log import SleepLog
from .texts import alert_message, problem_names, state_name, text
from .types import AlertLevel, ChildState
from .vital_log import VitalLog


def night_report(log: SleepLog, since: float, now: float, vitals: VitalLog | None = None) -> dict[str, Any]:
    """Numbers for the time since `since` (usually the evening before)."""
    stretches = [
        min(session.end if session.end is not None else now, now) - max(session.start, since)
        for session in log.sessions
        if (session.end is None or session.end > since) and session.start < now
    ]
    return {
        "since": since,
        "until": now,
        "slept_seconds": round(log.slept_between(since, now)),
        "cried_seconds": round(log.cried_between(since, now)),
        "wakeups": log.wakeups_between(since, now),
        "coughs": log.coughs_between(since, now),
        "sleep_phases": len(stretches),
        "longest_stretch_seconds": round(max(stretches, default=0.0)),
        "vital_sources": (vitals or VitalLog()).summary(since, now),
    }


def night_report_text(language: str, child: str, report: dict[str, Any]) -> str:
    """The night report as one sentence."""
    slept = int(report["slept_seconds"])
    coughs = text(language, "report_coughs", coughs=report["coughs"]) if report.get("coughs") else ""
    if slept <= 0:
        return text(language, "report_none", child=child) + coughs
    parts = [
        text(
            language,
            "report",
            child=child,
            hours=slept // 3600,
            minutes=(slept % 3600) // 60,
            wakeups=report["wakeups"],
            cried=round(int(report["cried_seconds"]) / 60),
            longest=round(int(report["longest_stretch_seconds"]) / 60),
        )
    ]
    if coughs:
        parts.append(coughs)
    vitals: dict[str, Any] = report.get("vital_sources") or {}
    for name, numbers in vitals.get("sources", {}).items():
        parts.append(
            text(
                language,
                "report_vital",
                source=text(language, f"vital_{name}") if name in ("radar", "video") else name,
                percent=numbers["usable_percent"],
                dropouts=numbers["dropouts"],
                longest=round(int(numbers["longest_dropout_seconds"]) / 60),
            )
        )
    if vitals.get("sources") or vitals.get("breathing_hints"):
        parts.append(
            text(
                language,
                "report_hints",
                hints=vitals.get("breathing_hints", 0),
                shadow=vitals.get("breathing_hints_shadow", 0),
            )
        )
    return "".join(parts)


def morning_report_text(language: str, child: str, report: dict[str, Any], trend: dict[str, Any]) -> str:
    """The night report, next to the child's own earlier nights. Information only."""
    parts = [text(language, "morning_title"), night_report_text(language, child, report)]
    if trend["coughs_mean"] is not None and (trend["coughs"] or trend["coughs_mean"]):
        if not trend["coughs"]:
            parts.append(text(language, "report_coughs", coughs=0))
        parts.append(text(language, "morning_coughs", nights=trend["nights"], mean=trend["coughs_mean"]))
    high = False
    for key, name in (("breath_rate", "morning_breath"), ("heart_rate", "morning_heart")):
        value = trend[key]
        if value is None:
            continue
        mean = trend[f"{key}_mean"]
        label = text(language, name)
        if mean is None:
            parts.append(text(language, "morning_rate_new", name=label, value=value))
        else:
            parts.append(text(language, "morning_rate", name=label, value=value, mean=mean))
        high = high or trend[f"{key}_high"]
    if high:
        parts.append(text(language, "morning_high", child=child))
    return "".join(parts)


def quick_check_text(language: str, child: str, snapshot: Snapshot, now: float) -> str:
    """How is the child, in one or two sentences."""
    parts = [text(language, "quick", child=child, state=state_name(language, snapshot.state))]
    if snapshot.alert_kind is not None and snapshot.alert_level >= AlertLevel.WARNING:
        alert = alert_message(language, child, snapshot.alert_kind, snapshot.alert_level, snapshot.alert_detail)
        parts.append(text(language, "quick_alert", alert=alert.rstrip(".")))
    if snapshot.asleep_since is not None and snapshot.state in (ChildState.ASLEEP, ChildState.RESTLESS):
        parts.append(text(language, "quick_asleep", minutes=round((now - snapshot.asleep_since) / 60)))
    if snapshot.assessment is not None and snapshot.assessment.reason:
        parts.append(text(language, "quick_ai", reason=snapshot.assessment.reason))
    if snapshot.problems:
        parts.append(text(language, "quick_problems", problems=problem_names(language, snapshot.problems)))
    return "".join(parts)
