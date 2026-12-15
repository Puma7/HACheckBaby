# Synchronize two drives, controller and Home Assistant

[Deutsch](lab-capture.de.md) · [Bench](README.md) · [Lab Record v1/v2](../docs/development/radar-lab.md) · [R5](../research/campaign/r5/README.md)

The [scorer](lab_capture.py) joins four local CSV files from **one session**. It distinguishes five questions. Was the target moving? Was a heartbeat present? Did a fresh diagnostic complete? Did it contain a rate? When did that exact record reach Home Assistant?

## Dry run

From the repository root with Python 3.10 or later and the standard library.

~~~sh
python hardware/lab_capture.py hardware/fixtures/r5-synthetic --first-ms 2000 --tick-ms 2000 --uncertainty-ms 2 --max-drift-ppm 100 --deadline-ms 500
python -m unittest discover -s hardware
~~~

The [example](fixtures/r5-synthetic/) comes from the [simulated adapter](../research/campaign/r5/example.py). Reception, gaps and delays are synthetic. Eight of 13 scheduled ticks have fresh records. Three are waiting, one heartbeat is missing and one snapshot retains an old record. Six new records arrive on time, one late and one never arrives. A duplicate and an out-of-order arrival are counted separately. Before the stop all three E reports are ambiguous. After the stop two match the rival, one matches neither source and two are explicitly withheld.

## Prepare a capture

1. Use two independent mechanical reflectors on an isolated bench. Measure **actual motion** with separate reference sensors. Commanded rates alone are insufficient. No human trials. Keep the rig and test receivers separate from operational alarms.
2. Record firmware versions, geometry, source separation, amplitudes, channel, settings, UART receipt times, discarded packets and clocks. Keep configuration fixed. Begin a new session after restart or profile changes.
3. Run the target alone, then both drives at equal rates and offsets of +3 and +12 cycles/min. Stop one at a time, keep the other running and exchange roles. Include holding the last position, a six-second pause with restart and a fully stationary control. Observe through at least 42 s from start as in R5. Vary intervention time between 14.2 and 15.8 s. Retain late returns and missing diagnostics.
4. Establish a common clock for reference sensors and HA arrivals. Capture independent simultaneous controller and bench markers at both ends and in between. Predefine uncertainty and permissible drift. Example limits are engineering test values. The scorer cannot independently establish the quality of the markers.

## Input files

UTF-8 with commas, decimal points and integer milliseconds. Quote the full v1 or v2 string as one CSV field. See the [four examples](fixtures/r5-synthetic/).

| File and header | Origin and meaning |
| --- | --- |
| [reference.csv](fixtures/r5-synthetic/reference.csv) · `start_ms,end_ms,target_cpm,rival_cpm` | Premarked contiguous intervals on the bench clock from zero, start inclusive and end exclusive. Use positive rates or `none` for verified absence. Unknown references invalidate the run. |
| [sync.csv](fixtures/r5-synthetic/sync.csv) · `controller_ms,bench_ms` | At least three increasing pairs. Endpoints establish a linear mapping. Interior markers check residuals. No extrapolation beyond the capture. |
| [ticks.csv](fixtures/r5-synthetic/ticks.csv) · `at_ms,id,controller_ms,published_ms,state` | Scheduled bench tick, actual heartbeat ID and controller time of the heartbeat. Then the original controller publication time and payload. Keep original time on stale snapshots. Leave publication time blank with `waiting`, `off` or empty state. Omit the row if the heartbeat is missing. |
| [arrivals.csv](fixtures/r5-synthetic/arrivals.csv) · `received_ms,state` | Bench-clock reception and unmodified text of the same HA entity in arrival order. Never fill gaps. |

From alpha 3 onwards, log the **Lab Tick** events `t1,id,controller_ms` separately. For R2 and R4 presets v2 appends R2, R4, controller_ms and published_ms. The scorer cross-checks both times against the CSV and scores active methods. published_ms marks record creation before transmission. Independent timing and synchronization anchors remain necessary.

An ordinary HA history alone lacks the required controller timestamps. Independently log heartbeats and publication times at the bench. The scorer does not start a capture or write to the device. The v1 text provides neither raw phase nor a reliable identifier of the selected phase channel. For R2, R4 and R5 additionally retain the exact inputs with channel and timestamps. Only A through E are scored from v1 alone.

## Read the result

- `--first-ms` and `--tick-ms` define the schedule through the end of the reference. `--uncertainty-ms` limits interior residuals and guards interval boundaries. `--max-drift-ppm` limits endpoint slope error. Conflicting identifiers, unpaired HA payloads or uncertain reference boundaries stop the analysis.
- Attribution uses the last sample time in the record. The `--deadline-ms` budget runs from sample to first receipt. `transport_ms` starts at publication. Deadlines within clock uncertainty remain inconclusive. `arrived_after_segment` flags an arrival after a reference change. The report stays with its original interval.
- `totals` and `segments` separate missing heartbeats, missing records, waiting, lab off, stale snapshots, disabled methods and explicit withholding. `reports_after_withholding` counts the first report after one or more explicit omissions within the same interval. A gap alone cannot establish withdrawal. `last_report_offset_ms` measures the offset from interval start to the last reported sample.
- [Two-reference scoring](source-metrics.md) uses ±2 cycles/min. The optional `--rival-harmonics` includes rival harmonics two through four. Decide before scoring. Numerical hits and complete logs cannot establish unique origin or real alarm timing.
