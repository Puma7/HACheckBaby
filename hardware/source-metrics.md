# Which reference fits a reported rate?

[Synchronize lab records and HA arrivals](lab-capture.md)

[Deutsch](source-metrics.de.md) · [Bench setup](README.md) · [Lab Record](../docs/development/radar-lab.md)

Use two independently driven mechanical reflectors in an isolated bench setup. A reading of 72 cycles/min fits a target moving at 72. It also fits the second harmonic of a competing reflector moving at 36. A frequency match alone cannot identify the source ([#25](https://github.com/Puma7/HACheckBaby/issues/25), [#82](https://github.com/Puma7/HACheckBaby/issues/82)).

## Reproduce the synthetic example

From the repository root, run the following with Python 3 and the standard library.

```sh
python hardware/source_metrics.py hardware/fixtures/source_reference.csv hardware/fixtures/source_observed.csv --tick-ms 2000 --rival-harmonics
python -m unittest discover -s hardware
```

The [reference](fixtures/source_reference.csv) and [observations](fixtures/source_observed.csv) are synthetic. JSON reports totals and individual intervals. Each expected tick falls into exactly one category. The example uses nine ticks and an inclusive engineering tolerance of ±2 cycles/min.

| Category | Count | Meaning |
| --- | ---: | --- |
| `matched` | 1 | Fits only the target among the frequencies tested |
| `rival` | 2 | Fits the competing fundamental and misses the target |
| `rival_harmonic` | 1 | Fits a competing harmonic and misses both fundamentals |
| `ambiguous` | 2 | Fits both the target and a competing frequency |
| `neither` | 1 | No match, including any rate when both reflectors are still |
| `withheld` | 1 | Explicit decision without a rate |
| `missing` | 1 | No record at a scheduled tick |

Repeat without `--rival-harmonics` to compare only fundamentals. The two ambiguous values at 6 and 8 seconds then count as matches. At 10 seconds the target has stopped and 72 counts as `neither`. The flag includes orders 2, 3 and 4 of the rival only. Decide which orders to test before reading the output. For a secondary channel, label its independent oscillator as the target and the primary oscillator as the rival.

## Prepare a synchronized capture

1. Measure each reflector independently. Check clock offset and drift before and after the run. Reject runs with missing references or uncertain alignment. Label constant-rate intervals before examining the estimates. Include source stops, equal rates and detuning. Keep the two drives, geometry, firmware versions and capture delays in the run log.
2. Set zero at the first scheduled evaluation. Use integer milliseconds. Reference columns are `start_ms,end_ms,target_cpm,rival_cpm`. Contiguous intervals include the start and exclude the end. Use positive decimal rates in cycles/min or `none` for verified absence of periodic motion. Unknown motion invalidates the reference.
3. Use one `at_ms,rate_cpm` file per method and configuration. Map each evaluation to its scheduled tick using independently synchronized timestamps and record IDs. Preserve actual timestamps separately. Check the original measurement time against interval boundaries and reject misaligned captures. Keep ticks in strictly increasing order at multiples of `--tick-ms`. Use a positive rate or `withheld` for an explicit rejection. Omit missing records. Never fill gaps with the last result. Home Assistant state changes alone cannot establish the schedule or distinguish missing records from rejections.

Review individual intervals, especially after either drive stops. Repeated ticks may share a signal window. These counts describe the recorded stream and provide no clinical or hardware validation.
