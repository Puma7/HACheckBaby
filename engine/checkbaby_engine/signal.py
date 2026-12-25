"""Breathing-movement hint: pure signal processing (numpy only, no I/O).

Feed grayscale ROI frames with timestamps into :class:`BreathingAnalyzer` and
ask it for a :class:`Result` about once per second.

The one property everything else is built around: missing or bad data is
reported as ``unusable`` and never as ``no_motion``. ``no_motion`` is only
produced from a contiguous run of valid frames that is long enough to judge.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from typing import NamedTuple

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]
ComplexArray = npt.NDArray[np.complex128]


class Status(StrEnum):
    """Wire contract: these strings are published over MQTT."""

    PERIODIC = "periodic"
    GROSS_MOTION = "gross_motion"
    NO_MOTION = "no_motion"
    UNUSABLE = "unusable"


@dataclass(frozen=True)
class SignalConfig:
    """Thresholds. The defaults are tuned on synthetic data only."""

    window_s: float = 25.0  # longest stretch of frames that is analysed
    min_window_s: float = 12.0  # shortest contiguous stretch that may be judged
    band_low_hz: float = 0.3  # 18 breaths/min
    band_high_hz: float = 1.5  # 90 breaths/min
    min_fps: float = 4.0  # effective frame rate needed inside the stretch
    max_gap_s: float = 1.0  # a longer gap between frames restarts the analysis
    stale_after_s: float = 2.0  # newest frame older than this: unusable
    frozen_after_s: float = 5.0  # identical frames for this long: unusable
    periodic_confidence: float = 0.3  # share of in-band power in the peak above the noise floor
    peak_halfwidth_hz: float = 0.1  # tolerated wobble of the breathing rate
    min_amplitude: float = 0.02  # periodic component, % of mean brightness (RMS)
    gross_motion_threshold: float = 3.0  # block change over motion_lag_s, % of mean brightness
    motion_lag_s: float = 0.5
    max_breathing_motion: float = 25.0  # block change that even regular movement may not exceed, same unit
    below_band_low_hz: float = 0.08  # slower movement than this is drift, not breathing below the band
    dark_level: float = 16.0  # mean grey level (0..255) below this: too dark
    saturated_level: float = 250.0
    max_saturated_fraction: float = 0.25
    min_contrast: float = 3.0  # spread of block brightness, % of mean brightness
    max_noise: float = 0.08  # pixel noise sigma / mean brightness
    grid: int = 8  # blocks per axis


@dataclass(frozen=True)
class Result:
    status: Status
    rate: float | None  # breaths per minute, only when status is periodic
    confidence: float  # 0..1
    motion: float  # gross motion measure of the newest frame, % of mean brightness
    reason: str  # short cause for logs; not part of the MQTT contract
    observed_at: float | None = None  # time of the latest accepted frame, never advanced by polling


# Share of the in-band power in one common pattern that shows an irregular movement.
# Still pictures: up to 0.19 with white noise, mostly below 0.45 after compression.
IRREGULAR_SHARE = 0.5

# Amplitude of a rhythm, relative to the jumps of the picture at keyframes, up to which
# the encoder alone can make it. Still pictures: up to 0.31.
KEYFRAME_SHARE = 0.35

# Smallest ROI, in pixels per axis, in which noise can be told from movement.
MIN_SIDE = 8

# How long recognised strong breathing explains movement above the gross threshold.
BREATHING_GRACE_S = 3.0


class Periodicity(NamedTuple):
    rate: float  # breaths per minute of the dominant in-band component
    confidence: float  # share of in-band power in that component above the noise floor, 0..1
    amplitude: float  # RMS of that component, in units of the input signal
    uncertain: str = ""  # reason if the spectrum cannot support a decision


class _Positions(NamedTuple):
    """The positions the picture takes during a movement to and fro."""

    centre: FloatArray  # mean block features
    directions: FloatArray  # orthonormal, one row per direction of the movement
    reach: float  # largest distance from the centre along them

    @classmethod
    def of(cls, features: FloatArray) -> _Positions:
        centre = features.mean(axis=0)
        _, strength, directions = np.linalg.svd(features - centre, full_matrices=False)
        directions = directions[strength > 0.1 * strength[0]]
        return cls(centre, directions, float(np.linalg.norm((features - centre) @ directions.T, axis=1).max()))

    def hold(self, features: FloatArray, slack: float, limit: float) -> bool:
        """Whether every row lies within ``slack`` times the reach and at most ``limit`` beside it."""
        offset = features - self.centre
        along = offset @ self.directions.T
        beside = np.abs(offset - along @ self.directions).mean(axis=1)
        return bool(np.linalg.norm(along, axis=1).max() <= slack * self.reach and beside.max() <= limit)


class _Breathing(NamedTuple):
    """Strong breathing as it was last recognised."""

    seen_at: float
    positions: _Positions


class _Sample(NamedTuple):
    ts: float
    features: FloatArray
    motion: float
    gross: bool
    limit: float  # motion above which this frame counts as gross
    keyframe: bool = False


_NOT_PERIODIC = Periodicity(0.0, 0.0, 0.0)
_UNRESOLVED = Periodicity(0.0, 0.0, 0.0, uncertain="unresolved_spectrum")
_BAND_EDGE = Periodicity(0.0, 0.0, 0.0, uncertain="band_edge")


def _transform(t: FloatArray, x: FloatArray) -> tuple[FloatArray, ComplexArray]:
    """Frequencies and the Fourier transform of each column: even spacing, no drift, Hann window."""
    n = t.size
    grid = np.linspace(t[0], t[-1], n)
    u = np.column_stack([np.interp(grid, t, column) for column in x.T])
    ramp = np.linspace(-1.0, 1.0, n)[:, None]
    u = u - u.mean(axis=0)
    u = u - ramp * (ramp * u).sum(axis=0) / float((ramp * ramp).sum())
    window = np.hanning(n)[:, None]
    transform = np.fft.rfft(u * window, axis=0) / np.sqrt(n * float((window * window).sum()))
    return np.fft.rfftfreq(n, d=float(t[-1] - t[0]) / (n - 1)), transform


def estimate_periodicity(
    timestamps: npt.ArrayLike,
    signals: npt.ArrayLike,
    config: SignalConfig = SignalConfig(),
) -> Periodicity:
    """Dominant frequency in the breathing band of one or more motion signals.

    ``signals`` is one value per timestamp, or one row per timestamp with a
    column per signal (for example per image block). The power spectra of the
    columns are averaged, so columns that move in opposite directions do not
    cancel and the noise floor becomes smooth.

    The default ``periodic_confidence`` is only meaningful with many columns
    (the analyzer uses one per image block). With a single column the noise
    floor is ragged, and pure white noise exceeds that threshold in roughly
    one window out of eight (25 s) to one out of three (12 s).
    """
    t = np.asarray(timestamps, dtype=np.float64)
    x = np.asarray(signals, dtype=np.float64)
    if x.ndim == 1:
        x = x[:, None]
    n = t.size
    if n < 8 or x.shape[0] != n or not np.all(np.diff(t) > 0) or not np.all(np.isfinite(x)):
        return _UNRESOLVED
    span = float(t[-1] - t[0])
    freqs, transform = _transform(t, x)
    # Scaled so that the bins of a sinusoid add up to its variance.
    power = 2.0 * (np.abs(transform) ** 2).mean(axis=1)
    band = np.flatnonzero((freqs >= config.band_low_hz) & (freqs <= config.band_high_hz))
    if band.size < 3 or band[0] == 0 or band[-1] >= power.size - 1:
        return _UNRESOLVED
    # A dominant high-frequency vibration is not quiet evidence. Ignore slow
    # baseline drift caused by settling after a movement. A resolved in-band
    # peak can coexist with an unrelated high-frequency tone.
    strongest = int(np.argmax(power[1:])) + 1
    if (
        strongest > band[-1] + 1
        and power[strongest] > 40.0 * float(power[band].max())
        and power[strongest] > max(0.2 * float(power[1:].sum()), config.min_amplitude ** 2)
    ):
        return _UNRESOLVED
    band_power = float(power[band].sum())
    k = int(band[np.argmax(power[band])])
    if band_power <= 0.0:
        return _NOT_PERIODIC
    # A true in-band sinusoid can round to the first bin *outside* the band.
    # Fit the Hann peak on both sides before deciding where its centre lies.
    edge = k == band[0] or k == band[-1]
    if edge:
        k = k - 1 + int(np.argmax(power[k - 1 : k + 2]))
        if k <= 0 or k + 1 >= power.size or power[k - 1] > power[k] or power[k + 1] > power[k]:
            return _UNRESOLVED if power[k] > band_power else _NOT_PERIODIC
    half = max(2, int(np.ceil(config.peak_halfwidth_hz * span)))
    peak_bins = band[(band >= k - half) & (band <= k + half)]
    peak = float(power[peak_bins].sum())
    freq = float((freqs[peak_bins] * power[peak_bins]).sum()) / peak
    # Only what stands out above the noise floor counts; the median bin is the floor.
    excess = max(0.0, peak - peak_bins.size * float(np.median(power[band])))
    if edge and excess >= max(config.periodic_confidence * band_power, config.min_amplitude ** 2):
        left, centre, right = np.log(np.maximum(power[k - 1 : k + 2], np.finfo(float).tiny))
        curvature = left - 2 * centre + right
        if curvature >= 0:
            return _UNRESOLVED
        freq = float((k + 0.5 * (left - right) / curvature) * freqs[1])
        # A few hundredths of a bin of uncertainty remain at a Hann peak.
        margin = 0.04 * freqs[1]
        if not config.band_low_hz + margin <= freq <= config.band_high_hz - margin:
            return _BAND_EDGE
    return Periodicity(60.0 * freq, min(1.0, excess / band_power), float(np.sqrt(excess)))


def _sinusoid(t: FloatArray, features: FloatArray, hz: float) -> tuple[FloatArray, FloatArray]:
    """Least-squares fit of a periodic movement on top of a linear drift.

    Returns (what the oscillation explains, what is left), one column per block.
    """
    phase = 2.0 * np.pi * hz * (t - t.mean())
    drift = np.column_stack([np.ones(t.size), np.linspace(-1.0, 1.0, t.size)])
    q, _ = np.linalg.qr(np.column_stack([drift, np.cos(phase), np.sin(phase)]))
    detrended = features - q[:, :2] @ (q[:, :2].T @ features)
    explained = q[:, 2:] @ (q[:, 2:].T @ features)
    return explained, detrended - explained


def _oscillation(t: FloatArray, features: FloatArray, hz: float) -> float:
    """RMS of a sinusoid of this frequency above what noise alone would explain."""
    explained, rest = _sinusoid(t, features, hz)
    noise = 2.0 * float((rest * rest).mean()) / max(1, t.size - 4)
    return float(np.sqrt(max(0.0, float((explained * explained).mean()) - 2.0 * noise)))


def moves_below_band(t: FloatArray, features: FloatArray, config: SignalConfig) -> bool:
    """Whether a regular movement slower than the breathing band is still going on.

    Settling after a movement is slow too, but it has no cycle of its own: it
    fits best at the lowest frequency on offer. A movement that has ended is
    missing from the most recent ``min_window_s``.
    """
    slowest = 0.5 * config.below_band_low_hz
    candidates = np.arange(slowest, config.band_low_hz + 1e-9, 0.2 / float(t[-1] - t[0]))
    found = [_oscillation(t, features, float(hz)) for hz in candidates]
    best = int(np.argmax(found))
    if candidates[best] < config.below_band_low_hz:
        return False
    recent = t >= t[-1] - config.min_window_s
    going_on = _oscillation(t[recent], features[recent], float(candidates[best]))
    return min(found[best], 2.0 * going_on) >= 2.0 * config.min_amplitude


def moves_irregularly(t: FloatArray, features: FloatArray, config: SignalConfig) -> bool:
    """Whether the picture moves as one in the breathing band, without a steady rhythm.

    A chest moves all blocks in step, whatever its rhythm: one pattern across
    the blocks holds most of the in-band power. Sensor noise and the artefacts
    of video compression differ from block to block. The power alone does not
    tell them apart: a compressed still picture has far more of it in the band
    than above, because the encoder carries its errors from frame to frame.
    What little its keyframes change in step stays below the amplitude limit.
    """
    freqs, transform = _transform(t, features)
    band = transform[(freqs >= config.band_low_hz) & (freqs <= config.band_high_hz)]
    strengths = np.linalg.svd(np.concatenate([band.real, band.imag]), compute_uv=False) ** 2
    amplitude = float(np.sqrt(2.0 * strengths[0] / features.shape[1]))  # RMS, as in estimate_periodicity
    return float(strengths[0]) > IRREGULAR_SHARE * float(strengths.sum()) and amplitude > 3.0 * config.min_amplitude


def comes_from_keyframes(
    t: FloatArray,
    features: FloatArray,
    keyframes: npt.NDArray[np.bool_],
    found: Periodicity,
    config: SignalConfig = SignalConfig(),
) -> bool:
    """Whether the rhythm that was found may be the encoder pulsing, not the child.

    Every keyframe is encoded afresh. At a low bitrate the picture jumps a
    little each time, which is periodic at the keyframe rate and its harmonics,
    or at multiples of half that rate if the encoder alternates between two.
    Such a rhythm is weak for the size of the jumps. Breathing at the same rate
    moves the picture between the keyframes as well, and is stronger.

    With many seconds between two keyframes some multiple is close to every rate.
    What tells weak breathing from the encoder then is what is left without the jumps.
    """
    at = np.flatnonzero(keyframes)
    pulse = keyframes[1:]  # the changes that lead to a keyframe
    if at.size < 2 or pulse.all():
        return False
    keyframe_rate = 60.0 * (at.size - 1) / float(t[at[-1]] - t[at[0]])
    multiple = 0.5 * max(1, round(2.0 * found.rate / keyframe_rate))
    if abs(found.rate - multiple * keyframe_rate) > 60.0 / float(t[-1] - t[0]):
        return False
    steps = np.diff(features, axis=0)
    change = (steps**2).mean(axis=1)
    jump = float(np.sqrt(max(0.0, change[pulse].mean() - change[~pulse].mean())))  # RMS beyond an ordinary frame
    if found.amplitude >= KEYFRAME_SHARE * jump:
        return False
    steps[pulse] = 0.0
    between = np.vstack([np.zeros_like(features[:1]), np.cumsum(steps, axis=0)])
    # Still pictures: up to 0.6 of the limit. Breathing keeps most of its strength.
    return _oscillation(t, between, found.rate / 60.0) < config.min_amplitude


def _measure(frame: FloatArray, config: SignalConfig) -> tuple[FloatArray | None, float, str]:
    """Return (block features, expected noise in the motion measure, fault).

    Features are block brightness in percent of the frame's mean brightness,
    which removes exposure and lighting changes that hit the whole ROI.
    """
    if not np.all(np.isfinite(frame)):
        return None, 0.0, "invalid_frame"
    mean = float(frame.mean())
    if mean <= 0.0 or mean < config.dark_level:
        return None, 0.0, "too_dark"
    if float((frame >= config.saturated_level).mean()) > config.max_saturated_fraction:
        return None, 0.0, "saturated"
    height, width = frame.shape
    if min(height, width) < MIN_SIDE:
        # Too few pixels to measure the noise, and noise would pass for movement.
        return None, 0.0, "roi_too_small"
    # Median of a Laplacian-like filter: responds to pixel noise, hardly to
    # image structure. For white noise of sigma s the filter output has
    # sigma 6 s.
    laplace = (
        4.0 * frame[1:-1, 1:-1]
        - 2.0 * (frame[:-2, 1:-1] + frame[2:, 1:-1] + frame[1:-1, :-2] + frame[1:-1, 2:])
        + (frame[:-2, :-2] + frame[:-2, 2:] + frame[2:, :-2] + frame[2:, 2:])
    )
    noise = 1.4826 * float(np.median(np.abs(laplace))) / 6.0 / mean
    if noise > config.max_noise:
        return None, 0.0, "too_noisy"
    rows = np.linspace(0, height, min(config.grid, height) + 1).astype(np.intp)
    cols = np.linspace(0, width, min(config.grid, width) + 1).astype(np.intp)
    sums = np.add.reduceat(np.add.reduceat(frame, rows[:-1], axis=0), cols[:-1], axis=1)
    areas = np.outer(np.diff(rows), np.diff(cols))
    features = np.asarray((100.0 / mean) * (sums / areas).ravel(), dtype=np.float64)
    if float(features.std()) < config.min_contrast:
        # Nothing in the picture that could show a movement (lens covered,
        # blank wall, fog of noise): absence of motion would mean nothing.
        return None, 0.0, "low_contrast"
    # Mean absolute difference of two block means that differ only by noise.
    noise_motion = 100.0 * noise * 2.0 / float(np.sqrt(np.pi * areas.mean()))
    return features, noise_motion, ""


class BreathingAnalyzer:
    """Sliding-window analysis of ROI frames. Not thread-safe."""

    def __init__(self, config: SignalConfig | None = None) -> None:
        self.config = config or SignalConfig()
        self._samples: deque[_Sample] = deque()
        self._last_ts: float | None = None
        self._fault = ""
        self._previous: FloatArray | None = None
        self._same_since: float | None = None
        self._breathing: _Breathing | None = None

    def reset(self) -> None:
        self._samples.clear()
        self._last_ts = self._previous = self._same_since = self._breathing = None
        self._fault = ""

    def add_frame(self, ts: float, frame: npt.ArrayLike, *, keyframe: bool = False) -> None:
        """Add one grayscale frame (2-D, grey levels 0..255) taken at ``ts`` seconds."""
        try:
            self._add_frame(ts, frame, keyframe)
        except Exception:
            self.reset()
            raise

    def _add_frame(self, ts: float, frame: npt.ArrayLike, keyframe: bool) -> None:
        if not np.isfinite(ts):
            raise ValueError("frame timestamp must be finite")
        image = np.asarray(frame, dtype=np.float64)
        if image.ndim != 2 or image.size == 0:
            raise ValueError("frame must be a non-empty 2-D grayscale array")
        cfg = self.config
        last = self._last_ts
        if last is not None and not 0.0 < ts - last <= cfg.max_gap_s:
            # Gap, duplicate or clock jump: never bridge it.
            self._forget_samples()
            self._previous = self._same_since = None
        features, noise_motion, self._fault = _measure(image, cfg)
        self._last_ts = ts  # used for gaps and frozen runs only
        if features is not None:
            # A live sensor always has some noise. Frames that stay identical
            # mean a frozen picture, which says nothing about the child.
            if self._previous is None or not np.array_equal(features, self._previous):
                self._same_since = None
            elif self._same_since is None:
                self._same_since = last
            self._previous = features
            if self._same_since is not None and ts - self._same_since >= cfg.frozen_after_s:
                features, self._fault = None, "frozen"
        if features is None:
            self._forget_samples()
            return
        if self._samples and self._samples[-1].features.shape != features.shape:
            self._forget_samples()
        motion, reference = 0.0, None
        if self._samples:
            reference = self._samples[0]
            for sample in reversed(self._samples):
                if sample.ts <= ts - cfg.motion_lag_s:
                    reference = sample
                    break
            motion = float(np.abs(features - reference.features).mean())
        limit = max(cfg.gross_motion_threshold, 5.0 * noise_motion)
        gross = motion > limit
        if reference is not None and (seen := self._recent_breathing(ts, features)) is not None:
            gross = _is_more_than_breathing(seen, features, features - reference.features, limit)
        self._samples.append(_Sample(ts, features, motion, gross, limit, keyframe))
        while self._samples[0].ts < ts - cfg.window_s:
            self._samples.popleft()

    def _forget_samples(self) -> None:
        """Start anew. Where breathing moved the picture before says nothing about what follows."""
        self._samples.clear()
        self._breathing = None

    def evaluate(self, now: float) -> Result:
        """Judge the frames seen so far, as of ``now`` (same clock as the frames)."""
        cfg = self.config
        if self._last_ts is None:
            return _unusable("no_frames")
        if self._fault or not self._samples:
            return _unusable(self._fault or "no_frames")
        observed_at = self._samples[-1].ts
        if not 0 <= now - observed_at <= cfg.stale_after_s:
            return _unusable("stale")
        self._excuse_strong_breathing()
        samples = list(self._samples)
        motion = samples[-1].motion
        last_gross = max((i for i, s in enumerate(samples) if s.gross), default=-1)
        run = samples[last_gross + 1 :]
        if not run or run[-1].ts - run[0].ts < cfg.min_window_s:
            if last_gross >= 0:
                # Moving, or settled so recently that breathing cannot be judged yet.
                return Result(Status.GROSS_MOTION, None, 0.0, motion, "gross_motion", observed_at)
            return _unusable("insufficient_data")
        ts = np.array([s.ts for s in run])
        if not _regular(ts, cfg):
            return _unusable("irregular_timestamps")
        features = np.stack([s.features for s in run])
        found = estimate_periodicity(ts, features, cfg)
        # The latest min_window_s on their own: what is still going on.
        i = max(0, int(np.searchsorted(ts, ts[-1] - cfg.min_window_s, side="right")) - 1)
        judged = _regular(ts[i:], cfg)
        recent = estimate_periodicity(ts[i:], features[i:], cfg) if judged else _UNRESOLVED
        faded = i > 0 and not recent.uncertain and recent.confidence < cfg.periodic_confidence
        if found.uncertain == "band_edge" and faded and recent.amplitude < cfg.min_amplitude:
            # A decaying peak from motion that ended many seconds ago can drift
            # across a boundary. Only an independently quiet, complete recent
            # window can resolve that case. An ongoing edge tone stays uncertain.
            found = recent
        if found.uncertain:
            return _unusable(found.uncertain)
        if found.confidence >= cfg.periodic_confidence and found.amplitude >= cfg.min_amplitude:
            if not comes_from_keyframes(ts, features, np.array([s.keyframe for s in run]), found, cfg):
                return Result(Status.PERIODIC, found.rate, found.confidence, motion, "periodic", observed_at)
            # Breathing that ended fades from the window until only the pulses
            # are left. Nothing else is periodic any more by then.
            if not faded or recent.amplitude >= cfg.min_amplitude:
                return _unusable("keyframes")
        if not judged:
            # Too few frames lately to say that nothing moves.
            return _unusable("irregular_timestamps")
        if moves_below_band(ts, features, cfg):
            return _unusable("below_band")
        if moves_irregularly(ts[i:], features[i:], cfg):
            return _unusable("irregular")
        return Result(Status.NO_MOTION, None, found.confidence, motion, "no_motion", observed_at)

    def _recent_breathing(self, ts: float, features: FloatArray) -> _Positions | None:
        """Where strong breathing moved the picture, if it was recognised a moment ago."""
        seen = self._breathing
        if seen is None or ts - seen.seen_at > BREATHING_GRACE_S or seen.positions.centre.shape != features.shape:
            return None
        return seen.positions

    def _excuse_strong_breathing(self) -> None:
        """Take back "gross" where breathing in the band explains it all.

        The closer the camera and the faster the child breathes, the sooner
        breathing alone exceeds the fixed threshold. No two breaths are alike,
        so no fixed oscillation has to fit. But breathing returns to the same
        positions again and again: each third of the latest ``min_window_s``
        has to stay within the positions of the other two. A jerk, a turn or
        a drift reaches positions that the rest never had, and remains gross
        motion.
        """
        cfg = self.config
        stretch: list[_Sample] = []
        for sample in reversed(self._samples):
            stretch.insert(0, sample)
            if stretch[-1].ts - sample.ts >= cfg.min_window_s:
                break
        else:
            return
        ordinary = max(cfg.gross_motion_threshold, min(s.limit for s in stretch))
        strongest = max(s.motion for s in stretch)
        if not ordinary < strongest <= cfg.max_breathing_motion:
            return
        ts = np.array([s.ts for s in stretch])
        if not _regular(ts, cfg):
            return
        features = np.stack([s.features for s in stretch])
        found = estimate_periodicity(ts, features, cfg)
        if found.uncertain or found.confidence < cfg.periodic_confidence:
            return
        thirds = np.array_split(features, 3)
        ranges = [_Positions.of(third) for third in thirds]
        for i, positions in enumerate(ranges):
            if not all(positions.hold(third, 1.3, ordinary) for k, third in enumerate(thirds) if k != i):
                return
        self._breathing = _Breathing(stretch[-1].ts, _Positions.of(features))
        for i in range(-len(stretch), 0):
            self._samples[i] = self._samples[i]._replace(gross=False)


def _is_more_than_breathing(seen: _Positions, features: FloatArray, moved: FloatArray, limit: float) -> bool:
    """Whether a child that was just breathing strongly has moved in another way.

    Strong breathing goes on, or it ends. Either way the picture stays within
    the positions it had while breathing. A child that turns or is lifted out
    leaves them, however slowly.
    """
    if not seen.hold(features[None, :], 1.25, limit):
        return True
    beside = moved - (seen.directions @ moved) @ seen.directions
    return float(np.abs(beside).mean()) > limit


def _regular(ts: FloatArray, cfg: SignalConfig) -> bool:
    gaps = np.diff(ts)
    span = float(ts[-1] - ts[0])
    undersampled = float(gaps[gaps > 0.5 / cfg.band_high_hz].sum())
    return (ts.size - 1) / span >= cfg.min_fps and undersampled <= 0.1 * span


def _unusable(reason: str) -> Result:
    return Result(Status.UNUSABLE, None, 0.0, 0.0, reason)
