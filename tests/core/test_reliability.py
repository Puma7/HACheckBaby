"""Cross-boundary replays from the 0.0.6 review, without live inputs."""

from __future__ import annotations

from dataclasses import replace
import math

import pytest

from custom_components.checkbaby.ai_policy import evaluate_assessment
from custom_components.checkbaby.ai_schema import parse_assessment
from custom_components.checkbaby.alerts import AlertManager
from custom_components.checkbaby.climate import tog_recommendation
from custom_components.checkbaby.monitor import Monitor
from custom_components.checkbaby.profiles import AgeProfile
from custom_components.checkbaby.settings import Settings
from custom_components.checkbaby.types import AlertKind as K, AlertLevel as L, ChildState, Stage

from .test_parts import GOOD

PROFILE = AgeProfile.NEWBORN


def feed(m: Monitor, t: int, state: bool | None) -> None:
    m.signals.set_vital(
        "radar", valid=state is not None, breathing=bool(state), moving=False, rate=42.0 if state else None, now=t
    )
    m.watchdog.set_healthy("vital_sensor", state is not None, t)
    m.tick(t, PROFILE)


@pytest.mark.parametrize("disconnect", [22, 84])
def test_failure_neither_creates_nor_resolves_an_incident(disconnect: int) -> None:
    m = Monitor(Settings(armed=True, breathing_alert=True), 0)
    m.watchdog.expect("vital_sensor", core=True)
    for t in range(0, disconnect, 2):
        feed(m, t, t == 0)
    assert m.alerts.active[K.NO_BREATHING].level is L.CRITICAL
    m.drain_notifications()
    feed(m, disconnect, None)
    assert K.MONITORING_FAILURE in m.alerts.active
    assert not any(n.stage == Stage.CLEARED for n in m.drain_notifications())
    restored = Monitor(m.settings, 90)
    restored.restore(m.to_dict())
    for t in (90, 110, 150):
        feed(restored, t, None)
    assert restored.alerts.local_wanted()
    assert restored.alerts.active[K.NO_BREATHING].level is L.CRITICAL
    feed(restored, 152, True)
    assert K.NO_BREATHING not in restored.alerts.active
    m.acknowledge(100)
    feed(m, 102, None)
    assert not m.alerts.local_wanted()
    assert K.NO_BREATHING not in m.alerts.active


def test_silent_sources_are_not_forgotten_on_partial_failure() -> None:
    m = Monitor(Settings(armed=True, breathing_alert=True), 0)
    for t in range(0, 26, 2):
        m.signals.set_vital("video", valid=t < 22, breathing=t == 0, moving=False, rate=None, now=t)
        feed(m, t, t in (0, 24))
        if t >= 20:
            assert m.alerts.active[K.NO_BREATHING].detail["sources"] == ["radar", "video"]
    m.signals.set_vital("video", valid=True, breathing=True, moving=False, rate=36.0, now=26)
    feed(m, 26, True)
    assert K.NO_BREATHING not in m.alerts.active


def test_rollback_on_restore_preserves_elapsed_time() -> None:
    m = Monitor(Settings(armed=True, breathing_alert=True), 10000)
    m.alerts.raise_alert(K.NO_BREATHING, L.CRITICAL, {"sources": ["radar"]}, 9990)
    m.snooze(900, 9991)
    restored = Monitor(m.settings, 500)
    restored.restore(m.to_dict())
    assert restored.settings.snooze_until == 0
    active = restored.alerts.active[K.NO_BREATHING]
    assert active.raised_at == active.level_since == active.last_push == active.unanswered_since == 490
    feed(restored, 500, None)
    feed(restored, 560, None)
    assert restored.alerts.local_wanted()
    feed(restored, 562, True)
    assert K.NO_BREATHING not in restored.alerts.active


def test_cooldown_does_not_move_or_prevent_escalation() -> None:
    a = AlertManager()
    a.raise_alert(K.LEFT_BED, L.WARNING, {}, 0)
    a.clear(K.LEFT_BED, 1)
    a.drain()
    for t in (10, 20, 40):
        a.raise_alert(K.LEFT_BED, L.WARNING, {}, t)
        a.tick(t)
        a.clear(K.LEFT_BED, t + 1)
        assert not a.drain()
    a.raise_alert(K.LEFT_BED, L.WARNING, {}, 50)
    a.tick(110)
    assert a.local_wanted()
    a.tick(121)
    assert [n.stage for n in a.drain()] == [Stage.LOCAL, Stage.FIRST]
    a.raise_alert(K.LEFT_BED, L.INFO, {}, 123)
    assert not a.local_wanted()
    a.raise_alert(K.LEFT_BED, L.WARNING, {}, 124)
    assert not a.local_wanted()


def test_acknowledgement_and_snooze_are_scoped() -> None:
    a = AlertManager()
    a.raise_alert(K.CRYING, L.WARNING, {}, 1)
    a.raise_alert(K.LEFT_BED, L.WARNING, {}, 2)
    a.snooze(303, 3, only=K.CRYING)
    assert a.snooze_until == 0 and a.active[K.LEFT_BED].notified
    a.tick(65)
    assert a.local_wanted()
    old = a.active[K.CRYING].action_id
    a.raise_alert(K.CRYING, L.CRITICAL, {}, 70)
    assert a.active[K.CRYING].action_id != old
    assert a.acknowledge(71, only=K.LEFT_BED) == 1
    assert a.needs_attention()


def test_blind_view_cannot_clear_and_weak_vote_cannot_confirm() -> None:
    m = Monitor(Settings(armed=True), 0)
    first = parse_assessment({**GOOD, "position": "prone", "airway_risk": "likely", "confidence": 0.01}, 1)
    assert first
    second = replace(first, at=10, confidence=0.9)
    for previous in (first, second, replace(second, at=15), replace(second, at=1, view_ok=False)):
        assert all(i.level < L.CRITICAL for i in evaluate_assessment(second, previous, PROFILE))
    m.apply_assessment(second, 10, PROFILE, "manual")
    hidden = replace(second, at=25, position="unknown", airway_risk="none", view_ok=False)
    m.apply_assessment(hidden, 25, PROFILE, "manual")
    assert m.alerts.active[K.AIRWAY_RISK].level == L.WARNING
    assert m.alerts.active[K.PRONE_POSITION].level == L.WARNING
    for idx, presence in enumerate(("not_visible", "in_bed")):
        m.apply_assessment(replace(hidden, at=26+idx, view_ok=True, face_visible=None, presence=presence), 26+idx, PROFILE, "manual")
        assert m.alerts.active[K.AIRWAY_RISK].level == L.WARNING
        assert m.alerts.active[K.PRONE_POSITION].level == L.WARNING
    m.ai_failed(28, "timeout")
    assert m.assessment is None
    m.apply_assessment(replace(second, at=29), 29, PROFILE, "manual")
    assert m.alerts.active[K.AIRWAY_RISK].level == L.WARNING
    m.discard_ai_request(25)
    assert m.events[-1]["type"] == "ai_skipped"
    m.invalidate_assessment()
    assert m.assessment is None


@pytest.mark.parametrize("confidence", [True, -0.5, 7, "inf", float("inf"), math.nan])
def test_invalid_confidence(confidence: object) -> None:
    assert parse_assessment({**GOOD, "confidence": confidence}, 2) is None


def test_pause_interrupts_sleep_without_splicing_across_unknown() -> None:
    m = Monitor(Settings(armed=True), 0)
    m.expected_vitals = {"radar"}
    feed(m, 0, True)
    m.settings.privacy = True
    feed(m, 2, True)
    feed(m, 60, True)
    assert m.state is ChildState.UNKNOWN
    m.settings.privacy = False
    feed(m, 62, True)
    feed(m, 64, True)
    assert m.sleep_log.slept_between(0, 64) == 4
    assert m.vital_log.summary(0, 64)["sources"]["radar"]["watched_seconds"] == 4


def test_restart_interrupts_open_intervals() -> None:
    m = Monitor(Settings(armed=True), 0)
    m.signals.crying.set(True, 0)
    m.tick(15, PROFILE)
    m.tick(30, PROFILE)
    restored = Monitor(m.settings, 600)
    restored.restore(m.to_dict())
    restored.signals.crying.set(True, 600)
    restored.tick(620, PROFILE)
    restored.tick(7200, PROFILE)
    assert restored.sleep_log.cried_between(0, 7200) == 15 + 6580
    restored.sleep_log.interrupt(None)
    assert restored.sleep_log.cried_between(0, 7200) <= 7200


def test_settings_are_validated_as_pairs_and_finite_values() -> None:
    cfg = Settings.from_dict({
        "armed": "false", "no_breathing_s": "nan", "cry_critical_s": True,
        "temp_min": 22, "temp_max": 18, "humidity_min": 50, "humidity_max": 45,
    })
    assert cfg == Settings()
    assert Settings.from_dict({"no_breathing_s": 1e30, "escalate_s": 0, "noise_margin_db": 42}) == Settings()
    cfg.validate()
    cfg.temp_min, cfg.temp_max = 21, 20
    with pytest.raises(ValueError):
        cfg.validate()
    assert tog_recommendation(math.inf) is None

