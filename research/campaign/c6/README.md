# R3 · Can a small C++ crossing estimator reproduce the Python calculation?

[Deutsch](README.de.md) · [Plan](../r3/PLAN.md) · [Counts](parity.csv) · [Diagnostic header](../../../esphome/tests/c6_crossings.h)

**All 1,155 accepted synthetic windows gave the same report decisions on the host.** Of 1,536 windows, the native gate rejected 381 before comparison. Python and the [frozen C++ port](https://github.com/Puma7/HACheckBaby/commit/93d8f87a4a621a2c432e3288d398c33695d05989) both withheld on 213 more and both reported on 942. On Windows the maximum absolute difference across those paired reports was below 0.000001 cycles/min. This compares implementations. It does not measure frequency error against a moving target.

Both produced 12 reports on 96 stopped traces containing an impulse and 96 reports on 96 identical signals assigned to a different source. No clean-stop rate survived the crossing checks. The upstream gate rejected all 96 fixed-reflector windows, leaving no estimate for comparison there.

## Scope and controls

This ports only the [R2 line-centred crossing estimator](../adaptive/run.py). It fits a straight baseline over the last five seconds, reconstructs the signal on a uniform grid, smooths it and times the last three zero crossings. A's estimate supplies the prior period. This test excludes the joint sinusoidal fit, local phase estimation and adaptive selection.

- The original host-side [UART replay](../endpoint/replay.cpp) selects the suffix and computes A. Both implementations receive the same original double timestamps and binary32 phase on that suffix. The independent C++ port sees neither scene names nor target rates. The shared gate, prior and generator limit the independence of this comparison.
- Indices 17500–17515, both 10 and 25 Hz, all 16 R2 scenes and the three baseline conditions none, neg_up and pos_down give 48 windows in each of 32 rows. Index 17600 is reserved for smoke tests. Reporting disagreements and absolute differences over 0.001 cycles/min fail separately. A shared omission measures no numerical agreement. Matching reports on identical foreign motion give no evidence of source attribution.
- The [host controls](replay.cpp) include short, malformed, flat, gapped and oversized input. The first correctness check on a 48/min sine with 0.35 rad offset and 0.035 rad/s drift failed a 0.5/min target-error bound. On a five-second window at 8, 10, 25 and 51 Hz, the Python reference itself gives 48.793–48.827/min. This bias survives a faithful port. The C++ regression compares against those reference values and retains the original 0.001/min parity threshold.
- At most 256 input samples span at least 5 seconds, hence the inferred grid has at most 51 Hz and 256 points. Two fixed arrays of 13 doubles hold interpolation history and Gaussian weights. Only three root times are retained. The estimator allocates no heap memory. The caller owns the suffix. This bounds storage and work but gives no device timing or peak stack measurement.

## Reproduce

From the repository root with Python, NumPy 2 and a C++17 compiler as in [R1](../README.md). Use a new filename for each export.

~~~sh
python research/campaign/c6/run.py --quick
python research/campaign/c6/run.py --out crossings.csv
python esphome/check_build.py --check-only
~~~

With the ESPHome version pinned in [CI](../../../.github/workflows/ci.yml), `python esphome/check_build.py` links the normal image first and then the [standalone C6 probe](../../../esphome/tests/c6-crossings.yaml) in a separate build directory. The probe uses a synthetic 12-second sine and a volatile local result. It has no radar, network or Home Assistant path. Nothing is uploaded. The production YAML does not include this code. Linking does not establish on-device arithmetic, sampling deadlines, stack reserve or sensor accuracy.
