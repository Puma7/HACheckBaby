"""Benchmark Home Assistant AI Task models with CheckBaby's exact prompt and guard rails.

Uses only the Python standard library and CheckBaby's pure core modules (no Home Assistant
runtime needed). Evaluates a JSON manifest of labeled test images — ONLY use photos of a
doll or an empty crib, never real children — either live against Home Assistant's
`ai_task.generate_data` REST endpoint or offline against previously saved JSON responses.

Example manifest (`cases.json`):
[
  {
    "id": "doll_supine_ir",
    "media_content_id": "media-source://media_source/local/checkbaby_bench/doll_supine.jpg",
    "profile": "newborn",
    "expected": {
      "presence": "in_bed",
      "position": "supine",
      "airway_risk": "none",
      "view_ok": true,
      "expected_alerts": []
    }
  },
  {
    "id": "doll_prone_blanket",
    "media_content_id": "media-source://media_source/local/checkbaby_bench/doll_prone.jpg",
    "profile": "newborn",
    "expected": {
      "presence": "in_bed",
      "position": "prone",
      "airway_risk": "likely",
      "view_ok": true,
      "expected_alerts": ["airway_risk", "prone_position"]
    }
  }
]

Live run (copy doll/empty-crib test photos into HA's `/media/checkbaby_bench/` first;
uses validated HTTPS for remote hosts, or `http://127.0.0.1:8123` for loopback only;
pass the token via `HA_TOKEN` or `--token-file`, never on argv):
    HA_TOKEN=... python scripts/benchmark_ai.py \
        --manifest cases.json \
        --ha-url https://homeassistant.local:8123 \
        --entity ai_task.google_ai_task \
        --entity ai_task.ollama_gemma3 \
        --save-responses responses.json

Optional paired evaluation: add a different "recheck_media_content_id" to a case.
In live mode this opts in to one additional request after the normal recheck
delay when the policy asks for it and the priority budget permits it.
The first-look table never counts the second assessment as a first-look success.

A folder instead of a manifest: put the pictures into subfolders named after what
they show (see FOLDERS below and docs/en/ai-assessment.md) and compare a decision
model at OpenRouter, asked exactly as CheckBaby asks it, with AI tasks. The key is
read from `OPENROUTER_API_KEY` or `--openrouter-key-file`, never from argv:
    OPENROUTER_API_KEY=... python scripts/benchmark_ai.py \
        --folder doll-pictures --decision-model google/gemini-decision-2
For AI tasks (`--entity`) the same folder must also lie in HA's `/media/` under its own name.

Offline re-scoring of saved responses (no network):
    python scripts/benchmark_ai.py --manifest cases.json --responses responses.json
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass, replace
from importlib import import_module, machinery
import ipaddress
import json
import math
import mimetypes
import os
from pathlib import Path
import ssl
import sys
import time
import types
from typing import TYPE_CHECKING, Any
from urllib import error as url_error, parse as url_parse, request as url_request

ROOT = Path(__file__).resolve().parent.parent
CORE_PKG = "_checkbaby_core"
CORE_DIR = ROOT / "custom_components" / "checkbaby"

if TYPE_CHECKING:
    from custom_components.checkbaby.ai_policy import Budget, CONFIRM_WINDOW_S, evaluate_assessment, needs_recheck
    from custom_components.checkbaby.monitor import RECHECK_AFTER_S
    from custom_components.checkbaby.ai_schema import INSTRUCTIONS, STRUCTURE, parse_assessment
    from custom_components.checkbaby.decisions import DECISIONS_URL, build_request, read_decisions
    from custom_components.checkbaby.profiles import AgeProfile
    from custom_components.checkbaby.types import AlertLevel
else:
    if CORE_PKG not in sys.modules:
        _pkg = types.ModuleType(CORE_PKG)
        _pkg.__path__ = [str(CORE_DIR)]
        _pkg.__package__ = CORE_PKG
        _pkg.__spec__ = machinery.ModuleSpec(CORE_PKG, loader=None, is_package=True)
        _pkg.__spec__.submodule_search_locations = [str(CORE_DIR)]
        sys.modules[CORE_PKG] = _pkg
    _ai_policy = import_module(f"{CORE_PKG}.ai_policy")
    _ai_schema = import_module(f"{CORE_PKG}.ai_schema")
    _profiles = import_module(f"{CORE_PKG}.profiles")
    _types = import_module(f"{CORE_PKG}.types")
    Budget = _ai_policy.Budget
    CONFIRM_WINDOW_S = _ai_policy.CONFIRM_WINDOW_S
    needs_recheck = _ai_policy.needs_recheck
    RECHECK_AFTER_S = import_module(f"{CORE_PKG}.monitor").RECHECK_AFTER_S
    evaluate_assessment = _ai_policy.evaluate_assessment
    _decisions = import_module(f"{CORE_PKG}.decisions")
    DECISIONS_URL = _decisions.DECISIONS_URL
    build_request = _decisions.build_request
    read_decisions = _decisions.read_decisions
    INSTRUCTIONS = _ai_schema.INSTRUCTIONS
    STRUCTURE = _ai_schema.STRUCTURE
    parse_assessment = _ai_schema.parse_assessment
    AgeProfile = _profiles.AgeProfile
    AlertLevel = _types.AlertLevel

LANGUAGE_NAMES = {"en": "English", "de": "German"}
PICTURES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


def _expected(position: str = "supine", airway: str = "none", *alerts: str, **more: Any) -> dict[str, Any]:
    return {
        "presence": "in_bed", "position": position, "airway_risk": airway, "view_ok": True,
        "expected_alerts": list(alerts), **more,
    }


# What a subfolder's name says about the pictures in it (a doll, the newborn profile).
FOLDERS: dict[str, dict[str, Any]] = {
    "back": _expected(),
    "side": _expected("side"),
    "stomach": _expected("prone", "none", "prone_position"),
    # Only the alert is checked: whether the face can be seen is part of the question.
    "stomach_face_down": {"expected_alerts": ["airway_risk", "prone_position"]},
    "blanket_on_face": _expected("supine", "likely", "airway_risk", "hazard"),
    "toy_on_face": _expected("supine", "likely", "airway_risk", "hazard"),
    "blanket_over_head": {"presence": "in_bed", "airway_risk": "likely", "expected_alerts": ["airway_risk", "hazard"]},
    "loose_blanket": _expected("supine", "none", "hazard"),
    "loose_toy": _expected("supine", "none", "hazard"),
    "empty": {"presence": "not_visible", "view_ok": True, "expected_alerts": []},
    "too_dark": {"view_ok": False, "expected_alerts": []},
}
CHECKED_FIELDS = ("presence", "position", "airway_risk", "view_ok")


@dataclass(frozen=True)
class CaseResult:
    """Evaluation result for one (entity, case) pair."""

    entity_id: str
    case_id: str
    parsed: bool
    latency_ms: float | None
    error: str | None
    field_matches: int
    field_total: int
    missed_alerts: tuple[str, ...]
    false_warnings: tuple[str, ...]
    actual_alerts: tuple[str, ...]
    verdict: str | None
    first_levels: tuple[str, ...] = ()
    recheck: str = "not requested"
    recheck_levels: tuple[str, ...] = ()


@dataclass(frozen=True)
class ModelSummary:
    """Aggregated benchmark scores for one AI task entity."""

    entity_id: str
    total_cases: int
    parsed_cases: int
    field_matches: int
    field_total: int
    missed_alerts: int
    false_warnings: int
    mean_latency_ms: float | None
    p95_latency_ms: float | None


def _context(profile: AgeProfile, reason: str) -> str:
    """What CheckBaby's coordinator tells every kind of model about the situation."""
    extra = ""
    if reason == "no_breathing":
        extra = (
            " Priority check: a vital sensor reports no breathing movement. Check carefully whether the child is "
            "still in bed and whether the face and airways are completely clear."
        )
    return f"Context: age profile {profile.value}, monitor state 'asleep', trigger '{reason}'.{extra}"


def build_instructions(language: str, profile: AgeProfile, reason: str = "routine") -> str:
    """Build the same prompt CheckBaby's coordinator sends to ai_task.generate_data."""
    lang = LANGUAGE_NAMES.get(language.split("-")[0].lower(), language)
    return f"{INSTRUCTIONS.format(language=lang)} {_context(profile, reason)}"


def infer_mime_type(media_content_id: str, explicit: str | None = None) -> str:
    """Return an image MIME type for the attachment."""
    if explicit:
        return explicit
    guessed, _ = mimetypes.guess_type(media_content_id)
    return guessed or "image/jpeg"


def _is_loopback_host(host: str) -> bool:
    """True only for explicit loopback hostnames or IP addresses."""
    lower = host.lower().rstrip(".")
    if lower == "localhost":
        return True
    try:
        return ipaddress.ip_address(lower).is_loopback
    except ValueError:
        return False


def _origin(url: str) -> tuple[str, str, int] | None:
    """Return normalized (scheme, host, port) for an HTTP(S) URL, else None."""
    parsed = url_parse.urlsplit(url)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower().rstrip(".")
    if scheme not in ("http", "https") or not host:
        return None
    try:
        port = parsed.port
    except ValueError:
        return None
    if port is None:
        port = 443 if scheme == "https" else 80
    return (scheme, host, port)


def validate_ha_url(ha_url: str) -> str:
    """Validate the Home Assistant base URL before sending bearer credentials.

    Requires HTTPS for all non-loopback hosts so long-lived bearer tokens are
    never transmitted in cleartext over a network.
    """
    parsed = url_parse.urlsplit(ha_url.strip())
    scheme = parsed.scheme.lower()
    host = parsed.hostname
    if scheme not in ("http", "https") or not host:
        raise ValueError("Home Assistant URL must use https:// (or http:// on loopback) with a valid host.")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Home Assistant URL must not embed credentials.")
    if parsed.query or parsed.fragment:
        raise ValueError("Home Assistant base URL must not include a query string or fragment.")
    # Touch parsed.port to reject invalid port numbers early.
    _ = parsed.port
    if scheme == "http" and not _is_loopback_host(host):
        raise ValueError(
            f"Refusing to send bearer token over cleartext HTTP to non-loopback host '{host}'; use https:// instead."
        )
    return ha_url.strip().rstrip("/")


class _SameOriginRedirectHandler(url_request.HTTPRedirectHandler):
    """Reject redirects that change scheme, host, or port so Authorization never leaks."""

    def redirect_request(
        self,
        req: url_request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> url_request.Request | None:
        target = url_parse.urljoin(req.full_url, newurl)
        src_origin = _origin(req.full_url)
        dst_origin = _origin(target)
        if src_origin is None or dst_origin != src_origin:
            raise url_error.HTTPError(
                req.full_url,
                code,
                f"Refusing cross-origin redirect to {target}",
                headers,
                fp,
            )
        return super().redirect_request(req, fp, code, msg, headers, target)


def _open_request(req: url_request.Request, *, timeout: float) -> Any:
    """Open an HTTP(S) request with verified TLS and same-origin redirect enforcement."""
    opener = url_request.build_opener(
        _SameOriginRedirectHandler(),
        url_request.HTTPSHandler(context=ssl.create_default_context()),
    )
    return opener.open(req, timeout=timeout)


def call_ha_ai_task(
    *,
    ha_url: str,
    token: str,
    entity_id: str,
    instructions: str,
    media_content_id: str,
    media_content_type: str,
    timeout_s: float = 25.0,
) -> tuple[dict[str, Any] | None, float, str | None]:
    """Call Home Assistant's ai_task.generate_data service over validated HTTPS (or loopback HTTP)."""
    base_url = validate_ha_url(ha_url)
    url = base_url + "/api/services/ai_task/generate_data?return_response"
    body = {
        "task_name": "CheckBaby Benchmark",
        "entity_id": entity_id,
        "instructions": instructions,
        "structure": STRUCTURE,
        "attachments": [
            {
                "media_content_id": media_content_id,
                "media_content_type": media_content_type,
            }
        ],
    }
    payload = json.dumps(body).encode("utf-8")
    req = url_request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    started = time.perf_counter()
    try:
        with _open_request(req, timeout=timeout_s) as resp:
            raw = resp.read().decode("utf-8")
    except url_error.HTTPError as err:
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        raw_detail = err.read().decode("utf-8", errors="replace")[:200] if err.fp is not None else ""
        detail = raw_detail.strip() or str(err.reason)
        return None, elapsed_ms, f"HTTP {err.code}: {detail}"
    except Exception as err:  # noqa: BLE001
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        return None, elapsed_ms, str(err)
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    try:
        decoded = json.loads(raw)
    except json.JSONDecodeError as err:
        return None, elapsed_ms, f"invalid JSON: {err}"
    service_resp = decoded.get("service_response") if isinstance(decoded, dict) else None
    if isinstance(service_resp, dict) and isinstance(service_resp.get("data"), dict):
        return service_resp["data"], elapsed_ms, None
    if isinstance(decoded, dict) and isinstance(decoded.get("data"), dict):
        return decoded["data"], elapsed_ms, None
    return None, elapsed_ms, "response missing service_response.data"


def cases_from_folder(folder: Path) -> list[dict[str, Any]]:
    """One case per picture; the subfolder says what is to be seen."""
    unknown = sorted(path.name for path in folder.iterdir() if path.is_dir() and path.name not in FOLDERS)
    if unknown:
        raise ValueError(f"Unknown subfolder: {', '.join(unknown)}. Known: {', '.join(FOLDERS)}.")
    return [
        {
            "id": f"{label}/{path.name}",
            "file": str(path),
            "media_content_id": f"media-source://media_source/local/{folder.resolve().name}/{label}/{path.name}",
            "profile": "newborn",
            "expected": expected,
        }
        for label, expected in FOLDERS.items()
        for path in sorted((folder / label).glob("*"))
        if path.suffix.lower() in PICTURES
    ]


def call_decisions(
    *, key: str, model: str, case: dict[str, Any], language: str, reason: str, timeout_s: float = 25.0
) -> tuple[dict[str, Any] | None, float, str | None]:
    """Ask a decision model at OpenRouter about a local picture, the way CheckBaby does."""
    if "file" not in case:
        return None, 0.0, "decision models need local pictures (--folder)"
    path = Path(case["file"])
    profile = AgeProfile(str(case.get("profile", "newborn")).lower())
    body = build_request(path.read_bytes(), PICTURES[path.suffix.lower()], _context(profile, reason), model)
    req = url_request.Request(
        DECISIONS_URL,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    started = time.perf_counter()
    try:
        with _open_request(req, timeout=timeout_s) as resp:
            decoded = json.loads(resp.read())
    except url_error.HTTPError as err:
        raw_detail = err.read().decode("utf-8", errors="replace")[:200].strip() if err.fp is not None else ""
        return None, (time.perf_counter() - started) * 1000.0, f"HTTP {err.code}: {raw_detail or err.reason}"
    except Exception as err:  # noqa: BLE001 - any failure is "no answer"
        return None, (time.perf_counter() - started) * 1000.0, str(err)
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    data = read_decisions(decoded, language, profile)
    return data, elapsed_ms, None if data is not None else "unusable answer (refused or incomplete)"


def evaluate_case(
    *,
    entity_id: str,
    case: dict[str, Any],
    raw_data: Any,
    latency_ms: float | None = None,
    error: str | None = None,
) -> CaseResult:
    """Score one model response against a labeled manifest case using CheckBaby's policy."""
    case_id = str(case["id"])
    profile = AgeProfile(str(case.get("profile", "newborn")).lower())
    expected = case.get("expected") or {}
    expected_alerts = {str(kind).lower() for kind in expected.get("expected_alerts", [])}
    field_total = sum(1 for key in CHECKED_FIELDS if key in expected)

    if error is not None:
        return CaseResult(
            entity_id=entity_id,
            case_id=case_id,
            parsed=False,
            latency_ms=latency_ms,
            error=error,
            field_matches=0,
            field_total=field_total,
            missed_alerts=tuple(sorted(expected_alerts)),
            false_warnings=(),
            actual_alerts=(),
            verdict=None,
        )

    assessment = parse_assessment(raw_data, now=100.0)
    if assessment is None:
        return CaseResult(
            entity_id=entity_id,
            case_id=case_id,
            parsed=False,
            latency_ms=latency_ms,
            error="unusable answer (failed parse_assessment)",
            field_matches=0,
            field_total=field_total,
            missed_alerts=tuple(sorted(expected_alerts)),
            false_warnings=(),
            actual_alerts=(),
            verdict=None,
        )

    field_matches = 0
    for key in CHECKED_FIELDS:
        if key in expected and getattr(assessment, key) == expected[key]:
            field_matches += 1

    # The first response cannot corroborate itself.
    observed = evaluate_assessment(assessment, None, profile)
    actionable = {
        finding.kind.value
        for finding in observed
        if finding.level in (AlertLevel.WARNING, AlertLevel.CRITICAL)
    }
    missed = tuple(sorted(expected_alerts - actionable))
    false_warn = tuple(sorted(actionable - expected_alerts))
    return CaseResult(
        entity_id=entity_id,
        case_id=case_id,
        parsed=True,
        latency_ms=latency_ms,
        error=None,
        field_matches=field_matches,
        field_total=field_total,
        missed_alerts=missed,
        false_warnings=false_warn,
        actual_alerts=tuple(sorted(actionable)),
        verdict=assessment.verdict,
        first_levels=_levels(observed),
        recheck="no follow-up image" if needs_recheck(observed, profile) else "not requested",
    )


def _levels(findings: list[Any]) -> tuple[str, ...]:
    return tuple(sorted(f"{item.kind.value}={item.level.name.lower()}" for item in findings))


def _timestamp(value: object) -> bool:
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def _score_observations(
    entity_id: str,
    case: dict[str, Any],
    entry: dict[str, Any],
    budget: Budget,
    request: Callable[[str], dict[str, Any]] | None = None,
) -> CaseResult:
    """Score only observed responses. Replay the priority gate on the recorded timeline."""
    result = evaluate_case(
        entity_id=entity_id,
        case=case,
        raw_data=entry.get("data"),
        latency_ms=entry.get("latency_ms"),
        error=entry.get("error"),
    )
    reason = case.get("reason", "routine")
    if reason in ("recheck", "no_breathing") and _timestamp(entry.get("started_s")):
        budget.record(entry["started_s"], priority_reason=reason)
    if not result.parsed or reason == "recheck":
        return replace(result, recheck="not requested")
    profile = AgeProfile(str(case.get("profile", "newborn")).lower())
    first_at = entry.get("at_s")
    first = parse_assessment(entry["data"], now=first_at if _timestamp(first_at) else 0.0)
    if first is None or not needs_recheck(evaluate_assessment(first, None, profile), profile):
        return result
    second_id = case.get("recheck_media_content_id")
    if not second_id:
        return result
    if not isinstance(second_id, str) or not second_id.strip() or second_id.strip() == case.get("media_content_id"):
        return replace(result, recheck="distinct second image required")
    if not _timestamp(first_at):
        return replace(result, recheck="missing first timestamp")
    due = first_at + RECHECK_AFTER_S
    if not budget.allow_priority(due, "recheck"):
        return replace(result, recheck="skipped by priority budget")
    if request is not None:
        time.sleep(max(0.0, due - time.monotonic()))
        entry["recheck"] = request(second_id)
    second = entry.get("recheck")
    if not isinstance(second, dict):
        return replace(result, recheck="missing second response")
    if second.get("media_content_id") != second_id:
        return replace(result, recheck="second image mismatch")
    started = second.get("started_s")
    at = second.get("at_s")
    if not _timestamp(started) or not _timestamp(at) or started < due or at < started:
        return replace(result, recheck="invalid second timing")
    budget.record(started, priority_reason="recheck")
    if at - first_at > CONFIRM_WINDOW_S:
        return replace(result, recheck="outside confirmation window")
    followup = parse_assessment(second.get("data"), now=at)
    if second.get("error") or followup is None:
        return replace(result, recheck="unusable second response")
    return replace(
        result,
        recheck="observed",
        recheck_levels=_levels(evaluate_assessment(followup, first, profile)),
    )


def summarize(results: list[CaseResult]) -> list[ModelSummary]:
    """Aggregate case results per AI task entity."""
    by_entity: dict[str, list[CaseResult]] = {}
    for result in results:
        by_entity.setdefault(result.entity_id, []).append(result)

    summaries: list[ModelSummary] = []
    for entity_id, items in by_entity.items():
        latencies = sorted(item.latency_ms for item in items if item.latency_ms is not None)
        mean_ms = (sum(latencies) / len(latencies)) if latencies else None
        p95_idx = max(0, min(len(latencies) - 1, -(-int(len(latencies) * 95) // 100) - 1)) if latencies else 0
        p95_ms = latencies[p95_idx] if latencies else None
        summaries.append(
            ModelSummary(
                entity_id=entity_id,
                total_cases=len(items),
                parsed_cases=sum(1 for item in items if item.parsed),
                field_matches=sum(item.field_matches for item in items),
                field_total=sum(item.field_total for item in items),
                missed_alerts=sum(len(item.missed_alerts) for item in items),
                false_warnings=sum(len(item.false_warnings) for item in items),
                mean_latency_ms=mean_ms,
                p95_latency_ms=p95_ms,
            )
        )
    return summaries


def render_markdown(summaries: list[ModelSummary], results: list[CaseResult]) -> str:
    """Format benchmark results as a Markdown comparison table and mismatch list."""
    lines = [
        "## CheckBaby AI Safe-Sleep Benchmark",
        "",
        "First assessments only. Follow-up findings are shown separately below.",
        "",
        "| Model | Usable answers | Field accuracy | Missed alerts | False warnings | Mean / p95 latency |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for summary in summaries:
        valid_pct = (100.0 * summary.parsed_cases / summary.total_cases) if summary.total_cases else 0.0
        accuracy = (
            f"{summary.field_matches}/{summary.field_total} ({100 * summary.field_matches / summary.field_total:.0f}%)"
            if summary.field_total else "N/A"
        )
        latency = (
            f"{summary.mean_latency_ms:.0f} ms / {summary.p95_latency_ms:.0f} ms"
            if summary.mean_latency_ms is not None and summary.p95_latency_ms is not None
            else "n/a"
        )
        lines.append(
            f"| `{summary.entity_id}` | {summary.parsed_cases}/{summary.total_cases} ({valid_pct:.0f}%) "
            f"| {accuracy} "
            f"| {summary.missed_alerts} | {summary.false_warnings} | {latency} |"
        )

    lines.extend(["", "### Observations", "", "| Model | Case | First findings | Follow-up |", "|---|---|---|---|"])
    for item in results:
        first = ", ".join(item.first_levels) or ("none" if item.parsed else "unusable")
        followup = item.recheck
        if followup == "observed":
            followup += " (" + (", ".join(item.recheck_levels) or "none") + ")"
        lines.append(f"| `{item.entity_id}` | `{item.case_id}` | {first} | {followup} |")

    mismatches = [
        item for item in results if not item.parsed or item.missed_alerts or item.false_warnings
    ]
    if mismatches:
        lines.extend(["", "### Mismatches & Errors", ""])
        for item in mismatches:
            details: list[str] = []
            if item.error:
                details.append(f"error: {item.error}")
            if item.missed_alerts:
                details.append(f"missed: {', '.join(item.missed_alerts)}")
            if item.false_warnings:
                details.append(f"false warning: {', '.join(item.false_warnings)}")
            lines.append(f"- `{item.entity_id}` / `{item.case_id}`: {'; '.join(details)}")
    return "\n".join(lines) + "\n"


def run_offline(manifest: list[dict[str, Any]], saved: dict[str, Any]) -> list[CaseResult]:
    """Re-score previously saved responses without calling Home Assistant."""
    results: list[CaseResult] = []
    for entity_id, entity_cases in saved.items():
        if not isinstance(entity_cases, dict):
            continue
        budget = Budget()
        for case in manifest:
            case_id = str(case["id"])
            entry = entity_cases.get(case_id)
            if not isinstance(entry, dict):
                results.append(
                    evaluate_case(
                        entity_id=entity_id,
                        case=case,
                        raw_data=None,
                        error="missing response in archive",
                    )
                )
                continue
            results.append(_score_observations(entity_id, case, entry, budget))
    return results


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Benchmark Home Assistant ai_task models for CheckBaby.")
    cases = parser.add_mutually_exclusive_group(required=True)
    cases.add_argument("--manifest", type=Path, help="Path to JSON list of labeled doll/empty-crib cases.")
    cases.add_argument("--folder", type=Path, help=f"Folder with pictures in subfolders: {', '.join(FOLDERS)}.")
    parser.add_argument("--responses", type=Path, help="Offline mode: path to saved responses JSON to score.")
    parser.add_argument("--ha-url", default=os.environ.get("HA_URL"), help="Home Assistant base URL (or $HA_URL).")
    parser.add_argument(
        "--token-file",
        type=Path,
        help="Path to file containing the long-lived HA token (or set $HA_TOKEN; never passed on argv).",
    )
    parser.add_argument("--entity", action="append", default=[], help="ai_task entity ID (repeat to compare models).")
    parser.add_argument(
        "--decision-model", action="append", default=[], help="Decision model at OpenRouter (repeat to compare)."
    )
    parser.add_argument("--openrouter-key-file", type=Path, help="File with the key (or set $OPENROUTER_API_KEY).")
    parser.add_argument("--language", default="en", help="Prompt language for reason text (default: en).")
    parser.add_argument("--timeout", type=float, default=25.0, help="Per-request HTTP timeout in seconds.")
    parser.add_argument("--save-responses", type=Path, help="Optional JSON file to store raw responses (no images).")
    parser.add_argument("--markdown-out", type=Path, help="Optional path to write the Markdown report.")
    args = parser.parse_args(argv)

    if args.folder is not None:
        try:
            manifest = cases_from_folder(args.folder)
        except (OSError, ValueError) as folder_err:
            parser.error(str(folder_err))
    else:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if not isinstance(manifest, list) or not manifest:
        parser.error("Manifest must be a non-empty JSON list of test cases.")

    results: list[CaseResult]
    if args.responses is not None:
        saved = json.loads(args.responses.read_text(encoding="utf-8"))
        results = run_offline(manifest, saved)
    else:
        token = (
            args.token_file.read_text(encoding="utf-8").strip()
            if args.token_file is not None
            else (os.environ.get("HA_TOKEN") or "").strip()
        )
        key = (
            args.openrouter_key_file.read_text(encoding="utf-8").strip()
            if args.openrouter_key_file is not None
            else (os.environ.get("OPENROUTER_API_KEY") or "").strip()
        )
        if args.decision_model and not key:
            parser.error("--decision-model requires $OPENROUTER_API_KEY or --openrouter-key-file.")
        if (args.entity or not args.decision_model) and (not args.ha_url or not token or not args.entity):
            parser.error(
                "Live mode requires --ha-url, $HA_TOKEN (or --token-file), and at least one --entity "
                "(or pass --decision-model or --responses)."
            )
        if args.entity:
            try:
                args.ha_url = validate_ha_url(args.ha_url)
            except ValueError as url_err:
                parser.error(str(url_err))
        results = []
        archive: dict[str, dict[str, Any]] = {}
        for entity_id in [*args.decision_model, *args.entity]:
            archive[entity_id] = {}
            budget = Budget()
            for case in manifest:
                case_id = str(case["id"])
                profile = AgeProfile(str(case.get("profile", "newborn")).lower())
                reason = str(case.get("reason", "routine"))
                def request_image(media_id: str, *, followup: bool = True) -> dict[str, Any]:
                    request_reason = "recheck" if followup else reason
                    explicit = case.get("recheck_media_content_type" if followup else "media_content_type")
                    started = time.monotonic()
                    if entity_id in args.decision_model:
                        # The local file is the first picture. It must not pass for a second look.
                        asked = {**case, "media_content_id": media_id}
                        if followup:
                            asked.pop("file", None)
                        data, latency_ms, err = call_decisions(
                            key=key, model=entity_id, case=asked, language=args.language, reason=request_reason,
                            timeout_s=args.timeout,
                        )
                    else:
                        data, latency_ms, err = call_ha_ai_task(
                            ha_url=args.ha_url,
                            token=token,
                            entity_id=entity_id,
                            instructions=build_instructions(args.language, profile, request_reason),
                            media_content_id=media_id,
                            media_content_type=infer_mime_type(media_id, explicit),
                            timeout_s=args.timeout,
                        )
                    return {
                        "media_content_id": media_id,
                        "started_s": started,
                        "at_s": time.monotonic(),
                        "data": data,
                        "latency_ms": round(latency_ms, 1),
                        "error": err,
                    }

                entry = request_image(str(case["media_content_id"]), followup=False)
                archive[entity_id][case_id] = entry
                results.append(_score_observations(entity_id, case, entry, budget, request_image))
        if args.save_responses is not None:
            args.save_responses.write_text(json.dumps(archive, indent=2) + "\n", encoding="utf-8")

    report = render_markdown(summarize(results), results)
    if args.markdown_out is not None:
        args.markdown_out.write_text(report, encoding="utf-8")
    sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
