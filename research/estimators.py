"""Candidate frequency estimators for synthetic phase traces. No hardware or HA I/O.

This independent, float64 comparison does not reproduce firmware thresholds or
identify the source of a vibration. All frequencies inside this module are Hz.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np

LOW, HIGH = 0.34, 1.40
GRID = np.arange(16, 72) * 0.02  # includes one extra bin on each side
METHODS = (
    "hann_grid",
    "hann_peak",
    "time_fit",
    "hann_fit",
    "two_halves",
    "kaiser",
    "blackman_harris",
    "multitaper",
    "autocorrelation",
    "kalman",
    "morlet",
    "music",
    "esprit",
    "vmd",
)


def detrend(t, x):
    u = t - t.mean()
    return x - x.mean() - u * (u @ x) / (u @ u)


@lru_cache(maxsize=12)
def dpss(n, nw=2.0, count=3):
    """Dominant discrete prolate spheroidal sequences via concentration matrix."""
    if not 1 <= count <= n or not 0 < nw < n / 2:
        raise ValueError("invalid DPSS parameters")
    index = np.arange(n)
    width = 2 * nw / n
    kernel = width * np.sinc(width * np.subtract.outer(index, index))
    _, vectors = np.linalg.eigh(kernel)
    return vectors[:, -count:][:, ::-1].T


@lru_cache(maxsize=12)
def tapers(n):
    phase = 2 * np.pi * np.arange(n) / (n - 1)
    bh = (
        0.35875
        - 0.48829 * np.cos(phase)
        + 0.14128 * np.cos(2 * phase)
        - 0.01168 * np.cos(3 * phase)
    )
    return np.vstack([np.hanning(n), np.kaiser(n, 6), bh, dpss(n)])


def parabolic(y, i):
    """Offset of a bounded, concave local maximum in grid steps."""
    left, top, right = y[i - 1 : i + 2]
    curvature = 2 * top - left - right
    if curvature <= 0 or top < max(left, right):
        return 0.0
    return float((right - left) / (2 * curvature))


def peak(y, interpolate=True):
    i = 1 + np.argmax(y[1:-1])
    offset = parabolic(y, i) if interpolate else 0
    return GRID[i] + offset * 0.02


def fit_scores(t, x, frequencies, hann=False):
    """Fit offset, trend and quadratures jointly at every candidate frequency.

    Regress both sinusoids and x on the offset and trend first, retaining
    the sine-cosine cross term. Return the explained residual fraction and
    amplitude. Use the actual observed times, without interpolation.
    """
    u = (t - t[0]) / (t[-1] - t[0])
    w = 0.5 - 0.5 * np.cos(2 * np.pi * u) if hann else np.ones_like(u)
    w /= w.sum()
    u -= w @ u
    slope = w * u / (u @ (w * u))

    def remove_line(a):
        return a - np.outer(a @ w, np.ones_like(u)) - np.outer(a @ slope, u)

    phase = 2 * np.pi * np.outer(frequencies, t - t[0])
    c, s = remove_line(np.cos(phase)), remove_line(np.sin(phase))
    v = remove_line(x[None, :])[0]
    cc, ss, cs = (c * c) @ w, (s * s) @ w, (c * s) @ w
    yc, ys = c @ (w * v), s @ (w * v)
    determinant = cc * ss - cs * cs
    divisor = np.where(determinant > 1e-12, determinant, np.inf)
    a, b = (ss * yc - cs * ys) / divisor, (cc * ys - cs * yc) / divisor
    fraction = (a * yc + b * ys) / max(float((v * v) @ w), 1e-12)
    return np.clip(fraction, 0, 1), np.hypot(a, b)


def refine(t, x, start, hann=False, radius=0.02):
    frequencies = np.linspace(max(LOW, start - radius), min(HIGH, start + radius), 21)
    scores, _ = fit_scores(t, x, frequencies, hann)
    i = int(np.argmax(scores))
    correction = parabolic(scores, i) if 0 < i < len(scores) - 1 else 0
    return frequencies[i] + correction * (frequencies[1] - frequencies[0])


def extrapolate(t, x, start):
    """Line through rates at the centres of two halves, projected to the end."""
    (ta, tb), (xa, xb) = np.array_split(t, 2), np.array_split(x, 2)
    a = refine(ta, xa, start, True, 0.085)
    b = refine(tb, xb, start, True, 0.085)
    ma, mb = (ta[0] + ta[-1]) / 2, (tb[0] + tb[-1]) / 2
    return b + (b - a) * (t[-1] - mb) / (mb - ma)


def correlation(y, fs):
    """First near-best positive local maximum of overlap-normalized correlation."""
    lag = np.arange(int(np.ceil(fs / LOW)) + 2)
    sums = np.r_[0, np.cumsum(y * y)]
    power = sums[len(y) - lag] * (sums[-1] - sums[lag])
    rho = np.correlate(y, y, "full")[len(y) - 1 + lag] / np.sqrt(
        np.maximum(power, 1e-16)
    )
    possible = np.flatnonzero((rho[1:-1] >= rho[2:]) & (rho[1:-1] > rho[:-2])) + 1
    possible = possible[(possible >= fs / HIGH - 0.5) & (possible <= fs / LOW + 0.5)]
    if not len(possible) or rho[possible].max() < 0.55:
        return np.nan
    i = possible[rho[possible] >= rho[possible].max() - 0.08][0]
    return fs / (i + parabolic(rho, i))


def subspace(y, fs):
    """Rank-two embedding, one real sinusoid, with MUSIC and ESPRIT estimates."""
    width = round(2.5 * fs)
    h = np.lib.stride_tricks.sliding_window_view(y, width)
    _, vectors = np.linalg.eigh(h.T @ h)
    q = vectors[:, -2:]
    steering = np.exp(2j * np.pi * np.outer(GRID, np.arange(width) / fs))
    projection = np.sum(abs(steering @ q) ** 2, axis=1)
    music = peak(1 / np.maximum(width - projection, 1e-12))
    shift = np.linalg.lstsq(q[:-1], q[1:], rcond=None)[0]
    poles = np.linalg.eigvals(shift)
    esprit = (
        abs(np.angle(poles[0])) * fs / (2 * np.pi) if np.iscomplex(poles[0]) else np.nan
    )
    return music, esprit


def vmd(y, fs):
    """Three-mode variational decomposition in the denoising limit (no dual step).

    Follow Dragomiretskiy & Zosso, equations 29/30, using Hz and a finite
    work budget. Report the strongest in-band centre, no reconstructed signal.
    """
    padded = np.pad(y, len(y) // 2, mode="reflect")
    hz = np.fft.rfftfreq(len(padded), 1 / fs)
    residual = np.fft.rfft(padded)
    centres = np.array([0.55, 1.10, 2.10])
    modes = np.zeros((3, len(hz)), dtype=complex)
    scale = np.vdot(residual, residual).real
    if scale < 1e-12:
        return np.nan
    for _ in range(40):
        diff = 0.0
        for i in range(len(centres)):
            residual += modes[i]
            updated = residual / (1 + 80 * (hz - centres[i]) ** 2)
            delta = updated - modes[i]
            diff += np.vdot(delta, delta).real
            modes[i] = updated
            residual -= updated
            power = np.abs(updated) ** 2
            if power.sum() > 1e-12:
                centres[i] = (hz @ power) / power.sum()
        if diff < 1e-7 * scale:
            break
    energy = (np.abs(modes) ** 2).sum(axis=1)
    energy[(centres < LOW) | (centres > HIGH)] = 0
    return centres[np.argmax(energy)] if energy.max() > 0 else np.nan


class Tracker:
    """Constant-velocity Kalman filter. Missing measurements erase the track."""

    def __init__(self):
        self.last = None

    def observe(self, at, frequency):
        if not np.isfinite(frequency):
            self.last = None
            return np.nan
        if self.last is None or not 0 < at - self.last <= 2.5:
            self.x = np.array([frequency, 0.0])
            self.p = np.diag([0.01**2, 0.02**2])
        else:
            dt = at - self.last
            model = np.array([[1.0, dt], [0.0, 1.0]])
            g = np.array([dt**2 / 2, dt])
            self.x = model @ self.x
            self.p = model @ self.p @ model.T + 0.003**2 * np.outer(g, g)
            gain = self.p[:, 0] / (self.p[0, 0] + 0.01**2)
            self.x += gain * (frequency - self.x[0])
            self.p -= np.outer(gain, self.p[0])
        self.last = at
        return float(self.x[0])


def valid_window(t, x, at):
    if t.ndim != 1 or t.shape != x.shape or len(t) < 96 or not np.isfinite(at):
        return False
    if not np.isfinite(t).all() or not np.isfinite(x).all():
        return False
    dt = np.diff(t)
    return (
        0 <= at - t[-1] <= 0.15
        and 11.85 <= t[-1] - t[0] <= 12.15
        and dt.min() >= 0.01
        and dt.max() <= 0.15
        and dt.mean() <= 1 / 8
    )


def estimate(t, x, at, tracker):
    """Candidate rates in Hz on a 12 s window. NaN denotes abstention."""
    result = dict.fromkeys(METHODS, np.nan)
    if not valid_window(t, x, at):
        tracker.observe(at, np.nan)
        return result

    # Uniform-grid methods retain all input points. No reduction to 128 samples.
    n = len(t)
    times = np.linspace(t[0], t[-1], n)
    fs = (n - 1) / (times[-1] - times[0])
    y = detrend(times, np.interp(times, t, x))
    spectrum = np.exp(-2j * np.pi * np.outer(GRID, times - times[0]))
    amplitudes = np.abs(spectrum @ (tapers(n) * y).T)
    start = peak(amplitudes[:, 0], False)
    result["hann_grid"] = start
    result["hann_peak"] = peak(amplitudes[:, 0])
    result["time_fit"] = refine(t, x, start)
    result["hann_fit"] = refine(t, x, start, True)
    result["two_halves"] = extrapolate(t, x, start)
    result["kaiser"] = peak(amplitudes[:, 1])
    result["blackman_harris"] = peak(amplitudes[:, 2])
    result["multitaper"] = peak(np.mean(amplitudes[:, 3:] ** 2, axis=1))
    result["autocorrelation"] = correlation(y, fs)
    result["music"], result["esprit"] = subspace(y, fs)
    result["vmd"] = vmd(y, fs)

    # A single causal slice of a Morlet-like transform. Recent estimates cost
    # more variance. Unit coherent gain keeps candidate amplitudes comparable.
    z = np.outer(GRID, times - (times[-1] - 2.5))
    envelope = np.exp(-0.5 * (z / 0.8) ** 2)
    result["morlet"] = peak(abs((spectrum * envelope) @ y) / envelope.sum(axis=1))

    # A common *quality* check is independent of which peak estimator is tested.
    # It cannot establish the origin of a strong periodic signal.
    candidates = np.array(list(result.values()))
    scores, amps = fit_scores(t, x, np.nan_to_num(candidates))
    for name, f, score, amp in zip(METHODS, candidates, scores, amps):
        if not (LOW <= f <= HIGH and score >= 0.40 and amp >= 0.08):
            result[name] = np.nan
    value = tracker.observe(at, result["hann_peak"])
    if LOW <= value <= HIGH:
        quality, amplitude = fit_scores(t, x, [value])
        if quality[0] >= 0.40 and amplitude[0] >= 0.08:
            result["kalman"] = value
    if not np.isfinite(result["kalman"]):
        tracker.observe(at, np.nan)
    return result
