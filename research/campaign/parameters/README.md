# How window, search radius and fit threshold interact

[Deutsch](README.de.md) · [Aggregate CSV](summary.csv) · [Firmware estimators](../../../esphome/components/checkbaby_mr60bha2/research.h)

Shortening the analysis window helped estimate a changing synthetic rate after a reversal. It also made partial cancellation harder to handle. **No setting reliably identified whether the intended source was still moving.** The comparison changes no firmware defaults or alarm logic.

## Reproduce

From the repository root, use Python 3.10+ and a C++17 compiler. `CXX` selects the executable. Defaults are `g++` on Linux and `clang++` with LLD in a Windows developer shell with MSVC and the Windows SDK. Builds are temporary. Only `--out` writes a CSV, which must be a new file.

~~~sh
python research/campaign/parameters/run.py --quick
python research/campaign/parameters/run.py --split dev
python research/campaign/parameters/run.py --split eval
python research/campaign/parameters/run.py --out parameters.csv
~~~

The full run uses 16 development seeds (1000–1015) and 32 separate evaluation seeds (4000–4031). CI uses smoke seeds 100–103. Each seed has separate 10 and 25 Hz streams, paired across scenes and settings. The grid, endpoint tolerance and short/wide comparison were fixed before evaluation. No parameter was selected on that split. Future tuning needs fresh evaluation data. The reference run used Python 3.12.6 and Clang 21.1.6 on Windows. Rounding can affect borderline decisions.

## Design

[replay.cpp](replay.cpp) feeds checksummed, synthetic UART distance and phase frames at a fixed 70 cm through a fresh firmware processor per trace. It evaluates once at 12 s. At 25 Hz the ring retains about 10.2 s. A uses the Hann/Goertzel grid and B its parabolic peak. These retain the full upstream window in all 27 settings. C and D fit sinusoids with offset and trend on the original reception times, using uniform and Hann weights respectively. E extrapolates two Hann fits to the last sample.

- C–E use the latest 6, 9 or 12 s of accepted input. The ±0.01, ±0.02 and ±0.04 Hz search radii around A become ±0.0425, ±0.085 and ±0.12 Hz in each E half. The minimum explained fraction is 0.25, 0.50 or 0.95. Defaults are 12 s, ±0.02 Hz and 0.50.
- The six target scenes are a clean off-grid tone, a jittered tone, linear ramps, quadratic rates reversing at 6 s, a neighboring tone 0.065–0.14 Hz away and a second tone nearly canceling the target at 12 s. Apart from the clean trace, these include ±15% receipt jitter relative to the sampling interval, noise, drift and a 2.2 Hz component.
- Three controls have no intended target at the endpoint. They use low-amplitude noise alone, a target stopped after 10.8 s with interference continuing, or an unrelated oscillator giving the exact same input as the jitter scene.

Checks cover the entire grid, bounded work, invalid input decisions, A/B invariance, stricter fit gates never introducing or changing a rate, and identical outputs from identical stimuli.

## Evaluation results

The table counts hits within ±2 cycles/min of the injected instantaneous endpoint across **all 384 target windows**. Withheld windows count as misses. This engineering tolerance favors E's endpoint objective on ramps. A–D primarily describe a window. MAE and nearest-rank P95 use absolute endpoint errors on reported targets in cycles/min. Controls count any rate in the 192 negative windows.

| Method | Reported | Hits | MAE | P95 | Controls with output |
|---|---:|---:|---:|---:|---:|
| A default | 368 | 226 | 2.2573 | 6.3855 | 128 |
| B default | 368 | 235 | 2.1527 | 6.1808 | 128 |
| C default | 351 | 229 | 1.9844 | 6.0898 | 128 |
| D default | 368 | 234 | 2.1510 | 6.1537 | 128 |
| E default | 355 | 268 | 1.0785 | 4.5728 | 128 |
| C short/wide | 296 | 215 | 1.2596 | 4.3536 | 128 |
| D short/wide | 299 | 214 | 1.3475 | 4.4652 | 128 |
| E short/wide | 335 | 289 | 0.9322 | 4.3795 | 114 |

Short/wide means 6 s, ±0.04 Hz, minimum 0.50. E gained 70 hits and lost 49 compared with its default. On reversals it went from 1 to 58 hits out of 64, on partial cancellation from 64 to 38. C's lower MAE came with 55 fewer reports and 14 fewer hits. On the 284 targets reported by both C settings, MAE changed by only −0.223.

**Interaction for E** with a 0.50 gate, shown as hits / reports out of 384.

| Window | ±0.01 Hz | ±0.02 Hz | ±0.04 Hz |
|---|---:|---:|---:|
| 6 s | 205 / 226 | 277 / 315 | 289 / 335 |
| 9 s | 238 / 279 | 291 / 348 | 299 / 365 |
| 12 s | 206 / 278 | 268 / 355 | 269 / 361 |

Reducing the gate to 0.25 left these counts unchanged. With 12 s and ±0.02 Hz, raising it to 0.95 reduced E to 193 hits and 256 reports. For C it cut MAE from 1.984 to 0.656 but lost 101 hits. All five defaults reported on 64/64 stopped and 64/64 unrelated-source windows, and 0/64 noise-only windows. These are endpoint observations. The replay has no alarm path, hardware timing, human data or evidence of source attribution.

The CSV contains all settings in `scene=all` and per-scene details for both comparisons. `paired` counts target windows with both the current and same-method default estimate. `delta_mae` is current minus default MAE on those pairs. `gained` and `lost` compare hit status including abstentions. Empty errors have no observations. Reused stimuli make grid cells dependent.
