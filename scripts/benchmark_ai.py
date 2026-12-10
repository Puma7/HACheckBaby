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

Offline re-scoring of saved responses (no network):
    python scripts/benchmark_ai.py --manifest cases.json --responses responses.json
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from importlib import import_module, machinery
import ipaddress
import json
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
    from custom_components.checkbaby.ai_policy import evaluate_assessment
    from custom_components.checkbaby.ai_schema import INSTRUCTIONS, STRUCTURE, parse_assessment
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
    evaluate_assessment = _ai_policy.evaluate_assessment
    INSTRUCTIONS = _ai_schema.INSTRUCTIONS
    STRUCTURE = _ai_schema.STRUCTURE
    parse_assessment = _ai_schema.parse_assessment
    AgeProfile = _profiles.AgeProfile
    AlertLevel = _types.AlertLevel

LANGUAGE_NAMES = {"en": "English", "de": "German"}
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


def build_instructions(language: str, profile: AgeProfile, reason: str = "routine") -> str:
    """Build the same prompt CheckBaby's coordinator sends to ai_task.generate_data."""
    lang = LANGUAGE_NAMES.get(language.split("-")[0].lower(), language)
    context = f"age profile {profile.value}, monitor state 'asleep', trigger '{reason}'"
    extra = ""
    if reason == "no_breathing":
        extra = (
            " Priority check: a vital sensor reports no breathing movement. Check carefully whether the child is "
            "still in bed and whether the face and airways are completely clear."
        )
    return INSTRUCTIONS.format(language=lang) + f" Context: {context}.{extra}"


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

    # Evaluate as a confirmed (two-look) check to measure final actionable warning/critical alerts.
    confirmed = evaluate_assessment(assessment, assessment, profile)
    actionable = {
        finding.kind.value
        for finding in confirmed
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
        "| Model (`ai_task`) | Valid JSON | Field accuracy | Missed alerts | False warnings | Mean / p95 latency |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for summary in summaries:
        valid_pct = (100.0 * summary.parsed_cases / summary.total_cases) if summary.total_cases else 0.0
        field_pct = (100.0 * summary.field_matches / summary.field_total) if summary.field_total else 100.0
        latency = (
            f"{summary.mean_latency_ms:.0f} ms / {summary.p95_latency_ms:.0f} ms"
            if summary.mean_latency_ms is not None and summary.p95_latency_ms is not None
            else "n/a"
        )
        lines.append(
            f"| `{summary.entity_id}` | {summary.parsed_cases}/{summary.total_cases} ({valid_pct:.0f}%) "
            f"| {summary.field_matches}/{summary.field_total} ({field_pct:.0f}%) "
            f"| {summary.missed_alerts} | {summary.false_warnings} | {latency} |"
        )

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
            results.append(
                evaluate_case(
                    entity_id=entity_id,
                    case=case,
                    raw_data=entry.get("data"),
                    latency_ms=entry.get("latency_ms"),
                    error=entry.get("error"),
                )
            )
    return results


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Benchmark Home Assistant ai_task models for CheckBaby.")
    parser.add_argument("--manifest", required=True, type=Path, help="Path to JSON list of labeled doll/empty-crib cases.")
    parser.add_argument("--responses", type=Path, help="Offline mode: path to saved responses JSON to score.")
    parser.add_argument("--ha-url", default=os.environ.get("HA_URL"), help="Home Assistant base URL (or $HA_URL).")
    parser.add_argument(
        "--token-file",
        type=Path,
        help="Path to file containing the long-lived HA token (or set $HA_TOKEN; never passed on argv).",
    )
    parser.add_argument("--entity", action="append", default=[], help="ai_task entity ID (repeat to compare models).")
    parser.add_argument("--language", default="en", help="Prompt language for reason text (default: en).")
    parser.add_argument("--timeout", type=float, default=25.0, help="Per-request HTTP timeout in seconds.")
    parser.add_argument("--save-responses", type=Path, help="Optional JSON file to store raw responses (no images).")
    parser.add_argument("--markdown-out", type=Path, help="Optional path to write the Markdown report.")
    args = parser.parse_args(argv)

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
        if not args.ha_url or not token or not args.entity:
            parser.error(
                "Live mode requires --ha-url, $HA_TOKEN (or --token-file), and at least one --entity "
                "(or pass --responses)."
            )
        try:
            args.ha_url = validate_ha_url(args.ha_url)
        except ValueError as url_err:
            parser.error(str(url_err))
        results = []
        archive: dict[str, dict[str, Any]] = {}
        for entity_id in args.entity:
            archive[entity_id] = {}
            for case in manifest:
                case_id = str(case["id"])
                profile = AgeProfile(str(case.get("profile", "newborn")).lower())
                reason = str(case.get("reason", "routine"))
                media_id = str(case["media_content_id"])
                mime = infer_mime_type(media_id, case.get("media_content_type"))
                instructions = build_instructions(args.language, profile, reason)
                data, latency_ms, err = call_ha_ai_task(
                    ha_url=args.ha_url,
                    token=token,
                    entity_id=entity_id,
                    instructions=instructions,
                    media_content_id=media_id,
                    media_content_type=mime,
                    timeout_s=args.timeout,
                )
                archive[entity_id][case_id] = {
                    "data": data,
                    "latency_ms": round(latency_ms, 1),
                    "error": err,
                }
                results.append(
                    evaluate_case(
                        entity_id=entity_id,
                        case=case,
                        raw_data=data,
                        latency_ms=latency_ms,
                        error=err,
                    )
                )
        if args.save_responses is not None:
            args.save_responses.write_text(json.dumps(archive, indent=2) + "\n", encoding="utf-8")

    report = render_markdown(summarize(results), results)
    if args.markdown_out is not None:
        args.markdown_out.write_text(report, encoding="utf-8")
    sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
