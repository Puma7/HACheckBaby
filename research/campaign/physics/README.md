# When a reflection doubles the apparent frequency

[Deutsch](README.de.md) · [Run the experiment](run.py) · [Full aggregates](results.csv)

In the synthetic case `clutter_2_120`, a **stationary** reflection turns a single sinusoidal displacement into a phase trace dominated by twice its frequency. Both incremental phase methods reported the doubled rate in **32 of 32 windows**. Even the weakest complex magnitude stayed above 0.10 throughout. A strong return and two agreeing estimators can still be misleading.

This is a numerical counterexample in one unresolved range cell. It assumes ideal access to complex I/Q samples. The MR60BHA2 UART channel, gain, antialias filtering, internal tracking, clock and conversion to phase are outside the model. There is no evidence here that the device provides these I/Q samples or that this pattern survives its signal chain. No people, recordings, firmware or medical endpoints are involved.

## Reproduce

From the repository root with Python and NumPy 2.x (reference run Python 3.12.6, NumPy 2.2.0 on Windows) use the following commands.

~~~sh
python research/campaign/physics/run.py --quick
python research/campaign/physics/run.py
python research/campaign/physics/run.py --out physics-new.csv
~~~

Both runs assert wavelength, phase recovery, circle geometry, alias equivalence, agreement with [the host estimators](../../estimators.py) on control inputs, and selected failure cases. The short run uses seeds 0–1. The full run uses 0–31, giving 47 cases × 32 windows × 4 methods = 6,016 estimates. Only `--out` writes an aggregate file and requires a fresh path. Numerical libraries may change borderline outcomes.

## Physical assumptions

Use [the SI speed of light](https://physics.nist.gov/cuu/Constants/Value/c.html) and an assumed 60 GHz carrier. The wavelength is 4.99654 mm. A monostatic return travels out and back, so a radial displacement of 1 mm changes its phase by about 2.515 radians. Following the ideal [complex signal and static-offset model](https://pmc.ncbi.nlm.nih.gov/articles/PMC9781610/), sum the phasors **before** computing an angle.

$$
x(t)=a\sin(2\pi f t+\varphi),\qquad p(t)=4\pi x(t)/\lambda
$$

$$
z(t)=e^{i\beta}\!\left[e^{i p(t)\cos\theta}
 + C e^{i\chi}
 + M e^{-i(2\pi D + p(t-\tau)/2)}\right]+\eta(t).
$$

- The direct amplitude is one. Angle θ relates motion to the line of sight. Default peak displacement a is 0.30 mm, θ = 0°, with 12 s sampled at 20 Hz including both endpoints. Each seed selects a rate in 0.54–0.625 Hz (`tone_hz=0` in the CSV), motion phase φ and return phase β uniformly. Methods see the same samples. Cases reuse seeds. This is a designed sweep, not a population sample.
- Static clutter has relative amplitude C and offset χ. The optional echo has amplitude M, extra path length D wavelengths, delay τ = Dλ/c and an assumed signed projection of −½. A value of D = 32.25 gives an extra quarter cycle relative to 32. No path loss or antenna pattern is inferred. C and M vary independently of the geometry.
- Add independent Gaussian noise to I and Q (σ = 0.01 by default) and round each to multiples of 1/1024 without clipping. Separate cases change angle, displacement, sample rate, noise, quantization, static offset or echo. All settings are columns of the CSV.

The derivative of the measured phase at zero displacement with only a static reflector and θ = 0° is

$$
\left.\frac{d}{dp}\arg(e^{ip}+Ce^{i\chi})\right|_{p=0}
=\frac{1+C\cos\chi}{1+2C\cos\chi+C^2}.
$$

At C = 2 and χ = 120° the numerator vanishes while the denominator equals three. The first nonzero change is quadratic, so a sine generates a constant component and a second harmonic. In contrast, C = 1 and χ = 180° makes the denominator vanish. These two failure modes require different checks.

## Paired results

Counts below are **reported windows / windows with absolute error above 3 cycles/min**, out of 32 in each row. This illustrative cutoff has no operational meaning.

| Case | Wrapped Hann | Increment Hann | Increment fit | Circle fit |
| --- | ---: | ---: | ---: | ---: |
| 0.30 mm, direct | 29 / 0 | 32 / 0 | 32 / 0 | 32 / 0 |
| 0.30 mm, 85° | 0 / 0 | 0 / 0 | 0 / 0 | 7 / 0 |
| 1.80 mm, direct | 0 / 0 | 32 / 0 | 32 / 0 | 32 / 0 |
| 2.25 mm, 1.15 Hz, 10 Hz sampling | 6 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Same, 15 Hz sampling | 6 / 0 | 32 / 0 | 32 / 0 | 32 / 0 |
| Static C = 2, χ = 120° | 31 / 31 | 32 / 32 | 32 / 32 | 32 / 0 |
| Echo M = 1, D = 32.5 | 31 / 0 | 0 / 0 | 0 / 0 | 32 / 0 |
| Noise σ = 0.20 | 25 / 0 | 32 / 0 | 32 / 0 | 8 / 0 |

1. `wrapped_hann` feeds the principal angle directly to the interpolated Hann peak as a deliberately naive control. `increment_hann` first sums the principal angles of successive products `z[k] * conj(z[k−1])`. This handles branch crossings under the single-return model when true steps remain below π in magnitude. A step of λ/4 in radial displacement reaches that limit. Noise and cancellation can break the model earlier.
2. `increment_fit` refines the coarse Hann peak by fitting trend, sine and cosine on the same incremental phase. All methods use the host 0.34–1.40 Hz band, amplitude ≥ 0.08 rad and explained fraction ≥ 0.40. These gates are illustrative.
3. `circle_fit` first estimates a centre by least squares on I² + Q² = 2uI + 2vQ + b and subtracts u + iv before the same incremental fit. A rank-deficient fit or undefined phase yields no estimate. It corrects a constant translation in ideal I/Q. Short noisy arcs produce biased centres. In the 120° case MAE falls from 35.19 to 0.003 cycles/min, yet in the high-noise case coverage falls from 32/32 to 8/32. A phase-only stream lacks the magnitude needed for this correction.

## What is observable?

The `impostor` source exactly repeats the direct motion under a different label. An equal, opposing moving phasor in `cancel` produces the identical samples as `noise_only`. The incremental fit reports 32/32 in the first pair and 1/32 in the second pair, irrespective of label. A 9.5 Hz nuisance sampled at 10 Hz produces 32/32 false reports for that method, compared with 0/32 at 20 or 25 Hz. The experiment assumes no prefilter. A second independent measurement is needed to adjudicate physically indistinguishable sources.

In the CSV, `reported` counts all finite rates, `fp` counts reports without an injected target. MAE and nearest-rank P95 refer only to reported target windows, in cycles/min. Empty means undefined. `shared` pairs each method with `increment_fit` on accepted target windows, with the two MAEs in that order. `near_double` counts estimates within 0.02 Hz of twice the target. Window diagnostics count any principal-angle jump above π, true direct phase step at least π, or magnitude below 0.10 (`wrap_windows`, `step_ge_pi`, `fade_windows`). The true step is simulation-only. None of these diagnostics changes a decision.

Next test an independently measured mechanical oscillator and move a fixed reflector through several phase offsets. Measure what reaches the actual UART before considering any estimator change. No mounting or safety recommendation follows from this sweep.
