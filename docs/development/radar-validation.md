# MR60BHA2 bench checks

[Deutsch](radar-validation.de.md) · [Hardware precautions](../../hardware/3d-prints/README.md)

The XIAO image processes messages from the separate radar module. Neither a successful build nor matching C++ and Rust estimates establishes accuracy in infants. Use an instrumented fixture with independent timing, away from a child. Do not rely on this experimental breathing-movement hint for safety decisions.

## Reproduce the build

From the repository root in an isolated Python 3.13 environment, run the following commands.

```sh
python -m pip install esphome==2026.11.3
python esphome/check_build.py
```

The script copies the component and both YAML files into a temporary directory, creates disposable settings, checks both configurations, tests invalid zones and links the custom C6 image. It never uploads firmware. With only PyYAML installed, `--check-only` checks the wiring of the templates and sensors without compiling.

## Bench acceptance

1. Record the board, module firmware version, ESPHome version, source commit, configuration and reference instrument. Keep the independent reference log. Reject runs with missing timing.
2. Set the **hub** in the YAML to a distinctive test configuration, e.g. yaw +35°, X 0–75, Y 20–135 cm, radial bounds 30–110 cm, adult profile, leave delay 30 s. These are test inputs, not mounting recommendations. Check the effective values on blank flash, reboot and OTA. The template controls read back the processor every 2 s. Live trials are temporary. Reboot restores the hub values and ignores previously stored controls. Put durable changes in the hub YAML.
3. Try crossing two limits. The last valid values must remain visible and **Calibration Rejected** must turn on. A valid edit clears that warning. Changes invalidate prior evidence. Y changes must leave the radial window alone. Check **Vital Source**, **Position Source**, **Vital Quality** and **Invalid Frames** alongside **Vital Status**. A heartbeat only indicates that the adapter is publishing.
4. With known periodic motion, test a flat signal, off-zone motion, simultaneous targets, signal loss and recovery. Replay identical frames with regular sampling, jitter and 300/500 ms bursts. A burst or ambiguous target must not yield a confident rate. At startup the adapter discards any pre-existing queue. A service gap of at least 250 ms, a nearly full queue or a failed read clears tracking. An unchanged discard count cannot exclude all driver-level loss.
5. Run at least 24 h with the reference fixture, including Wi-Fi reconnects, log traffic, concurrent sensors and the highest observed frame rate. Record resets, missing reports, **UART Discard Events**, checksum errors and minimum free loop stack. Compare independent timestamps against **Maximum UART Service Gap** and **Maximum DSP Evaluation**. The counters restart on boot. Capture them externally to avoid hiding resets. The supplied loop stack is 16,384 bytes. As provisional engineering targets require at least 4,096 bytes free, evaluation and service gaps each shorter than the shortest observed phase interval, no unexplained resets, missed frames or new discards under normal load. Test deliberate overload separately and verify clean reacquisition. These margins still require on-board measurements.
6. For the stock example, observe actual sensor `last_reported` timestamps in Home Assistant for more than 120 s while equal packets arrive. Stop the UART separately and confirm a timeout produces an unknown reading. A missing packet cannot be recovered by `force_update`.

## Replay timing

Use one line per record, with monotonic acquisition time in seconds followed by hex bytes. Retain the timing of idle gaps and simultaneous arrivals. Prefer source-side timestamps over a later USB read. Run the following command.

```sh
cargo run --manifest-path firmware-rs/Cargo.toml -p mr60bha2-cli -- replay capture.hex --format timestamped-hex
```

Automatic detection recognizes decimal timestamps. Use explicit `timestamped-hex` for integer seconds. Mixed timed and untimed records are rejected. Raw binary and plain hex produce an **UNTIMED** summary with counts, checksums and firmware only. The previous synthetic `--step-ms` option has been removed. The host replay does not measure board CPU load or detect driver overruns.

Use `--bed-zone 0,75,20,135` for X/Y and `--bed-distance 30,110` for the separate radial bounds in cm. Set both to the values used during the capture.
