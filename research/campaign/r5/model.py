"""Check R4 reports against the last portion of a fitted oscillation."""

import math

import numpy as np


def support(t, x, rate):
    """Fit on 1.4 seconds, then test 0.6 seconds without updating the fit."""
    if (
        not math.isfinite(rate)
        or not 19.8 <= rate <= 90
        or len(t) != len(x)
        or len(t) < 16
    ):
        return math.nan
    if not np.isfinite(t).all() or not np.isfinite(x).all():
        return math.nan
    u = t - t[-1]
    if u[0] > -2 or np.any((np.diff(u) <= 0) | (np.diff(u) > 0.15)):
        return math.nan
    train = (u >= -2) & (u < -0.6)
    test = u >= -0.6
    angle = np.pi / 30 * rate * u
    basis = np.column_stack((np.ones_like(u), np.sin(angle), np.cos(angle)))
    coef, _, rank, _ = np.linalg.lstsq(basis[train], x[train], rcond=None)
    amplitude = np.hypot(*coef[1:])
    if rank != 3 or amplitude < 0.042:
        return math.nan
    residual = x - basis @ coef
    # Compare against a flat continuation, including on the held-out tail.
    if np.mean(residual[train] ** 2) > 0.32 * np.var(x[train]):
        return math.nan
    if np.mean(residual[test] ** 2) > 0.50 * np.mean((x[test] - coef[0]) ** 2):
        return math.nan
    return rate
