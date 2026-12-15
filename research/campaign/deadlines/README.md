# Can R4 finish before the next publication?

[Deutsch](README.de.md) · [Bench](../../../esphome/BENCH.md) · [Records](../../../docs/development/radar-lab.md)

**Alpha 5 met every simulated deadline at 10 ms loop spacing.** The deadline is the next heartbeat two seconds later. Each call could perform eight steps. C6 timing remains unknown. Start with R2 on the isolated mechanical fixture, then repeat the same motion with R4.

## Deadlines at 25 Hz and 10 ms loop spacing

| Set | R4 alpha 4 | R4 alpha 5 | Longest evaluation, alpha 5 | R4 reports, alpha 5 |
|---|---:|---:|---:|---:|
| [Development](alpha5.csv) | 2/275 | 0/275 | 1,620 ms | 257 |
| [Previously seen holdout](holdout-alpha5.csv) | 3/546 | 0/546 | 1,610 ms | 511 |
| [Replication](replication-alpha5.csv) and [baseline](replication-alpha4.csv) | 20/2,469 | 0/2,469 | 1,780 ms | 2,344 |

The replication used 32 additional seeds (44000–44031), 18 familiar scenes and two sample rates. Of 3,456 scheduled ticks at 25 Hz, 987 had no eligible input. R4 withheld 125 rates after completing the calculation. Only 102 evaluations finished within 500 ms. R2 took at most 160 ms. Neither method missed a deadline at 10 Hz. Across both modes, sample rates and all three schedules, 29,662 previously completed records matched in rates and withholding decisions. Nine took longer. Repeated schedules are dependent observations.

**Stress test.** The nominal margin of 220 ms is narrow. With only [seven](replication-steps7.csv) or [six](replication-steps6.csv) steps per pass, R4 missed 1 or 5 of 2,469 deadlines, respectively. Only a temporary adapter copy receives this cap. The 1.5 ms budget and incoming UART data can limit the work possible on the C6.

## What does a timely rate tell us?

A post hoc check compares the reported rate to the synthetic target at window end and at controller publication. The firmware never sees the reference. Within ±2/min, H means a target match without a matching rival, A an ambiguous match, W an incorrect value with an active target and F a rival-only match with an active target. When the target is off, R matches a rival and C is another reported rate. A dash means withheld. Even H cannot establish source identity.

| 2,469 admitted windows | H | A | W or F | R or C / target absent | Withheld |
|---|---:|---:|---:|---:|---:|
| R2 at publication | 1,267 | 287 | 345 | 468/545 | 102 |
| R4 at capture | 1,360 | 283 | 246 | 455/545 | 125 |
| R4 at publication | 1,293 | 270 | 262 | 519/609 | 125 |

The target can change before publication. At the first tick after a step (16 s, normal, weak or mixed change), R4 matched at publication in 46/96 cases and R2 in 5/96. At the same tick for stops, replacements and pauses, R4 still published a rate in 170/219 cases and R2 in 181/219. This artificial scene mix cannot estimate real-world error rates.

The [three previously missed records](holdout-recoveries.csv) finished after 1,570, 1,610 and 1,600 ms. All three were misleading. A rate persisted after a stop and the old rate persisted after two weak steps. The [20 additional records](recoveries.csv) in the replication yielded five H, three A, three W and nine R or C at publication.

## Alpha 5 changes

R4 tests rates near the prior first. Lower rates win ties. The search reuses common residuals for phase offsets and ramps, skipping excluded change times and duplicate hypotheses. In a [direct comparison](kernel.cpp) on 12,000 synthetic windows with time jitter, step calls fell from 7,565,627 to 5,572,348 (−26.3%). R2 and R4 decisions matched the prior version on this host. Step counts do not measure CPU time. The test cannot cover every rounding boundary or real signal.

## Reproduce with full Git history

Use Python, NumPy 2 and C++17. For the older holdout replace `--replication` with `--holdout` and use fresh filenames. The two commands with `--steps` probe capacity limits.

~~~sh
python research/campaign/deadlines/run.py --replication --alpha4 --detail a4.csv
python research/campaign/deadlines/run.py --replication --compare a4.csv --detail a5.csv
python research/campaign/deadlines/audit.py a4.csv a5.csv --out extra.csv
python research/campaign/deadlines/kernel.py
python research/campaign/deadlines/run.py --replication --steps 7
python research/campaign/deadlines/run.py --replication --steps 6
~~~

## Historical comparison of alpha 3 and alpha 4

### Results

The table shows missed deadlines among started evaluations. A completed evaluation can withhold a rate. The last column counts actual R4 rates. At 10 Hz, 215 of 768 ticks had no admitted input. At 25 Hz this was 222. There were no mid-computation cancellations.

| Phase rate | Loop gap | R4 alpha 3 | R4 alpha 4 | R2 alpha 4 | R4 rates alpha 4 |
|---|---|---|---|---|---|
| 10 Hz | 1 ms | 0/553 | 0/553 | 0/553 | 515 |
| 10 Hz | 5 ms | 3/553 | 0/553 | 0/553 | 515 |
| 10 Hz | 10 ms | 24/553 | 0/553 | 0/553 | 515 |
| 25 Hz | 1 ms | 0/546 | 0/546 | 0/546 | 511 |
| 25 Hz | 5 ms | 49/546 | 0/546 | 0/546 | 511 |
| 25 Hz | 10 ms | 521/546 | 3/546 | 0/546 | 508 |

All 5,997 previously completed records retained their published rates and abstentions. Another 594 records finished on time. These counts include both modes and repeated evaluations of the same signals. Additional reports can also reflect a competing source. The experiment cannot establish improved accuracy.

### Changes

Alpha 4 computes R3 only on an R4 fallback. A subset of observations provides a lower bound for the minimum sum of squared residuals. The comparison uses the full window size. Inconclusive solves trigger the complete fit. The search includes the unchanged prefix in its error bound from the start. If a slip cannot change the outcome the search can finish early. Float rounding can still affect borderline cases on other signals. This comparison cannot prove general equivalence.

### Design and limits

The [C++ runner](runner.cpp) feeds identical synthetic UART messages to the actual adapter with lab off, R2 and R4. Each stream has six scored ticks from 14 to 24 seconds. The following heartbeat two seconds later determines the deadline. The simulated clock advances between calls and stays frozen during a call. Up to eight computation steps are always available. On hardware the 1.5 ms budget and incoming UART bytes can reduce that number. Wi-Fi and processor load are unmodelled. Tests also compare normal rates, status, heartbeat and UART discards.

Development used [alpha 3](alpha3.csv) and [alpha 4](alpha4.csv) with seeds 42000–42007. The subsequent [before](holdout-alpha3.csv) and [after](holdout-alpha4.csv) comparison used seeds 43000–43015, 256 streams and eight scenes per sample rate. These cover steady motion, a step, a weak step, stop, continuing rival, noisy stop, phase slip and mixed change. The seeds are fresh, the signal models familiar.

Run in a full Git checkout with Python, NumPy 2 and a C++17 compiler. Use new output paths. Omit `--holdout` for development or use `--quick` for one seed.

~~~sh
python research/campaign/deadlines/run.py --holdout --baseline --detail before.csv
python research/campaign/deadlines/run.py --holdout --compare before.csv
python research/campaign/bench_parity.py
~~~
