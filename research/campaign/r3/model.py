"""An offline change-point model for recent frequency steps in total phase."""

import math

import numpy as np


def early_fit(t, x, prior):
    """Fit the pre-change baseline, drift and tone on a fixed early section."""
    best = None
    loss = math.inf
    for rate in prior + np.arange(-12, 12.01, 0.5):
        if not 19.8 <= rate <= 90:
            continue
        angle = (2 * np.pi / 60) * rate * t
        design = np.column_stack((np.ones_like(t), t, np.sin(angle), np.cos(angle)))
        coeff, _, rank, _ = np.linalg.lstsq(design, x, rcond=None)
        if rank != 4:
            continue
        residual = x - design @ coeff
        mse = np.mean(residual**2)
        if mse < loss:
            loss = mse
            best = rate, coeff
    if best is None or loss > 0.03**2 or np.hypot(*best[1][2:]) < 0.15:
        return None
    return best


def piecewise(t, x, prior, fallback):
    """Replace a reported R2 rate only on evidence of a phase-continuous step."""
    if not math.isfinite(fallback):
        return math.nan
    if (
        len(t) != len(x)
        or len(t) < 56
        or not 19.8 <= prior <= 90
        or not np.isfinite(t).all()
        or not np.isfinite(x).all()
        or np.any((np.diff(t) <= 0) | (np.diff(t) > 0.15))
        or t[-1] - t[0] < 7
    ):
        return fallback
    t = t - t[-1]
    early = (t >= -7) & (t < -2.6)
    fit = early_fit(t[early], x[early], prior)
    if fit is None:
        return fallback
    rate, (dc, slope, sn, cs) = fit
    u = t[t >= -2.6]
    y = x[t >= -2.6] - dc - slope * u
    # Search an off-grid set of break times. The straight extrapolation (zero
    # change) competes with the step and is included in the same loss surface.
    changes = np.arange(-14, 15, dtype=float)
    ages = np.arange(15, 256, 10) / 100
    elapsed = np.maximum(0, ages[:, None] + u)
    phase = (2 * np.pi / 60) * (rate * u + changes[:, None, None] * elapsed)
    square = (y - sn * np.sin(phase) - cs * np.cos(phase)) ** 2
    loss = square.mean(axis=2)
    i, j = np.unravel_index(loss.argmin(), loss.shape)
    candidate = rate + changes[i]
    if (
        abs(changes[i]) < 4
        or not 19.8 <= candidate <= 90
        or (90 - candidate) * (-t[0]) < 60
        or candidate * (-t[0]) < 150
        or loss[i, j] > 0.75 * loss[len(changes) // 2, 0]
        or loss[i, j] > 0.035**2
        or square[i, j, u >= -0.2].mean() > 0.045**2
    ):
        return fallback
    return candidate
