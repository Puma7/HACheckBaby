# Offline comparison of motion frequencies

[Deutsch](README.de.md)

[R2 and R4 under finite service schedules](campaign/deadlines/README.md)

[Model comparison and bench limits](../docs/development/radar-lab.md)

[R5 tests stops, restarts and attribution with two movement sources](campaign/r5/README.md).

[R4 tracks returning reports after stops and challenges the adaptive estimator](campaign/r4/README.md).

[R3 tests rapid frequency changes, weak signals, competing sources, reflections and a separate ESP32-C6 diagnostic](campaign/r3/README.md).

[R2 compares adaptive selection and weak signals](campaign/adaptive/README.md). [R1](campaign/README.md) includes actual DSP replay, interference, control parameters, stops, controller timing and alternatives to frequency-domain estimates. All data are synthetic.

This experiment asks which method estimates the **current frequency of a simulated oscillation** when samples arrive unevenly, the source changes or a second tone is present. It supplies no measurements to Home Assistant, a device or an alert rule. The model contains one phase channel, no distance information and no heart-rate reference. It cannot establish the cause of motion or validate a breathing-movement hint.

## Reproduce from the repository root

Use a separate Python environment. The reference run used Python 3.12.6 and NumPy 2.2.0 on Windows. The smoke test can use a compatible NumPy 2.x wheel for the CI Python version. No SciPy, device, network input or recordings are required.

~~~sh
python -m pip install "numpy==2.2.0"
python -m unittest discover -s research -p "test_*.py"
python research/benchmark.py --quick
python research/benchmark.py --out synthetic-run
~~~

The quick run uses seed 0 for 363 windows. The full run uses 0–7 for 2,904 windows. Supply a **new** directory for each export or omit `--out` for terminal output only. [benchmark.py](benchmark.py) writes `windows.csv` (40,656 method observations, including abstentions) and `summary.csv` (168 method/scenario aggregates, including totals). In raw data, `nan` denotes a missing target or a withheld estimate in the respective column. Undefined summary statistics are empty. Floating-point libraries can change the last digits and borderline decisions.

## Compare exported Lab Records offline

Run `python research/records.py history.csv` with a UTF-8 Home Assistant history export for **one** Lab Record entity (CSV `state` column), or pass a text file with one raw state per line. This separate tool needs only Python. To try it locally, save the following synthetic line as `sample.txt` and run `python research/records.py sample.txt`.

~~~text
v1,123,12.000,I,7,12.00,0.0200,0.500,121,12.000,30.000,29.900,30.250,nan,nan,0.9000,nan,nan,195
~~~

Mask 7 enables A, B and C. B differs from A by −0.100 and C by +0.250 cycles/min. The reader groups by profile, mask, window, search radius and fit threshold. It reports abstentions per enabled method and signed and absolute mean differences only for pairs in the same row. A is a comparator without a known true rate. With A disabled there are no pairs. These counts describe exported rows only, including any repeats. They cannot establish availability over time or accuracy. The reader counts `off`, `waiting`, `unknown` and `unavailable` separately. Invalid records are excluded and produce a nonzero exit code. Keep exports private and outside version control.

## Full run

Of 1,632 windows with a target at the endpoint, **coverage** counts the ones that produced a rate. MAE and nearest-rank P95 refer to absolute error in cycles/min on those reported windows. Shared MAE uses only the 684 positive windows that all 14 methods accepted. FP counts any estimate in the 1,272 windows with no target at the endpoint. A lingering rate after a stop counts even if earlier samples still contain the tone. These are counts of overlapping windows, not independent events. None of the numbers is an alarm statistic.

| Host method | Reports (coverage) | MAE | P95 | Shared MAE | FP |
| --- | ---: | ---: | ---: | ---: | ---: |
| `hann_grid` | 1399 (85.72 %) | 1.96 | 8.93 | 0.63 | 448 |
| `hann_peak` | 1401 (85.85 %) | 1.81 | 9.41 | 0.44 | 448 |
| `time_fit` | 1401 (85.85 %) | 1.63 | 8.85 | 0.34 | 448 |
| `hann_fit` | 1401 (85.85 %) | 1.81 | 9.40 | 0.44 | 448 |
| `two_halves` | 921 (56.43 %) | 0.86 | 7.06 | 0.56 | 405 |
| `kaiser` | 1401 (85.85 %) | 1.79 | 9.36 | 0.43 | 448 |
| `blackman_harris` | 1397 (85.60 %) | 1.89 | 9.49 | 0.48 | 448 |
| `multitaper` | 1158 (70.96 %) | 1.51 | 8.07 | 0.37 | 371 |
| `autocorrelation` | 1396 (85.54 %) | 1.70 | 8.25 | 0.43 | 448 |
| `kalman` | 1392 (85.29 %) | 1.88 | 9.43 | 0.44 | 448 |
| `morlet` | 1043 (63.91 %) | 0.97 | 7.02 | 0.50 | 399 |
| `music` | 1397 (85.60 %) | 1.81 | 8.61 | 0.56 | 448 |
| `esprit` | 1397 (85.60 %) | 1.71 | 8.82 | 0.40 | 448 |
| `vmd` | 1218 (74.63 %) | 2.19 | 8.62 | 1.34 | 340 |

- `time_fit` reduced absolute error compared with `hann_peak` on 997 of 1,401 paired positive outputs and increased it on 404. With a nearby second tone, their MAEs were 0.23 and 0.78 over 264 reported windows each. With a modulated target both lagged badly at 5.30 and 5.69. Better frequency precision alone did nothing to reduce their 448 false positives.
- `two_halves` appears more accurate in its own subset, yet reported only 24 of 264 modulated windows. Only one such window survived the intersection across all methods. Compare coverage and scenario breakdowns before using either MAE.
- For `hann_peak`, 264 reports came from an indistinguishable impostor, 88 from aliasing and 96 from the history after a stop. A single-channel frequency fit cannot separate two identical traces by origin. At 10 Hz, 9.5 Hz aliases to 0.5 Hz before any estimator sees it. The model assumes this component can reach the sampler. The actual module's filtering is unknown.

## Paired design

Each trace lasts 32 s at 10, 20 or 25 Hz. Each method sees the same trailing 12 s every 2 s from 12 to 32 s, without future samples or labels. Instantaneous target frequency at the endpoint is the reference, so changes expose latency. The oscillator integrates the frequency in time to keep phase continuous. The simulated sensor samples regularly. Receipt stamps have uniform jitter within ±8% of one period, fixed at even seconds to align endpoints. The seed is reused across scenarios at each sample rate.

| Scenario | Intervention |
| --- | --- |
| `steady` | Uniform initial rate 0.52–1.02 Hz, random phase, amplitude 0.32 model radians, Gaussian noise σ = 0.022 and drift 0.004/s |
| `irregular`, `step` | Add sinusoidal rate modulations of 0.085 and 0.037 Hz with periods 17 and 7 s, or a +0.16 Hz step at 16 s |
| `neighbor` | Add a second tone 0.101 Hz above the target with amplitude 0.14 |
| `weak`, `gap` | Drop amplitude to 0.04 from 16 s, or remove all samples from 15 through 16 s. The target persists in both cases |
| `stopped` | Replace signal by noise at 16 s, remove target from then on |
| `colored_noise`, `fast_tone`, `alias` | No target. Use exponentially filtered noise, a 2.15 Hz tone or a 9.5 Hz tone |
| `impostor` | Same samples as `steady`, declared to originate entirely from another source |

## Candidate methods

[estimators.py](estimators.py) extends the earlier five-way signal experiment. These are independent float64 models. They retain all input points and use their own acceptance test. They do **not** execute firmware code or reproduce its buffers, precision, status logic or UART protocol. See the [C++ comparison](embedded/README.md) for a separate experiment that runs the embedded implementation.

Windows must have finite, increasing data, span 12 ± 0.15 s and end within the last 0.15 s. Gaps must be 0.01–0.15 s and the average rate at least 8 Hz. Uniform-grid methods interpolate linearly, then remove a straight line. The search band is 0.34–1.40 Hz. Each candidate must explain at least 40% of the energy remaining after linear detrending in a joint, unweighted sinusoidal fit on receipt times, with amplitude at least 0.08. These arbitrary simulation thresholds favour sinusoidal models. A rejected estimate stays missing.

| Methods | Computation |
| --- | --- |
| `hann_grid`, `hann_peak` | Direct Fourier magnitudes on a 0.02 Hz grid with a symmetric Hann window. The second method interpolates a parabola around the local maximum |
| `time_fit`, `hann_fit` | Joint fit of offset, trend, sine and cosine on receipt times. Refine within ±0.02 Hz of the coarse peak on 21 points plus interpolation. The second weights squared residuals by Hann |
| `two_halves` | Two Hann-weighted fits within ±0.085 Hz, extrapolated from half-window centres to the last sample |
| `kaiser`, `blackman_harris`, `multitaper` | Interpolated peak using Kaiser β = 6, four-term Blackman–Harris or mean power of the first three orthonormal [DPSS tapers](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.windows.dpss.html) with NW = 2 |
| `autocorrelation` | Normalize each lag by the overlapping vector norms. Require best local peak ≥ 0.55 and interpolate the first peak within 0.08 of that best value |
| `kalman` | Track accepted Hann peaks with a constant-velocity frequency model, measurement σ = 0.01 Hz, acceleration σ = 0.003 Hz/s². Recheck fitted quality. Missing values or gaps over 2.5 s reset the state |
| `morlet` | One Morlet-like slice of the available history, Gaussian envelope centred 2.5 s back with σ = 0.8/f, normalized by window sum |
| `music`, `esprit` | Two-dimensional signal subspace from a 2.5 s delay embedding. Estimate one sinusoid by spectral search or shift invariance |
| `vmd` | [Variational mode decomposition](https://ww3.math.ucla.edu/camreport/cam13-22.pdf), equations 29–30 adapted to Hz, three mirror-padded modes, zero dual step, at most 40 sweeps. Select the most energetic in-band centre |

Before considering any firmware change, freeze thresholds and repeat on held-out seeds and independently timed mechanical targets. Include two moving reflectors, empty scenes, multipath and measured sampling gaps. Record recovery time, stale readings, memory and runtime on the actual board. Preserve abstention throughout. These experiments provide no evidence for use as a safety or medical monitor.
