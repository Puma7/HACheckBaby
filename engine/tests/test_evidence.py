"""Regression scenes for frame freshness, timing and frequency ambiguity."""

from __future__ import annotations

import math
from types import SimpleNamespace

import numpy as np
import pytest
from helpers import FakeMqttClient, analyze, breathing

from checkbaby_engine import signal
from checkbaby_engine.capture import Frame, RtspSource, SyntheticSource
from checkbaby_engine.config import MqttConfig, Roi
from checkbaby_engine.publisher import Publisher
from checkbaby_engine.runner import Engine
from checkbaby_engine.signal import BreathingAnalyzer, SignalConfig, Status


@pytest.mark.parametrize("failure", ["black", "measure", "evaluate", "resync"])
def test_failed_analysis_cannot_renew_the_last_good_observation(
    failure: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    scene = SyntheticSource(breathing(36.0), duration_s=40)
    analyzer = BreathingAnalyzer(SignalConfig(dark_level=0))
    client = FakeMqttClient()
    now = scene.start_ts
    broken = False

    class Source:
        def read(self, timeout: float) -> Frame:
            frame = scene.read()
            assert frame is not None
            if broken and failure == "black":
                return Frame(frame.ts, np.zeros_like(frame.image))
            return Frame(frame.ts, frame.image, discontinuity=broken and failure == "resync")

        def close(self) -> None:
            pass

    def fail(*args: object) -> None:
        raise ArithmeticError

    engine = Engine(Source(), analyzer, Publisher(MqttConfig(), "test", client),
                    clock=lambda: now, monotonic=lambda: now, sleep=lambda _: None)
    for i in range(25 * 8):
        now = scene.start_ts + i / 8
        engine.step()
    assert client.messages[-1].json["status"] == "periodic"
    broken = True
    with monkeypatch.context() as patch:
        if failure == "measure":
            patch.setattr(signal, "_measure", fail)
        if failure == "evaluate":
            patch.setattr(analyzer, "evaluate", fail)
        for i in range(25 * 8, 27 * 8 + 1):
            now = scene.start_ts + i / 8
            engine.step()
            assert client.messages[-1].json["status"] == "unusable"
            assert client.messages[-1].json["rate"] is None
    broken = False
    for i in range(27 * 8 + 1, 40 * 8 + 1):
        now = scene.start_ts + i / 8
        engine.step()
        if i < 39 * 8:
            assert client.messages[-1].json["status"] == "unusable"
    assert client.messages[-1].json["status"] == "periodic"


@pytest.mark.parametrize("bpm", [18.0, 18.2, 19.0, 89.5, 89.8, 90.0])
def test_edges_never_turn_continuous_in_band_motion_into_stillness(bpm: float) -> None:
    reports = analyze(SyntheticSource(breathing(bpm), duration_s=52))
    assert all(r.status in (Status.PERIODIC, Status.UNUSABLE) for _, r in reports)
    if 18.0 < bpm < 90.0:
        assert all(r.status == Status.PERIODIC for t, r in reports if t >= 25)
        assert reports[-1][1].rate == pytest.approx(bpm, abs=1.5)


def test_unresolvable_band_never_proves_stillness() -> None:
    reports = analyze(SyntheticSource(breathing(36), duration_s=26),
                      SignalConfig(band_low_hz=0.58, band_high_hz=0.62))
    assert all(r.status == Status.UNUSABLE for _, r in reports)
    assert reports[-1][1].reason == "unresolved_spectrum"


@pytest.mark.parametrize("hz", [0.6, 8.9, 9.4, 10.6, 11.1])
@pytest.mark.parametrize("irregular", [False, True])
def test_native_cadence_rejects_vibration_aliases(hz: float, irregular: bool) -> None:
    scene = SyntheticSource(breathing(hz * 60), fps=30,
                            gain=lambda t: 1 + 0.02 * math.sin(2 * math.pi * 9.4 * t))
    now = scene.start_ts
    source = RtspSource("fake", Roi(), 8, 64, clock=lambda: now, monotonic=lambda: now)
    analyzer = BreathingAnalyzer()
    for i in range(30 * 26 + 1):
        if irregular and i % 71 == 1:
            continue
        t = i / 30 + (0.001 * math.sin(i) if irregular else 0.0)
        now = scene.start_ts + t
        source._handle(SimpleNamespace(time=t, to_ndarray=lambda format: scene.render(t)))
        frame = source._frames.get_nowait()
        analyzer.add_frame(frame.ts, frame.image)
        if i >= 13 * 30 and i % 30 == 0:
            result = analyzer.evaluate(now)
            if hz == 0.6:
                assert result.status == Status.PERIODIC
                assert result.rate == pytest.approx(36, abs=1.0)
            else:
                assert result.status == Status.UNUSABLE
                assert result.rate is None


def test_sustained_latency_never_rebases_pts_and_recovery_discontinues_analysis() -> None:
    now = 100.0
    source = RtspSource("fake", Roi(), 8, 64, clock=lambda: now, monotonic=lambda: now)

    def deliver(t: float | None) -> Frame | None:
        source._handle(SimpleNamespace(time=t, to_ndarray=lambda format: np.ones((8, 8))))
        return None if source._frames.empty() else source._frames.get_nowait()

    first = deliver(0.0)
    assert first and first.discontinuity
    for i in range(1, 25 * 8):
        now = 100 + i / 8
        frame = deliver(i / 8)
        assert frame and not frame.discontinuity
    for i in range(25 * 8, 46 * 8 + 1):
        now = 103 + i / 8
        assert deliver(i / 8) is None
    assert deliver(48.0) is None  # still catching up
    live = deliver(49.0)
    assert live and live.discontinuity and live.ts == now
    now += 0.125
    reset = deliver(0.0)
    assert reset and reset.discontinuity and reset.ts == now
    now += 0.125
    assert deliver(None) is None
    now += 0.125
    recovered = deliver(0.25)
    assert recovered and recovered.discontinuity
