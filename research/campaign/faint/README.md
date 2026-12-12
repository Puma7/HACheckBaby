# R3 · When is a weak continuation believable?

[Deutsch](README.de.md) · [Frozen candidate](https://github.com/Puma7/HACheckBaby/commit/6b33dfa5cbd11fddf096f00f2e959d12d783e18c) · [Paired counts](summary.csv) · [R2 controls](../adaptive/README.md)

**Reject the veto. It removed all 42 adaptive reports on louder noise but cost 56 hits on unchanged weak oscillations and all six hits after a rate change.**

## Test

For each of 24 new seeds (14000–14023), generate the same ten scenarios as [R2](../adaptive/weak.py) at 10 and 25 Hz with three baselines (unchanged, −0.35 rad with +0.035 rad/s, +0.35 rad with −0.035 rad/s). Each scene has 144 windows. The 1,440 observations share seeds and noise across conditions. Each 12 s window contains a change after 10.8 s. The primary rate before the change ranges from 34 to 68 cycles/min.

The actual [C++ processor](../endpoint/replay.cpp) receives the same synthetic UART input for all methods. It picks a common phase suffix or rejects the window. We compare E, R2 adaptive, the previously rejected R2 continuity override and a new veto. The veto can only remove an adaptive result. Neither scene names nor reference frequencies enter the estimators.

At the adaptive frequency, fit a constant, linear trend and sine/cosine pair from 5 s to 1 s before the endpoint. For the last second subtract the fitted baseline, mean-centre observed and predicted oscillations, then fit a single positive gain. Withhold if residual RMS exceeds either 0.022 rad or 55% of observed RMS. A degenerate fit also withholds. Both E and the adaptive frequency use the final second, so this is a retrospective consistency check. It cannot provide an independent validation of frequency or source.

## Falsification criteria

All three unchanged-frequency continuations must retain at least 90% of adaptive hits **each**. Zero adaptive hits makes that check inconclusive. The veto must strictly reduce wrong estimates on the simultaneous rate step, and strictly reduce reports on both louder noise and the rival. No control may increase reports. The identical substitute must produce exactly the same decisions as the 0.07 rad continuation. This last check detects use of labels. A match with the substitute remains a source ambiguity.

| Scene | E | Adaptive | Continuity | Veto | Count per 144 windows |
| --- | ---: | ---: | ---: | ---: | --- |
| 0.04 rad | 144 | 1 | 110 | 1 | Hits at unchanged frequency |
| 0.07 rad | 144 | 132 | 144 | 117 | Hits at unchanged frequency |
| 0.10 rad | 144 | 134 | 141 | 93 | Hits at unchanged frequency |
| 0.07 rad and +8/min | 0 | 6 | 0 | 0 | Hits after step |
| 0.07 rad and +8/min | 144 | 126 | 138 | 9 | Wrong rates on the same step |
| Stop or stop with impulse | 144 | 0 | 0 | 0 | Reports per scene |
| Frozen position | 134 | 0 | 0 | 0 | Reports |
| Louder noise | 144 | 42 | 45 | 0 | Reports |
| Rival at 0.73 Hz | 144 | 132 | 135 | 3 | Reports |
| Identical substitution | 144 | 141 | 144 | 117 | Reports |

The veto kept 1/1 adaptive hits at 0.04 rad, just one hit in 144 windows. At 0.07 and 0.10 rad it kept 117/132 (88.64%) and 93/134 (69.40%). Both failed the 90% requirement. On the rate step it removed 117 wrong outputs but also every correct one. Of 144 frozen-position controls, 10 failed the native gate. The gate admitted all other windows. Reports on the identical substitute fell along with reports on the target. No source was identified.

Hits use ±2 cycles/min inclusive, with 0.00001 rounding allowance. A withheld target is a miss. A report in a control is counted regardless of frequency. The CSV gives total native admissions, paired gains, losses and report changes against adaptive. Vetoes cannot establish quiet or determine alert timing. There was no physical validation or live deployment.

## Repeat from the repository root

Use Python, NumPy 2 and a C++17 compiler as in [R1](../README.md). The smoke test uses separate seeds 14100–14101. Use a new output filename.

~~~sh
python -m unittest discover -s research -p test_faint.py
python research/campaign/faint/run.py --quick
python research/campaign/faint/run.py --out faint.csv
~~~
