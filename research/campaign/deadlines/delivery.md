# How old is an R4 rate when it arrives?

[Deutsch](delivery.de.md) · [Results](delivery.csv) · [Deadline study](README.md) · [Bench protocol](../../../hardware/lab-capture.md)

**Synthetic alpha 5 baseline.** The same estimates are scored at controller publication and again after an assumed 500 ms of transport. The alpha 6 host replay produced byte-identical detail logs for both cohorts (82,944 rows including the first cohort’s 10 Hz comparisons). UART stalls and delayed publication are covered separately in adapter tests. C6 timing and HA delivery remain unmeasured.

| 25 Hz, loop every 10 ms | R2 | R4 |
|---|---:|---:|
| Completed windows per mode | 7,394 | 7,394 |
| Numerical rates | 7,094 | 7,002 |
| Target active at capture, off by publication, rate reported | 0 | 237 |
| Target active at capture, off by simulated receipt, rate reported | 178 | 493 |
| Rate after a simple stop at the 16 s tick | 207/267 | 177/267 |
| Target match after a step at the 16 s tick | 20/288 | 138/288 |

Each mode had 10,368 scheduled ticks, including 2,974 without eligible input. The two delay rows overlap. The transition count (`active_to_off_report`) is a subset of all reports without a target (`report_while_off`). In the 16 s subsets, simple stops include quiet and noisy stops. Steps include normal, weak and mixed changes. A match falls within ±2 cycles/min of the target alone. A rate can track another source. Repeated windows and schedules share signals.

## Reproduction

Use Python with NumPy 2 and a fresh output name. Choose one command. The first verifies the two archived detail files by SHA-256. The second requires full Git history and C++17. It extracts commit `f3fe007` to a temporary directory, invokes `run.py --replication` for seeds 44000–44031 and replays 45000–45063 at 25 Hz. Only 25 Hz rows enter the table. Both cohorts use 18 scenes and six ticks per stream. Host floating-point differences can affect a rebuild.

~~~sh
python research/campaign/deadlines/delivery.py --archive esphome/dist/CheckBaby-Alpha5-Pruefdaten.zip --out archived.csv
python research/campaign/deadlines/delivery.py --replay --out replay.csv
~~~

On the fixture, record separate timestamps for the last sample, controller publication and first HA receipt. Align them with independent motion references. A timely record can still describe a source that stopped.
