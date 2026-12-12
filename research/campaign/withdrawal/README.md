# Earlier withdrawal of a stale rate

[Deutsch](README.de.md) · [Results](results.csv)

This offline test asks how soon a short measurement could withhold a periodic estimate after a simulated stop, and how much valid frequency coverage that costs. The three filters see the same C++ processor decisions. They can only abstain. They cannot alter the processor, infer a quiet state or influence any device or alarm. No human measurements or clinical conclusions are involved.

## Reproduce

From the repository root with Python 3.10+ and g++ or CXX set to clang++. Temporary executables are deleted. Without --out the script prints CSV. Reference run on Windows with Python 3.12.6 and Clang 21.1.6. Floating point libraries can shift marginal results.

~~~sh
python research/campaign/withdrawal/run.py --quick
python research/campaign/withdrawal/run.py --out /tmp/withdrawal-results
~~~

## Experiment

Synthetic UART frames carry total phase and a constant 70 cm distance. The default infant processor evaluates every 2 s. Each event occurs shortly before 20 s, leaving 0.25, 0.75, 1.25 or 1.75 s to the first post-event decision, rounded up to whole samples. The grid crosses 9, 13 and 22 samples/s with 0.43, 0.73 and 1.03 Hz and initial phase 0.23, 1.31 and 2.44 rad at the continuous transition. Quick uses 13 samples/s and 0.73 Hz. Each full case contains 108 traces, eight decisions per trace, two before 4 s. Overlapping windows are dependent.

The 0.60 rad tone stops at its current value or continues. Noise adds deterministic uniform pseudorandom fluctuations bounded by 0.030 rad. The other persistent disturbances are 0.12 rad at 0.61 Hz and 0.08 rad at 2.3 Hz. Weak controls use 0.09 rad throughout. The drop and faint steps end at 0.095 and 0.04 rad. The frequency change goes from 0.43 to 1.07 Hz or from the higher tones to 0.47 Hz.

For a sine with amplitude A and frequency f, the smallest continuous excursion over T seconds is A × (1 − cos(π min(1,fT))). A short interval centered on an extremum attains this bound. A sampled range can miss extrema. Each rule compares the latest native maximum minus minimum with a fraction of that bound, using the actual sample span and the refined candidate frequency.

| Rule | Lookback | Amplitude | Fraction |
|---|---:|---|---:|
| live | unchanged | — | — |
| floor | 1 s | 0.08 rad | 0.50 |
| short | 0.75 s | live spectral estimate | 0.25 |
| long | 1.25 s | live spectral estimate | 0.50 |

## Tradeoffs

The CSV partitions decisions into no live periodic result, additional vetoes and retained P. For moving targets it separately counts retained estimates within ±3 cycles/min, lost matches and retained estimates outside the tolerance. A numerical allowance of 0.0001 cycles/min covers rounding. A matching frequency can be inherited from an earlier window. The tolerance only serves this experiment.

- After a clean stop, short retained 27/864 periodic decisions versus 149/864 live. The latest moved from 3.33 to 0.33 s. Bounded noise gave the same counts.
- Short retained all live matches on the four sustained controls. It lost 97/489 matches after the drop and 129/158 after the faint step. Floor lost 0/489 and 47/158.
- Short retained 350/407 spurious periodic results under in-band interference. None of the filters removed the 93 wrong-rate decisions after frequency changes.

The test supports further offline study of changes in amplitude. It provides insufficient evidence for a live filter. Neither target identity nor a new frequency follows from excursion alone.
