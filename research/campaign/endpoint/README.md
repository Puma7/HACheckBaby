# Frequency at the last sample

[Deutsch](README.de.md) · [Plan](../PLAN.md) · [Controller replay](replay.cpp) · [Offline alternatives](models.py) · [Data](results.csv)

On the main held-out set, E had the most estimates within ±2 cycles/min of the final frequency. It returned 99 fewer estimates than H or I. The lead of six or seven hits over those methods is too small to recommend a new controller algorithm. **All nine methods reported a rate for every pause and every substituted source.**

## Reproduce

From the repository root with Python 3.10+, NumPy 2.x and a C++17 compiler run `python research/campaign/endpoint/run.py --out endpoint-new.csv`. The output path must be new. Without `--out` the program only prints summary rows. Use `--dev-only` for development or `--quick` for smoke seeds 400–401. The [code before evaluation](https://github.com/Puma7/HACheckBaby/tree/b9759482a77586ece77c5099197dcc01ee358c40/research/campaign/endpoint) was fixed before running evaluation indices 1000–1047. An exact-seed guard added afterwards prevents a gain of 100% on zero residual. The CSV remained byte-identical on the reference host.

## Inputs and comparison

Each 12 s window contains one artificial 70 cm distance and total phase channel sampled at 10 or 25 Hz. The controller's 256-point ring retains 12 or about 10.2 seconds. Nominal frequency ranges from 34 to 68 cycles/min. A 0.32 rad sine receives 0.016 rad Gaussian noise and up to 8.5% reception-time jitter, with endpoint times fixed. The same source parameters and noise are reused within matched comparisons. Initial development used 16 seed groups. The held-out 48 groups each contribute two sampling rates and the same seven positive cases.

- Main cases cover constant frequency, a linear ramp of either sign, reversal, an 8 cycles/min step three seconds before the end, nearby interference, amplitude modulation and four impulses.
- The separate challenge crosses a second frequency through the target or delays the step until 0.4 s before the end. Each case contributes 96 windows.
- Controls include noise, a signal that stopped 1.2 s earlier, and a different source producing exactly the same samples as the steady target. This last distinction exists only in the labels. The software cannot infer it.

A–E use the actual controller [sweep](../../../esphome/components/checkbaby_mr60bha2/research.h). F–I are offline and require a successful native comparison. Failed gates stay in the denominator. The offline inputs use the selected suffix of total phase, without wraps in these traces.

| Method | Calculation | Reports / 672 | Hits / 672 | Reported MAE | Challenge hits / 192 |
| --- | --- | ---: | ---: | ---: | ---: |
| A | Hann and Goertzel grid | 632 | 348 | 2.889 | 3 |
| B | Interpolated peak | 632 | 349 | 2.771 | 1 |
| C | Uniform time fit | 561 | 340 | 2.177 | 1 |
| D | Tapered time fit | 632 | 349 | 2.769 | 1 |
| E | Two half-window fits extrapolated to the end | 533 | 432 | 0.928 | 14 |
| F | Median of finite estimates A–E | 632 | 350 | 2.725 | 1 |
| G | Median only if all five are present within a band of 1.5/min | 309 | 291 | 0.294 | 0 |
| H | Robust quadratic phase fit | 632 | 425 | 1.382 | 16 |
| I | Conditional extrapolation | 632 | 426 | 2.075 | 6 |

H fits offset, trend, sine and cosine using phase `2π(f u + k u²/2)` for centred time u. Six bounded Gauss–Newton iterations reweight residuals. The endpoint is `60(f + k u_end)`. I uses H only if weighted residual energy improves by at least 20% over a fixed B seed (A if missing), H and E agree within 1.5/min and C and D agree within 0.6/min. Otherwise it uses the first available of C, B, A. The gain also includes frequency refinement and cannot establish a slope by itself.

## Interpretation

The CSV reports mean absolute error and nearest-rank P95 on published estimates only. The common A column gives the error of A on each method's paired support. The main hit fraction counts all windows with a target including abstentions. A 0.00001/min allowance covers float rounding. For the difference in hit fractions versus A, bootstrap 4,000 samples of whole seed groups with replacement using seed 815. E improves by 12.50 percentage points with a 95% percentile interval of 9.23–15.77. This describes this generator and case mix. Sampling at two rates does not double independent evidence. The two challenge scenarios are excluded from the main comparison.

On linear ramps H hit 96/96 and E 71/96. On reversals H hit 24/96 and E 43/96. On the late step every method missed all 96 values. Low conditional error, high agreement and apparent continuity can all hide a wrong or old estimate. Keep experimental results disconnected from alarms.

