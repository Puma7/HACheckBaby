"""Synthetic single-cell phasor study. All length parameters are in mm."""

import argparse
import csv
import os
import sys
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

if __name__ == "__main__":
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["MKL_NUM_THREADS"] = "1"

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import estimators as host  # noqa: E402

C = 299_792_458_000.0  # Vacuum speed of light, mm/s
WAVELENGTH = C / 60e9
K = 4 * np.pi / WAVELENGTH
METHODS = ("wrapped_hann", "increment_hann", "increment_fit", "circle_fit")


@dataclass(frozen=True)
class Case:
    name: str
    fs: int = 20
    travel_mm: float = 0.30
    angle_deg: int = 0
    clutter: float = 0
    offset_deg: int = 0
    echo: float = 0
    delay_cycles: float = 0
    sigma: float = 0.01
    levels_per_unit: int = 1024
    tone_hz: float = 0  # zero selects seeded tone
    source: str = "target"


CASES = (
    Case("direct"),
    *(Case(f"angle_{a}", angle_deg=a) for a in (60, 80, 85, 90)),
    *(Case(f"travel_{x}", travel_mm=x) for x in (0.025, 0.08, 1, 1.8)),
    *(
        Case(f"fast_{fs}", fs=fs, travel_mm=2.25, tone_hz=1.15)
        for fs in (10, 15, 20, 25)
    ),
    *(
        Case(f"clutter_{a}_{p}", clutter=a, offset_deg=p)
        for a in (0.5, 1, 2)
        for p in (0, 90, 120, 180)
    ),
    *(
        Case(f"echo_{a}_{p}", echo=a, delay_cycles=32 + p / 360)
        for a in (0.5, 1, 2)
        for p in (0, 90, 180, 270)
    ),
    *(Case(f"noise_{s}", sigma=s) for s in (0.05, 0.20)),
    *(Case(f"coarse_{n}", levels_per_unit=n) for n in (16, 4)),
    Case("impostor", source="other"),
    Case("cancel", source="cancel"),
    Case("noise_only", source="empty"),
    *(Case(f"alias_{fs}", fs=fs, tone_hz=9.5, source="other") for fs in (10, 20, 25)),
)


def scene(case, seed):
    """One direct scatterer, static offset and optional reflected path."""
    rng = np.random.default_rng(seed)
    t = np.arange(12 * case.fs + 1) / case.fs
    f = case.tone_hz or rng.uniform(0.54, 0.625)
    start, bearing = rng.uniform(-np.pi, np.pi, 2)

    def displacement(time):
        return case.travel_mm * np.sin(2 * np.pi * f * time + start)

    phase = K * displacement(t) * np.cos(np.deg2rad(case.angle_deg))
    direct = np.exp(1j * (bearing + phase))
    if case.source == "cancel":
        # Equal amplitude, opposite initial phase, identical motion.
        direct = direct - direct
    elif case.source == "empty":
        direct = np.zeros_like(direct)
    static = case.clutter * np.exp(1j * (bearing + np.deg2rad(case.offset_deg)))
    delay = case.delay_cycles * WAVELENGTH / C
    # Extra path length in wavelengths. The reflected path sees motion
    # along a different direction, here a signed projection of -1/2.
    reflected = case.echo * np.exp(
        1j
        * (bearing - 2 * np.pi * case.delay_cycles - 0.5 * K * displacement(t - delay))
    )
    i, q = rng.normal(0, case.sigma, (2, len(t)))
    z = direct + static + reflected + i + 1j * q
    scale = case.levels_per_unit
    observed = (np.rint(z.real * scale) + 1j * np.rint(z.imag * scale)) / scale
    target = f if case.source in ("target", "cancel") else np.nan
    return t, observed, target, phase


def increments(z):
    """Principal phase differences. The missing global offset is immaterial."""
    if np.any(abs(z) == 0):
        return None
    return np.r_[0, np.cumsum(np.angle(z[1:] * np.conj(z[:-1])))]


def center(z):
    """Algebraic circle centre fit. Deliberately test bias on short arcs."""
    design = np.column_stack((2 * z.real, 2 * z.imag, np.ones(len(z))))
    beta, _, rank, _ = np.linalg.lstsq(design, abs(z) ** 2, rcond=None)
    if rank != 3:
        return None
    return z - complex(beta[0], beta[1])


@lru_cache(maxsize=8)
def basis(n):
    t = np.linspace(0, 12, n)
    return t, np.exp(-2j * np.pi * np.outer(host.GRID, t)) * np.hanning(n)


def score(t, x, refine=False):
    """Fast subset of host.estimate, checked against it by self_test."""
    if x is None or not host.valid_window(t, x, 12):
        return np.nan
    uniform, spectrum = basis(len(t))
    y = host.detrend(uniform, np.interp(uniform, t, x))
    a = abs(spectrum @ y)
    f = host.refine(t, x, host.peak(a, False)) if refine else host.peak(a)
    quality, amplitude = host.fit_scores(t, x, [f])
    if host.LOW <= f <= host.HIGH and quality[0] >= 0.40 and amplitude[0] >= 0.08:
        return f
    return np.nan


def measure(t, z):
    """No access to injected frequency, case parameters, phase or labels."""
    wrapped = np.angle(z) if np.all(abs(z) > 0) else None
    delta = increments(z)
    corrected = center(z)
    fixed = increments(corrected) if corrected is not None else None
    return (
        score(t, wrapped),
        score(t, delta),
        score(t, delta, True),
        score(t, fixed, True),
    )


def experiment(case, seeds):
    truth, readings = [], []
    wraps = overspeed = fades = 0
    for seed in range(seeds):
        t, z, target, phase = scene(case, seed)
        truth.append(target)
        readings.append(measure(t, z))
        wraps += int(np.any(abs(np.diff(np.angle(z))) > np.pi))
        overspeed += int(np.any(abs(np.diff(phase)) >= np.pi))
        fades += int(abs(z).min() < 0.10)
    ref = np.asarray(truth)
    observed = np.asarray(readings)
    positive = np.isfinite(ref)
    for i, method in enumerate(METHODS):
        rates = observed[:, i]
        accepted = np.isfinite(rates)
        paired = accepted & positive & np.isfinite(observed[:, 2])
        errors = abs(rates - ref) * 60
        valid = errors[accepted & positive]
        yield dict(
            **asdict(case),
            method=method,
            windows=seeds,
            targets=int(positive.sum()),
            wrap_windows=wraps,
            step_ge_pi=overspeed,
            fade_windows=fades,
            reported=int(accepted.sum()),
            fp=int((accepted & ~positive).sum()),
            mae=round(float(valid.mean()), 5) if valid.size else None,
            p95=round(float(np.quantile(valid, 0.95, method="inverted_cdf")), 5)
            if valid.size
            else None,
            err_gt_3=int((valid > 3).sum()),
            near_double=int((abs(rates - 2 * ref) <= 0.02).sum()),
            shared=int(paired.sum()),
            shared_mae=round(float(errors[paired].mean()), 5) if paired.any() else None,
            shared_ref_mae=round(
                float(abs(observed[paired, 2] - ref[paired]).mean() * 60), 5
            )
            if paired.any()
            else None,
        )


def self_test():
    np.testing.assert_allclose(WAVELENGTH, 4.996540966666667, rtol=1e-12)
    np.testing.assert_allclose(K * WAVELENGTH / 4, np.pi)
    t, z, f, phase = scene(Case("direct"), 0)
    np.testing.assert_array_equal(z, scene(Case("other", source="other"), 0)[1])
    np.testing.assert_array_equal(
        scene(Case("cancel", source="cancel"), 0)[1],
        scene(Case("empty", source="empty"), 0)[1],
    )
    np.testing.assert_allclose(
        increments(np.exp(1j * phase)), phase - phase[0], atol=1e-12
    )
    pure = np.exp(1j * phase)
    np.testing.assert_allclose(center(pure + 1 + 2j), pure, atol=1e-12)
    if (
        center(np.ones(40, dtype=complex)) is not None
        or increments(np.array([1, 0])) is not None
    ):
        raise AssertionError("Undefined phase or rank-deficient circle accepted")
    np.testing.assert_allclose(
        np.exp(2j * np.pi * 9.5 * t[::2]),
        np.exp(-2j * np.pi * 0.5 * t[::2]),
        atol=2e-13,
    )
    for fs in (10, 20, 25):
        t, z, f, _ = scene(Case("check", fs=fs), 0)
        x = increments(z)
        baseline = host.estimate(t, x, 12, host.Tracker())
        np.testing.assert_allclose(
            [score(t, x), score(t, x, True)],
            [baseline["hann_peak"], baseline["time_fit"]],
            atol=1e-10,
        )
        np.testing.assert_allclose(measure(t, z)[2], f, atol=0.005)


def verify(rows, seeds):
    """Regression controls on paired outputs, not hardware acceptance limits."""
    data = {(r["name"], r["method"]): r for r in rows}
    if len(data) != len(CASES) * len(METHODS):
        raise AssertionError("Missing or repeated method/case")
    for method in METHODS:
        for positive, negative in (("direct", "impostor"), ("cancel", "noise_only")):
            if data[positive, method]["reported"] != data[negative, method]["fp"]:
                raise AssertionError("Identical signals received different decisions")
    for name, key, expected in (
        ("direct", "reported", seeds),
        ("fast_10", "step_ge_pi", seeds),
        ("fast_20", "step_ge_pi", 0),
        ("clutter_2_120", "near_double", seeds),
        ("alias_10", "fp", seeds),
        ("alias_20", "fp", 0),
    ):
        if data[name, "increment_fit"][key] != expected:
            raise AssertionError(f"Revisit control {name} / {key}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--quick", action="store_true", help="2 instead of 32 seeds per scene"
    )
    parser.add_argument("--out", type=Path, help="new aggregate CSV file")
    args = parser.parse_args()
    self_test()
    seeds = 2 if args.quick else 32
    rows = [r for case in CASES for r in experiment(case, seeds)]
    verify(rows, seeds)
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=rows[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    print(
        f"NumPy {np.__version__}, {len(CASES)} cases x {seeds} seeds x {len(METHODS)} methods"
    )
    print(
        "case                 reported / errors >3 per min / false reports in method order"
    )
    print("                     " + " ".join(f"{m:>15}" for m in METHODS))
    for j in range(0, len(rows), len(METHODS)):
        print(
            f"{rows[j]['name']:20}",
            " ".join(
                f"{r['reported']:5}/{r['err_gt_3']:4}/{r['fp']:4}"
                for r in rows[j : j + len(METHODS)]
            ),
        )


if __name__ == "__main__":
    main()
