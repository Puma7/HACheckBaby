# Radar research R1 · 12 December 2026

[Continue to R2](adaptive/README.md) · [R3 and counterexamples](r3/README.md) · [R4 and continuous streams](r4/README.md) · [R5 and restart](r5/README.md) · The combined replay includes 25 tables.

[Deutsch](README.de.md) · [Study plan](PLAN.md) · [Controller baseline](https://github.com/Puma7/HACheckBaby/tree/9f7e0dcf5fe85e91bef9a6ab0e73907ab740b7e5) · [Reference hashes](reference.json)

**The most important open question is which source moved.** When identical samples were attributed to the target in one run and to an unrelated oscillator in another, all recentered local methods returned a value on 64/64 unrelated controls per condition. A frequency estimator alone cannot resolve this ambiguity. Two independently driven reflectors are the priority for the next bench test.

All inputs are synthetic. There were no human studies or physical device reliability tests. Firmware, Home Assistant and alert rules remain unchanged. These results cannot establish suitability for monitoring a child or interpreting a medical situation.

## What did the counterexamples show?

In the endpoint comparisons a hit is within ±2 cycles/min of the injected instantaneous rate at the last sample. All target windows count, including abstentions. This is an engineering tolerance. Compare paired outcomes within a series because scenarios and seeds differ across series.

| Study and data | Observation | Next check |
| --- | --- | --- |
| [Reflections](physics/README.md) · [CSV](physics/results.csv) | A fixed reflector at relative amplitude 2 and 120° produced 32/32 doubled rates in both phase-increment methods. Circle centering helped here but reported only 8/32 under high noise. | Establish whether the module exposes complex I/Q samples. |
| [Transitions](transitions/README.md) · [CSV](transitions/results.csv) | At least four seconds after a stop, in-band interference yielded 366/864 periodic decisions, out-of-band interference 0/864. | Stop the intended source while another keeps moving. |
| [Leakage](harmonics/README.md) · [CSV](harmonics/aggregate.csv) | Deliberate leakage gave 96/96 secondary estimates with no second oscillator. With a detuned second oscillator, a veto would remove 661 wrong rates and 264 of 456 hits. | Vary coupling and frequency separation independently. |
| [Parameters](parameters/README.md) · [CSV](parameters/summary.csv) | Among 27 configurations, 6 s and ±0.04 Hz raised E from 268 to 289 hits per 384 windows vs default. With partial cancellation E fell from 64 to 38 per 64. | Reserve additional cancellation cases for testing before selecting parameters. |
| [Endpoint](endpoint/README.md) · [CSV](endpoint/results.csv) | E with extrapolation scored 432/672, A with Hann and Goertzel 348/672. Quadratic phase H scored 96/96 on ramps and 24/96 on reversals. All nine missed every one of 96 jumps 0.4 s before the end. | Stratify by time since the change. |
| [Timing](timing/README.md) · [CSV](timing/aggregate.csv) | All 1,062,960 comparisons of live outputs agreed with the lab on and off. Under simulated timing, All missed 1,237 deadlines and A missed none. | Measure ESP32-C6 runtime, UART gaps and record age by ID. |
| [Withdrawal](withdrawal/README.md) · [CSV](withdrawal/results.csv) | A 0.75 s filter cut periodic decisions after a clean stop from 149 to 27 per 864 decisions. It lost 97/489 hits after an amplitude drop. | Retain controls with weak ongoing motion. |
| [Local cycles](local_cycles/README.md) · [CSV](local_cycles/summary.csv) | Interpolated zero crossings scored 394/640, E 298/640. On impulses, crossings scored 48 per 64 against E's 63. | Challenge the assumed zero baseline. |
| [Offset and drift](local_cycles/offset.py) · [CSV](local_cycles/offset.csv) | With fresh seeds, raw crossings scored 385/640 and produced no estimates at +0.35 rad. Subtracting the mean recovered 384 hits. Under drift, line subtraction beat the mean by 367 to 329. | Combine drift with impulses and reflections. |

The first six questions were in the [plan](PLAN.md). Withdrawal, local cycles and the replication with offsets are exploratory follow-ups. The nine tables include overlapping groups and totals. Rows are not independent replications. Reproduction cases are tracked in [#25](https://github.com/Puma7/HACheckBaby/issues/25), [#34](https://github.com/Puma7/HACheckBaby/issues/34) and [#82](https://github.com/Puma7/HACheckBaby/issues/82).

## Reproduce R1

Run from the root with Python, NumPy 2 and C++17. The reference used Windows, Python 3.12.6, NumPy 2.2.0 and Clang 21.1.6 in a developer console with MSVC, Windows SDK and LLD. Defaults are clang++ on Windows and g++ on Linux. Use CXX to select the compiler.

~~~sh
python -m pip install "numpy==2.2.0"
python research/campaign/reproduce.py --quick
python research/campaign/reproduce.py --out replay-01
python research/campaign/reproduce.py --exact --out replay-02
~~~

Each export requires a new directory. Without `--out` the files are temporary. Quick mode runs small functional checks. Full mode checks columns and groups, counts changed rows and requires all counts of aggregated decisions to match. For MAE, differences of MAE and P95 only, the maximum permitted absolute difference is 0.001 cycles/min. This is a numerical reproducibility bound. A run with `--exact` also requires matching SHA-256 hashes after normalizing line endings to LF. All modes check the committed tables against the reference manifest.

The [GitHub workflow](../../.github/workflows/ci.yml) archives tables and `manifest.json` as a time-limited artifact identified by run and attempt. The reference tables, code and documentation are preserved in Git history. For a new research snapshot, record changes to the protocol, use a fresh output directory, review the differences and commit the revised tables, matching code and manifest together.

## Next bench test

Begin with one moving reflector and independent, synchronized displacement measurements. Stop it and run a second source at an adjustable distance and frequency. Add a fixed reflector, vary the angle and introduce controlled data gaps. Record power, firmware version, geometry, UART timestamps, dropped packets, lab record ID and Home Assistant timestamps together. Score each method on the same recordings for hits, omissions, source errors and stale durations.

[Motion interference in radar recordings](https://pmc.ncbi.nlm.nih.gov/articles/PMC8956695/) and [static contributions to the radar signal](https://pmc.ncbi.nlm.nih.gov/articles/PMC9781610/) motivate the experiments. Both study different setups and provide no validation of HACheckBaby.

## Saved checkpoints

[Study plan](https://github.com/Puma7/HACheckBaby/commit/b99a7b98876f06e9112ab680a2c79a2b90950617) · [Reflections](https://github.com/Puma7/HACheckBaby/commit/f741ccf6093f1ea4c6370ae0f53d0bb5b336b4ef) · [Transitions](https://github.com/Puma7/HACheckBaby/commit/45e2f198b0ab1510cbb5d78197ec8b7b5137592f) · [Parameters](https://github.com/Puma7/HACheckBaby/commit/80c7ee0661b547b1edb274a5612f92e3c7c71c51) · [Leakage](https://github.com/Puma7/HACheckBaby/commit/075239b532975a7a19f46034caf238c8432fc179) · [Timing](https://github.com/Puma7/HACheckBaby/commit/e56a782217927caea584d120761e9d814a80ca3b) · [Endpoint code frozen](https://github.com/Puma7/HACheckBaby/commit/b9759482a77586ece77c5099197dcc01ee358c40) · [Endpoint test](https://github.com/Puma7/HACheckBaby/commit/e142753a2b78e9b67c5eb0576cb4932761c9ad4f) · [Withdrawal filter](https://github.com/Puma7/HACheckBaby/commit/ef7ca33fb08185631e3edc2c0c276be072b4fb52) · [Cycles](https://github.com/Puma7/HACheckBaby/commit/604bd74e015913106890c59dc3dd765200238c5e) · [Offset and drift](https://github.com/Puma7/HACheckBaby/commit/c04c36582e343cc9c59403763783e3ad125290e0) · [Reproduction](https://github.com/Puma7/HACheckBaby/commit/79ec434511b70b73859b1d11c2c490b65fecbf86) · [Shortened windows](https://github.com/Puma7/HACheckBaby/commit/d255a481ff25cf78f67e5a7a3b6da95f9e64ad25) · [Reference checks](https://github.com/Puma7/HACheckBaby/commit/3b4251b8c924ee924d9de71b951c767bc2b8921a)

