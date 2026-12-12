"""Offline slope estimates. No control surface or path back to a live channel."""

import math

import numpy as np


def quadratic_phase(t, x, seed):
    """Bounded Gauss-Newton fit with a smooth taper and clipped residual weights.

    t is in seconds, centred here. Frequency and slope use cycles/s and cycles/s².
    Both solutions are scored on the same weights before deciding to extrapolate.
    """
    u = t - (t[0] + t[-1]) / 2
    z = u / (t[-1] - t[0])
    taper = 0.6 + 0.4 * np.cos(2 * np.pi * z)
    ones = np.ones_like(z)
    f0 = seed / 60
    f, k = f0, 0.0
    weight = taper

    def solve(design, y, w):
        root = np.sqrt(w)
        coef, _, rank, _ = np.linalg.lstsq(design * root[:, None], y * root, rcond=1e-8)
        return coef if rank == design.shape[1] else None

    def regress(freq, slope, w):
        phase = 2 * np.pi * (freq * u + 0.5 * slope * u**2)
        co, si = np.cos(phase), np.sin(phase)
        model = np.column_stack((ones, z, co, si))
        amp = solve(model, x, w)
        if amp is None:
            return None
        derivative = 2 * np.pi * (amp[3] * co - amp[2] * si)
        return x - model @ amp, model, derivative

    base = regress(f0, 0.0, taper)
    if base is None:
        return math.nan, 0.0
    for _ in range(6):
        result = regress(f, k, weight)
        if result is None:
            return math.nan, 0.0
        residual, model, d = result
        scale = max(0.005, 1.4826 * np.median(np.abs(residual - np.median(residual))))
        weight = taper * np.minimum(1, 1.5 * scale / np.maximum(1e-9, np.abs(residual)))
        jac = np.column_stack((model, d * u, 0.5 * d * u**2))
        step = solve(jac, residual, weight)
        if step is None:
            return math.nan, 0.0
        f += float(np.clip(step[4], -0.02, 0.02))
        k += float(np.clip(step[5], -0.015, 0.015))
        if abs(f - f0) > 0.065 or abs(k) > 0.04:
            return math.nan, 0.0
    endpoint = 60 * (f + k * u[-1])
    final = regress(f, k, taper)
    if final is None or not 20 <= endpoint <= 84:
        return math.nan, 0.0
    ref_error = np.sum(taper * base[0] ** 2)
    # A perfect seed offers no residual energy to improve on.
    gain = 1 - np.sum(taper * final[0] ** 2) / ref_error if ref_error > 1e-12 else 0.0
    return float(endpoint), float(gain)


def compare(t, x, rates):
    """F median, G agreement-only, H fitted chirp, I conditional extrapolation."""
    a, b, c, d, e = rates
    if not math.isfinite(a):
        return [math.nan] * 4
    median = float(np.nanmedian(rates))
    agreement = (
        median if np.all(np.isfinite(rates)) and np.ptp(rates) <= 1.5 else math.nan
    )
    stable = c if math.isfinite(c) else b if math.isfinite(b) else a
    chirp, gain = quadratic_phase(t, x, b if math.isfinite(b) else a)
    # A model gain alone is not evidence that the endpoint follows a ramp.
    # Require a consistent result from the same data fitted in two halves.
    follow = gain >= 0.20 and abs(chirp - e) <= 1.5 and abs(c - d) <= 0.6
    conditional = chirp if follow else stable
    return [median, agreement, chirp, conditional]
