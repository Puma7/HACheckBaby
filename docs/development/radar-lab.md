# Compare five estimators on the same radar input

[Deutsch](radar-lab.de.md) · [Installation and OTA](ota-and-runtime.md) · [Bench checks](radar-validation.md) · [Compiled estimator replay](../../research/embedded/README.md) · [14 offline methods](../../research/README.md)

**Controller 0.1.0-alpha.4 for bench use.** Use a mechanical motion simulator with an independent reference, away from children. Disconnect the device from active alarms. Several methods can agree on the wrong source. Neither a reading nor a missing value establishes a child's safety.

## Change methods without reflashing

1. Install the [YAML and component](../../esphome/README.md) from the same commit on the XIAO. In Home Assistant open the device under **Settings → Devices & services → ESPHome**. Verify **Controller Firmware**. **Radar Firmware** identifies the separate module.
2. Start with **Lab Algorithms → Off**. Log profile, calibration, source, quality, time, UART errors, maximum loop gap and stack headroom under Wi-Fi load. The regular estimator always runs. Keep Lab entities out of CheckBaby inputs and alarm rules.
3. Choose **All**. Select **A** to **E** for a single method. Change individual **Lab … Enabled** switches for combinations. **Custom** preserves the current selection. From **Off** it stays empty until you enable a switch. Disabling the last switch selects **Off**.
4. Read back the applied values after the next update. Changing a setting discards pending calculations and old results. Lab-only changes retain the common input history. Before each trial wait for a full window of stable conditions. Reboot or OTA disables the lab and restores the default parameters and YAML calibration.
5. Export **Lab Record** locally for paired comparisons. Compare windows of the same reference motion. Other sensors reach HA as separate messages. Adding a new method to the compiled set requires a firmware update.

## What is being estimated?

Only a currently accepted periodic phase with unambiguous occupancy and without gross motion starts a comparison. Raw module rates cannot start it. All variants depend on the same upstream choice of channel and frequency. The estimates describe motion in cycles/min. No method publishes an experimental heart rate to HA.

| Choice | Calculation | Limitation |
| --- | --- | --- |
| A | Reference from a Hann window and Goertzel search on a 0.02 Hz grid | Spacing of 1.2/min gives no accuracy guarantee |
| B | Parabola through the peak and its neighbours in A | Interference may move the peak |
| C | Joint fit of sine, cosine, offset and linear trend to UART reception times | Equal weights give edge artefacts more influence |
| D | Model C with time-based Hann weights | Edges count less, fast changes may appear late |
| E | Two separate Hann fits with linear extrapolation from the second midpoint to the last sample | Targets the endpoint. A nearby tone can induce a false slope |

A and B use the regular window. For C to E you can select its most recent part. At 25 Hz the 256-sample ring limits the span to about 10.2 s. Timestamps mark reception at the controller. The exact acquisition intervals inside the module are unknown. The lab cannot independently establish target identity or reverse errors that precede sampling.

| Setting | Range | Default | Effect on C through E |
| --- | --- | --- | --- |
| Lab Fit Window | 6–12 s | 12 s | Maximum duration of the recent segment |
| Lab Search Radius | 0.01–0.04 Hz | 0.02 Hz | Radius around A, multiplied by 4.25 and capped at 0.12 Hz for each half of E |
| Lab Minimum Fit | 0.25–0.95 | 0.50 | Minimum fraction of detrended energy explained, the weaker half for E |

The controller rounds in-range inputs to steps of 0.5 s, 0.005 Hz and 0.05. It rejects invalid inputs. The record contains the applied settings.

Fit quality cannot establish the probability of correct attribution. Short windows, too few cycles or an ill-defined maximum can prevent a reading. Lower errors accompanied by substantially lower coverage may reflect selection bias.

## Records

Export a single-entity **Lab Record** history CSV. From the repository root run `python research/records.py trial.csv`. The [offline reader](../../research/README.md) separates settings and compares paired results with A. Measuring absolute accuracy requires an independent reference.

**Lab Record** contains `off`, `waiting` or a record. A formatting error gives `invalid`. Fields are comma-separated with decimal points.

~~~text
v1,id,end_s,profile,mask,window_s,radius_hz,min_fit,n,span_s,A,B,C,D,E,fit_C,fit_D,fit_E,cost_us
~~~

- `id` matches the heartbeat at the start of the evaluation and wraps to zero after 999999. `end_s` is the last sample time on the controller's clock. Split sessions on reboot, retain the HA timestamp and independently synchronise the reference.
- `profile` is I or A for the scan band. Bits 1, 2, 4, 8, 16 represent A through E. `n` and `span_s` describe the segment available for the fits. A disabled or rejected result is `nan`. Consult the mask.
- `cost_us` sums measured copying and computation time, excluding waits and HA transmission. Between UART checks the controller runs up to eight steps of at most 32 samples each. No additional step starts after 1.5 ms within a pass. A single step can take longer.
- Loss of validity or a missed deadline discards the comparison. The last completed record may remain visible during the next calculation. Pair only by the recorded ID. A history of state transitions cannot by itself count every dropped window or measure outage duration.

## How to decide

Include a target leaving between two reports, or a stale position stream while phase data continues. Once position evidence lapses, the processor must discard prior movement before qualifying a returning target.

Repeat the same script with lab off, single variants and all variants under heavy Wi-Fi traffic. Prespecify intervals of constant motion, ramps, abrupt stop, weak residual motion, interference, empty fixture and link failure. Record coverage and errors against the independent reference, false outputs without a target, time to withdrawal, UART discards, missed deadlines, worst slice time and minimum stack headroom. Stop on resets, data loss, delayed regular reports or unstable timestamps. Keep personal information out of public data.

The regular estimator also checks weak coherent residuals, recent amplitude and spectral support at original timestamps. It rejects additional potential harmonics as heart candidates in the mixed channel. More values may be withheld. These changes apply even with **Off**. Comparing against the previous version requires its saved build or a separate replay. Adopting an experimental method in the regular estimator requires a separate review.
