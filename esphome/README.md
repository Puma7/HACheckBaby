# CheckBaby ESPHome Firmware for Seeed Studio MR60BHA2

[Deutsche Fassung](README.de.md)

> **Not a medical device.** This firmware provides a **breathing-movement hint**, not medical breathing monitoring or SIDS protection. It is not clinically validated on infants and can fail without warning. Always follow safe-sleep guidelines and keep a simple backup baby monitor.

## What the firmware changes

ESPHome on the XIAO ESP32-C6 processes the MR60BHA2 UART stream. Flashing the XIAO leaves the closed radar firmware unchanged. Profiles select algorithm frequency bands. They establish no suitability for an age group.

Checks include phase timing, spectral ambiguity and position conflicts. Uncertain attribution or poor signal quality can produce `unusable`. The `periodic` status denotes periodic movement. The `no_motion` status has no diagnostic meaning. See the [source guide](../docs/en/vital-sources.md) for raw values and outages.

## Flashing onto the MR60BHA2 Kit (XIAO ESP32-C6)

1. In Home Assistant's **ESPHome Builder** (or local ESPHome CLI):
   - Copy the folder `esphome/components/checkbaby_mr60bha2/` into your ESPHome config directory under `components/checkbaby_mr60bha2/` (or uncomment the GitHub `external_components:` block in the YAML).
   - Copy `esphome/mr60bha2-checkbaby.yaml` into your ESPHome config directory and ensure `secrets.yaml` defines `wifi_ssid`, `wifi_password`, `api_encryption_key` (generate with `openssl rand -base64 32`), `ota_password`, and `fallback_ap_password`. On ESPHome `< 2026.9`, replace `channel_colors: GRB` with `rgb_order: GRB`.
2. Connect the MR60BHA2 kit via USB-C and install the firmware (subsequent updates work over Wi-Fi OTA).
3. Add the ESPHome device in Home Assistant (**Settings → Devices & services → ESPHome**).

## Bench connectivity check

Use a secured bench. Check the ESPHome link, advancing heartbeat and fresh UART input after boot. Disconnect and reconnect the device. Check that HA detects the outage, discards old readings and waits for fresh data. The heartbeat only shows controller activity.

[Seeed](https://wiki.seeedstudio.com/getting_started_with_mr60bha2_mmwave_kit/#installation-method-and-sensing-range) warns that seated desk rates may be inaccurate. [MR60BHA2 §7](https://files.seeedstudio.com/wiki/mmwave-for-xiao/mr60/datasheet/MR60BHA2_Breathing_and_Heartbeat_Module.pdf#page=10) requires one person in the detection area. Test the signal path with an independently controlled moving fixture. Never use a child or breathing exercises for acceptance. Quiet nights and high coverage cannot reveal missed events. **Leave the breathing-movement alert off.**

## Limits of position estimates

**Keep devices, adapters, batteries and the entire cable route at least 1 m from every part of the cot and out of reach.** Attach nothing to the cot. Use independent supports that cannot fall into it. If the sensing geometry conflicts with these limits, omit the sensor. [CPSC / JPMA](https://www.cpsc.gov/s3fs-public/5066.pdf) warns of strangulation from monitor cords.

The `bed_yaw_deg` adjustment only rotates reported 2D coordinates. Pitch, height, reflections and hidden targets can all affect attribution. Range alone gives no lateral position. A zone cannot reliably exclude signals from adjacent people. Test empty scenes, boundaries, interference and multiple targets on a bench.

Set the profile, zone and delays in the `checkbaby_mr60bha2` YAML block. HA controls apply only at runtime. Restart or OTA restores the YAML values. Y limits are independent of radial range limits. Each minimum must be below its maximum.

## Pairing with CheckBaby

In CheckBaby (**Sleep place** settings — works both with Frigate camera/audio AND in **Radar-Only** mode without camera or microphone):

| CheckBaby Sleep Place field | ESPHome Entity |
|---|---|
| **Vital status sensor (radar)** | `sensor.checkbaby_radar_crib_vital_status` |
| **Vital heartbeat sensor (radar)** | `sensor.checkbaby_radar_crib_heartbeat` |
| **Breathing rate sensor (radar)** | `sensor.checkbaby_radar_crib_breathing_rate` |
| **Heart rate sensor (radar)** | `sensor.checkbaby_radar_crib_heart_rate` |
| **Presence sensor for the bed** | `binary_sensor.checkbaby_radar_crib_in_bed` |
| **Motion sensor** *(optional, for Radar-Only)* | `binary_sensor.checkbaby_radar_crib_motion` |

### Home Assistant diagnostics

Use the actual entity IDs on the device page. For example, `sensor.checkbaby_radar_crib_radar_firmware` remains unknown until receipt of `0xFFFF`. Review phase rate, checksum errors, discarded data, source, position source and quality together. A 0 Hz reading alone does not establish that raw rates are active.

[Device checks](../docs/development/radar-validation.md) · [Bench reference and metrics](../hardware/README.md)

With working audio and the breathing-movement alert off (default), a lost optional radar can cause only an INFO entry (`vital_sensor`) with no push or local alarm. In radar-only mode or with the alert enabled, a detected outage while monitoring is active counts as a monitoring failure. Delivery depends on HA, the configured channels and power. Test a disconnection and recovery on the bench. Keep a separate audio monitor.

## Running the C++ DSP Unit Tests & Parallel Rust Conformance Suite

```bash
g++ -std=c++17 -Wall -Wextra -Werror -O2 \
  -I esphome/components/checkbaby_mr60bha2 \
  esphome/tests/test_mr60bha2_dsp.cpp -o /tmp/test_mr60bha2_dsp
/tmp/test_mr60bha2_dsp
```

A parallel `no_std` Rust implementation of the exact same UART parser and DSP core (with `riscv32imac-unknown-none-elf` cross-compilation, C FFI bridge, UART capture replay CLI, and a shared C++/Rust conformance check) lives in [`firmware-rs/`](../firmware-rs/README.md).
