# Embedded estimator replay

[Deutsch](README.de.md) · [Separate offline study](../README.md)

[benchmark.cpp](benchmark.cpp) feeds synthetic, checksummed distance and phase frames to the [firmware parser and DSP](../../esphome/components/checkbaby_mr60bha2/mr60bha2_dsp.h) on a PC. Only an accepted phase decision starts the [diagnostic sweep](../../esphome/components/checkbaby_mr60bha2/research.h). There are no human recordings, device connections or alarm decisions.

## Run from the repository root

Use Python 3.10+ and a C++17 compiler. The script uses the Python standard library and builds in a temporary directory. `CXX` selects the compiler executable. The default is `g++` on Linux and `clang++` with LLD in a Windows developer shell with MSVC and the Windows SDK.

~~~sh
python research/embedded/run.py
python research/embedded/run.py --out embedded-windows.csv
~~~

The optional export requires a new file. It includes withheld windows, status, slice count, injected centre and end frequencies and rates in cycles/min. A missing rate is `nan`.

## What is paired

Each scene uses 240 deterministic seeds at both 10 and 25 Hz. The same seeds are reused across scenes. Twelve seconds at 10 Hz give 121 samples. At 25 Hz the ring retains the last 256, spanning about 10.2 seconds. `centre` refers to the midpoint of the retained physical samples. A 70 cm distance and a 0.32 rad sine at 27–76 cycles/min at the midpoint model a single oscillating source.

- **clean** has no added noise. **jitter** adds receipt-time jitter up to 8% of one period between samples, noise, drift and a 2.15 Hz tone.
- **neighbor** adds a second tone 0.101 Hz above the target to the jitter scene.
- **rising** and **falling** use the jitter scene with a linear rate change of ±1 cycle/min per second.

A uses the 0.02 Hz Hann/Goertzel grid and B its parabolic peak. C and D fit a sinusoid with offset and linear trend to reception times, with uniform and Hann weights respectively. E fits each half with Hann weights and extrapolates to the last sample. Defaults are 12 s, ±0.02 Hz for C/D, ±0.085 Hz for E and 0.5 minimum explained fraction. A–D primarily describe the window. E targets its endpoint.

## Host results

Windows, Clang 21.1.6, Python 3.12.6. MAE is mean absolute error in cycles/min on reported windows. P95 uses nearest rank. Shared MAE compares endpoint errors on the 2,321 windows where all five reported. The last column compares accepted estimates with a separate 16-iteration double-precision ternary search of the same objective.

| Method | Reported / 2,400 | Centre MAE | End MAE | End P95 | Shared end MAE | Max search difference |
|---|---:|---:|---:|---:|---:|---:|
| A | 2,391 | 0.419 | 2.513 | 6.286 | 2.542 | — |
| B | 2,391 | 0.188 | 2.395 | 6.025 | 2.434 | — |
| C | 2,321 | 0.091 | 2.351 | 6.046 | 2.351 | 0.00426 |
| D | 2,391 | 0.187 | 2.394 | 6.023 | 2.433 | 0.00209 |
| E | 2,387 | 2.760 | 0.580 | 3.714 | 0.547 | 0.09039 |

E benefits from deliberately linear ramps. With a neighboring tone its largest endpoint error was **5.69 cycles/min**. C withheld 74 of the 480 neighboring-tone cases. A low error can reflect selective reporting. The script checks bounded work (≤168 steps) and search differences (≤0.02 for C/D and ≤0.15 for E) on this fixture. These are software regression limits. Compiler rounding can affect borderline results.

All windows contain a target. This replay cannot measure false positives on absent targets, determine the origin of motion, validate a breathing-movement hint or establish timing on an ESP32-C6. Board timing, UART delays, independent references and controlled interference still require separate testing.

