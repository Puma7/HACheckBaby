# Updating the MR60BHA2 kit and comparing algorithms

[Deutsch](ota-and-runtime.de.md) · [ESPHome setup](../../esphome/README.md) · [Bench checks](radar-validation.md)

Use an instrumented mechanical fixture away from children. Isolate the test device from live alerts. Updates interrupt reporting. CheckBaby is experimental and cannot establish that a baby is safe.

## What changes on the black kit?

Check the markings on both boards before choosing an image. The enclosure alone cannot identify the hardware.

| Layer | How it changes | What to record |
| --- | --- | --- |
| Seeed MR60BHA2 radar | Separate, closed firmware. Seeed documents a wired USB procedure using its own tool. | Hardware revision and actual module firmware version, or unknown |
| XIAO ESP32-C6 | ESPHome reads radar messages over UART and runs the CheckBaby calculations. USB installation and subsequent wireless updates target this controller. | Project `checkbaby.mr60bha2`, version `0.1.0-alpha.5`, source commit, ESPHome build version |
| Home Assistant | The ESPHome integration exposes controls and diagnostics. ESPHome Device Builder or the ESPHome CLI builds and uploads images. | Integration versions and effective settings for each run |

Keep the radar firmware fixed during comparisons. Seeed's [Home Assistant guide](https://wiki.seeedstudio.com/ha_with_mr60bha2/) and [kit FAQ](https://wiki.seeedstudio.com/getting_started_with_mr60bha2_mmwave_kit/) describe the two update paths. A separate radar update can require reinstalling the XIAO application.

## Update safely

Updates of the XIAO controller are built to fail safe: a failed or bad update leaves the previous firmware running. Each layer below covers what the one before it cannot.

| Layer | Protects against | How |
| --- | --- | --- |
| Two app slots | Interrupted upload, power loss during the upload, wrong or damaged file | The upload goes into the inactive slot. ESP-IDF checks the image (chip type, checksum) before it switches. Until then the running firmware stays untouched. |
| Bootloader rollback | Crash, watchdog reset or boot loop of the new image | A new image starts as "pending". Any reset before it is confirmed returns to the previous image. |
| CheckBaby update guard | New image runs but is useless: wrong Wi-Fi or API key, no Home Assistant, radar not read | The hub confirms a new image only after 60 s uptime, 20 valid radar frames and 30 s of uninterrupted Home Assistant connection. Otherwise it returns to the previous image after 10 minutes. Ordinary restarts are unaffected. |
| Safe mode | Even the previous image keeps failing | After 5 boots without success the controller starts only Wi-Fi and OTA for a repair upload. |
| Full flash backup over USB | Everything above failed | The ESP32-C6 serial bootloader is in ROM. No firmware can overwrite it, so a USB restore always works as long as no eFuse security option is burned. The template never enables secure boot, flash encryption or signed OTA, and `esphome/check_build.py` refuses them. |

None of this detects an image that runs, reaches Home Assistant and reads the radar but computes wrong values. Repeat the [bench checks](radar-validation.md) after every update. The radar module's own firmware is a separate matter, see [below](#radar-module-firmware).

### Once, over USB, at the bench

1. **Back up the whole flash.** Connect the kit with a USB-C data cable. Use the `esptool` that comes with ESPHome and replace `PORT` (for example `/dev/ttyACM0` or `COM5`):

   ```sh
   esptool --chip esp32c6 --port PORT read-flash 0 ALL checkbaby-backup.bin
   esptool --chip esp32c6 --port PORT verify-flash 0 checkbaby-backup.bin
   ```

   The file must be 4 MB (4194304 bytes) and `verify-flash` must report a match. It holds the firmware and all settings, including Wi-Fi password and keys. Keep it private and keep two copies. If the port does not appear, hold the XIAO's BOOT button while plugging in.
2. **Install this release once over USB.** Use `esphome/mr60bha2-checkbaby.yaml` and `esphome/components/` from the same commit, with your existing device name, API key and OTA password in `secrets.yaml`. From `esphome/` run `esphome run mr60bha2-checkbaby.yaml` and pick the serial port. Only a USB installation writes the bootloader. OTA never replaces it, and a bootloader from an older build may be unable to roll back. The [build check](radar-validation.md) uses disposable credentials. Never install its test image.
3. **Run the rollback drill** below once, so you have seen the protection work on your own device.

### Every update

1. Check that **Firmware Update Status** shows `Ready` or `Update confirmed`, Home Assistant is running and the power supply is stable. Keep USB reachable.
2. Build from one commit. CI compiles the template with ESPHome 2026.11.3 and fails if the image uses more than 90 % of an OTA slot. With another ESPHome version, read the size line of your own build.
3. Install wirelessly from Device Builder, or with the [CLI](https://esphome.io/guides/cli/) and the verified address in place of `DEVICE_IP`. Watching the log shows the guard's decision:

   ```sh
   esphome run mr60bha2-checkbaby.yaml --device DEVICE_IP
   ```

4. **Firmware Update Status** shows `Checking new firmware`, then `Update confirmed` after one to two minutes. Do not restart the device meanwhile: an unconfirmed restart counts as a failure and returns to the previous firmware.
5. Check **Controller Firmware**, the API connection, the effective calibration and fresh UART data.

| Firmware Update Status | Meaning | What to do |
| --- | --- | --- |
| `Ready` | Normal start, nothing to check | Nothing |
| `Checking new firmware` | New image is on probation, at most 10 minutes | Wait. Do not restart. |
| `Update confirmed` | New image passed and stays | Bench checks |
| `Rolling back` / `Last update rolled back` | New image failed, previous one runs again | Read the log line `New firmware failed its check (...)`, fix the cause, try again |
| `Updated without rollback protection` | The bootloader is too old to roll back | Install once over USB (step 2 above) |

### Rollback drill

Copy your YAML, set `lab_version: "rollback-drill"` and under `update_guard:` set `min_radar_frames: 100000`. The radar cannot deliver that many frames within 10 minutes, so this image always fails its check without any change to wiring. Install it wirelessly. The status shows `Checking new firmware`, the device restarts after about 10 minutes and then shows `Last update rolled back`, with **Controller Firmware** back at the previous version. Delete the drill copy afterwards.

### Recovery

1. **Automatic.** A failed update returns to the previous image by itself.
2. **Safe mode.** Press **Safe Mode** in Home Assistant, or wait for 5 failed boots. Measurements pause. Upload a working build within 5 minutes, otherwise the device restarts normally.
3. **USB.** Restore the backup, which brings back firmware and settings exactly:

   ```sh
   esptool --chip esp32c6 --port PORT write-flash 0 checkbaby-backup.bin
   ```

   Alternatively install a known working build with `esphome run` over USB. Repeat the bench checks afterwards.

### Radar module firmware

The rollback above covers only the XIAO. The MR60BHA2 module has its own closed firmware. Seeed's [kit guide](https://wiki.seeedstudio.com/getting_started_with_mr60bha2_mmwave_kit/) updates it over a pass-through sketch on the XIAO, calls this risky, warns that the module can become unusable, offers only a J-Link recovery and no support for that case. The procedure also replaces the XIAO firmware, so restore your backup afterwards. Leave the radar firmware alone unless a Seeed release fixes a problem you actually have, and record the **Radar Firmware** value before and after.

### Optional encrypted OTA migration

The template keeps `password: !secret ota_password` for compatibility. Password authentication alone allows unencrypted uploads. Use a trusted network. The encrypted Home Assistant API and OTA are separate connections.

For a paired device, follow [ESPHome's migration guide](https://esphome.io/components/ota/esphome/#encryption). Either route needs ESPHome 2026.9.0 or later and keeps the existing `api.encryption.key`.

- **Two installs** (until ESPHome 2027.3.0). Install once keeping the password. Wait for the device log to show `Encryption: offered, plaintext accepted`. Then replace the OTA `password:` line with `encryption:` at the same indentation, reinstall and verify `Encryption: required`. **ESPHome 2027.3.0 removes the plaintext fallback that the first install relies on.**
- **One install** (also after 2027.3.0). Add `encryption:` with `allow_plaintext_upload: true` below it and keep `password:` for this single install. Install, verify `Encryption: required`, then remove both `allow_plaintext_upload` and `password:` from the YAML.

Retain `encryption:` in future builds. If unsure, use USB. The update guard and rollback work the same with either setting.

## Compare without reflashing

Switch between compiled experiments using the exposed controls. Keep comparison results read-only and separate from alerts. Record the active settings, reference motion and time. After a change, wait for a fresh measurement window. A heartbeat only confirms publication. Check source, quality, UART discards and recovery from signal loss against the [bench protocol](radar-validation.md). Recheck settings after every reboot. Put lasting calibration in the hub YAML. Adding a new implementation requires a new build.

The [XIAO ESP32-C6](https://wiki.seeedstudio.com/xiao_esp32c6_getting_started/) has a RISC-V application core up to 160 MHz, 512 KB SRAM and 4 MB flash. [Rust supports this target](https://docs.espressif.com/projects/rust/book/getting-started/toolchain.html). The existing [Rust DSP library](../../firmware-rs/crates/mr60bha2-dsp/) can cross-build for `riscv32imac-unknown-none-elf`. It still needs linking into an application before it can run on the kit. Keep ESPHome for networking, OTA and Home Assistant. Before adopting a Rust kernel, compare identical inputs, complete image size against the OTA slot, free heap and stack, worst evaluation time and UART gaps with Wi-Fi active. A language change alone guarantees no size or accuracy improvement.
