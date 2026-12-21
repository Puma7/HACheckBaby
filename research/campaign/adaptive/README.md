# R2 · Choosing a frequency estimate when the baseline moves

[Deutsch](README.de.md) · [Protocol](PLAN.md) · [Frozen candidate](https://github.com/Puma7/HACheckBaby/commit/f4c03664aa10c468169b102b127534ff9d0f08c7) · [Results](summary.csv) · [Two-source bench](../../../hardware/source-metrics.md)

[R3 repeats this comparison with and without the two strongest scenes](../r3/README.md).

**The adaptive method gained 415 hits over E on 3,840 synthetic target windows.** Most of the gain came from following a frequency change. A change just 0.4 s before the end still defeated every method. At low amplitude E alone was better. No algorithm was enabled on the controller or in Home Assistant.

## Held-out comparison

A hit is within ±2 cycles/min of the injected instantaneous frequency at the last sample, including 0.00001 for rounding. A wrong result is a reported rate outside that range. Every withheld target counts as a miss, including the 320 windows with gaps. Absolute error metrics in cycles/min use reports only. Each row partitions the same 3,840 targets.

| Method | Hits | Wrong | Withheld | MAE | P95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Firmware E | 1,708 | 908 | 1,224 | 1.959 | 8.001 |
| E with recent range check | 1,658 | 908 | 1,274 | 1.991 | 8.003 |
| R1 line and crossings | 1,996 | 840 | 1,004 | 2.063 | 7.934 |
| Joint fit and crossings | 2,027 | 844 | 969 | 2.045 | 8.007 |
| Local agreement alone | 1,752 | 705 | 1,383 | 1.964 | 7.652 |
| Adaptive | 2,123 | 780 | 937 | 1.815 | 7.586 |

Against E the adaptive method gained 570 hits and lost 155 on paired windows. The difference was +10.81 percentage points (95% bootstrap interval +7.94 to +13.67). Against line-centred crossings it gained 284 and lost 157. The interval against E uses 4,000 resamples of the 32 complete seed blocks. It describes variation across these simulations only. Sampling rates, related scenes and changes to the same waveform are dependent.

| Scene | Hits for E / adaptive out of 320 | What went wrong |
| --- | ---: | --- |
| Step 3 s before end | 35 / 302 | E withheld 210 estimates. |
| Reversal | 105 / 250 | Even the adaptive method returned 70 wrong rates. |
| Ramp | 240 / 240 | Adaptive gave 76 wrong rates and withheld 4. E gave no wrong rates and withheld 80. |
| Weak continuation | 320 / 255 | Adaptive withheld 45 and returned 20 wrong rates. |
| Crossing oscillators | 10 / 18 | Adaptive returned 210 wrong rates. Agreement cannot identify the intended source. |
| Step 0.4 s before end | 0 / 0 | Both reported 320 wrong rates. |
| Gap or fixed reflector | 0 / 0 per scene | The native gate accepted no windows in either scene. This cannot demonstrate a reflection correction. |

Among **1,280 controls**, adaptive withheld on all 320 clean stops, 320 stops followed by an impulse and 320 noise windows. E still reported on both sets of stops. Joint crossings alone reported 52 times after the impulse. Every method reported on all 320 identical signals assigned to a different source. A withheld estimate says nothing about whether a target is still. Each trial is a fresh processor evaluated once, so no recovery time or alert latency can be inferred.

## What was measured

[The runner](run.py) feeds the [existing UART replay](../endpoint/replay.cpp) 12 s of total phase at a fixed simulated distance of 70 cm. Each accepted suffix comes from the actual C++ processor. It admitted 2,961 of 3,840 targets. The offline methods can use a suffix even when E itself has no rate. This is a comparison of complete decision rules, including their different rejection criteria.

- The [R1 generator](../endpoint/run.py) supplies the base scenes. The added weak case drops from 0.32 to 0.07 rad after 10.8 s with the same noise. A stopped case adds 0.35 rad at 11.5 s. The reflector adds a static phasor of magnitude 2 at 120° to a unit return with a 0.8 rad phase swing at 36/min. This is a single constructed geometry.
- Each of 16 scenes runs at 10 and 25 Hz without added bias and with four signed offset/drift pairs from the [plan](PLAN.md). Development has 1,280 windows and evaluation has 5,120. Per-scene, rate and bias rows overlap. Adaptive hits at the two sample rates were 1,065 and 1,058 out of 1,920. Across the five baseline conditions the range was 422–433 out of 768.
- For the last 5 s fit a constant and slope alongside sine and cosine at A's frequency. Subtract only the constant and slope. Take the [local crossing and phase estimates](../local_cycles/README.md), retaining their original smoothing and amplitude checks. The line control omits the sinusoidal regressors.
- Require the 90th minus 10th percentile of the corrected samples over the last second to reach 0.10 rad. Both adaptive and recent_E use this check. When local estimates differ by at most 3/min, take two parts crossing and one part phase. Require at least 2.5 cycles and separation of at least one inverse window from 1.5 Hz over the accepted suffix. Otherwise use E if available. The diagnostic line and joint rows show crossings alone.

## Follow-up on weak oscillations

[Code frozen separately](https://github.com/Puma7/HACheckBaby/commit/9b2392a1464f8752cd1635b159f6037285a70590) · [Paired counts](weak.csv)

After seeing the weak-signal losses we tried a phase continuity rule. This exploratory set uses fresh indices 11000–11031, two sampling rates, three baselines (none, neg_up and pos_down) and ten changes after 10.8 s, giving 1,920 windows. For each accepted suffix, fit a line and sinusoid at E over the four seconds preceding the last second. Require fitted amplitude ≥0.15 rad. For a final detrended 10th–90th percentile range ≤0.20 rad, compare the median observed values at the highest and lowest predicted thirds. If the contrast reaches 0.055 rad, use E. Otherwise keep R2. The offline rule cannot override the native gate.

| Last 1.2 s | Adaptive | Continuity | Interpretation per 192 windows |
| --- | ---: | ---: | --- |
| 0.04 rad | 6 | 131 | Hits, frequency unchanged |
| 0.07 rad | 160 | 192 | Hits, frequency unchanged |
| 0.10 rad | 168 | 192 | Hits, frequency unchanged |
| 0.07 rad and +8/min | 21 | 0 | Hits after a phase-continuous step |
| Stop, stop with impulse, or frozen position | 0 | 0 | Reports per scene |
| Noise at 2.5 times the original standard deviation | 49 | 58 | Reports after the intended motion ended |
| Rival at 0.73 Hz | 177 | 186 | Reports after replacement |
| Identical weak replacement | 166 | 192 | Reports on the copy of the 0.07 rad case |

**Reject this override for live use.** E alone scored 192 hits in each unchanged-frequency case, yet also reported on all 192 clean stops. Predicting an earlier phase can reward an old rate, erase every step hit and increase reports on unrelated motion. To distinguish these cases, independently vary displacement and frequency, log transitions against both reference drives and compare repeated decisions with the [bench scorer](../../../hardware/source-metrics.md). The single-channel replay cannot establish the source or test independent secondary-channel leakage.

## Reproduce

From the repository root with Python 3.10+, NumPy 2 and a C++17 compiler. The [R1 reproduction notes](../README.md) describe the compiler setup. Each output path must be new.

~~~sh
python -m unittest discover -s research
python -m unittest discover -s hardware
python research/campaign/adaptive/run.py --dev-only
python research/campaign/adaptive/run.py --out adaptive.csv
python research/campaign/adaptive/weak.py --out weak.csv
python research/campaign/reproduce.py --out replay
~~~

Both scripts accept `--quick`. The combined replay checks nine unchanged R1 tables and both R2 tables against the [reference](../reference.json). Use `--exact` for the normalized CSV hashes on the reference platform. The GitHub workflow retains each run's tables and comparison manifest. No physical device or child was measured.
