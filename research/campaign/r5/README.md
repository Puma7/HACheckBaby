# R5 · What happens when one source stops?

[Deutsch](README.de.md) · [Protocol](PLAN.md) · [Main run](streams.csv) · [Restart](restart.csv) · [Bench and CSV scoring](../../../hardware/lab-capture.md)

**With the target permanently stopped and another source running at +3 cycles/min, R5 reported the other source's frequency in 64 of 64 streams at 42 s.** Periodic motion in a shared phase channel cannot identify its origin. The new filter also fails to retain enough existing hits. It remains an offline experiment.

## Design and limitations

The [host replay](adapter.cpp) uses the project's C++ adapter with a simulated UART, sensor entities and clock. The loop runs every 5 ms, evaluations start every 2 s and snapshots are taken 500 ms later, checking ID and sample time. The clock stands still during computation. There were no measurements of compute cost, Wi-Fi, ESP32-C6, radar or real HA delivery. No people, changes to production firmware or alert rules.

The [generator](run.py) feeds total phase only at a fixed 70 cm. Two sources are the sum of two artificial oscillations on that channel. There is no spatial separation or second independent radar channel. Motion is mathematically prescribed. A and E come from completed v1 records rounded to three decimal places. R2, R4 and R5 use the corresponding input suffixes offline. They do not execute on the device.

[R4](../r4/README.md) evaluated every 0.4 s and often stopped by dropping to zero. R5 holds the last position, moves intervention time between 14.2 and 15.8 s and evaluates every 2 s. Counts across campaigns cannot be directly compared.

## 1. What the additional filter retains

The [R5 rule](model.py) fits a sinusoid with a constant offset at the R4 rate to the first 1.4 s of the most recent 2 s. It checks amplitude, fitting error and prediction error on the last 0.6 s. It can only withhold existing R4 reports. The rate itself already used the whole section, limiting the independence of this check.

The main run uses 15 scenes, 32 seeds 26000–26031 and 10 and 25 Hz. Of 6,720 checkpoints in 960 streams, 4,413 produced completed lab records. Each row below has 64 inputs. At 18 s the intervention is 2.2–3.8 s old. Omissions count as misses.

| Numerical hits at 18 s | R4 | R5 |
| --- | ---: | ---: |
| Constant | 64 | 64 |
| Step of ±8/min | 63 | 63 |
| Drop to 0.07 rad | 51 | 47 |
| Drop to 0.07 rad with step | 4 | 4 |
| Second source +3/min | 59 | 59 |
| Second source +12/min | 8 | 5 |

Weak steps also yielded 23 wrong reports and 37 omissions. At +3/min, 23 of the 59 R5 hits matched both sources. At +12/min R5 retained 2/3 R4 hits at 10 Hz and 3/5 at 25 Hz, below the required 90% per group.

## 2. Stops and incomplete observation

Count each stream with at least one report 2–10 s after target loss. The four checkpoints are at 18, 20, 22 and 24 s. The last column counts streams with completed diagnostics at all four checkpoints.

| 64 streams each | R4 reported | R5 reported | Fully observed |
| --- | ---: | ---: | ---: |
| Hold final position | 1 | 0 | 0 |
| Increased noise | 16 | 0 | 0 |
| Temporally correlated noise | 14 | 0 | 0 |
| Equal-rate rival | 50 | 50 | 11 |
| Rival +3/min | 55 | 55 | 12 |
| Rival +12/min | 24 | 23 | 0 |
| Byte-identical substitute | 64 | 64 | 64 |

**Zero reports without a rival cannot establish reliable withdrawal.** All three stop controls lacked completed diagnostics from 20 s onwards. At 16 s, before the predefined stop window, R5 still reported 16, 14 and 13 values. With a continuing second tone 128 of 192 streams had reports during the window. Substitution is a separate counterexample. Identical observations with changed origin yielded identical values and omissions.

## 3. How long until recovery?

After a six-second pause the main run had no completed diagnostics in 64 trials at 24 s. The [extension](restart.py) uses new seeds 27000–27031 and runs to 42 s. The predefined check requires target-only hits at both 28 and 30 s in at least 90% of streams.

| 64 streams each | Hits at both 28 and 30 s | Any consecutive pair of hits from 22 through 42 s |
| --- | ---: | ---: |
| Continuous motion | 62 | 64 |
| Resume from frozen phase | 9 | 64 |
| Resume at elapsed phase | 9 | 64 |
| Resume from frozen phase with rival +3/min | 16 | 58 |
| Continuous motion with rival +3/min | 23 | 57 |

For frozen-phase restart without a rival the processor reported `unusable` in all 64 cases at 24 s. At 28, 30 and 32 s, 10, 53 and 64 cases were periodic again. Median time since restart to the second consecutive R5 hit was 11.007 s, ranging from 7.754 to 13.390 s. R2 and R4 had the same median. These are discrete simulated checkpoints, not alarm delays. **The early recovery criterion fails.** On permanent stops without a rival R5 never reported from 18 s. With a continuing +3/min rival all 64 streams produced a rival match by the end.

## Check the data

[Independent counts and controls](../../test_r5.py) · [Synthetic capture faults](../../../hardware/test_lab_capture.py) · [Compiler setup](../README.md)

Each character represents one checkpoint starting at 14 s in 2 s increments. In `completed`, Y indicates a fresh v1 record. In `status`, P means periodic and U unusable. For methods, H means target only, A both, F rival only with the target active and W another error. With no target R matches the rival and C is another report. A dash means no report and must be interpreted alongside `completed`. Tolerance is ±2 cycles/min. Related scenes and checkpoints are dependent.

~~~sh
python -m unittest discover -s hardware
python -m unittest discover -s research
python research/campaign/r5/run.py --out main-r5.csv
python research/campaign/r5/restart.py --out restart-r5.csv
python research/campaign/r5/example.py --out synthetic-capture
python research/campaign/reproduce.py --out replay-r5
~~~

Choose fresh output paths. The combined replay includes 25 tables. The [synchronization guide](../../../hardware/lab-capture.md) processes the four example files and describes the outstanding independent measurement on a mechanical bench.
