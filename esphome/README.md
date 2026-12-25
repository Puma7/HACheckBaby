# CheckBaby ESPHome Firmware for Seeed Studio MR60BHA2

[Deutsche Fassung](README.de.md)

> **Not a medical device.** This firmware provides a **breathing-movement hint**, not medical breathing monitoring or SIDS protection. It is not clinically validated on infants and can fail without warning. Always follow safe-sleep guidelines and keep a simple backup baby monitor.

## What the firmware changes

ESPHome on the XIAO ESP32-C6 processes the MR60BHA2 UART stream. Flashing the XIAO leaves the closed radar firmware unchanged. Profiles select algorithm frequency bands. They establish no suitability for an age group.

Checks include phase timing, spectral ambiguity and position conflicts. Uncertain attribution or poor signal quality can produce `unusable`. The `periodic` status denotes periodic movement. The `no_motion` status has no diagnostic meaning. See the [source guide](../docs/en/vital-sources.md) for raw values and outages.

## Controller 0.1.0-alpha.5

This release stops old breathing evidence from turning into `no_motion`, reports an empty bed also while two people stand beside it, and calls the motion sensor unknown instead of off while the radar cannot judge. The [changelog](../CHANGELOG.md) lists all changes.

Wireless updates fail safe. A new controller image stays only after it has read the radar and held a Home Assistant connection. Otherwise the previous image returns after at most 10 minutes. **Firmware Update Status** shows the result. Install 0.1.0-alpha.3 or later once over USB, after a full flash backup, so the bootloader can roll back. See [Update safely](../docs/development/ota-and-runtime.md#update-safely).


The controller can withhold readings when positions disagree or the secondary channel strongly supports the same primary oscillation. A target swap invalidates earlier motion evidence. These checks also apply with the lab off and can discard real overlapping signals. Harmonics in the secondary channel remain ambiguous.

The [OTA guide](../docs/development/ota-and-runtime.md) covers backup, installation, the rollback drill and USB recovery. In the ESPHome device page in HA, select **Lab Algorithms → All** for a paired comparison on a test fixture. The [experiment guide](../docs/development/radar-lab.md) explains the five methods, switches, parameters and exported records. Restarting returns the lab to **Off**. Keep Lab entities out of CheckBaby inputs.

## Scan bands and observed limits

Breathing that stops ends in `no_motion` within about 9 s (infant profile) or 13 s (adult profile), also with sensor noise or a residual heartbeat. This needs breathing seen shortly before. Movement in the breathing band from about 0.03 rad keeps the status at `unusable` instead. These limits come from synthetic signals. They are not verified on the module, on infants or on the bench.

The profile names identify signal-processing settings for bench tests. A frequency inside a scan band can still be rejected. In a software sweep, a clean 0.6 rad motion tone was combined with a 0.08 rad tone at 120/min. The table describes only the motion estimate.

| Profile | Nominal motion band | Synthetic input at 10 Hz | Synthetic input at 25 Hz |
|---|---|---|---|
| `Infant` | 20–90/min | 20–84 detected, 85–90 withheld as ambiguous | 20–84 detected, 85–90 withheld as ambiguous |
| `Adult (Desk Test)` | 9–36/min | 9–12 withheld, too few cycles | 9–15 withheld, too few cycles |

These observations depend on sampling, window length and input signal. The second tone does not validate heart-rate estimation. This simulation establishes neither the accuracy of the real sensor nor its suitability for use on babies. Keep breathing-movement alerts off.

## From the browser, without any configuration

**[Open the installer](https://puma7.github.io/HACheckBaby/)** in Chrome or Edge on a computer, connect the kit over USB and follow the five steps. The page asks for the Wi-Fi after the installation. Home Assistant finds the kit and creates the key for the encrypted connection when you add it.

The page installs [`mr60bha2-checkbaby.factory.yaml`](mr60bha2-checkbaby.factory.yaml), the same firmware as below with three differences, because it is public and contains no password:

- No access point and no upload port in the network. A new Wi-Fi and repairs go over USB.
- New versions appear in Home Assistant as an update (**Firmware**) and are installed after your click, with the same [check and way back](../docs/development/ota-and-runtime.md#update-safely).
- The device name ends with part of its address, so two kits can stand in one home.

Nobody has reported a successful installation on a real kit yet. If you run firmware of your own, [back up the flash](../docs/development/ota-and-runtime.md#once-over-usb-at-the-bench) first.

The workflow [`installer.yml`](../.github/workflows/installer.yml) builds page and firmware with [`build_installer.py`](build_installer.py). In a fork, choose **Settings → Pages → Source: GitHub Actions** once and change the address in the factory file.

## Flashing your own build onto the MR60BHA2 Kit (XIAO ESP32-C6)

1. In Home Assistant's **ESPHome Builder** (or local ESPHome CLI):
   - Copy the folder `esphome/components/checkbaby_mr60bha2/` into your ESPHome config directory under `components/checkbaby_mr60bha2/` (or uncomment the GitHub `external_components:` block in the YAML).
   - Copy `esphome/mr60bha2-checkbaby.yaml` into your ESPHome config directory and ensure `secrets.yaml` defines `wifi_ssid`, `wifi_password`, `api_encryption_key` (generate with `openssl rand -base64 32`), `ota_password`, and `fallback_ap_password`. On ESPHome `< 2026.9`, replace `channel_colors: GRB` with `rgb_order: GRB`.
2. Connect the MR60BHA2 kit via USB-C, [back up the whole flash](../docs/development/ota-and-runtime.md#once-over-usb-at-the-bench) and install the controller firmware over USB. Later OTA updates require a reachable controller and compatible credentials and are rolled back automatically if the new image fails its check.
3. Add the ESPHome device in Home Assistant (**Settings → Devices & services → ESPHome**).

## Bench connectivity check

Use a secured bench. Check the ESPHome link, advancing heartbeat and fresh UART input after boot. Disconnect and reconnect the device. Check that HA detects the outage, discards old readings and waits for fresh data. The heartbeat only shows controller activity.

[Seeed](https://wiki.seeedstudio.com/getting_started_with_mr60bha2_mmwave_kit/#installation-method-and-sensing-range) warns that seated desk rates may be inaccurate. [MR60BHA2 §7](https://files.seeedstudio.com/wiki/mmwave-for-xiao/mr60/datasheet/MR60BHA2_Breathing_and_Heartbeat_Module.pdf#page=10) requires one person in the detection area. Test the signal path with an independently controlled moving fixture. Never use a child or breathing exercises for acceptance. Quiet nights and high coverage cannot reveal missed events. **Leave the breathing-movement alert off.**

## Limits of position estimates

**Keep devices, adapters, batteries and the entire cable route at least 1 m from every part of the cot and out of reach.** Attach nothing to the cot. Use independent supports that cannot fall into it. If the sensing geometry conflicts with these limits, omit the sensor. [CPSC / JPMA](https://www.cpsc.gov/s3fs-public/5066.pdf) warns of strangulation from monitor cords.

The `bed_yaw_deg` adjustment only rotates reported 2D coordinates. Pitch, height, reflections and hidden targets can all affect attribution. Range alone gives no lateral position. A zone cannot reliably exclude signals from adjacent people. Test empty scenes, boundaries, interference and multiple targets on a bench.

Multiple detected targets invalidate the estimate. A single reported target cannot rule out a second person. The `In Bed` entity on the same device cannot independently confirm whose movement the radar measured.

Set the profile, zone and delays in the `checkbaby_mr60bha2` YAML block. HA controls apply only at runtime. Restart or OTA restores the YAML values. Y limits are independent of radial range limits. The radial maximum must reach the far corners of the zone, 128 cm for the default zone, or a target there is lost while only its range is known. Each minimum must be strictly below its maximum. Check **Calibration Rejected** and read back the active settings. A rejected edit leaves the previous zone in effect.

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

The [Rust project](../firmware-rs/README.md) implements the UART parser and live DSP with a C FFI, replay CLI and shared output checks. The optional experiments run in the ESPHome C++ component. The Rust library alone cannot boot or install OTA updates.
