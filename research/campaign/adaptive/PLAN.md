# R2 protocol for combining local cycles and firmware estimates

[Deutsch](PLAN.de.md) · [R1](../README.md) · [Starting revision](https://github.com/Puma7/HACheckBaby/tree/48885b016b81b3af20ab34f685cdaff48b18999c)

Can a joint fit of the phase baseline, drift and oscillation recover local cycle timing when the baseline moves? Can disagreement between a crossing and a local phase estimate guide a fallback to firmware E? This is a synthetic offline experiment. It changes no device, Home Assistant state or alert.

## Design fixed before evaluation

- Use the R1 endpoint UART replay, native gate and accepted total-phase suffix. Pair 10 and 25 Hz, development indices 9100–9107, evaluation 10000–10031, smoke 9200–9201. Freeze the candidate code in a commit before opening evaluation results. Keep development separate.
- Reuse the thirteen local-cycle scenes, including the late step, crossing sources, an identical signal from a different source, pause, noise and missing samples. Add weak continuing motion, a fixed reflector and a corrupting impulse after a stop. Cross each scene with no added baseline and all four combinations of ±0.35 rad offset and ±0.035 rad/s drift. These are engineering stressors.
- Compare native E, E with the same recent-motion check as the selector, R1 line-centred crossings, joint-fit crossings, local agreement alone and the adaptive fallback. No estimator sees scene, seed or truth. Short windows and withheld estimates remain in the denominator.
- Primary outcome is hits within ±2 cycles/min of the final instantaneous frequency over **all target windows**. Report paired gains and losses against E and R1 line, wrong estimates, abstentions, MAE and nearest-rank P95 on reports. Bootstrap whole evaluation indices together across conditions, rates and scenes. Keep control outputs separate by scene. Never count an abstention as observed quiet.
- In the identical-source control require bitwise equivalent decisions to steady motion. No method is expected to infer identity. Report any outputs under interruption and noise, and the cost of the motion check on weak movement. No threshold selection from held-out results.

An isolated endpoint cannot establish recovery timing, sensor accuracy, source attribution or physical alert delivery. The two-source bench should retain the reference and observed clocks and score missing output slots separately.
