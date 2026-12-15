"""Offline competition between phase displacement and frequency change."""

import math

import numpy as np

K = np.pi / 30


def reference(t, x, prior):
    """Fit drift, fundamental and harmonic before the last 2 seconds."""
    early = (t >= -8) & (t < -2)
    u = t[early]
    rates = prior + np.arange(-40, 41) / 4
    rates = rates[(rates >= 19.8) & (rates <= 90)]
    a = K * rates[:, None] * u
    design = np.stack(
        [
            np.ones_like(a),
            np.broadcast_to(u, a.shape),
            np.sin(a),
            np.cos(a),
            np.sin(2 * a),
            np.cos(2 * a),
        ],
        axis=-1,
    )
    trans = design.transpose(0, 2, 1)
    coefs = np.linalg.solve(trans @ design, trans @ x[early, None])
    loss = np.mean(((design @ coefs)[:, :, 0] - x[early]) ** 2, axis=1)
    best = loss.argmin()
    beta = coefs[best, :, 0]
    if loss[best] > 0.032**2 or np.hypot(*beta[2:4]) < 0.15:
        return None
    return rates[best], beta


def compete(t, x, prior, fallback):
    """Only alter existing R3 reports. No intervention time or label input."""
    if not math.isfinite(fallback):
        return math.nan
    if (
        len(t) < 56
        or len(t) != len(x)
        or not 19.8 <= prior <= 90
        or not np.isfinite(t).all()
        or not np.isfinite(x).all()
        or np.any((np.diff(t) <= 0) | (np.diff(t) > 0.15))
        or t[-1] - t[0] < 7
    ):
        return fallback
    t = t - t[-1]
    fit = reference(t, x, prior)
    if fit is None:
        return fallback
    rate, (dc, slope, sn, cs, hs, hc) = fit
    u = t[t >= -2]
    y = x[t >= -2] - dc - slope * u
    recent = u >= -0.8
    # In a low-energy tail require coherent movement after trimming one impulse.
    v = y[recent]
    if np.quantile(abs(v), 0.8) < 0.13:
        wave = np.sin(K * rate * u[recent] + np.arctan2(cs, sn))
        keep = np.arange(len(v)) != abs(v).argmax()
        w, z = wave[keep], v[keep]
        gain = (w @ z) / max(1e-8, w @ w)
        if gain < 0.035 or np.mean((z - gain * w) ** 2) > 0.035**2:
            return math.nan
        return fallback

    def loss(offset):
        a = K * rate * u + offset
        pred = sn * np.sin(a) + cs * np.cos(a) + hs * np.sin(2 * a) + hc * np.cos(2 * a)
        return np.mean((y - pred) ** 2, axis=-1)

    elapsed = np.maximum(0, u + np.arange(2, 21)[:, None] / 10)
    changes = np.arange(-14, 15)[:, None, None]
    steps = loss(K * changes * elapsed)
    i, j = np.unravel_index(steps.argmin(), steps.shape)
    shift = np.arange(-32, 33)[:, None, None] / 20
    # Both short ramps and instantaneous displacements are alternatives.
    cost = min(
        loss(shift * (elapsed > 0)).min(),
        loss(shift * np.minimum(1, elapsed / 0.3)).min(),
    )
    best = min(cost, steps[i, j])
    change = (
        0 if cost <= steps[i, j] or best > 0.75 * steps[14, 0] else changes[i, 0, 0]
    )
    # Spend the extra parameter only on a poor fit and a large improvement.
    if best > 0.026**2:
        jumps = np.arange(-14, 15, 2)[:, None, None, None]
        offsets = np.arange(-8, 9)[None, :, None, None] / 10
        mixed = loss(K * jumps * elapsed + offsets * (elapsed > 0))
        if mixed.min() < 0.60 * best:
            change = jumps[np.unravel_index(mixed.argmin(), mixed.shape)[0], 0, 0, 0]
            best = mixed.min()
    if best > 0.034**2:
        return fallback
    candidate = rate + change
    if candidate * -t[0] < 150 or (90 - candidate) * -t[0] < 60 or candidate < 19.8:
        return fallback
    return candidate
