# Updating the MR60BHA2 kit and comparing algorithms

[Deutsch](ota-and-runtime.de.md) · [ESPHome setup](../../esphome/README.md) · [Bench checks](radar-validation.md)

**For the first USB migration** use the [HA kit](../../esphome/BENCH.md) and [acceptance criteria](../../hardware/first-run.md) first. The older procedure below assumes a known configuration.

Use an instrumented mechanical fixture away from children. Isolate the test device from live alerts. Updates interrupt reporting. CheckBaby is experimental and cannot establish that a baby is safe.

## What changes on the black kit?

Check the markings on both boards before choosing an image. The enclosure alone cannot identify the hardware.

| Layer | How it changes | What to record |
| --- | --- | --- |
| Seeed MR60BHA2 radar | Separate, closed firmware. Seeed documents a wired USB procedure using its own tool. | Hardware revision and actual module firmware version, or unknown |
| XIAO ESP32-C6 | ESPHome reads radar messages over UART and runs the CheckBaby calculations. USB installation and subsequent wireless updates target this controller. | Project `checkbaby.mr60bha2`, version `0.1.0-alpha.6`, source commit, ESPHome build version |
| Home Assistant | The ESPHome integration exposes controls and diagnostics. ESPHome Device Builder or the ESPHome CLI builds and uploads images. | Integration versions and effective settings for each run |

Keep the radar firmware fixed during comparisons. Seeed's [Home Assistant guide](https://wiki.seeedstudio.com/ha_with_mr60bha2/) and [kit FAQ](https://wiki.seeedstudio.com/getting_started_with_mr60bha2_mmwave_kit/) describe the two update paths. A separate radar update can require reinstalling the XIAO application.

## Install and recover

1. Save a known working USB installation image, matching YAML, local component directory, build version and private settings before updating. Confirm how to restore the previous installation. Keep binaries and secrets private. Images can contain credentials.
2. Use `esphome/mr60bha2-checkbaby.yaml` and `esphome/components/` from the same commit. Follow the setup guide for `secrets.yaml`. Preserve the existing device name, [native API encryption key](https://esphome.io/components/api/) and separate OTA password for a paired device. The [build check](radar-validation.md) uses disposable credentials. Never install its test image.
3. Use a USB-C data cable for a new installation or when the current OTA configuration is unknown. From `esphome/`, run `esphome run mr60bha2-checkbaby.yaml` and select the serial port. A device already running compatible ESPHome with known credentials can receive the update wirelessly.
4. For subsequent builds choose wireless installation in Device Builder, or use the [CLI](https://esphome.io/guides/cli/) with the verified device address in place of `DEVICE_IP`.

   ```sh
   esphome run mr60bha2-checkbaby.yaml --device DEVICE_IP
   ```

   Keep power stable. A networked build host can stay elsewhere. The XIAO needs power and Wi-Fi, with USB still accessible for recovery.
5. After reboot, verify the project version, API connection, effective calibration and fresh UART data. If startup fails repeatedly, [safe mode](https://esphome.io/components/safe_mode/) may allow a repair upload. It suspends measurements and offers no guarantee of rollback. If unreachable, restore the known working build over USB and repeat the bench checks.

### Optional encrypted OTA migration

The template keeps `password: !secret ota_password` for compatibility. Password authentication alone allows unencrypted uploads. Use a trusted network. The encrypted Home Assistant API and OTA are separate connections.

For a paired device, follow [ESPHome's migration guide](https://esphome.io/components/ota/esphome/#encryption). First install with ESPHome 2026.9.0 or later, keeping the password and existing `api.encryption.key`. Wait for the device log to show `Encryption: offered, plaintext accepted`. Only then replace the OTA `password:` line with `encryption:` at the same indentation. Reinstall and verify `Encryption: required`. Retain that setting in future builds. If support is uncertain, use USB.

## Compare without reflashing

Switch between compiled experiments using the exposed controls. Keep comparison results read-only and separate from alerts. Record the active settings, reference motion and time. After a change, wait for a fresh measurement window. A heartbeat only confirms publication. Check source, quality, UART discards and recovery from signal loss against the [bench protocol](radar-validation.md). Recheck settings after every reboot. Put lasting calibration in the hub YAML. Adding a new implementation requires a new build.

The [XIAO ESP32-C6](https://wiki.seeedstudio.com/xiao_esp32c6_getting_started/) has a RISC-V application core up to 160 MHz, 512 KB SRAM and 4 MB flash. [Rust supports this target](https://docs.espressif.com/projects/rust/book/getting-started/toolchain.html). The existing [Rust DSP library](../../firmware-rs/crates/mr60bha2-dsp/) can cross-build for `riscv32imac-unknown-none-elf`. It still needs linking into an application before it can run on the kit. Keep ESPHome for networking, OTA and Home Assistant. Before adopting a Rust kernel, compare identical inputs, complete image size against the OTA slot, free heap and stack, worst evaluation time and UART gaps with Wi-Fi active. A language change alone guarantees no size or accuracy improvement.
