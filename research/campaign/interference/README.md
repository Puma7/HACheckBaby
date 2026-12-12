# Can agreement identify the moving source?

[Deutsch](README.de.md) · [Counts](summary.csv) · [Runner](run.py) · [Two-source bench](../../../hardware/source-metrics.md)

**Reject strict agreement as a source test.** It failed both [predefined criteria](../r3/PLAN.md). After the target stopped, it reported on 129 of 288 windows with a competitor. For 121 of those 129 the adaptive method had reused E. Only eight retained a local estimate. With both sources active the stricter rule also lost one unambiguous target match.

| Six competing settings, 288 windows per condition | E | Adaptive | Strict |
| --- | ---: | ---: | ---: |
| Both active, target only | 86 | 86 | 85 |
| Both active, competitor only | 16 | 6 | 5 |
| Both active, ambiguous | 64 | 57 | 57 |
| Both active, neither | 66 | 89 | 36 |
| Both active, no report | 56 | 50 | 105 |
| After target stop, any report | 193 | 205 | 129 |
| Of those, competitor-compatible | 91 | 60 | 55 |

The native gate rejected 48 windows with both active and 82 after the stop. In separate controls adaptive reported on 0/48 clean stops and 48/48 unrelated replacements. The strong 72/min competitor and its harmonic alias were both rejected upstream on 48/48 windows. Identical rejection cannot establish source recognition.

**The reflection angle mattered.** With 1.4 rad swing at 110°, E doubled 41/48 rates and adaptive doubled 37/48. The native gate rejected seven. All 37 retained by strict were doubled and reused E. At 130° all three methods matched 48/48. At 120° across both amplitudes, the native gate rejected all 96 distorted records. Each method matched 96/96 after synthetic I/Q centering, as on the direct controls. This recovered coverage at 120°. The [frozen test](https://github.com/Puma7/HACheckBaby/commit/6b33dfa5cbd11fddf096f00f2e959d12d783e18c) never applied centering at 110°. A [separate follow-up at 110°](CENTER.md) tests correction on fresh data.

## Measurements and checks

The [R2 replay](../adaptive/run.py) sends just total phase and fixed 70 cm distance through the actual C++ parser. Each synthetic record lasts 12 s and starts a fresh processor. All methods use the accepted suffix. E is the firmware estimate. Adaptive is the frozen R2 selector. Strict keeps adaptive only when E exists and is within 2 cycles/min. Adaptive can itself reuse E, and `reused_E` counts those cases. Even local agreement uses the same phase samples.

Each of 24 seeds (15000–15023) supplies both 10 and 25 Hz with arrival jitter up to 0.085 sample intervals and fixed endpoints. Within one seed and cadence all scenes share timestamps and target phase. The 26 scenes × 48 records give 1,248 paired windows including deliberate copies. The three methods share the windows. The rows are dependent.

- The phase mixtures add a 36/min target at 0.32 rad and Gaussian noise with standard deviation 0.016 rad. In `stop_*` the target term drops to zero after 10.8 s. The competitor continues. It is absent in `alone`, otherwise 36, 39, 48 or 72/min in `equal`, `near`, `apart` or `octave`, with 0.16 rad amplitude or 0.48 rad for `strong`. This is a signal injection, without a model of how hardware mixes tracks.
- `replacement` reuses `on_alone` but labels the only source as unrelated. `harmonic` reuses `on_octave_strong` but labels the 72/min tone as a target harmonic. The replay rejects any difference in decisions between each pair. The two labels are intentionally indistinguishable from these data.
- The separate complex simulation adds a static return of magnitude 2 at 110°, 120° or 130° to a unit return with 0.8 or 1.4 rad phase swing at 36/min. Direct, distorted and corrected signals share independent Gaussian noise on each I/Q component with standard deviation 0.006. Only at 120° do we also test [R1 circle centering](../physics/run.py) on the full synthetic record before converting to phase. It estimates the center from the data. This requires complex samples, whose availability on the device is unconfirmed.

## Reading the counts

`native_rejected`, `method_withheld` and `reported` partition each row. Reports match only the active target, only the competitor, both (`ambiguous`) or neither within ±2 cycles/min plus 0.00001 rounding allowance. Paired gains and losses count target matches including ambiguous ones. `double_target` overlaps those classes and counts rates near twice the active target. `absent_reports` counts all reports when the intended target is absent, including valid frequencies of other sources. Neither count identifies a mechanism. Withholding provides no evidence of quiet.

Run from the repository root with the [R2 environment](../adaptive/README.md). The output filename must be new.

~~~sh
python -m unittest discover -s research -p test_interference.py
python research/campaign/interference/run.py --quick
python research/campaign/interference/run.py --out interference.csv
~~~

Smoke seeds 15100–15101 are separate. No human, physical radar, secondary UART channel or alarm path was tested.
