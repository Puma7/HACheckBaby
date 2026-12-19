# CheckBaby 0.1.0-alpha.6 · USB bench candidate

For the Seeed MR60BHA2 kit with **XIAO ESP32-C6, 4 MB**. Isolated mechanical fixture only. Verify both board markings. Only the XIAO is updated. Disconnect alarms. No use with children. This is not a medical device.

## Existing Home Assistant device

In the full checkout run `python esphome/ha_package.py` to create `esphome/dist/CheckBaby-ESPHome-HA-Alpha6.zip`. Extract everything and open **Start.en.html**. It contains instructions, a local YAML exporter, the nine component files, a helper to read your own 4 MB flash twice and a blank test log. No private credentials or installable binary are included.

A stock device can lack a Device Builder configuration. Use the existing hostname including any MAC suffix once. Preserve the existing API key. Create one privately only for a confirmed unencrypted API. Select encrypted OTA for USB migration from stock firmware. Do not use the MR60FDA2 V2.0 listing in the archive linked by Seeed for the MR60BHA2. Verify backup, recovery and alarm isolation first. The alternate command-line method below uses a fixed hostname and an OTA password.

## Before flashing

1. Save the working configuration, keys and a known-good USB recovery image. Use a data cable. Power off any device with the same network name.
2. Extract the entire source kit into a dedicated local directory. Keep the YAML and component together. From that directory use uv with internet access for an isolated Python 3.13 build. Alternatively use Python 3.13 with ESPHome 2026.11.3 installed and replace everything preceding `bench.py` with `python`.
3. Check the sources. For a first installation the second command prompts locally for Wi-Fi credentials and creates a **private** `secrets.yaml`. For an existing device skip `--init` and supply the existing `wifi_ssid`, `wifi_password`, `api_encryption_key`, `ota_password` and `fallback_ap_password`. Existing files are never overwritten by init.

~~~sh
uv run --no-project --python 3.13 bench.py --check
uv run --no-project --python 3.13 bench.py --init
uv run --no-project --python 3.13 --with esphome==2026.11.3 bench.py --build
~~~

4. **Stop on any error.** The final command validates and compiles in a fresh directory. Only on success does it print the new `private-build/<SHA256>/firmware.factory.bin` path. Keep the image private. It contains credentials. Never install a test build with disposable settings.
5. Install that full factory image via USB on the verified XIAO, for example with [ESPHome Web](https://web.esphome.io/). The script never uploads. Never use a factory image for OTA. Alternatively set up both YAML and `components/checkbaby_mr60bha2` in ESPHome Device Builder, configure the five secrets locally, validate, compile and install via USB.

## First run

**Check R2 with references A and E first.** Add R4 only after a stable initial test. At 25 Hz and 10 ms loop spacing R4 met all 2,469 simulated deadlines. With seven steps per pass instead of eight it missed one. At steps and stops, check the reference at both capture and publication. An old rate can persist after a stop. The simulation cannot establish C6 compute time. Stop on any increase in **Lab Missed Deadlines** and record the parameters and latest snapshot ID.

1. Pair the ESPHome device in Home Assistant with the private API key. Verify **Controller Firmware** reads `0.1.0-alpha.6`. Log **Radar Firmware** separately. **Lab Algorithms** boots **Off**. Check heartbeat every 2 seconds, fresh UART data, source, quality, error counters and stack headroom. Disconnect and reconnect. Stale values must never count as new measurements.
2. Run an independently measured mechanical target at 42 cycles/min. Use the **Infant (20-90/min)** frequency band. Adaptive runs require accepted total phase. A different channel, missing occupancy, gross movement or unusable input can keep the state at `waiting`. Keep thresholds unchanged.
3. Repeat with **Off**, **All** (A–E), **R2** (A, E, R2) and **R4** (A, E, R2, R4). Start with a 12 s window, 0.02 Hz radius and 0.50 minimum fit. Allow at least one full stable window before scoring. Changing an A–E switch exits the adaptive preset. Keep all lab entities out of CheckBaby inputs.
4. Log **Lab Tick**, **Lab Record**, heartbeat and HA arrivals against an independent clock. Cover steady motion, a step to 50/min, weak motion, stop at the current position, restart and an empty fixture. Repeat the stop with an additional source at 45/min. A report can be caused entirely by that source. Count missing reports separately. Log firmware, clock and configuration per session.
5. **Stop** on reset, any increase in UART discards or missed deadlines, heartbeat delays, stack headroom below 4,096 bytes or service gaps reaching the shortest observed phase interval. Return to **Off** and investigate. Follow a successful short test with 24 hours under Wi-Fi load. This cannot establish medical suitability.

See `hardware/lab_capture.py`, `hardware/lab-capture.md` and `research/campaign/bench_parity.py` in the repository.
