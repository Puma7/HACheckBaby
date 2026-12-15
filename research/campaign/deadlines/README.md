# Can R4 finish before the next publication?

[Deutsch](README.de.md) · [Bench](../../../esphome/BENCH.md) · [Records](../../../docs/development/radar-lab.md)

**Start with R2 on the mechanical fixture.** R4 is the candidate for rapid frequency changes. At 25 Hz and one loop pass every 10 ms R4 still missed three publications on held-out inputs. Even at 5 ms only 326 of 546 started evaluations completed within 500 ms. Actual XIAO runtime remains unknown.

## Results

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

## Changes

Alpha 4 computes R3 only on an R4 fallback. A subset of observations provides a lower bound for the minimum sum of squared residuals. The comparison uses the full window size. Inconclusive solves trigger the complete fit. The search includes the unchanged prefix in its error bound from the start. If a slip cannot change the outcome the search can finish early. Float rounding can still affect borderline cases on other signals. This comparison cannot prove general equivalence.

## Design and limits

The [C++ runner](runner.cpp) feeds identical synthetic UART messages to the actual adapter with lab off, R2 and R4. Each stream has six scored ticks from 14 to 24 seconds. The following heartbeat two seconds later determines the deadline. The simulated clock advances between calls and stays frozen during a call. Up to eight computation steps are always available. On hardware the 1.5 ms budget and incoming UART bytes can reduce that number. Wi-Fi and processor load are unmodelled. Tests also compare normal rates, status, heartbeat and UART discards.

Development used [alpha 3](alpha3.csv) and [alpha 4](alpha4.csv) with seeds 42000–42007. The subsequent [before](holdout-alpha3.csv) and [after](holdout-alpha4.csv) comparison used seeds 43000–43015, 256 streams and eight scenes per sample rate. These cover steady motion, a step, a weak step, stop, continuing rival, noisy stop, phase slip and mixed change. The seeds are fresh, the signal models familiar.

Run in a full Git checkout with Python, NumPy 2 and a C++17 compiler. Use new output paths. Omit `--holdout` for development or use `--quick` for one seed.

~~~sh
python research/campaign/deadlines/run.py --holdout --baseline --detail before.csv
python research/campaign/deadlines/run.py --holdout --compare before.csv
python research/campaign/bench_parity.py
~~~
