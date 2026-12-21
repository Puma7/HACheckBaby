# Transition replay

[Deutsch](README.de.md) · [Full results](results.csv)

This offline experiment feeds synthetic, checksummed UART bytes into the actual C++ processor with its default infant profile. It tests decisions about simulated motion only. No measurements, human recordings, alert timing or clinical validation are involved.

## Reproduce

From the repository root with Python 3.10+ and a C++17 compiler, default g++ or set CXX to clang++. Temporary binaries are removed. Omitting --out prints CSV. The reference run used Python 3.12.6 and Clang 21.1.6 on Windows. Floating point libraries can shift marginal decisions.

~~~sh
python research/campaign/transitions/run.py --quick
python research/campaign/transitions/run.py --out /tmp/transition-results
~~~

Each of 19 cases uses 8, 10, 20 and 25 samples/s, 0.4, 0.7 and 1.1 Hz, phase index 0–3 times π/4 and offsets 1, fs or 2fs samples after 24 s. That gives 144 traces per case, 2,736 total. Quick mode uses 10 and 25 samples/s, 0.7 Hz, phases 0 and 2, first and last offsets. The processor evaluates every 2 s from boot. Only total phase varies. Distance stays at 70 cm unless specified.

The 0.60 rad tone meets the next amplitude continuously at a common displacement. A stop holds that value. Onset starts from constant phase. Restart follows a hold from 16 s. The amplitude steps are 0.000005, 0.001, 0.04, 0.06, 0.079, 0.081 and 0.090 rad. Interference runs continuously through a target stop at 0.55 Hz and 0.12 rad or 2.2 Hz and 0.08 rad. Departure sends explicit absence despite continuing phase. Gross motion uses one Doppler 3 target. Rollback subtracts 0.5 s from subsequent timestamps. Phase, UART and position gaps last 2, 12 and 10.5 s respectively, rounded up to whole samples. Position recovery coincides with a stop. The other gaps resume the tone.

## Reading the results

Each trace contributes eight decisions in [0,16) s plus separate gap decisions. Prior P and N count the preceding evaluation. P means periodic, N no_motion, U unusable, G gross motion and E empty. Wrong counts mean P with a held target or N with continuing target motion. They exclude U. The columns at0 and ge4s give separate numerators and denominators. Examples encode sample rate, frequency, phase index and offset. Goal delays use nearest-rank percentiles conditional on reaching the specified state. Missing counts remain visible. Tail timing requires at least two consecutive hits ending at the last decision. Empty fields mean inapplicable. Overlapping windows are dependent.

- The steady control produced 1,152/1,152 P. A held target retained 185 P through 3 s, none at ≥4 s. All 144 traces reached N, median 5 s and maximum 5.96 s. Before the breathing evidence outlived the transition, 37 of them ended unusable.
- First P after onset or restart took a median 9 s, maximum 13 s. All 48 N at restart occurred exactly at zero, before any distinguishable change. At 0.081 rad the median first P was 1 s but the final sustained run began at 12 s median.
- At 0.001 rad, 7/1,152 N occurred through 3.96 s. At 0.000005 rad the processor returned N on 864/864 decisions at ≥4 s. This synthetic input probes the numerical floor.
- In-band interference alone sustained P on 366/864 decisions at ≥4 s, through 15.96 s. Out-of-band interference produced 0/864 P. The processor returned N on 816 of its 1,152 decisions, because a tone well above the breathing band is no sign of breathing. A single channel cannot attribute a plausible oscillation to a particular target.
- Departure and position recovery each produced 1,152 U. Checks cover expiry, timing, fresh acquisition, weak signals, motion suppression, protocol integrity and the steady control. They intentionally leave observed failure counts visible.
