# CheckBaby ESPHome Firmware for Seeed Studio MR60BHA2

[Deutsche Fassung](README.de.md)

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
- Uses **`0x0A04` 2D crib coordinates `(x, y)`** with an optional **rotatable crib zone (`bed_yaw_deg`)** for corner mounting (filtering empty `(0, 0)` target slots, with automatic `0x0A16` distance-window fallback supporting both meters and cm as well as legacy 4-byte float payloads, plus `0x0A17` fallback) and asymmetric debounce (**10 s** enter / **60 s** leave), ignoring parents standing or sleeping right outside the crib rail.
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

## Mounting in the Nursery (Centered or Corner Mount)

- **Height & downward tilt matter:** Mount **50–80 cm** above the mattress, tilted **35–45° downward** toward the baby's torso center (3D slant distance ~0.7–1.1 m, cleanly inside the MR60BHA2's 0.4–1.5 m sweet spot), with no metal or thick wood blocking the line of sight. Do **not** lay the radar flat at mattress level: shallow grazing angles lose the vertical chest-movement component (`sin(α)`) and get blocked by blankets or slats.
- **Corner mounting works well:** A 90° crib corner fits well inside the radar's wide beam when aimed diagonally (~30–35° yaw) toward the mattress center. Set **`Bed Zone Yaw`** (live in Home Assistant or `bed_yaw_deg:` in YAML) so the 2D zone stays aligned with the crib rails instead of bleeding into an adjacent parents' bed (crucial for co-sleepers / *Beistellbett*).
- **Reach & cable safety (important!):** Babies start grabbing rail-mounted objects around 5–6 months. Never clamp a loose USB-powered enclosure directly onto the low crib rail within reach. Mount rigidly on the wall or a high canopy arm above the corner and route the USB power cable strictly behind furniture (≥ 1 m out of reach of the crib bars).
- Switch **Detection Profile** back to **`Infant (20-90/min)`** and **Leave Bed Delay** back to **`60 s`**.

### Starting Zone Presets (at ~60 cm elevation above mattress)

Because the radar measures 3D slant distance along its tilted beam, `X Max` / `Y Max` include ~10–15 cm of projection margin while the `X = 0` boundary stays razor-sharp along the crib rail:

| Mounting position & crib size | `Bed Zone Yaw` | `X Min .. X Max` (cm) | `Y Min .. Y Max` (cm) | Notes |
|---|---|---|---|---|
| Centered on head/foot rail (`60×120` / `70×140 cm`) | `0°` | `-45 .. +45` | `25 .. 120` (`140`) | Classic centered mount |
| **Left corner**, aimed right (`60×120 cm` crib) | `+35°` | `0 .. +75` | `20 .. 135` | `X = 0` separates left rail / adjacent bed |
| **Right corner**, aimed left (`60×120 cm` crib) | `-35°` | `-75 .. 0` | `20 .. 135` | Mirror of left corner |
| **Left corner**, aimed right (`70×140 cm` crib) | `+35°` | `0 .. +85` | `20 .. 155` | Larger crib / toddler bed |
| **Co-sleeper (*Beistellbett*, `50×90 cm`)**, left corner | `+30°` | `0 .. +65` | `15 .. 105` | Excludes parent sleeping past open side |

**10-second verification:** Stand right outside the crib rail (or lie in the parents' bed) and verify `In Bed` stays `Off`; hold your hand over the crib center and verify `In Bed` turns `On`. If left and right are inverted by your bracket orientation, simply flip the sign of **`Bed Zone Yaw`** and mirror **`X Min` / `X Max`**.

> **Open-Source 3D-Printable Mounting Kit:** Ready-to-customize, support-free OpenSCAD files for both **wall-corner brackets** (safest for all ages) and **crib-corner post clamps + round rod**, RF-clean **MR60BHA2 cradles** (bare PCB or official Seeed case), **universal camera adapters** (UniFi G3/G4/G6 Instant, Tapo C110/C120, Reolink E1 Pro, `1/4"-20`), cable clips, and a **USB wall-adapter vs. powerbank guide** live in [`hardware/3d-prints/`](../hardware/3d-prints/README.md).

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

