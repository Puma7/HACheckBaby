# Can a second oscillator be distinguished from a harmonic?

[Deutsch](README.de.md) · [Full results](aggregate.csv)

**A dedicated field can still contain a copy of the primary signal's harmonic.** With no secondary oscillator and 0.06 rad of this deliberately injected interference, the firmware reported a secondary frequency in 96 of 96 windows. Both matching controls without the injection reported zero in 96. This demonstrates a failure mode of the estimator. It does not measure how often a physical module exhibits crosstalk.

## Reproduce

From the repository root with Python 3.10+ and a C++17 compiler on PATH, run any of the following. The default compiler is g++ on Linux and clang++ with LLD in a Windows developer shell. Set `CXX` to select another compiler.

```sh
python research/campaign/harmonics/run.py --quick
python research/campaign/harmonics/run.py
python research/campaign/harmonics/run.py --out results.csv
```

Only `--out` persists a file. The temporary host program feeds checksummed range and phase frames to the repository's [C++ processor](../../../esphome/components/checkbaby_mr60bha2/mr60bha2_dsp.h). Each window starts with a fresh processor and the default profile. Checks cover parser counters, occupancy, status, accounting, tolerance boundaries, clean and negative controls. The 954-window quick run uses one centre and phase indices 0 and 4. The full run has 7,590 windows in 480 groups. The checked-in CSV was generated with Clang 21.1.6 on Windows. Floating-point details can vary by build.

## Injection model

Each 12 s window contains 121 or 241 evenly timed samples at 10 or 20 Hz. Range is fixed at 70 cm. Total phase contains up to three sinusoids. The dedicated breathing field is zero.

| Component | Frequency | Peak amplitude |
|---|---|---|
| Fundamental | Centre divided by order 2, 3 or 4 | 0.50 rad |
| Harmonic | Centre at 2.16 or 2.52 Hz | 0 or 0.10 rad |
| Secondary | Centre plus −180, −50, 0, +50 or +180 mHz | 0, 0.01, 0.04 or 0.14 rad |

Percentages in the CSV refer to 0.50 rad. For index `j = 0…7`, the fundamental starts at `0.31 j` rad. The harmonic starts at that phase times the order. The secondary adds `0.43 + 2π j / 8` rad to the harmonic phase. Each normal group contains two centres and eight phase pairs. Six single-window controls with order zero cover flat input and a secondary alone. All six were rejected.

The `mixed` path sets the heart-phase field to zero. The `separate` path supplies the secondary plus a 3.91 Hz, 0.006 rad dither to keep that field active even without a secondary. The `leaky` path adds 60% of the harmonic amplitude to the same field. It is only run with a harmonic present.

## Matched comparison

Filter the CSV to `harmonic_pct = 20`, `secondary_pct > 0` and `delta_mhz ≠ 0`. Each path then has exactly 1,152 windows. A hit is a frequency match within 20 mHz, allowing 0.01 mHz extra for float32 grid accumulation. A matching frequency alone cannot establish source identity.

| Path | Hit | Withheld | Wrong near harmonic | Other wrong |
|---|---:|---:|---:|---:|
| Mixed | 256 | 896 | 0 | 0 |
| Separate | 768 | 384 | 0 | 0 |
| Leaky | 456 | 35 | 660 | 1 |

The leaky path missed all 384 weakest secondary tones by reporting the harmonic. At 0.04 rad it matched 72 times, withheld 35 and returned 277 wrong frequencies. At 0.14 rad it matched all 384. Removing the harmonic from total phase increased mixed-path hits from 256 to 384 in the corresponding 1,152 windows. These are counts on a designed grid of artificial oscillators, with neither human recordings nor a hardware reference.

The five mutually exclusive secondary outcomes are `withheld` (no estimate), `hit`, `coincident` (frequency matches at zero spacing, origin ambiguous), `harmonic_false` and `other_false`. In negative controls any secondary output is false. Primary rejection and wrong-frequency counts are separate diagnostics. All 7,584 windows containing a fundamental matched its frequency. Console totals exclude order zero and pool different harmonic conditions. Use the matched CSV subset for comparisons.

## Offline trade-off

The `veto_*` columns count subsets of existing outputs that a hypothetical filter would remove. It suppresses a reported secondary within 1/12 Hz of the nearest integer multiple of `breath_fine_hz` for multiples ≥ 2. It uses no injected truth and has no access to the private refined secondary peak. It does not alter firmware.

In the matched leaky subset this would remove 661 wrong frequencies **and 264 of 456 hits**. In the clean separate subset it would remove 384 of 768 hits without correcting any errors. The next bench test should vary coupling and offset independently using two controlled motion sources and a synchronized reference before changing the acceptance rule. The experiment cannot validate physiological measurements or alarm performance.
