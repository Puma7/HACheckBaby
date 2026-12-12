# Radar experiments of 12 December 2026

[Deutsch](PLAN.de.md) · [Starting point](https://github.com/Puma7/HACheckBaby/tree/9f7e0dcf5fe85e91bef9a6ab0e73907ab740b7e5)

This series uses synthetic inputs only. The live controller, HA, alerts and thresholds stay unchanged. Software replay and the response of physical radar to a moving target are separate questions. No human recordings, medical claims or installation instructions are part of this experiment.

## Questions fixed before the new runs

| Experiment | Factors | Main checks |
| --- | --- | --- |
| Transitions | motion onset, stop, restart, residual oscillation, interference, target departure, missing data and clocks | Count wrong states separately from no decision. Include the delay and trials without recovery. |
| Secondary tone | harmonics 2–4, detuning, amplitude ratio, mixed and dedicated channels, leakage | Distinguish withheld, misassigned and unidentifiable components, including a missing second source. |
| RF model | radial projection, phasor addition, clutter, indirect paths, wrapping, sampling | Compare processing variants on the same interference. Include indistinguishable controls. |
| Timing | UART service, stalls, batching, overflow, deadlines and timer wrap | Check the actual loop with simulated I/O, pair regular outputs with lab off and on. |
| Controls | 6/9/12 s × 0.01/0.02/0.04 Hz × 0.25/0.50/0.95 | Compare against 12 s, 0.02 Hz and 0.50 using independent development and evaluation traces. |
| Endpoint | established A–E, naive median, signal consensus, frequency-slope model and a conditional alternative | Measure the frequency at the last input, including nonlinear change and interfering oscillators. |

## Endpoint comparison protocol

Use the actual UART parser and A–E code as a gate and baseline. Feed the same samples to offline candidates. Each synthetic record stands on its own. Use 10 and 25 Hz, development indices 0–15 and separate evaluation indices 1000–1047. Include stationary motion, frequency ramps, reversal, frequency steps, near tones, amplitude modulation, impulses, a pause, noise and swapped origin. Reserve an out-of-family challenge for the final run. Do not select thresholds on evaluation data.

Primary engineering measure is the number of windows with an estimate within ±2 cycles/min of the injected instantaneous frequency, divided by **all positive windows**. Report coverage, errors on reported windows, high error tails, negative-control outputs, and paired comparisons on common windows. Use clustered uncertainty by independent trial index, keeping its scenes and sample rates together. A sensitivity margin is a test convention without clinical meaning. A lower error purchased by declining difficult windows is not sufficient for adoption.

## Publication

Save each independently reproducible milestone as its own Git commit with commands and aggregate data. Leave rough scratch files and intermediate binaries outside Git. Document unsuccessful approaches, limitations and the next discriminating measurement. Do not replace a baseline or deploy on the basis of simulation.

