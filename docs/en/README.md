# CheckBaby documentation

[Deutsche Fassung](../de/README.md)

CheckBaby is a Home Assistant integration that turns signals from Frigate, optional sensors and an optional AI assessment into a baby monitor. **It is not a medical device.** It supports your supervision and the rules for safe infant sleep; it replaces neither.

**Status of this documentation.** Every page describes what the code does today. The integration is covered by automated tests and runs in a lab with a real Home Assistant and simulated devices. A first installation on a real Home Assistant has taken place; it is not yet confirmed that a push arrives on a real phone, and nothing is known yet about a real Frigate, a real AI provider or a radar sensor. Where a page relies on the documentation of Frigate, ESPHome or the companion app instead of our own measurement, it says so.

## Pages

| Page | What it covers |
|---|---|
| [Installation](installation.md) | Requirements, installation through HACS, the setup dialog step by step, the first function test |
| [Frigate](frigate.md) | What CheckBaby reads from Frigate over MQTT, which Frigate settings it needs, and how to run without Frigate |
| [How it works](how-it-works.md) | Child states, the three alert levels, where an alert arrives (phone, Home Assistant's notifications, local alarm, wall displays), acknowledge and snooze, on duty, modes, the watchdog, the learned noise floor, privacy mode, restarts |
| [Entities and actions](entities-and-actions.md) | Every entity and every action with its fields and return values |
| [AI assessment](ai-assessment.md) | What an AI task is, setting it up, what the AI is asked, when, what it may and may not do, consent and privacy |
| [Vital sources](vital-sources.md) | The breathing-movement hint: radar sensor, vital engine, the rule, shadow mode, known limits |
| [Hardware](hardware.md) | Camera candidates, the buying trap, bill of materials, mounting and cable safety |
| [Safety and privacy](safety-and-privacy.md) | Intended use and limits, safe-sleep basics, network isolation, cloud AI, recording other people |
| [Troubleshooting](troubleshooting.md) | Every monitoring problem and repair issue with cause and fix; no notification on the phone; silent critical alerts; crying not detected |

## Examples

All examples are untested on real hardware. Each file says so at the top and explains what to adjust.

| File | What it is |
|---|---|
| [`dashboard.yaml`](../examples/dashboard.yaml) | Dashboard view made of standard cards, for a Home Assistant set to English. Loaded in the lab with simulated devices. |
| [`dashboard.de.yaml`](../examples/dashboard.de.yaml) | The same view for a Home Assistant set to German (the entity IDs differ, see [Entities and actions](entities-and-actions.md#entity-ids-depend-on-the-language)) |
| [`frigate-camera.yaml`](../examples/frigate-camera.yaml) | Frigate camera section with audio detection for crying |
| [`mr60bha2-checkbaby.yaml`](../../esphome/mr60bha2-checkbaby.yaml) | Custom ESPHome DSP firmware for the Seeed MR60BHA2 radar kit (recommended over stock `seeed_mr60bha2`; see [`esphome/README.md`](../../esphome/README.md)) |
| [`firmware-rs/`](../../firmware-rs/README.md) | Parallel `no_std` Rust DSP crate, C FFI library, and offline UART replay CLI (`0-diff` parity with C++) |
| [`hardware/3d-prints/`](../../hardware/3d-prints/README.md) | Parametric, support-free OpenSCAD corner & wall mounting kit for MR60BHA2 + UniFi Instant / Tapo / Reolink cameras |
| [`esphome-mr60bha2.yaml`](../examples/esphome-mr60bha2.yaml) | Legacy ESPHome configuration using the stock `seeed_mr60bha2` component |
| [`esphome-deadman-buzzer.yaml`](../examples/esphome-deadman-buzzer.yaml) | Outage buzzer (dead-man buzzer): an ESP32 with a buzzer that sounds when Home Assistant stops sending its sign of life |
| [`benchmark_ai.py`](../../scripts/benchmark_ai.py) | CLI to compare Home Assistant `ai_task` models against labeled doll / empty-crib photos with CheckBaby's exact prompt and guard rails |
| [`quiet_house.yaml`](../../blueprints/automation/checkbaby/quiet_house.yaml) | Automation blueprint: run actions while the child sleeps and when it wakes |
| [`alert_light.yaml`](../../blueprints/automation/checkbaby/alert_light.yaml) | Automation blueprint: a light shows warning and critical alerts by colour |
| [`outage_buzzer.yaml`](../../blueprints/automation/checkbaby/outage_buzzer.yaml) | Check that the outage buzzer is armed after reconnecting and respect a manual hold |
| [`radar_no_breathing.yaml`](../../blueprints/automation/checkbaby/radar_no_breathing.yaml) | Automation blueprint without the integration: breathing-movement hint straight from the radar (MR60BHA2: no new breathing rate while the bed is occupied), starts in record-only mode |
| [`radar_reading_check.yaml`](../../blueprints/automation/checkbaby/radar_reading_check.yaml) | Automation blueprint: radar without a reading, estimated breathing rate outside a range, debounced |
| [`radar_bed_presence.yaml`](../../blueprints/automation/checkbaby/radar_bed_presence.yaml) | Automation blueprint: someone in bed / bed empty according to the radar, debounced |
| [`gentle_soothing.yaml`](../../blueprints/automation/checkbaby/gentle_soothing.yaml) | Automation blueprint: quiet white noise and/or a dim night light while the child is restless; stops on crying, sleep, a visit or after a set time |

See [`audit-and-roadmap.md`](../development/audit-and-roadmap.md) for the English technical audit and roadmap, [`phase-0-checklist.md`](../development/phase-0-checklist.md) for the real-hardware verification checklist, and [MASTERPLAN.md](../MASTERPLAN.md) (German) for the original full architecture specification.
