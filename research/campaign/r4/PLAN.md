# R4 · Protocol of 13 December 2026

[Deutsch](PLAN.de.md) · [R3](../r3/README.md)

Simulation only, starting at 2893dff. Record the protocol and candidates locally before the main run. Separate indices for smoke tests. Retain the criteria on failure. No live changes. These are engineering criteria.

1. **Frequency or phase**. Seeds 21000–21031 at 10 and 25 Hz. Keep one processor per stream from 12 to 15.2 s, evaluating every 0.4 s. Compare E, R2, R3 and competing phase and frequency changes. Primary endpoint 1.2 s after intervention. Pure steps and pure shifts then share the same final phase. Require at least 80% hits each on steps, abrupt and smooth shifts, at most five percentage points net loss against R3 in each active scene and no added control outputs. Pool cadences. Compare to R3 with 4,000 paired whole-seed bootstrap draws. Hit band ±2/min plus 0.00001. Misses include omissions.
2. **Weak movement and stops**. Three amplitudes with and without a step. At 1.2 s retain at least 90% of individual R3 hits per cadence and condition. Empty references are inconclusive. For clean, impulsive and loud stops at most 5% of streams per condition and cadence may report at or after 1.2 s. Also examine restart after 2 s.
3. **Two sources**. Target alone and with a continuing equal, close or distant tone. For attribution require no reports from 1.2 s after target loss and no lost R3 hits on continuing targets at 1.2 s. A byte-identical substitute must produce identical decisions. Any output there refutes unique attribution.
4. **I/Q and reflections**. Seeds 22000–22023. Compare raw phase, circle fitting and conditional centering using observed spread and stability across halves. At each of 105°, 115° and 125° convert at least 80% of wide-arc R2 doubles to hits. No direct hits lost or new stationary reports. Intermediate arcs and drifting reflectors are stress tests. Empty comparisons are inconclusive.
5. **C6 diagnostic**. Compare a bounded full C++ R2 selector on the host with Python using the same accepted sections and A and E inputs from the streams. At least one shared report and omission, identical report decisions and maximum difference 0.001/min. Separate build probe without device data. Agreement does not imply correctness.

Within-stream observations are dependent. Count streams, decisions and controls separately. No inference about device timing or people.
