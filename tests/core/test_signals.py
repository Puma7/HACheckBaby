"""Observation clocks, startup and validation of measurements."""

import json

import pytest

from custom_components.checkbaby.radar import RadarHeartbeat, breathing_rate
from custom_components.checkbaby.signals import Signals, engine_observation
from custom_components.checkbaby.watchdog import Watchdog


def test_silence_needs_observed_time_and_a_continuous_session() -> None:
    signals = Signals()

    def sample(t: float, breath: bool, valid: bool = True) -> None:
        signals.set_vital("radar", valid=valid, breathing=breath, moving=False, rate=None, now=t)

    sample(0, True)
    sample(2, False)
    reading = signals.vitals["radar"]
    assert reading.quiet_for(14, None) == 2
    sample(60, False)
    assert reading.quiet_for(60, None) is None
    sample(61, True)
    signals.forget_breathing()
    sample(61, True)
    assert reading.last_breathing is None
    sample(62, True)
    sample(63, False, valid=False)
    sample(64, False)
    assert reading.quiet_for(64, None) is None


def test_heartbeat_stall_wrap_and_reset() -> None:
    clock = RadarHeartbeat()
    assert clock.observe(999999, 0, 0) == (0, False)
    assert clock.observe(0, 2, 2) == (2, False)
    assert clock.observe(0, 7, 7) == (2, False)
    assert clock.observe(0, 11, 11) == (None, True)
    assert clock.observe(1, 13, 13) == (13, True)
    assert clock.observe(0, 14, 14) == (14, True)
    for bad in (None, 1.1, 1000000, -1):
        assert clock.observe(bad, 16, 16) == (None, True)


@pytest.mark.parametrize("bad", [float("inf"), float("-inf"), float("nan")])
def test_audio_recovers_from_nonfinite_baseline(bad: float) -> None:
    signals = Signals(baseline_db=bad)
    signals.set_level(bad, 15, 0)
    assert signals.level_updated is None
    signals.set_level(-50, 15, 2)
    signals.set_level(-10, 15, 3)
    assert signals.baseline_db == -50 and signals.loud.active
    assert breathing_rate(120.1, someone_in_bed=True) is None


def test_grace_does_not_make_an_unseen_source_ready() -> None:
    dog = Watchdog(0)
    dog.expect("engine", max_age_s=15, core=True)
    assert dog.problems(10) == []
    assert not dog.ready(10) and not dog.usable(10)
    dog.set_healthy("engine", True, 12)
    assert dog.ready(12) and dog.usable(12)
    dog.expect("radar", minor=True)
    dog.set_healthy("radar", True, 12, pending=True)
    # The radar has yet to prove itself. The engine alone still tells the child's state (#172).
    assert not dog.ready(12) and dog.usable(12) and not dog.problems(12)
    dog.set_healthy("radar", True, 14)
    assert dog.ready(14) and dog.usable(14)
    assert not dog.ready(28) and not dog.usable(28)
    dog.restart_grace(30)
    assert not dog.ready(30)


def test_live_engine_schema_and_clock() -> None:
    base = dict(status="periodic", rate=36, ts=10, synthetic=False, motion=0, confidence=0.8)
    assert engine_observation(json.dumps(base), 12, 9) == ("periodic", 36, 10)
    for status in ("gross_motion", "no_motion", "unusable"):
        assert engine_observation(json.dumps(dict(base, status=status, rate=None)), 12, None) == (status, None, 10)
    assert engine_observation(json.dumps(base), 12, 10) is None
    assert engine_observation(json.dumps(base), 26, None) is None
    assert engine_observation(json.dumps(base), 9, None) is None
    for payload in ("bad", "[]", "{}", *(
        json.dumps({**base, **change}) for change in (
            {"rate": None}, {"rate": "36"}, {"rate": True}, {"rate": -12}, {"rate": 120.01},
            {"ts": float("inf")}, {"motion": -1}, {"confidence": 2}, {"status": "no_motion"},
            {"rate": float("nan")}, {"synthetic": True}, {"synthetic": 0}, {"status": "unknown"},
        )
    )):
        assert engine_observation(payload, 12, None) is None


def test_event_driven_caregiver_has_a_bounded_veto() -> None:
    signals = Signals()
    signals.person.set(True, 0)
    assert signals.caregiver_present(1799)
    assert not signals.caregiver_present(1800)
    signals.adult_at_bed.set(True, 1801)
    assert signals.caregiver_present(1802)
    assert not signals.caregiver_present(3601)
