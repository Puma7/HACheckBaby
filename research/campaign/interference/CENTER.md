# Does estimated centering correct the doubled rates at 110°?

[Deutsch](CENTER.de.md) · [Results](center.csv) · [Code](center.py) · [Original challenge](README.md)

The earlier challenge found doubled rates at 110° but tested centering only at 120°. This **exploratory follow-up** selected 110° after that result. The [code was frozen](https://github.com/Puma7/HACheckBaby/commit/108be9b9986ede6b7acd282e256ed8d2a81b6373) before testing fresh seeds 16000–16023.

**At 110° and 1.4 rad, centering converted every doubled estimate into a fundamental hit on the same record.** Across both noise levels this occurred 40 times for adaptive and 44 times for E. Both methods went from 0/96 to 96/96 hits, including 52 previously rejected windows.

| Phase swing | Noise | Static return | Adaptive hits, raw → centered | E hits, raw → centered |
| --- | ---: | --- | ---: | ---: |
| 1.4 rad | 0.006 | Yes | 0 → 48 | 0 → 48 |
| 1.4 rad | 0.06 | Yes | 0 → 48 | 0 → 48 |
| 0.25 rad | 0.006 | Yes | 0 → 48 | 0 → 48 |
| 0.25 rad | 0.06 | Yes | 0 → 0 | 0 → 0 |
| 0.25 rad | 0.06 | No | 44 → 0 | 47 → 0 |

Each row shows 48 paired records. The remaining direct moving controls kept all 48 hits per condition. With a noisy short arc, centering caused the native gate to reject all 48 direct records. With less noise, the short arc yielded 48/48 hits after centering even though **all 48 fitted centers missed by more than 0.1 unit**. A correct rate cannot establish an accurate center. All stationary records were rejected upstream, including those whose corrected phase crossed the branch cut. These results rule out unconditional centering.

## Matched controls

Each 12 s record models a unit phasor moving at 36/min with 1.4 rad or 0.25 rad phase amplitude, or stationary at phase zero. Independent Gaussian I and Q noise has standard deviation 0.006 or 0.06 per component. Within a seed and cadence, all conditions use the same normalized noise, start phase and arrival jitter (±0.085 sample intervals). The static case adds a constant complex offset of magnitude 2 at 110°. For both geometries compare raw phase with phase after an [algebraic circle fit](../physics/run.py) on the entire record. The fit has no access to the true offset.

The 24 seeds × 2 rates (10 and 25 Hz) × 3 amplitudes × 2 noise levels × 2 geometries × 2 preprocessing choices give 1,152 paired records. The fit removes a constant translation by construction. The runner verifies that paired corrected complex samples agree within 10⁻⁹. Counting both as independent successes would overstate the evidence. Both paths unwrap phase before the shared native C++ gate and [R2 replay](../adaptive/run.py).

- Each row partitions 48 records into native rejections, additional method abstentions and reports. Reports match 36/min, match 72/min or fall into `other`, using ±2/min plus 0.00001 for rounding. On stationary controls any report counts as `other` and also `control_reports`.
- Changes are paired against the raw row for the same method and geometry. `double_to_hit` requires a raw doubled rate and a corrected fundamental on that record. `double_to_withheld` counts abstentions instead.
- `phase_wraps` counts records crossing the phase branch cut before unwrapping. `center_error_gt_0_1` counts fitted centers farther than 0.1 unit from the true offset. This diagnostic uses known simulation truth only after fitting.

~~~sh
python -m unittest discover -s research -p test_center.py
python research/campaign/interference/center.py --quick
python research/campaign/interference/center.py --out center.csv
~~~

Run from the root with the [R2 environment](../adaptive/README.md) and a new filename. Smoke uses seed 16100. This single-cell model leaves out competing moving reflectors and changes in geometry. It requires synthetic I/Q data. Device availability and performance remain unverified.
