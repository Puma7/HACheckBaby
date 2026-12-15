# R4 · When do false frequency reports return?

[Deutsch](README.de.md) · [Protocol](PLAN.md) · [Streams](streams.csv) · [Previous study R3](../r3/README.md)

**The new estimator separates phase shifts from frequency changes better than R3 on a linear baseline. It fails on weak steps and reports again after a noisy stop.** No variant moves into live use. All data are synthetic. There were no measurements on people or devices. Production firmware and alert rules remain unchanged.

## 1. Same final phase, different rates

The [generator](streams.py) changes a 36–60 cycles/min signal after 12 s. It includes random phase, a small harmonic, linear drift, timestamp jitter and correlated noise. Steps are ±5–12/min. Pure shifts retain the original rate after the transition. The abrupt shift and 0.25 s ramp reach the same phase as the genuine step at the primary checkpoint. The mixed case adds an opposing shift of half that size to the step.

| Hits 1.2 s after intervention, 64 each | E | Adaptive R2 | R3 step model | R4 |
| --- | ---: | ---: | ---: | ---: |
| Constant rate | 64 | 64 | 62 | 63 |
| Frequency step | 0 | 24 | 48 | 59 |
| Abrupt phase shift | 49 | 22 | 22 | 57 |
| Smooth phase shift | 55 | 15 | 15 | 64 |
| Step with shift | 0 | 0 | 16 | 45 |

On frequency steps R4 gained 14 hits and lost three against R3. That is +17.19 percentage points with a paired 95% bootstrap interval of +3.13 to +32.81. The 4,000 draws keep both cadences of each seed together. This interval only describes the generator. It has no simultaneous adjustment across comparisons and does not establish device accuracy. At 0.4 s only 12/64 steps were correct. All three pure changes exceed the 80% target at 1.2 s. **The overall criterion fails** because weak steps lose more than five percentage points.

The [model](model.py) can only change or withhold existing R3 outputs. It estimates linear drift, the fundamental and its second harmonic before the final two seconds. Over the tail it compares a frequency change with abrupt and smooth phase shifts. Poor fits trigger a search over combinations. The search uses observed values including prior A from the whole accepted section. Choosing the lowest fitting error provides no independent evidence for the inferred cause.

### New intervention times and curved baselines

[Follow-up](transfer.py) · [Decisions](transfer.csv) · [Correction](drift.py) · [Challenge](drift.csv)

Seeds 23000–23031 use interventions 0.65–1.55 s before the end. One shift control matches the step in final phase, the other in final rate by changing its initial rate. Counts are hits in 64 isolated windows each.

| Background | Step | Shift with same final phase | Shift with same final rate | Constant |
| --- | ---: | ---: | ---: | ---: |
| Linear | 57 | 55 | 55 | 63 |
| Additional 0.045 rad at 0.18 Hz | 13 | 14 | 20 | 60 |

For seeds 25000–25031 another variant estimates a slow disturbance between 0.08 and 0.28 Hz on the early section and subtracts it if the error falls sufficiently. With an unknown fixed disturbance frequency, step hits rose from 15 to 47/64. With a changing disturbance frequency they rose from 17 to 18/64, while steady hits fell from 59 to 55/64. **Correction rejected.** It misses the 80% step target and exceeds the five-point loss limit.

## 2. Weak movement, stops and restart

| Amplitude after change | R3 → R4 at the same rate | R3 → R4 with a frequency step |
| --- | ---: | ---: |
| 0.04 rad | 5 → 5 | 0 → 0 |
| 0.07 rad | 49 → 49 | 4 → 2 |
| 0.10 rad | 55 → 55 | 11 → 1 |

Each cell covers 64 target cases at 1.2 s. On low-energy tails R4 compares the final 0.8 s with the earlier oscillation after trimming one extreme sample. On 0.10 rad steps it retained 0/6 R3 hits at 10 Hz and 1/5 at 25 Hz against the required 90% each. Empty references cannot establish retention.

| Seconds since stop | 0.4 | 0.8 | 1.2 | 1.6 | 2.0 | 2.4 | 2.8 | 3.2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| R4 reports after a stop with increased noise, 64 each | 63 | 2 | 1 | 0 | 0 | 42 | 15 | 5 |

**One quiet checkpoint is insufficient.** At or after 1.2 s R4 reported at least once in 26/32 streams at 10 Hz and 21/32 at 25 Hz. R3 reported in all 64. The [audit](audit.py) attributes 41 of the 42 reports at 2.4 s to fallback to R3 after the early fit failed. As time passes the early section starts to include part of the stop. On clean and impulsive stops R4 reported in 0/64 streams each from 1.2 s. When motion resumed after 2 s, R4 scored only 51, 30 and 11 hits out of 64 at 2.4, 2.8 and 3.2 s. Only 23 sections passed the native gate at the last checkpoint.

**Local follow-up rejected.** The [additional filter](local.py) checks the last 1.1 s at the R3 rate independently of the early fit. On [new seeds 24000–24031](local.csv) it reported from 1.2 s after increased noise in 9/32 and 0/32 streams at 10 and 25 Hz. Slowly correlated noise yielded 14/32 and 16/32. The limit was 5% per group. On 0.10 rad steps it retained all seven R3 hits but also produced 54 wrong values in 64 cases.

## 3. Which source is moving?

With a second tone continuing after target loss, R4 reported from 1.2 s in 64/64 streams at equal rates, 53/64 at +3/min and 41/64 at +12/min. That is 158/192 streams. With both sources active and 3/min apart, 13 of the 40 numerical hits at the primary endpoint matched both. A byte-identical substitute gave the same estimates as the constant target in all 64 streams. **Unique attribution is refuted.** A frequency report cannot confirm target movement.

## 4. Reflections and doubling

[Runner](iq.py) · [Paired counts](iq.csv)

Conditional centering checks spread, circle radii and agreement between fitted centers in both halves. Seeds 22000–22023 with two cadences and noise levels yield 96 cases per geometry and arc. At 105° on wide arcs the method converted all 93 R2 doubles to hits. At 115° and 125° there were 96 hits after correction each, but **no doubles before correction**. The criterion remains open there. No direct hits were lost and no stationary reports were added. On noisy short direct arcs unconditional centering cost 43 of 45 original hits. With a reflector drifting from 105° to 125° on wide arcs unconditional centering yielded 96/96 hits. The conditional method retained raw phase and the processor rejected all 96. Availability of complex I/Q on the real module remains open.

## 5. C++ comparison for the ESP32-C6 diagnostic

The [C++ port](../../../esphome/tests/c6_adaptive.h) implements the entire adaptive R2 selection on an accepted suffix with A and E supplied. Of 11,264 decisions, 915 were rejected upstream. In 10,349 comparisons the implementations produced 8,543 shared reports within 0.001/min and 1,806 shared omissions. No report decisions differed. The workspace holds two arrays of 256 doubles. The [separate build probe](../../../esphome/tests/c6-crossings.yaml) has been extended. Only the host comparison and portable wiring check ran locally. ESPHome was unavailable. No C6 build for this revision, timing, memory or sensor measurements. Agreement includes wrong values. R4 itself remains Python code.

## Evidence and reproduction

The [main run](run.py) uses seeds 21000–21031 at 10 and 25 Hz across 22 scenes. Each of the 1,408 streams has its own persistent C++ processor. Eight evaluations from 12.4 to 15.2 s use only data received so far. The diagnostic sweep runs immediately. No Home Assistant transport time is simulated. Evaluations are dependent. All targets count including omissions. The tolerance is ±2 cycles/min plus 0.00001. Follow-ups have separate denominators and criteria set before their respective main runs.

Each eight-character field in the stream table runs in time order. H means target hit, A matches both sources, F matches only the other source and W is another error. With no target R matches the substitute and C marks any other report. A dash means no report. In native, Y means accepted. In parity, Y means shared report, N shared omission and a dash no native acceptance. M and D would mark different decisions or values outside tolerance.

[Signal tests](../../test_r4.py) · [Independent evidence checks](../../test_r4_evidence.py) · [Compiler setup](../README.md)

~~~sh
python -m unittest discover -s research
python -m unittest discover -s hardware
python research/campaign/r4/audit.py
python research/campaign/reproduce.py --exact --out replay-r4
python esphome/check_build.py --check-only
~~~

Choose a fresh output directory for the combined replay of 25 tables including [R5](../r5/README.md). The next comparison needs a [synchronized bench](../../../hardware/source-metrics.md) with independently stoppable sources. Record late returns, missing diagnostics and stale values separately after the stop. Simulated intervals do not measure alarm timing.
