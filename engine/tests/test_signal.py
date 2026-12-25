"""Signal processing against synthetic scenes.

The property tested hardest: bad or missing data gives ``unusable`` and never
``no_motion``.
"""

from __future__ import annotations

import math
from functools import partial

import numpy as np
import pytest
from helpers import analyze, breathing, check_invariants, irregular_breathing, statuses, through_encoder

from checkbaby_engine.capture import Image, SyntheticSource
from checkbaby_engine.signal import (
    BreathingAnalyzer,
    Periodicity,
    SignalConfig,
    Status,
    _Sample,
    comes_from_keyframes,
    estimate_periodicity,
)

CFG = SignalConfig()
READY = CFG.min_window_s + 1.0  # first evaluation that has enough data
# A breathing rate of 0 is a chest that does not move.
STILL_OR_BREATHING = pytest.mark.parametrize("bpm", [0.0, 40.0], ids=["still", "breathing"])


def test_status_strings_are_the_wire_contract() -> None:
    assert {s.value for s in Status} == {"periodic", "gross_motion", "no_motion", "unusable"}
    assert f"{Status.NO_MOTION}" == "no_motion"  # formats as the bare string


# --- periodic -----------------------------------------------------------------


@pytest.mark.parametrize("fps", [5.0, 8.0, 10.0])
@pytest.mark.parametrize("bpm", [20.0, 30.0, 40.0, 60.0, 80.0])
def test_breathing_rate_is_found(bpm: float, fps: float) -> None:
    results = analyze(SyntheticSource(breathing(bpm), fps=fps, duration_s=45.0, seed=int(bpm)))
    assert statuses(results, end=CFG.min_window_s - 1.0) == {"unusable"}
    ready = [r for t, r in results if t >= READY]
    assert len(ready) >= 30
    for result in ready:
        assert result.status is Status.PERIODIC
        assert result.rate == pytest.approx(bpm, abs=3.0)
        assert result.confidence >= CFG.periodic_confidence


@pytest.mark.parametrize("seed", range(4))
@pytest.mark.parametrize(
    ("amplitude", "noise_sigma"),
    [(0.3, 5.0), (0.15, 3.0), (0.1, 2.0)],  # pixels of shift, grey levels of sensor noise
)
@pytest.mark.parametrize("bpm", [20.0, 40.0, 60.0])
def test_breathing_rate_is_found_in_noise(bpm: float, amplitude: float, noise_sigma: float, seed: int) -> None:
    source = SyntheticSource(
        breathing(bpm, amplitude), duration_s=40.0, noise_sigma=noise_sigma, seed=seed
    )
    for t, result in analyze(source):
        if t >= READY:
            assert result.status is Status.PERIODIC
            assert result.rate == pytest.approx(bpm, abs=3.0)


def test_breathing_with_a_wandering_rate_stays_periodic() -> None:
    # 36/min wandering by +-3.6/min over 20 s, as real breathing does.
    def chest(t: float) -> float:
        wander = 0.06 / (2.0 * math.pi * 0.05) * math.sin(2.0 * math.pi * 0.05 * t)
        return 0.3 * math.sin(2.0 * math.pi * (0.6 * t + wander))

    for t, result in analyze(SyntheticSource(chest, duration_s=80.0)):
        if t >= READY:
            assert result.status is Status.PERIODIC
            assert result.rate == pytest.approx(36.0, abs=4.0)


@pytest.mark.parametrize("noise_sigma", [1.0, 5.0])
def test_sensor_noise_alone_is_never_breathing(noise_sigma: float) -> None:
    worst = 0.0
    for seed in range(20):
        results = analyze(SyntheticSource(duration_s=40.0, noise_sigma=noise_sigma, seed=seed))
        assert statuses(results, start=READY) == {"no_motion"}
        worst = max(worst, max(r.confidence for _, r in results))
    # Not just below the threshold but far below it.
    assert worst < 0.5 * CFG.periodic_confidence


# --- breathing stops ----------------------------------------------------------


@pytest.mark.parametrize("noise_sigma", [1.0, 3.0])
@pytest.mark.parametrize("bpm", [20.0, 40.0, 60.0])
def test_breathing_that_stops_becomes_no_motion_within_the_window(bpm: float, noise_sigma: float) -> None:
    stop = 40.0
    chest = breathing(bpm)
    source = SyntheticSource(
        lambda t: chest(min(t, stop)), duration_s=90.0, noise_sigma=noise_sigma, seed=int(bpm)
    )
    results = analyze(source)
    assert statuses(results, start=READY, end=stop) == {"periodic"}
    first_still = min(t for t, r in results if r.status is Status.NO_MOTION)
    assert stop < first_still <= stop + CFG.window_s + 3.0
    assert statuses(results, start=first_still) == {"no_motion"}
    # The data stayed valid throughout, so nothing else may show up.
    assert statuses(results, start=READY) == {"periodic", "no_motion"}


@pytest.mark.parametrize(
    ("bpm", "amplitude", "variation"), [(55.0, 0.2, 0.3), (55.0, 0.3, 0.4), (40.0, 0.4, 0.4), (65.0, 0.2, 0.2)]
)
@pytest.mark.parametrize("seed", range(4))
def test_irregular_breathing_is_not_no_motion_and_its_stop_is(
    bpm: float, amplitude: float, variation: float, seed: int
) -> None:
    chest, starts = irregular_breathing(bpm, amplitude, variation, seed)
    stop = next(t for t in starts if t >= 100.0)  # after a complete breath
    results = analyze(SyntheticSource(lambda t: chest(min(t, stop)), duration_s=stop + 40.0, seed=seed))
    still = [r.status is Status.NO_MOTION for t, r in results if READY <= t <= stop]
    # Home Assistant alerts after 20 s without a breath.
    assert sum(still) <= 5
    assert statuses(results, start=stop + CFG.window_s) == {"no_motion"}


def test_a_compressed_still_picture_is_not_irregular_breathing() -> None:
    # The errors of the encoder are not white: a still scene has several times
    # more power inside the band than above it.
    scene = SyntheticSource(duration_s=50.0, width=320, height=240, seed=1)
    reasons = _play(through_encoder(scene, kbit=80, keyframe_s=1.5), keyframes_known=False)
    assert "irregular" not in reasons
    assert reasons.count("no_motion") >= 0.9 * len(reasons)


def _play(clip: list[tuple[float, Image, bool]], keyframes_known: bool = True) -> list[str]:
    """Reasons, once per second, for a clip of 8 frames per second."""
    analyzer = BreathingAnalyzer()
    reasons = []
    for i, (t, image, keyframe) in enumerate(clip):
        analyzer.add_frame(1_000.0 + t, image, keyframe=keyframe and keyframes_known)
        if t >= READY and i % 8 == 0:
            reasons.append(analyzer.evaluate(1_000.0 + t).reason)
    return reasons


def test_a_still_picture_that_pulses_with_the_keyframes_is_not_breathing() -> None:
    clip = through_encoder(SyntheticSource(duration_s=50.0, width=320, height=240, seed=1), kbit=60, keyframe_s=1.5)
    assert _play(clip, keyframes_known=False).count("periodic") >= 8
    reasons = _play(clip)
    assert "periodic" not in reasons and "keyframes" in reasons


@pytest.mark.filterwarnings("error")
def test_a_stream_of_keyframes_after_another_first_picture_has_no_pulse() -> None:
    t = np.linspace(0.0, 20.0, 41)
    features = np.sin(t)[:, None] * np.ones((1, 4))
    keyframes = np.arange(41) > 0
    assert not comes_from_keyframes(t, features, keyframes, Periodicity(rate=120.0, confidence=0.8, amplitude=0.2))


def test_weak_breathing_is_found_with_many_seconds_between_the_keyframes() -> None:
    # Some multiple of a rate of 6 per minute is close to every breathing rate.
    scene = SyntheticSource(
        lambda t: breathing(40.0, 0.1)(t) if t < 45.0 else 0.0, duration_s=90.0, width=320, height=240, seed=1
    )
    reasons = _play(through_encoder(scene, kbit=60, keyframe_s=10.0))
    assert set(reasons[12:30]) == {"periodic"}
    assert set(reasons[-15:]) == {"no_motion"}  # and so is its end


def test_what_may_come_from_keyframes_is_no_stillness() -> None:
    clip = through_encoder(
        SyntheticSource(breathing(40.0, 0.1), duration_s=50.0, width=320, height=240, seed=1), kbit=60, keyframe_s=10.0
    )
    seen, judged = _play(clip), _play(clip, keyframes_known=False)
    assert not [i for i, (a, b) in enumerate(zip(seen, judged, strict=True)) if a == "no_motion" and b == "periodic"]


def test_breathing_at_the_keyframe_rate_is_still_found() -> None:
    scene = SyntheticSource(breathing(40.0, 1.0), duration_s=30.0, width=320, height=240, seed=1)
    assert set(_play(through_encoder(scene, kbit=60, keyframe_s=1.5))) == {"periodic"}


# --- gross motion -------------------------------------------------------------


def _thrash(start: float, end: float, bpm: float = 36.0) -> SyntheticSource:
    """Breathing, large random movement between ``start`` and ``end``, breathing again."""
    fps = 8.0
    walk = np.cumsum(np.random.default_rng(1).normal(0.0, 3.0, int(end * fps) + 2))
    chest = breathing(bpm)

    def position(t: float) -> float:
        if start <= t < end:
            return float(walk[int(t * fps)])
        return chest(t) + (float(walk[int(end * fps)]) if t >= end else 0.0)

    return SyntheticSource(position, fps=fps, duration_s=80.0)


def test_gross_motion_is_reported_at_once_and_breathing_returns() -> None:
    results = analyze(_thrash(30.0, 40.0))
    assert statuses(results, start=READY, end=29.0) == {"periodic"}
    assert statuses(results, start=31.0, end=40.0) == {"gross_motion"}
    assert max(r.motion for t, r in results if 31.0 <= t <= 40.0) > CFG.gross_motion_threshold
    # Calm again: periodic as soon as a clean stretch is long enough.
    assert statuses(results, start=40.0 + CFG.min_window_s + 2.0) == {"periodic"}
    # The child moved or breathed the whole time.
    assert "no_motion" not in statuses(results)
    assert "unusable" not in statuses(results, start=READY)


def test_a_single_twitch_does_not_turn_into_no_motion() -> None:
    chest = breathing(36.0)
    source = SyntheticSource(lambda t: chest(t) + (4.0 if 30.0 <= t < 30.4 else 0.0), duration_s=60.0)
    results = analyze(source)
    assert statuses(results, start=31.0, end=40.0) == {"gross_motion"}
    assert statuses(results, start=30.4 + 0.5 + CFG.min_window_s + 2.0) == {"periodic"}
    assert statuses(results, start=READY) == {"periodic", "gross_motion"}


def test_a_slow_turn_is_gross_motion_not_breathing() -> None:
    source = SyntheticSource(lambda t: 8.0 * min(1.0, max(0.0, (t - 30.0) / 4.0)), duration_s=60.0)
    results = analyze(source)
    assert statuses(results, start=32.0, end=40.0) == {"gross_motion"}
    assert "periodic" not in statuses(results)


@pytest.mark.parametrize("amplitude", [0.3, 0.5, 0.7, 1.0, 1.5])
@pytest.mark.parametrize("bpm", [25.0, 40.0, 60.0])
def test_breathing_of_any_strength_is_found_and_its_stop_too(bpm: float, amplitude: float) -> None:
    # Close to the camera, breathing alone exceeds the gross motion threshold.
    stop = 40.0
    chest = breathing(bpm, amplitude)
    results = analyze(SyntheticSource(lambda t: chest(min(t, stop)), duration_s=80.0, seed=int(bpm)))
    before = [r for t, r in results if READY <= t <= stop]
    assert {r.status for r in before} == {Status.PERIODIC}
    assert all(r.rate == pytest.approx(bpm, abs=3.0) for r in before)
    # Gross motion in between would discard the evidence that the child breathed.
    assert statuses(results, start=stop) == {"periodic", "no_motion"}
    assert statuses(results, start=stop + CFG.window_s + 3.0) == {"no_motion"}


@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("variation", [0.05, 0.1])
@pytest.mark.parametrize(("bpm", "amplitude"), [(40.0, 2.4), (48.0, 2.4), (65.0, 1.5)])
def test_strong_breathing_need_not_be_regular(bpm: float, amplitude: float, variation: float, seed: int) -> None:
    chest, starts = irregular_breathing(bpm, amplitude, variation, seed)
    stop = next(t for t in starts if t >= 60.0)
    results = analyze(SyntheticSource(lambda t: chest(min(t, stop)), duration_s=stop + 30.0, seed=seed))
    before = [r.status for t, r in results if READY <= t <= stop]
    assert before.count(Status.PERIODIC) >= 0.8 * len(before)
    # As for regular breathing: gross motion would discard the evidence.
    assert statuses(results, start=stop - 5.0) == {"periodic", "no_motion"}
    assert statuses(results, start=stop + CFG.window_s + 3.0) == {"no_motion"}


@pytest.mark.parametrize("duration", [0.5, 6.0, 10.0])
@pytest.mark.parametrize("seed", range(3))
def test_a_child_that_leaves_its_position_moves_however_slowly(seed: int, duration: float) -> None:
    # 8 px in 10 s stay far below the threshold for a movement in half a second.
    chest, _ = irregular_breathing(40.0, 2.0, 0.1, seed)

    def position(t: float) -> float:
        return chest(min(t, 40.0)) + 8.0 * min(1.0, max(0.0, (t - 40.0) / duration))

    results = analyze(SyntheticSource(position, duration_s=80.0, seed=seed))
    assert "periodic" in statuses(results, end=40.0)
    assert "gross_motion" in statuses(results, start=40.5, end=40.0 + duration + 1.0)
    assert "periodic" not in statuses(results, start=40.0 + duration + 2.0)


@pytest.mark.parametrize("amplitude", [0.3, 1.0])
def test_a_twitch_stands_out_of_strong_breathing(amplitude: float) -> None:
    chest = breathing(40.0, amplitude)
    source = SyntheticSource(lambda t: chest(t) + (6.0 if 30.0 <= t < 30.4 else 0.0), duration_s=60.0)
    results = analyze(source)
    assert statuses(results, start=READY, end=29.9) == {"periodic"}
    assert statuses(results, start=31.0, end=41.0) == {"gross_motion"}
    assert statuses(results, start=30.9 + CFG.min_window_s + 2.0) == {"periodic"}


@pytest.mark.parametrize("shift", [2.0, 3.0, -2.5])
@pytest.mark.parametrize("bpm", [25.0, 40.0, 50.0])
def test_a_movement_no_stronger_than_the_breathing_is_still_gross_motion(bpm: float, shift: float) -> None:
    # Lifted out right after strong breathing was recognised: what follows is no stop.
    moved_at = 30.0
    chest = breathing(bpm, 1.0)

    def position(t: float) -> float:
        return chest(t) if t < moved_at else chest(moved_at) + shift * min(1.0, (t - moved_at) / 0.5)

    results = analyze(SyntheticSource(position, duration_s=60.0, seed=int(bpm)))
    strongest = max(r.motion for t, r in results if t <= moved_at)
    assert strongest > CFG.gross_motion_threshold
    assert statuses(results, start=READY, end=moved_at) == {"periodic"}
    assert statuses(results, start=moved_at + 1.0, end=moved_at + 10.0) == {"gross_motion"}


@pytest.mark.parametrize("fault", ["dark", "gap", "clock set back"])
def test_strong_breathing_from_before_a_fault_proves_no_movement_after_it(fault: str) -> None:
    # The scene after the fault is still, but not where the chest was while breathing.
    analyzer = BreathingAnalyzer()
    before = analyze(SyntheticSource(breathing(40.0, 2.0), duration_s=18.0), analyzer=analyzer)
    assert before[-1][1].status is Status.PERIODIC
    end = SyntheticSource.start_ts + 18.0
    if fault == "dark":
        analyzer.add_frame(end + 0.125, np.zeros((48, 64)))
    resumed = end + {"dark": 0.25, "gap": 1.5, "clock set back": -5.0}[fault]
    after = SyntheticSource(lambda t: 6.0, duration_s=CFG.min_window_s - 1.0, start_ts=resumed)
    assert {r.reason for _, r in analyze(after, analyzer=analyzer)} == {"insufficient_data"}


def test_a_steady_shift_under_strong_breathing_is_not_excused() -> None:
    t = np.arange(0.0, 20.0, 0.125)
    blocks = np.random.default_rng(3)
    base, along, across = blocks.normal(0.0, 20.0, 64), blocks.normal(0.0, 4.0, 64), blocks.normal(0.0, 1.0, 64)
    across *= 8.0 / float(np.abs(across).mean())  # 4 % in motion_lag_s, above the threshold

    def verdicts(shift: float) -> set[bool]:
        analyzer = BreathingAnalyzer()
        for at in t:
            features = base + along * math.sin(2.0 * math.pi * 0.7 * at) + shift * across * at
            analyzer._samples.append(_Sample(float(at), features, 5.0, True, CFG.gross_motion_threshold))
        analyzer._excuse_strong_breathing()
        return {sample.gross for sample in list(analyzer._samples)[-90:]}

    assert verdicts(0.0) == {False}
    assert verdicts(1.0) == {True}


def test_large_regular_movement_is_not_breathing() -> None:
    # Regular or not: this much is a rocking child or cot.
    results = analyze(SyntheticSource(breathing(40.0, amplitude=8.0), duration_s=45.0))
    assert max(r.motion for _, r in results) > CFG.max_breathing_motion
    assert statuses(results, start=READY) == {"gross_motion"}


def test_strong_breathing_with_missing_frames_is_not_excused() -> None:
    source, analyzer = SyntheticSource(breathing(40.0, amplitude=1.0), duration_s=40.0), BreathingAnalyzer()
    count = 0
    while (frame := source.read()) is not None:
        count += 1
        # Five frames, then a hole of 0.75 s: too little to follow a breath.
        if count % 11 < 5:
            analyzer.add_frame(frame.ts, frame.image)
            assert analyzer.evaluate(frame.ts).status is not Status.PERIODIC


# --- slower than the breathing band -------------------------------------------


@pytest.mark.parametrize("amplitude", [0.1, 0.3, 0.6])
@pytest.mark.parametrize("bpm", [6.0, 8.0, 10.0, 12.0, 14.0, 15.0, 16.0, 18.0, 19.0, 20.0])
def test_slow_breathing_is_never_no_motion_and_its_stop_is(bpm: float, amplitude: float) -> None:
    stop = 45.0
    chest = breathing(bpm, amplitude)
    results = analyze(SyntheticSource(lambda t: chest(min(t, stop)), duration_s=80.0, seed=3))
    assert "no_motion" not in statuses(results, start=READY, end=stop + 5.0)
    assert statuses(results, start=stop + CFG.window_s + 3.0) == {"no_motion"}


def test_slow_movement_has_its_own_reason() -> None:
    results = analyze(SyntheticSource(breathing(8.0), duration_s=60.0))
    assert {r.reason for t, r in results if t >= CFG.window_s} == {"below_band"}


def test_breathing_that_slows_out_of_the_band_is_not_a_stop() -> None:
    def chest(t: float) -> float:
        return 0.3 * math.sin(2.0 * math.pi * (20.0 / 60.0 * min(t, 40.0) + 14.0 / 60.0 * max(0.0, t - 40.0)))

    results = analyze(SyntheticSource(chest, duration_s=110.0))
    assert statuses(results, start=READY, end=45.0) == {"periodic"}
    assert statuses(results, start=70.0) == {"unusable"}
    assert "no_motion" not in statuses(results)


@pytest.mark.parametrize("tau", [2.0, 4.0, 8.0, 15.0])
def test_settling_after_a_movement_ends_in_no_motion(tau: float) -> None:
    source = SyntheticSource(lambda t: 3.0 * math.exp(-(t - 20.0) / tau) if t >= 20.0 else 0.0, duration_s=70.0)
    results = analyze(source)
    assert statuses(results, start=21.0, end=30.0) == {"gross_motion"}
    assert statuses(results, start=20.5 + CFG.min_window_s + 2.0) == {"no_motion"}


# --- unusable, never no_motion ------------------------------------------------


def test_no_frames_is_unusable() -> None:
    result = BreathingAnalyzer().evaluate(1_000.0)
    assert (result.status, result.rate, result.reason) == (Status.UNUSABLE, None, "no_frames")


@STILL_OR_BREATHING
def test_too_little_data_is_unusable(bpm: float) -> None:
    results = analyze(SyntheticSource(breathing(bpm), duration_s=CFG.min_window_s - 0.5))
    assert len(results) >= 11
    assert statuses(results) == {"unusable"}
    assert {r.reason for _, r in results} == {"insufficient_data"}


BAD_SCENES = {
    "dark": ("too_dark", partial(SyntheticSource, brightness=5.0, contrast=2.0)),
    "saturated": ("saturated", partial(SyntheticSource, brightness=252.0, contrast=30.0)),
    "covered_lens": ("low_contrast", partial(SyntheticSource, contrast=0.5)),
    "covered_lens_with_gain_noise": ("low_contrast", partial(SyntheticSource, contrast=0.5, noise_sigma=6.0)),
    "heavy_noise": ("too_noisy", partial(SyntheticSource, noise_sigma=30.0)),
}


@STILL_OR_BREATHING
@pytest.mark.parametrize("scene", BAD_SCENES)
def test_bad_pictures_are_unusable(scene: str, bpm: float) -> None:
    reason, make_source = BAD_SCENES[scene]
    results = analyze(make_source(breathing(bpm), duration_s=40.0))
    assert len(results) == 41
    assert statuses(results) == {"unusable"}
    assert {r.reason for _, r in results} == {reason}


def test_invalid_pixels_are_unusable_and_wrong_shapes_are_rejected() -> None:
    analyzer = BreathingAnalyzer()
    frame = SyntheticSource().render(0.0)
    frame[3, 3] = np.nan
    analyzer.add_frame(1.0, frame)
    assert analyzer.evaluate(1.0).reason == "invalid_frame"
    with pytest.raises(ValueError):
        analyzer.add_frame(2.0, np.zeros((4, 4, 3)))
    with pytest.raises(ValueError):
        analyzer.add_frame(2.0, np.zeros((0, 4)))


@STILL_OR_BREATHING
def test_a_stalled_stream_turns_unusable(bpm: float) -> None:
    source = SyntheticSource(breathing(bpm), duration_s=30.0)
    analyzer = BreathingAnalyzer()
    before = analyze(source, analyzer=analyzer)[-1][1]
    assert before.status is (Status.PERIODIC if bpm else Status.NO_MOTION)
    last = source.start_ts + 30.0
    assert analyzer.evaluate(last + 1.0).status is before.status  # one late frame is tolerated
    for delay in (CFG.stale_after_s + 0.1, 5.0, 30.0, 3600.0):
        result = analyzer.evaluate(last + delay)
        check_invariants(result)
        assert (result.status, result.reason) == (Status.UNUSABLE, "stale")


def test_after_a_gap_the_old_data_is_not_reused() -> None:
    # Still scene: no_motion before the gap must not carry over to after it.
    analyzer = BreathingAnalyzer()
    assert analyze(SyntheticSource(duration_s=30.0), analyzer=analyzer)[-1][1].status is Status.NO_MOTION
    resumed = SyntheticSource(duration_s=30.0, start_ts=1_700_000_040.0, seed=1)
    results = analyze(resumed, analyzer=analyzer)
    assert statuses(results, end=CFG.min_window_s - 1.0) == {"unusable"}
    assert statuses(results, start=READY) == {"no_motion"}


def _feed(analyzer: BreathingAnalyzer, source: SyntheticSource, times: list[float]) -> list[str]:
    """Feed frames at the given times (seconds); evaluate after each. Returns the statuses."""
    seen = []
    for t in times:
        analyzer.add_frame(source.start_ts + t, source.render(t))
        result = analyzer.evaluate(source.start_ts + t)
        check_invariants(result)
        seen.append(result.status.value)
    return seen


def _irregular_times(kind: str) -> list[float]:
    rng = np.random.default_rng(0)
    if kind == "two_fps":
        return [i * 0.5 for i in range(80)]
    if kind == "bursts":  # four frames in quick succession, then nothing for most of a second
        return [s + i * 0.02 for s in range(40) for i in range(4)]
    if kind == "heavy_loss":  # 8 fps camera, 60 % of the frames lost
        return [i * 0.125 for i in range(320) if rng.random() > 0.6]
    if kind == "long_gaps":  # a 1.5 s hole every 5 s
        return [i * 0.125 for i in range(320) if (i * 0.125) % 5.0 >= 1.5]
    raise AssertionError(kind)


@STILL_OR_BREATHING
@pytest.mark.parametrize("kind", ["two_fps", "bursts", "heavy_loss", "long_gaps"])
def test_irregular_timestamps_are_unusable(kind: str, bpm: float) -> None:
    source = SyntheticSource(breathing(bpm))
    seen = _feed(BreathingAnalyzer(), source, _irregular_times(kind))
    assert len(seen) >= 80
    assert set(seen) == {"unusable"}


def test_a_camera_that_became_too_slow_shows_no_stillness() -> None:
    times = [i / 15 for i in range(13 * 15)] + [13.0 + i / 3.1 for i in range(1, 38)]
    seen = _feed(BreathingAnalyzer(), SyntheticSource(), times)
    assert "no_motion" in seen[: 13 * 15]
    # All of the latest 12 s came with fewer than 4 frames per second; the 25 s as a whole did not.
    assert set(seen[-2:]) == {"unusable"}


@pytest.mark.parametrize(
    ("config", "times"),
    [
        (
            SignalConfig(window_s=60, min_window_s=12, band_low_hz=1.5, band_high_hz=1.8, max_gap_s=6.0),
            [i / 10 for i in range(480)] + [48.0 + i * 0.27 for i in range(23)] + [59.5],
        ),
        (
            SignalConfig(window_s=60, min_window_s=3, band_low_hz=1.0, band_high_hz=2.0, min_fps=4.5, max_gap_s=5.0,
                         frozen_after_s=2.0),
            [i / 10 for i in range(560)] + [60.0],
        ),
    ],
)  # fmt: skip
def test_hardly_any_frame_at_the_end_is_unusable_not_an_error(config: SignalConfig, times: list[float]) -> None:
    analyzer, scene = BreathingAnalyzer(config), SyntheticSource()
    for t in times:
        analyzer.add_frame(scene.start_ts + t, scene.render(t))
    assert analyzer.evaluate(scene.start_ts + times[-1]).status is Status.UNUSABLE


@pytest.mark.parametrize(("shape", "noise"), [((2, 64), 40.0), ((1, 2), 3.0), ((7, 64), 3.0), ((64, 7), 3.0)])
def test_too_few_pixels_are_unusable_whatever_the_noise(shape: tuple[int, int], noise: float) -> None:
    analyzer, rng = BreathingAnalyzer(), np.random.default_rng(0)
    picture = np.linspace(40.0, 180.0, shape[0] * shape[1]).reshape(shape)
    for i in range(8 * 20):
        analyzer.add_frame(1_000.0 + i / 8, picture + rng.normal(0.0, noise, shape))
        assert analyzer.evaluate(1_000.0 + i / 8).reason == "roi_too_small"


def test_timestamps_that_jump_back_or_repeat_restart_the_analysis() -> None:
    source = SyntheticSource()
    analyzer = BreathingAnalyzer()
    times = [i * 0.125 for i in range(160)]
    assert _feed(analyzer, source, times)[-1] == "no_motion"
    assert _feed(analyzer, source, [10.0])[-1] == "unusable"  # clock jumped back
    assert _feed(analyzer, source, [10.125, 10.125])[-1] == "unusable"  # duplicate
    assert analyzer.evaluate(source.start_ts + 10.125).reason == "insufficient_data"


def test_mild_jitter_is_tolerated() -> None:
    rng = np.random.default_rng(3)
    source = SyntheticSource(breathing(40.0))
    times = [i * 0.125 + rng.uniform(-0.03, 0.03) for i in range(320)]
    analyzer = BreathingAnalyzer()
    assert set(_feed(analyzer, source, times)[int(READY * 8) :]) == {"periodic"}
    assert analyzer.evaluate(source.start_ts + times[-1]).rate == pytest.approx(40.0, abs=3.0)


@STILL_OR_BREATHING
def test_a_frozen_picture_is_unusable(bpm: float) -> None:
    source = SyntheticSource(breathing(bpm), duration_s=30.0)
    analyzer = BreathingAnalyzer()
    before = analyze(source, analyzer=analyzer)[-1][1].status
    frozen = source.render(30.0)
    seen = []
    for i in range(1, 30 * 8):
        ts = source.start_ts + 30.0 + i / 8.0
        analyzer.add_frame(ts, frozen)
        seen.append((i / 8.0, analyzer.evaluate(ts)))
    # Until the freeze is recognised the previous answer stands; then unusable.
    # (The first frozen frame still differs from the last live one.)
    recognised = CFG.frozen_after_s + 1.0 / 8.0
    assert {r.status for t, r in seen if t < recognised} == {before}
    assert {(r.status, r.reason) for t, r in seen if t >= recognised} == {(Status.UNUSABLE, "frozen")}
    if bpm:
        assert Status.NO_MOTION not in {r.status for _, r in seen}
    # Live again: the frozen stretch must not count as evidence of stillness.
    live = SyntheticSource(duration_s=10.0, start_ts=source.start_ts + 60.0, seed=5)
    assert statuses(analyze(live, analyzer=analyzer)) == {"unusable"}


def test_breathing_child_with_data_faults_is_never_no_motion() -> None:
    """Random dark, saturated, noisy, frozen and missing stretches while the child breathes."""
    kinds = ["dark", "saturated", "noisy", "frozen", "gap", "jitter"]
    total = {"periodic": 0, "unusable": 0}
    for seed in range(12):
        rng = np.random.default_rng(seed)
        bpm = float(rng.uniform(25.0, 70.0))
        source = SyntheticSource(breathing(bpm), seed=seed, noise_sigma=float(rng.uniform(1.0, 4.0)))
        faults = sorted(
            (float(rng.uniform(5.0, 110.0)), float(rng.uniform(0.3, 8.0)), str(rng.choice(kinds)))
            for _ in range(6)
        )
        analyzer = BreathingAnalyzer()
        held = None
        for i in range(120 * 8):
            t = i / 8.0
            active = {kind for start, length, kind in faults if start <= t < start + length}
            if "gap" in active:
                continue
            frame = source.render(t)
            if "dark" in active:
                frame = np.clip(frame * 0.04, 0.0, 255.0)
            if "saturated" in active:
                frame = np.clip(frame * 4.0, 0.0, 255.0)
            if "noisy" in active:
                frame = np.clip(frame + rng.normal(0.0, 35.0, frame.shape), 0.0, 255.0)
            if "frozen" in active:
                frame = held = frame if held is None else held
            else:
                held = None
            ts = source.start_ts + t + (float(rng.uniform(-0.04, 0.04)) if "jitter" in active else 0.0)
            analyzer.add_frame(ts, frame)
            result = analyzer.evaluate(ts)
            check_invariants(result)
            assert result.status is not Status.NO_MOTION, (seed, t, sorted(active), result)
            if result.status is Status.PERIODIC:
                assert result.rate == pytest.approx(bpm, abs=4.0)
            total[result.status.value] = total.get(result.status.value, 0) + 1
    # The scenario is not trivially unusable throughout, and the faults did bite.
    assert total["periodic"] > 2000 and total["unusable"] > 2000


def test_bad_frames_in_the_middle_restart_the_analysis() -> None:
    dark = (30.0, 33.0)
    source = SyntheticSource(
        breathing(40.0), duration_s=70.0, gain=lambda t: 0.04 if dark[0] <= t < dark[1] else 1.0
    )
    results = analyze(source)
    assert statuses(results, start=READY, end=29.0) == {"periodic"}
    assert {r.reason for t, r in results if dark[0] <= t < dark[1]} == {"too_dark"}
    assert statuses(results, start=dark[0], end=dark[1] + CFG.min_window_s - 1.0) == {"unusable"}
    assert statuses(results, start=dark[1] + READY) == {"periodic"}
    assert "no_motion" not in statuses(results)


# --- periodic, but not breathing ----------------------------------------------


@pytest.mark.parametrize(
    ("hz", "amplitude"), [(0.1, 0.3), (0.1, 1.0), (3.0, 0.1), (3.0, 0.3), (4.0, 0.3)]
)
def test_movement_outside_the_band_is_not_breathing(hz: float, amplitude: float) -> None:
    source = SyntheticSource(
        lambda t: amplitude * math.sin(2.0 * math.pi * hz * t), fps=10.0, duration_s=60.0
    )
    results = analyze(source)
    assert "periodic" not in statuses(results)
    assert max(r.confidence for _, r in results) < 0.5 * CFG.periodic_confidence


@pytest.mark.parametrize("hz", [0.1, 0.7, 1.0])
def test_lighting_flicker_is_not_breathing(hz: float) -> None:
    # 20 % brightness flicker of the whole ROI, also at breathing-like frequencies.
    source = SyntheticSource(
        gain=lambda t: 1.0 + 0.2 * math.sin(2.0 * math.pi * hz * t), fps=10.0, duration_s=60.0
    )
    results = analyze(source)
    assert statuses(results, start=READY) == {"no_motion"}
    assert max(r.confidence for _, r in results) < 0.5 * CFG.periodic_confidence


def test_breathing_is_still_found_under_lighting_flicker() -> None:
    source = SyntheticSource(
        breathing(40.0), gain=lambda t: 1.0 + 0.2 * math.sin(2.0 * math.pi * 0.1 * t), duration_s=50.0
    )
    for t, result in analyze(source):
        if t >= READY:
            assert result.status is Status.PERIODIC
            assert result.rate == pytest.approx(40.0, abs=3.0)


# --- precomputed motion signals -----------------------------------------------

T = np.arange(0.0, 25.0, 0.125)


@pytest.mark.parametrize("bpm", [20.0, 30.0, 45.0, 60.0, 85.0])
def test_precomputed_signal_in_band(bpm: float) -> None:
    signal = np.sin(2.0 * np.pi * bpm / 60.0 * T) + np.random.default_rng(0).normal(0.0, 0.3, T.size)
    found = estimate_periodicity(T, signal)
    assert found.rate == pytest.approx(bpm, abs=1.0)
    assert found.confidence > 0.8
    assert found.amplitude == pytest.approx(math.sqrt(0.5), rel=0.15)  # RMS of a unit sinusoid


@pytest.mark.parametrize("hz", [0.05, 0.1, 0.2, 1.7, 2.0, 3.0])
def test_precomputed_signal_out_of_band_has_no_confidence(hz: float) -> None:
    assert estimate_periodicity(T, np.sin(2.0 * np.pi * hz * T)).confidence == 0.0
    # With a breathing component added, that one is found instead.
    both = 5.0 * np.sin(2.0 * np.pi * hz * T) + np.sin(2.0 * np.pi * 0.7 * T)
    if hz < 0.15 or hz > 1.9:
        assert estimate_periodicity(T, both).rate == pytest.approx(42.0, abs=1.5)


def test_columns_moving_in_opposite_directions_do_not_cancel() -> None:
    wave = np.sin(2.0 * np.pi * 0.5 * T)
    found = estimate_periodicity(T, np.column_stack([wave, -wave]))
    assert found.rate == pytest.approx(30.0, abs=0.5)
    assert found.confidence > 0.95


def test_precomputed_signal_on_uneven_timestamps() -> None:
    t = np.sort(T + np.random.default_rng(1).uniform(-0.04, 0.04, T.size))
    assert estimate_periodicity(t, np.sin(2.0 * np.pi * 0.8 * t)).rate == pytest.approx(48.0, abs=1.0)


def test_unsuitable_precomputed_input_has_no_confidence() -> None:
    assert estimate_periodicity(T[:5], np.ones(5)).confidence == 0.0  # too short
    assert estimate_periodicity(T, np.full(T.size, 3.0)).confidence == 0.0  # constant
    assert estimate_periodicity(T[::-1], np.sin(T)).confidence == 0.0  # time runs backwards
    assert estimate_periodicity(T, np.full(T.size, np.nan)).confidence == 0.0
    assert estimate_periodicity(T[:16], np.sin(2 * np.pi * 0.5 * T[:16])).confidence == 0.0  # 2 s
