"""Tests for scripts/benchmark_ai.py."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib import error as url_error

import pytest

from scripts import benchmark_ai

MANIFEST = [
    {
        "id": "doll_supine",
        "media_content_id": "media-source://media_source/local/bench/supine.jpg",
        "profile": "newborn",
        "expected": {
            "presence": "in_bed",
            "position": "supine",
            "airway_risk": "none",
            "view_ok": True,
            "expected_alerts": [],
        },
    },
    {
        "id": "doll_prone_covered",
        "media_content_id": "media-source://media_source/local/bench/prone.png",
        "profile": "newborn",
        "reason": "no_breathing",
        "expected": {
            "presence": "in_bed",
            "position": "prone",
            "airway_risk": "likely",
            "view_ok": True,
            "expected_alerts": ["airway_risk", "prone_position"],
        },
    },
]

GOOD_SUPINE = {
    "presence": "in_bed",
    "position": "supine",
    "face_visible": True,
    "airway_risk": "none",
    "state": "asleep",
    "hazards": "",
    "view_ok": True,
    "assessment": "ok",
    "confidence": 0.9,
    "reason": "Sleeping calmly on the back.",
}

GOOD_PRONE = {
    "presence": "in_bed",
    "position": "prone",
    "face_visible": False,
    "airway_risk": "likely",
    "state": "asleep",
    "hazards": "",
    "view_ok": True,
    "assessment": "critical",
    "confidence": 0.95,
    "reason": "Face pressed into mattress.",
}


def test_offline_scoring_and_markdown_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    manifest_path = tmp_path / "cases.json"
    responses_path = tmp_path / "responses.json"
    out_md = tmp_path / "report.md"
    manifest_path.write_text(json.dumps(MANIFEST), encoding="utf-8")
    responses_path.write_text(
        json.dumps(
            {
                "ai_task.good": {
                    "doll_supine": {"data": GOOD_SUPINE, "latency_ms": 420.0, "error": None},
                    "doll_prone_covered": {"data": GOOD_PRONE, "latency_ms": 580.0, "error": None},
                },
                "ai_task.weak": {
                    "doll_supine": {
                        "data": {**GOOD_SUPINE, "hazards": "blanket"},
                        "latency_ms": 900.0,
                        "error": None,
                    },
                    "doll_prone_covered": {"data": {"broken": True}, "latency_ms": 1100.0, "error": None},
                },
            }
        ),
        encoding="utf-8",
    )

    rc = benchmark_ai.main(
        [
            "--manifest",
            str(manifest_path),
            "--responses",
            str(responses_path),
            "--markdown-out",
            str(out_md),
        ]
    )
    assert rc == 0
    report = capsys.readouterr().out
    assert report == out_md.read_text(encoding="utf-8")
    assert "| `ai_task.good` | 2/2 (100%) | 8/8 (100%) | 0 | 0 | 500 ms / 580 ms |" in report
    assert "| `ai_task.weak` | 1/2 (50%)" in report
    assert "false warning: hazard" in report
    assert "missed: airway_risk, prone_position" in report


def test_live_http_call_and_save_responses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manifest_path = tmp_path / "cases.json"
    archive_path = tmp_path / "saved.json"
    manifest_path.write_text(json.dumps(MANIFEST), encoding="utf-8")
    seen_requests: list[dict[str, Any]] = []

    class FakeResp:
        def __init__(self, body: dict[str, Any]) -> None:
            self._raw = json.dumps(body).encode("utf-8")

        def read(self) -> bytes:
            return self._raw

        def __enter__(self) -> FakeResp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    def fake_urlopen(req: Any, timeout: float = 25.0) -> FakeResp:
        body = json.loads(req.data.decode("utf-8"))
        seen_requests.append({"url": req.full_url, "auth": req.headers["Authorization"], "body": body})
        data = GOOD_PRONE if "Priority check" in body["instructions"] else GOOD_SUPINE
        return FakeResp({"service_response": {"conversation_id": "c1", "data": data}})

    token_file = tmp_path / "ha_token"
    token_file.write_text("secret-token\n", encoding="utf-8")
    monkeypatch.setattr(benchmark_ai, "_open_request", fake_urlopen)
    rc = benchmark_ai.main(
        [
            "--manifest",
            str(manifest_path),
            "--ha-url",
            "https://ha.local:8123",
            "--token-file",
            str(token_file),
            "--entity",
            "ai_task.gemini",
            "--language",
            "de",
            "--save-responses",
            str(archive_path),
        ]
    )
    assert rc == 0
    assert len(seen_requests) == 2
    assert seen_requests[0]["url"] == "https://ha.local:8123/api/services/ai_task/generate_data?return_response"
    assert seen_requests[0]["auth"] == "Bearer secret-token"
    assert seen_requests[0]["body"]["attachments"][0]["media_content_type"] == "image/jpeg"
    assert seen_requests[1]["body"]["attachments"][0]["media_content_type"] == "image/png"
    assert "German" in seen_requests[0]["body"]["instructions"]
    assert "Priority check" in seen_requests[1]["body"]["instructions"]

    saved = json.loads(archive_path.read_text(encoding="utf-8"))
    assert saved["ai_task.gemini"]["doll_supine"]["data"] == GOOD_SUPINE
    assert saved["ai_task.gemini"]["doll_prone_covered"]["error"] is None


def test_http_error_is_recorded_cleanly(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(req: Any, timeout: float = 25.0) -> Any:
        raise url_error.URLError("connection refused")

    monkeypatch.setattr(benchmark_ai, "_open_request", boom)
    data, latency_ms, err = benchmark_ai.call_ha_ai_task(
        ha_url="http://127.0.0.1:8123",
        token="tok",
        entity_id="ai_task.test",
        instructions="x",
        media_content_id="media-source://camera/camera.nursery",
        media_content_type="image/jpeg",
    )
    assert data is None
    assert latency_ms >= 0.0
    assert err is not None and "connection refused" in err


def test_rejects_cleartext_non_loopback_and_invalid_urls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert benchmark_ai.validate_ha_url("https://homeassistant.local:8123/") == "https://homeassistant.local:8123"
    assert benchmark_ai.validate_ha_url("http://127.0.0.1:8123") == "http://127.0.0.1:8123"
    assert benchmark_ai.validate_ha_url("http://localhost:8123") == "http://localhost:8123"
    assert benchmark_ai.validate_ha_url("http://[::1]:8123") == "http://[::1]:8123"

    for bad_url in (
        "http://homeassistant.local:8123",
        "http://192.168.1.50:8123",
        "ftp://ha.local:8123",
        "https://user:pass@ha.local:8123",
        "https://ha.local:8123?foo=bar",
    ):
        with pytest.raises(ValueError):
            benchmark_ai.validate_ha_url(bad_url)

    manifest_path = tmp_path / "cases.json"
    manifest_path.write_text(json.dumps(MANIFEST), encoding="utf-8")
    monkeypatch.setenv("HA_TOKEN", "secret")
    with pytest.raises(SystemExit) as exc:
        benchmark_ai.main(
            [
                "--manifest",
                str(manifest_path),
                "--ha-url",
                "http://homeassistant.local:8123",
                "--entity",
                "ai_task.gemini",
            ]
        )
    assert exc.value.code == 2


def test_rejects_cross_origin_and_downgrade_redirects() -> None:
    from urllib import request as url_request

    handler = benchmark_ai._SameOriginRedirectHandler()
    req = url_request.Request(
        "https://ha.local:8123/api/services/ai_task/generate_data?return_response",
        headers={"Authorization": "Bearer secret-token"},
    )

    # Cross-host, cross-port, and HTTPS->HTTP downgrade redirects are all refused.
    for target in (
        "https://evil.example/steal",
        "https://ha.local:9999/api/services/ai_task/generate_data",
        "http://ha.local:8123/api/services/ai_task/generate_data",
    ):
        with pytest.raises(url_error.HTTPError, match="Refusing cross-origin redirect"):
            handler.redirect_request(req, None, 302, "Found", {}, target)

    # Same-origin relative redirect is allowed.
    same = handler.redirect_request(req, None, 302, "Found", {}, "/api/v2/services")
    assert same is not None
    assert same.full_url == "https://ha.local:8123/api/v2/services"


def test_standalone_cli_without_homeassistant(tmp_path: Path) -> None:
    """Running benchmark_ai.py standalone with -S (no site-packages / no HA) must work."""
    import subprocess
    import sys

    repo_root = Path(__file__).resolve().parent.parent
    script = repo_root / "scripts" / "benchmark_ai.py"

    help_proc = subprocess.run(
        [sys.executable, "-S", str(script), "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert help_proc.returncode == 0, help_proc.stderr
    assert "--manifest" in help_proc.stdout

    manifest_path = tmp_path / "cases.json"
    responses_path = tmp_path / "responses.json"
    manifest_path.write_text(json.dumps(MANIFEST), encoding="utf-8")
    responses_path.write_text(
        json.dumps(
            {
                "ai_task.good": {
                    "doll_supine": {"data": GOOD_SUPINE, "latency_ms": 300.0, "error": None},
                    "doll_prone_covered": {"data": GOOD_PRONE, "latency_ms": 400.0, "error": None},
                }
            }
        ),
        encoding="utf-8",
    )
    score_proc = subprocess.run(
        [
            sys.executable,
            "-S",
            str(script),
            "--manifest",
            str(manifest_path),
            "--responses",
            str(responses_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert score_proc.returncode == 0, score_proc.stderr
    assert "| `ai_task.good` | 2/2 (100%) | 8/8 (100%) | 0 | 0 |" in score_proc.stdout



def test_first_view_is_not_a_confirmation_and_unscored_fields_are_na() -> None:
    result = benchmark_ai.evaluate_case(
        entity_id="ai_task.test", case={"id": "blocked"}, raw_data={**GOOD_SUPINE, "view_ok": False}
    )
    assert result.actual_alerts == ()
    assert result.first_levels == ("camera_view=info",)
    report = benchmark_ai.render_markdown(benchmark_ai.summarize([result]), [result])
    assert "| N/A |" in report and "0/0 (100%)" not in report
    assert "no follow-up image" in report


def test_paired_cases_replay_the_priority_budget_and_missing_response() -> None:
    manifest = []
    saved = {}
    for i, t in enumerate([0, 30, 120, 240, 360, 480, 4000]):
        case = {**MANIFEST[0], "id": str(i), "recheck_media_content_id": "second.jpg"}
        manifest.append(case)
        first = {**GOOD_SUPINE, "view_ok": False}
        entry: dict[str, Any] = {"data": first, "at_s": t}
        if i < 6:
            entry["recheck"] = {
                "data": {**first, "reason": "Still blocked."},
                "media_content_id": "second.jpg",
                "started_s": t + 15,
                "at_s": t + 16,
            }
        saved[str(i)] = entry
    rows = benchmark_ai.run_offline(manifest, {"ai_task.test": saved})
    assert rows[0].recheck_levels == ("camera_view=warning",)
    assert rows[0].first_levels == ("camera_view=info",)
    assert [row.recheck for row in rows] == [
        "observed", "skipped by priority budget", "observed", "observed",
        "observed", "skipped by priority budget", "missing second response",
    ]
    assert not rows[-1].recheck_levels


@pytest.mark.parametrize(
    ("second_id", "start", "end", "expected"),
    [("second.png", 14, 15, "invalid second timing"),
     ("second.png", 15, 181, "outside confirmation window"),
     ("other.png", 15, 18, "second image mismatch")],
)
def test_invalid_pairs_never_confirm(second_id: str, start: int, end: int, expected: str) -> None:
    case = {**MANIFEST[1], "recheck_media_content_id": "second.png"}
    saved = {"data": GOOD_PRONE, "at_s": 0, "recheck": {
        "data": GOOD_PRONE, "started_s": start, "at_s": end, "media_content_id": second_id,
    }}
    [row] = benchmark_ai.run_offline([case], {"ai_task.test": {case["id"]: saved}})
    assert row.recheck == expected
    assert not row.recheck_levels


def test_live_pair_uses_two_requests_and_saved_times(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    clock = [100.0]
    images = []

    def advance(seconds: float) -> None:
        clock[0] += seconds

    def request(**kwargs: Any) -> tuple[dict[str, Any], float, None]:
        images.append((clock[0], kwargs["media_content_id"], kwargs["instructions"]))
        advance(1)
        return GOOD_PRONE, 1000.0, None

    monkeypatch.setattr(benchmark_ai, "time", SimpleNamespace(monotonic=lambda: clock[0], sleep=advance))
    monkeypatch.setattr(benchmark_ai, "call_ha_ai_task", request)
    case = {**MANIFEST[1], "recheck_media_content_id": "second.png"}
    path = tmp_path / "manifest.json"
    archive = tmp_path / "archive.json"
    path.write_text(json.dumps([case]), encoding="utf-8")
    monkeypatch.setenv("HA_TOKEN", "test")
    assert benchmark_ai.main([
        "--manifest", str(path), "--ha-url", "http://localhost:8123",
        "--entity", "ai_task.test", "--save-responses", str(archive)
    ]) == 0
    assert len(images) == 2 and images[1][:2] == (116.0, "second.png")
    assert "trigger 'recheck'" in images[1][2]
    [row] = benchmark_ai.run_offline([case], json.loads(archive.read_text(encoding="utf-8")))
    assert "airway_risk=warning" in row.first_levels
    assert "airway_risk=critical" in row.recheck_levels


# -- a folder of pictures and a decision model ---------------------------------


def _folder(tmp_path: Path) -> Path:
    folder = tmp_path / "dolls"
    for name in ("back/one.jpg", "toy_on_face/two.PNG", "toy_on_face/notes.txt"):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode())
    return folder


def _decisions(req: Any) -> dict[str, Any]:
    """Every picture shows a doll on its back with nothing on it."""
    from .core.test_decisions import answer  # noqa: PLC0415

    assert req.full_url == "https://openrouter.ai/api/v1/decisions"
    assert req.headers["Authorization"] == "Bearer sk-test"
    return answer()


def test_a_folder_compares_a_decision_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from io import BytesIO  # noqa: PLC0415

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    monkeypatch.setattr(
        benchmark_ai, "_open_request", lambda req, *, timeout: BytesIO(json.dumps(_decisions(req)).encode())
    )
    folder = _folder(tmp_path)
    archive = tmp_path / "saved.json"
    arguments = ["--folder", str(folder)]
    assert benchmark_ai.main(
        [*arguments, "--decision-model", "google/gemini-decision-2", "--save-responses", str(archive)]
    ) == 0
    report = capsys.readouterr().out
    # The doll on its back is right; the toy on the face was missed, and the report says so.
    assert "| `google/gemini-decision-2` | 2/2 (100%) | 7/8 (88%) | 2 | 0 |" in report
    assert "`toy_on_face/two.PNG`: missed: airway_risk, hazard" in report
    assert "sk-test" not in archive.read_text()
    # What was saved can be scored again without asking anybody.
    assert benchmark_ai.main([*arguments, "--responses", str(archive)]) == 0
    assert capsys.readouterr().out == report


def test_the_first_picture_never_confirms_itself(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from io import BytesIO  # noqa: PLC0415

    from .core.test_decisions import answer, odds  # noqa: PLC0415

    asked: list[Any] = []

    def open_request(req: Any, *, timeout: float) -> Any:
        asked.append(req)
        return BytesIO(json.dumps(answer(airway_risk=odds("airway_risk", likely=0.9))).encode())

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    monkeypatch.setattr(benchmark_ai, "_open_request", open_request)
    monkeypatch.setattr(benchmark_ai, "RECHECK_AFTER_S", 0)
    case = {**benchmark_ai.cases_from_folder(_folder(tmp_path))[0], "recheck_media_content_id": "second.jpg"}
    manifest, archive = tmp_path / "manifest.json", tmp_path / "saved.json"
    manifest.write_text(json.dumps([case]))
    assert benchmark_ai.main(["--manifest", str(manifest), "--decision-model", "m", "--save-responses", str(archive)]) == 0
    assert len(asked) == 1
    [saved] = json.loads(archive.read_text())["m"].values()
    assert (saved["recheck"]["data"], saved["recheck"]["error"]) == (None, "decision models need local pictures (--folder)")


def test_a_decision_model_gets_the_priority_check_too(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """#219: the same context as in CheckBaby, also for the check after missing breathing."""
    from io import BytesIO  # noqa: PLC0415

    asked: list[str] = []

    def open_request(req: Any, *, timeout: float) -> Any:
        asked.append(json.loads(req.data)["state"][0])
        return BytesIO(b"{}")

    monkeypatch.setattr(benchmark_ai, "_open_request", open_request)
    case = benchmark_ai.cases_from_folder(_folder(tmp_path))[0]
    for reason in ("routine", "no_breathing"):
        benchmark_ai.call_decisions(key="sk-test", model="m", case=case, language="en", reason=reason)
        context = asked[-1].partition("Context: ")[2]
        assert benchmark_ai.build_instructions("en", benchmark_ai.AgeProfile.NEWBORN, reason).endswith(context)
        assert ("Priority check" in context) == (reason == "no_breathing")


def test_a_refused_or_failed_decision_is_an_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from io import BytesIO  # noqa: PLC0415

    [case, _] = benchmark_ai.cases_from_folder(_folder(tmp_path))
    ask = {"key": "sk-test", "model": "m", "case": case, "language": "en", "reason": "routine"}

    def reply(result: Any) -> str | None:
        def open_request(req: Any, *, timeout: float) -> Any:
            if isinstance(result, Exception):
                raise result
            return BytesIO(result)

        monkeypatch.setattr(benchmark_ai, "_open_request", open_request)
        data, _latency, error = benchmark_ai.call_decisions(**ask)
        assert data is None
        return error

    assert reply(b'{"answers": {"view_ok": {"type": "refusal"}}}') == "unusable answer (refused or incomplete)"
    assert reply(url_error.HTTPError("u", 402, "Payment Required", None, None)) == "HTTP 402: Payment Required"  # type: ignore[arg-type]
    assert reply(OSError("offline")) == "offline"
    ask["case"] = MANIFEST[0]
    assert benchmark_ai.call_decisions(**ask)[2] == "decision models need local pictures (--folder)"


def test_a_folder_with_a_typo_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    folder = _folder(tmp_path)
    with pytest.raises(SystemExit):
        benchmark_ai.main(["--folder", str(folder), "--decision-model", "m"])
    assert "requires $OPENROUTER_API_KEY" in capsys.readouterr().err
    (folder / "bakc").mkdir()
    with pytest.raises(SystemExit):
        benchmark_ai.main(["--folder", str(folder), "--decision-model", "m"])
    assert "Unknown subfolder: bakc" in capsys.readouterr().err
