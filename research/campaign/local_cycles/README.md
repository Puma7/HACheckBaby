# How quickly can a local cycle estimate follow a change?

[Deutsch](README.de.md) · [Paired results](summary.csv) · [Signal generator](../endpoint/run.py)

**On simulated oscillations, the time since a step matters.** Three seconds after a step of ±8 cycles/min, interpolated zero crossings hit the endpoint tolerance in 64/64 cases. Only 0.4 seconds after the same step they missed all 64 while still producing numbers. These offline tests change no firmware, alert or Home Assistant state.

## Reproduce

From the repository root with Python 3.10+, NumPy 2 and a C++17 compiler. The [endpoint replay](../endpoint/replay.cpp) uses `CXX` or defaults to g++ on Linux and Clang with LLD in a Windows developer shell. The reference used Python 3.12.6, NumPy 2.2.0 and Clang 21.1.6.

~~~sh
python research/campaign/local_cycles/run.py --quick
python research/campaign/local_cycles/run.py --dev-only
python research/campaign/local_cycles/run.py --out local.csv
~~~

The full run uses development seeds 5000–5007 and separate evaluation seeds 6000–6031 at both 10 and 25 Hz. CI uses 7000–7001. Only the optional export needs a new filename. The methods, splits, comparison against E and ±2 cycles/min tolerance were fixed before evaluation.

## Measurement

Each trace ends at 12 s. Use all twelve endpoint scenarios and add a missing interval from 10 to 10.4 s on a steady trace. The native parser and DSP gate A–E and the three offline methods. The latter use A's period and the same accepted total-phase samples. They interpolate the last 5 s onto a regular grid, smooth with a 55 ms Gaussian truncated near ±120 ms, and discard incomplete edges. They abstain if the smoothed range in the last second is below 0.10 rad.

- **zeros** times one cycle from the last three linearly interpolated zero crossings. This assumes a centred signal.
- **peaks** uses three alternating quadratic extrema. Both event methods check event age and half-period lengths against A.
- **phase** scales the derivative using A's angular frequency, unwraps the angle of this pair and estimates its slope over the last 1.65 s. Weak amplitude or large fit residuals veto it.

## Held-out results

Hits count all 640 target windows including abstentions. Gains and losses compare hit status with E on identical inputs. MAE and nearest-rank P95 use absolute endpoint errors on reported windows in cycles/min. The CSV includes A–D and each scene separately.

| Method | Reports | Hits | Hit rate | Gained / lost | MAE | P95 |
|---|---:|---:|---:|---:|---:|---:|
| E | 471 | 298 | 46.56% | 0 / 0 | 2.131 | 8.063 |
| zeros | 530 | 394 | 61.56% | 132 / 36 | 1.861 | 7.862 |
| peaks | 501 | 354 | 55.31% | 124 / 68 | 2.139 | 7.783 |
| phase | 506 | 378 | 59.06% | 140 / 60 | 1.916 | 7.285 |

Zeros improved reversals from E's 25 to 63 hits per 64, but fell from 63 to 48 under impulses. Crossing tones yielded at most 15/64 hits among these four. All methods withheld on gaps. On 192 control windows the local methods withheld on noise and on all 64 clean pauses. E still produced 64 pause estimates. The local methods share an extra amplitude gate, so this comparison cannot credit the timing method alone. All reported on 64/64 unrelated oscillators identical to the target. No source identification or device timing follows from these paired, synthetic windows.

## Does the assumed zero level matter?

[Independent replay](offset.py) · [Offset results](offset.csv)

~~~sh
python research/campaign/local_cycles/offset.py --quick
python research/campaign/local_cycles/offset.py --out offsets.csv
~~~

Fresh seeds 8000–8031 (smoke 8100–8101) repeat all 13 scenes. Each receives either no adjustment, a +0.35 rad offset or a +0.035 rad/s drift starting at zero. The change precedes native processing and can affect acceptance. The replay uses the accepted suffix, including a shortened one after an impulse. Before the same crossing calculation, subtract either nothing, the latest 5 s mean, a least-squares line over 5 s or the midpoint of the latest 3 s minimum and maximum. E is the native reference. Each cell gives hits / reports on **640 target windows**.

| Method | Unchanged | Constant offset | Linear drift |
|---|---:|---:|---:|
| E | 292 / 468 | 292 / 468 | 283 / 454 |
| Raw crossings | 385 / 523 | 0 / 0 | 0 / 0 |
| Mean | 384 / 520 | 384 / 520 | 329 / 468 |
| Line | 378 / 518 | 378 / 518 | 367 / 504 |
| Midrange | 355 / 497 | 355 / 497 | 310 / 464 |

The zero reference was decisive. Removing a line gained 38 hits over removing the mean under drift but lost six with a constant offset. A short fit can absorb part of an oscillation. Every recentered variant still emitted on all 64 unrelated-source controls per condition. A silent raw method under bias shows loss of coverage. The imposed offsets are stress tests and have no calibration against a real sensor.
