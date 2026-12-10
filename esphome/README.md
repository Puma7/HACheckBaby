# CheckBaby ESPHome Firmware for Seeed Studio MR60BHA2

> **Not a medical device.** This firmware provides a **breathing-movement hint**, not medical breathing monitoring or SIDS protection. It is not clinically validated on infants and can fail without warning. Always follow safe-sleep guidelines and keep a simple backup baby monitor.

## Why a custom ESPHome component?

Seeed's stock ESPHome component (`seeed_mr60bha2`) has four limitations that hurt baby-monitoring reliability:

1. **Deduplication freezes `last_reported`:** identical consecutive readings are dropped, so steady healthy sleep looks like a dead sensor after 120 s.
2. **`0.0` is swallowed and `1.0` leaks through:** when the radar loses the chest (e.g., holding your breath), it drops to `1.0` (which looks like a number) or stops publishing instead of reporting `no_motion`.
3. **Heart rate stays frozen when nobody is in bed:** after leaving the room, the last measured heart rate (e.g. `78 bpm`) can remain stuck for hours.
4. **Adult-only band and room-wide presence:** `Person Information` covers ~4–6 m (the whole room), and the built-in vital estimator is tuned for adult breathing (12–25/min), whereas newborns breathe 30–60/min and have heart rates of 100–180 bpm.

`checkbaby_mr60bha2` replaces the stock component on the XIAO ESP32-C6 of your MR60BHA2 kit:

- Parses raw **`0x0A13` phase frames** (`total_phase`, `breath_phase`, `heart_phase`, ~144° per mm of chest movement at 60 GHz) using an ESP32-C6-optimized single-pass Goertzel spectral scan (dual-channel `total_phase` + `breath_phase`) in two live-switchable bands:
  - **`Infant (20-90/min)`**: breathing 20–90/min, heart 90–200 bpm.
  - **`Adult (Desk Test)`**: breathing 9–36/min, heart 48–120 bpm — so you can validate breath-hold, leave-zone and rate tracking on yourself right on your desk.
- Uses **`0x0A04` 2D crib coordinates `(x, y)`** (filtering empty `(0, 0)` target slots, with automatic `0x0A16` distance-window fallback supporting both meters and cm as well as legacy 4-byte float payloads, plus `0x0A17` fallback) and asymmetric debounce (**10 s** enter / **60 s** leave), ignoring parents standing outside the crib zone.
- Detects **gross body movement** via phase velocity and Doppler (`dop_index`) so rolling or lifting the baby never triggers a false no-breathing alert.
- Publishes every **2 s** without deduplication, uses a wrap-safe 64-bit monotonic clock, drains large `0x0A08` point-cloud frames cleanly (up to 256-byte payloads), and clears rates to `unknown` (`NAN`) as soon as the bed is empty or the radar is unusable.
- Automatically turns **off** the bright onboard WS2812 RGB LED on boot for nursery use, and includes `captive_portal:` plus `Restart` / `Safe Mode` buttons for recovery.

## Flashing onto the MR60BHA2 Kit (XIAO ESP32-C6)

1. In Home Assistant's **ESPHome Builder** (or local ESPHome CLI):
   - Copy the folder `esphome/components/checkbaby_mr60bha2/` into your ESPHome config directory under `components/checkbaby_mr60bha2/` (or uncomment the GitHub `external_components:` block in the YAML).
   - Copy `esphome/mr60bha2-checkbaby.yaml` into your ESPHome config directory and ensure `secrets.yaml` defines `wifi_ssid`, `wifi_password`, `api_encryption_key` (generate with `openssl rand -base64 32`), `ota_password`, and `fallback_ap_password`. On ESPHome `< 2026.9`, replace `channel_colors: GRB` with `rgb_order: GRB`.
2. Connect the MR60BHA2 kit via USB-C and install the firmware (subsequent updates work over Wi-Fi OTA).
3. Add the ESPHome device in Home Assistant (**Settings → Devices & services → ESPHome**).

## Desk Test (before mounting over the crib)

1. Place the MR60BHA2 upright on your desk, 60–90 cm in front of your chest.
2. On the ESPHome device page in Home Assistant, switch **Detection Profile** to **`Adult (Desk Test)`**.
3. For faster desk testing, temporarily lower **Leave Bed Delay** to `15 s` (remember to restore it to **`60 s`** for the nursery!).
4. Check four things:
   - **Normal breathing:** `Vital Status` shows `periodic`, `In Bed` is `On`, `Breathing Rate` tracks your breaths/min, and `Heartbeat` increments every 2 s.
   - **Hold your breath for 20–25 s** (stay still): within ~5–12 s `Vital Status` switches to `no_motion` and `Breathing Rate` drops to `0.0`.
   - **Move / lean forward quickly:** `Vital Status` switches briefly to `gross_motion` and `Motion` turns `On`.
   - **Walk away from your desk:** after `Leave Bed Delay`, `In Bed` turns `Off`, `Vital Status` switches to `bed_empty`, and both `Breathing Rate` and `Heart Rate` immediately become `unknown` (never frozen).

## Mounting in the Nursery

- Mount **0.6–1.0 m** above the mattress at roughly **45°** aimed at the baby's torso, with no metal or thick wood blocking the line of sight.
- **Cable safety:** keep the USB power cable and mount completely out of reach (at least **1 m** away from the crib bars / routed securely behind furniture).
- Switch **Detection Profile** back to **`Infant (20-90/min)`** and **Leave Bed Delay** back to **`60 s`**.
- Measure your crib bounds using the **Distance** sensor and adjust **Bed Zone X Min/Max** and **Bed Zone Y Min/Max** so a parent standing beside the crib sits outside the zone.

## Pairing with CheckBaby

In CheckBaby (**Sleep place** settings — works both with Frigate camera/audio AND in **Radar-Only** mode without camera or microphone):

| CheckBaby Sleep Place field | ESPHome Entity |
|---|---|
| **Vital status sensor (radar)** | `sensor.checkbaby_radar_crib_vital_status` |
| **Vital heartbeat sensor (radar)** *(recommended)* | `sensor.checkbaby_radar_crib_heartbeat` |
| **Breathing rate sensor (radar)** | `sensor.checkbaby_radar_crib_breathing_rate` |
| **Heart rate sensor (radar)** | `sensor.checkbaby_radar_crib_heart_rate` |
| **Presence sensor for the bed** | `binary_sensor.checkbaby_radar_crib_in_bed` |
| **Motion sensor** *(optional, for Radar-Only)* | `binary_sensor.checkbaby_radar_crib_motion` |

### Diagnostic Entities (Hardware Verification)

Three diagnostic entities help verify your physical MR60BHA2 module right from Home Assistant:

- **`text_sensor.checkbaby_radar_crib_radar_firmware`**: passive radar module firmware version from `0xFFFF` (e.g. `1.6.10` or `1.6.12`, `unknown` until received).
- **`sensor.checkbaby_radar_crib_phase_frame_rate`**: measured arrival rate of raw `0x0A13` phase frames in Hz (typically ~10 Hz on v1.6.4+ or ~25 Hz on v1.6.3; `0 Hz` indicates `0x0A13` is absent and the component is falling back to built-in rates).
- **`sensor.checkbaby_radar_crib_uart_checksum_errors`**: cumulative TinyFrame checksum errors (should remain `0` after boot).

Leave **Breathing-movement alert** switched **off** (shadow mode) for the first 1–2 weeks of real nights and review the nightly vital-coverage report before enabling live alerts.

## Running the C++ DSP Unit Tests & Parallel Rust Conformance Suite

```bash
g++ -std=c++17 -Wall -Wextra -Werror -O2 \
  -I esphome/components/checkbaby_mr60bha2 \
  esphome/tests/test_mr60bha2_dsp.cpp -o /tmp/test_mr60bha2_dsp
/tmp/test_mr60bha2_dsp
```

A parallel `no_std` Rust implementation of the exact same UART parser and DSP core (with `riscv32imac-unknown-none-elf` cross-compilation, C FFI bridge, UART capture replay CLI, and a shared C++/Rust conformance check) lives in [`firmware-rs/`](../firmware-rs/README.md).

