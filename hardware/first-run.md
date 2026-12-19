# First MR60BHA2 run on the XIAO ESP32-C6

[Deutsch](first-run.de.md) · [Blank log](first-run.csv) · [USB and recovery](../docs/development/ota-and-runtime.md)

**Isolated mechanical fixture only.** Keep the device away from children and disconnected from alarm paths. No human trials. This protocol describes checks still to be performed. A stable run cannot establish safety or suitability for monitoring.

## Check startup with the lab off

1. Confirm **Controller Firmware** shows `0.1.0-alpha.6` after its first update. Record **Radar Firmware** separately. Verify **Lab Algorithms** starts at **Off** and **Calibration Rejected** is off. Check the effective profile and zone against the test configuration.
2. Observe several minutes of **Heartbeat** at the expected 2 s cadence. Check fresh UART data, **Vital Source**, **Vital Quality** and **Vital Status** separately. A heartbeat alone only shows the controller is publishing. Record the initial counters. A queued UART burst can be discarded at startup. Investigate subsequent increases.
3. Log a deliberate reboot after a stable start. Confirm **Off** and fresh data again. Start a new session after each reboot or settings change. Counters and extrema restart on boot and can span multiple modes.

## Decide whether to continue

Apply these provisional [bench criteria](../docs/development/radar-validation.md) throughout the run. **Stop**, save the readings and last **Lab Snapshot ID**, select **Off** if accessible and investigate before continuing if any of the following occurs.

- Unexpected restart, missing or delayed heartbeat, stale input, rejected calibration, new **UART Discard Events**, **UART Checksum Errors**, **Invalid Frames** or **Lab Missed Deadlines** under normal load. One stall can cause both a discard and a missed deadline. Keep both counts.
- **Minimum Loop Stack Free** below 4,096 bytes.
- **Maximum UART Service Gap** in ms or **Maximum DSP Evaluation** in µs reaches the shortest independently observed interval between phase frames. Convert units first. For example, 40 ms equals 40,000 µs. An average **Phase Frame Rate** cannot establish that minimum.

Without independent timing and measured target motion, record **observation only**. Leave unknown fields blank. Do not mark the timing or accuracy checks passed.

## Compare and stress

Repeat the same sequence in **Off**, **All**, **R2**, then **R4**. Advance only after a stable preceding run. Use the **Infant (20-90/min)** band, 12 s window, 0.02 Hz radius and 0.50 minimum fit. Allow one full stable window before scoring. Test 42 then 50 cycles/min, weak motion, stop, restart and an empty fixture. Repeat the stop with an independent 45 cycles/min source. Record rates persisting after a stop. Distinguish `waiting`, a withheld rate, a missed deadline and missing HA delivery. Never lower thresholds to obtain a rate.

After a stable short run, test for at least 24 h at the highest observed frame rate with logging, concurrent sensors and planned Wi-Fi reconnects. Mark outages and verify reacquisition. Log deliberate overload separately. Preserve controller logs across disconnects.

Use the [CSV](first-run.csv) locally for one row at startup, at each transition or anomaly and at the end. Record absolute counters, UTC time and `observe`, `stop` or `continue`. Note the setup, settings and reason. This summary is separate from the [four synchronized capture files](lab-capture.md) required to compare **Lab Tick**, **Lab Record**, reference motion and HA arrivals.
