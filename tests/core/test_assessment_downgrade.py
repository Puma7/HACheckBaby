"""Inconclusive follow-ups must not end or restart a live AI incident."""

import pytest

from custom_components.checkbaby.ai_schema import parse_assessment
from custom_components.checkbaby.monitor import Monitor
from custom_components.checkbaby.profiles import AgeProfile
from custom_components.checkbaby.settings import Settings
from custom_components.checkbaby.types import AlertKind as K, AlertLevel as L, Stage

from .test_parts import GOOD


def observe(m: Monitor, at: float, **fields: object) -> None:
    answer = parse_assessment({**GOOD, "hazards": "", "confidence": 0.9, **fields}, at)
    assert answer is not None
    m.apply_assessment(answer, at, AgeProfile.NEWBORN, "manual")


@pytest.mark.parametrize("risk", ["garbage", "possible", "none"])
def test_unknown_face_preserves_critical_alert_and_local_deadline(risk: str) -> None:
    m = Monitor(Settings(armed=True), 0)
    for at in (0, 16):
        observe(m, at, position="prone", face_visible=False, airway_risk="likely", assessment="warning")
    airway = m.alerts.active[K.AIRWAY_RISK]
    assert airway.level is L.CRITICAL
    action_id = airway.action_id
    m.drain_notifications()

    observe(m, 32, position="unknown", face_visible=None, airway_risk=risk, assessment="warning")
    assert airway.level is L.CRITICAL and airway.action_id == action_id
    assert m.alerts.active[K.PRONE_POSITION].level is L.CRITICAL
    assert not m.drain_notifications()
    m.alerts.tick(60)
    assert airway.local_fired and m.alerts.local_wanted()
    m.drain_notifications()

    # A clear posture alone resolves the posture alert, even if the face is still unknown.
    observe(m, 64, face_visible=None, airway_risk=risk)
    assert K.PRONE_POSITION not in m.alerts.active
    assert m.alerts.active[K.AIRWAY_RISK].level is L.CRITICAL and m.alerts.local_wanted()
    assert [n.kind for n in m.drain_notifications()] == [K.PRONE_POSITION]
    observe(m, 80)
    assert K.AIRWAY_RISK not in m.alerts.active and not m.alerts.local_wanted()
    assert [n.stage for n in m.drain_notifications()] == [Stage.CLEARED]


def test_uncertain_hint_cannot_rearm_seen_warning_or_confirm_a_new_vote() -> None:
    m = Monitor(Settings(armed=True), 0)
    observe(m, 0, airway_risk="likely")
    assert m.acknowledge(1) == 1
    m.drain_notifications()
    observe(m, 16, face_visible=None, airway_risk="possible")
    observe(m, 32, airway_risk="likely")
    airway = m.alerts.active[K.AIRWAY_RISK]
    assert airway.level is L.WARNING and airway.acked
    assert not m.drain_notifications()

    # Two new confident looks can still upgrade the acknowledged warning.
    observe(m, 48, airway_risk="likely")
    assert airway.level is L.CRITICAL and not airway.acked
    assert [n.stage for n in m.drain_notifications()] == [Stage.UPGRADE]
    observe(m, 64, face_visible=True, airway_risk="possible")
    assert airway.level is L.INFO
    assert [n.stage for n in m.drain_notifications()] == [Stage.CLEARED]
