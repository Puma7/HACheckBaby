# R3 · How robust are the adaptive estimates?

[Deutsch](README.de.md) · [Predefined criteria](PLAN.md) · [Main results](summary.csv) · [Additional challenge](slip.csv) · [R2](../adaptive/README.md)

**The new model recovers more rapid frequency changes in simulation. A phase shift can also make it report a spurious frequency change.** Keep it offline. The replication also falls short of demonstrating a general advantage for the earlier adaptive selector.

All inputs are synthetic. The seven tables cover 14,336 evaluated windows including paired variants and deliberate copies. Several rows summarize the same windows in different ways. They provide no independent measurements of people. The production firmware and Home Assistant alert rules are unchanged.

## 1. How much of the R2 gain survives?

In R2, 412 of the 415 additional hits over E came from two scenes. Excluding the step 3 s before the endpoint and the reversal left 1,571 versus 1,568 hits. An [independent calculation](../../test_evidence.py) checks this post hoc observation. We specified both comparisons in the [protocol](https://github.com/Puma7/HACheckBaby/commit/6777cf48af921fd21d6570cfd478c22cd817e009) before replication.

| Fresh data | E | Adaptive R2 | New step model | R2 minus E in percentage points, 95% interval |
| --- | ---: | ---: | ---: | ---: |
| All 3,840 target windows | 1,840 | 2,298 | 2,383 | +11.93 [8.93 to 14.79] |
| Without the two scenes, 3,200 targets | 1,640 | 1,701 | 1,781 | +1.91 [−0.91 to 4.56] |

**R2 misses the criterion for a broad advantage.** The second interval includes zero. Alongside the net gain of 61 hits in that subset, R2 also returned more wrong values than E (591 versus 531). Across all targets the new step model gained 95 hits over R2 and lost ten, including five losses at constant frequency. This comparison of the new model is exploratory.

The [runner](run.py) uses 16 R2 scenes, five baselines, 10 and 25 Hz and 32 fresh seeds 13200–13231. Of 5,120 windows, 1,280 are controls. All three methods reported frequencies for all 320 identical foreign signals. The 320 gaps and 320 rejected reflector cases remain in the target denominator. A hit is within 2 cycles/min of the injected endpoint frequency, with 0.00001 rounding allowance. Every abstention on a target counts as a miss.

Intervals use empirical 2.5% and 97.5% quantiles of 4,000 paired bootstrap draws. Each seed stays together with all its conditions. These intervals describe variation within this generator. Transfer to measured data remains untested.

## 2. How quickly does the estimate follow a frequency step?

[Frozen model](https://github.com/Puma7/HACheckBaby/commit/d559c69ce78a97e98200d3a4c7fe795b3efe0fea) · [Source](model.py)

| Time from step to endpoint | E | Adaptive R2 | Step model |
| --- | ---: | ---: | ---: |
| 0.2 s | 0 | 0 | 12 |
| 0.4 s | 0 | 0 | 42 |
| 0.6 s | 0 | 0 | 83 |
| 0.8 s | 0 | 0 | 106 |
| 1.2 s | 0 | 36 | 127 |
| 1.6 s | 0 | 100 | 127 |
| 2.4 s | 5 | 122 | 125 |

Each row covers 128 windows with both step directions, 10 and 25 Hz and 32 seeds 13000–13031. Initial frequencies range from 36 to 64 cycles/min with steps of 5 to 12 cycles/min. Phase, drift, offset, timestamp jitter and noise vary. The first five rows form the primary test. At equal coverage, hits rose from 36 to 370 of 640 (+52.19 percentage points, 95% interval +47.19 to +57.50). **270 estimates were still wrong.** These independent processor runs on 12 s windows cannot establish firmware or alarm latency.

The model uses the suffix accepted by the C++ processor. It starts from A and fits a sinusoid with offset and drift between 7 and 2.6 s before the endpoint. Across the final 2.6 s it tests 25 break times and 29 frequency changes including zero. Phase stays continuous. A step must reduce mean squared error by at least 25% over constant extrapolation and meet the other limits in [model.py](model.py). Otherwise the R2 value stands. A already sees the full window. The best of 725 fits offers no independent confirmation.

**The narrow step criterion passes despite a major failure.** On an amplitude change R2 and the new model each hit 64/64. On a gradual transition they hit 0/64 and 31/64 respectively. On a single 0.45 rad phase displacement without a rate change, E hit 64/64, R2 only 2/64 and the step model 0/64. The loss of two R2 hits fits within the allowed five percentage points. The absolute failure precludes a positive overall conclusion. With a stop 1.2 s before the endpoint there were 0/64 further reports. The step model inherits the reporting decision from R2 by construction.

### Additional phase displacement challenge

[Separately frozen comparison](https://github.com/Puma7/HACheckBaby/commit/535abfa9a57c5fe9bce2af6131b43fa4783307d2) · [Program](slip.py) · [Counts](slip.csv)

A first variant mistook an actual 48 to 56 cycles/min step for a phase displacement in development. The second compares the two explanations directly. It uses the earlier rate only when a phase offset provides a substantially better fit. Fresh seeds 18000–18023 include variable event times, a small harmonic and correlated noise.

| Scene, 144 windows each | E | Adaptive R2 | Step model | With offset check |
| --- | ---: | ---: | ---: | ---: |
| Phase slip only | 142 | 44 | 21 | 83 |
| Rate step only | 0 | 29 | 78 | 77 |
| Both simultaneously | 0 | 30 | 43 | 43 |
| Smooth phase shift | 144 | 51 | 21 | 53 |

At constant frequency all methods hit 48/48. After stops at variable times E reported 144/144 and the others each reported 75/144. Noise and waveform also differed from the first stop control. On pure phase slips the offset check achieved only 57.6% against the required 80%. **Reject this check.**

### What changes with time since stopping?

[Predefined follow-up](https://github.com/Puma7/HACheckBaby/commit/0038847283d5146ebde1c67ca8ca9b2ebae3b538) · [Program](stops.py) · [Counts](stops.csv)

For seeds 19000–19031, signal, noise realization, drift and timestamps stay fixed within each block. We vary the time and type of intervention. The additional `floor` filter uses the same early fit as the step model. Over the last 0.4 s it removes the estimated linear baseline, trims the largest absolute deviation and withholds if the remaining root mean square is at most 0.032 rad. This leaves only three or four samples at 10 Hz. The filter can only remove an existing report.

| Time since event | Stop | Stop with impulse | Stop with louder noise | Hits at 0.07 rad |
| --- | ---: | ---: | ---: | ---: |
| 0.4 s | 64 → 3 | 64 → 34 | 64 → 53 | 61 → 54 |
| 0.6 s | 64 → 1 | 64 → 3 | 64 → 50 | 57 → 49 |
| 0.8 s | 59 → 1 | 63 → 3 | 64 → 50 | 53 → 46 |
| 1.0 s | 0 → 0 | 8 → 0 | 54 → 45 | 49 → 45 |
| 1.2 s | 0 → 0 | 0 → 0 | 51 → 44 | 54 → 51 |

Each cell shows the step model before and after filtering in 64 windows. The first three columns count all frequency reports after stopping. The 0.35 rad impulse occurs 0.2 s before the end. In the noise test the standard deviation rises from 0.016 to 0.06 rad at the stop. The last column counts correct frequencies during continued motion. The unchanged reference is identical across times and should only be counted once.

**Reject the filter.** Criteria apply separately per time and sampling rate. From 0.6 s onward each stop condition allowed at most 5% reports. At 10 Hz and 0.6 s, 3/32 survived with an impulse. Each active condition required retaining at least 90% of hits. At 10 Hz and 0.6 s, only 22 of 28 weak-signal hits survived. No hits were lost on frequency steps or steady full-amplitude motion. The independent replays leave continuous timing unmeasured.

## 3. Other decisions

| Test | Observation | Decision |
| --- | --- | --- |
| [Weak signals](../faint/README.md) | With a simultaneous step and amplitude drop, wrong reports fell from 126 to 9, but all six hits were lost. At 0.10 rad only 93 of 134 hits survived. | Reject the veto. It misses the 90% threshold. |
| [Competing sources](../interference/README.md) | After target loss, strict agreement kept 129/288 reports. 121 used E on both sides. | Such agreement cannot identify the source. |
| [Reflections and harmonics](../interference/CENTER.md) | At 110° all 40 doubled adaptive rates became hits on the same records. Without a static reflector, the same correction lost all 44 hits on a short noisy arc. The processor rejected all 48 windows. | No unconditional centering. The synthetic correction needs complex I/Q samples. Availability on the module is unknown. |
| [ESP32-C6](../c6/README.md) | Of 1,536 windows, 1,155 reached the comparison. Python and C++ on the host agreed within tolerance on 942 values and both withheld on 213 more. | The line-centred crossing port passes the comparison. Neither the full adaptive selector nor the step model ran on a device. |

The [C6 build](https://github.com/Puma7/HACheckBaby/actions/runs/49039192694/job/150841260609) produced the existing firmware and a separate synthetic diagnostic. No device was flashed. The probe discards the computed value. The 942 shared host reports include 12 after a stop with an impulse. In the 48/min control **both** implementations miss by about 0.8/min. Real timing, memory and sensor measurements remain outstanding.

## Check and continue

Run from the root with Python, NumPy 2 and C++17. The [R1 guide](../README.md) describes the compiler setup. Choose a new output path.

~~~sh
python -m unittest discover -s research
python -m unittest discover -s hardware
python research/campaign/reproduce.py --out replay-r3
~~~

[R4](../r4/README.md) expands the combined replay from 18 to 23 tables. [R5](../r5/README.md) adds two more. With `--exact` the normalized hashes must also match. [R2 evidence checks](../../test_evidence.py) and [R3 evidence checks](../../test_r3_evidence.py) recalculate central claims from individual groups. Experiment runners also accept `--quick` for separate smoke seeds.

The next informative test needs a [synchronized two-source bench](../../../hardware/source-metrics.md). Compare phase displacement and genuine rate changes ending at the same frequency. Then stop one source while the other continues. Record raw timestamps, new and missing diagnostics and Home Assistant arrival times separately to distinguish omissions, stale reports and misattribution across successive decisions.
