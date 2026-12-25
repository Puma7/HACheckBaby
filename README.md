<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/brand/logo-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/brand/logo-light.png">
  <img alt="CheckBaby" src="docs/assets/brand/logo-light.png" width="420">
</picture>

### Local-First Baby Monitor for Home Assistant

Combining **Frigate** audio & video, optional **60 GHz mmWave radar** (`Seeed MR60BHA2`) breathing-movement hints, optional **privacy-first AI checks** — installed via HACS / Home Assistant Marketplace.

**English** · [Deutsch (German)](README.de.md) · [Documentation](docs/en/README.md) · [MR60BHA2 Firmware](esphome/README.md) · [Bench prototypes](hardware/3d-prints/README.md) · [Lab](lab/README.md)

[![CI](https://github.com/Puma7/HACheckBaby/actions/workflows/ci.yml/badge.svg)](https://github.com/Puma7/HACheckBaby/actions/workflows/ci.yml)
[![Lab](https://github.com/Puma7/HACheckBaby/actions/workflows/lab.yml/badge.svg)](https://github.com/Puma7/HACheckBaby/actions/workflows/lab.yml)
[![Home Assistant 2026.2+](https://img.shields.io/badge/Home%20Assistant-2026.2%2B-41BDF5?logo=home-assistant&logoColor=white)](https://www.home-assistant.io/)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
[![License: MIT](https://img.shields.io/badge/License-MIT-1A6B7C.svg)](LICENSE)
[![Languages: EN | DE](https://img.shields.io/badge/Languages-EN%20%7C%20DE-0F2942.svg)](README.de.md)

</div>

---

> [!WARNING]
> **CheckBaby is NOT a medical device.** It provides a **breathing-movement hint**, not medical breathing monitoring or SIDS protection. It cannot prevent sudden infant death and can fail without warning. It supports your supervision and safe-sleep guidelines; it replaces neither. Always keep a simple dedicated audio baby monitor as an independent fallback.

---

## Screenshots (Live from the CheckBaby Lab)

All screenshots below were captured directly from a real Home Assistant `2026.12` instance running CheckBaby in the [CheckBaby Lab](lab/README.md) with simulated devices and a drawn crib (no real child footage is ever committed to this repository).

### The CheckBaby Page — One Sentence, the Picture, One Big Button

![The CheckBaby page: calm, crying, and a fault with what to do](docs/assets/screenshots/parents-view.en.png)

It comes with the integration, in the sidebar and as a card. It never shows a quiet night if a sensor is missing or the connection is lost.

### Live Nursery Dashboard — Calm Sleep vs. Active Critical Alert

| Calm Sleep (`Asleep`, `-50 dBFS`, Radar `36 /min` & `128 bpm`) | Escalated Crying Alert (`Critical`, `-19 dBFS`, One-Tap Acknowledge) |
|---|---|
| ![CheckBaby Dashboard — Calm Sleep](docs/assets/screenshots/lab-dashboard-calm.png) | ![CheckBaby Dashboard — Active Alert](docs/assets/screenshots/lab-dashboard-alert.png) |

*Notice in the right screenshot: even when the optional AI assessment reports `All fine`, CheckBaby's deterministic crying alert still escalates to `Critical` — AI can add context or raise an alert, never suppress a deterministic alert.*

### Native Home Assistant Integration & Device View

| Integration Overview (`custom_components/checkbaby/brand/`) | Device Controls, Diagnostics & Activity Log |
|---|---|
| ![CheckBaby Integration Overview](docs/assets/screenshots/lab-integration-overview.png) | ![CheckBaby Device Controls](docs/assets/screenshots/lab-device-controls.png) |

---

## Architecture at a Glance

CheckBaby separates its **deterministic, local-first core** (`custom_components/checkbaby/monitor.py`) from optional vital sources and optional AI checks. Every alert tier works locally without cloud dependencies.

```mermaid
flowchart LR
    subgraph Sources["Local Signal Sources"]
        F["Frigate MQTT / Entities<br/>(crying, yell, dBFS, motion, zones)"]
        S["Optional Room Sensors<br/>(door, bed presence, climate, smoke, internet)"]
        R["Optional 60 GHz Radar / Vital Engine<br/>(Seeed MR60BHA2 C++/Rust DSP or RTSP engine)"]
        A["Optional AI Task<br/>(Gemini, OpenRouter, or local Ollama)"]
    end

    subgraph Core["CheckBaby Core (Home Assistant)"]
        M["Deterministic State Machine & Rules<br/>Fail-Closed Watchdog · Learned Noise Floor<br/>Privacy Mode · 3 Alert Levels"]
    end

    subgraph Outputs["Multi-Channel Alerts & Safety Net"]
        P["Companion App Push<br/>(iOS Critical · Android Alarm + TTS · Seen / Snooze)"]
        L["Local Bedroom Alarm<br/>(Siren / Smart Light — no internet needed)"]
        D["Dead-Man Outage Buzzer<br/>(ESPHome heartbeat fallback)"]
        U["HA Dashboard, Notifications<br/>Sleep Log & Morning Report"]
    end

    F --> M
    S --> M
    R --> M
    A -. "Adds context or raises only<br/>(blocked in Privacy Mode)" .-> M
    M --> P
    M --> L
    M --> D
    M --> U
```

---

## Key Features

- **Guided setup (zero YAML):** Tick what you have (camera, radar, room sensors) and answer only the questions for it. Frigate cameras and radar devices are found by themselves, and a test alert goes to your phones before the setup ends. Configure child profile (newborn / infant / toddler), sleep places (multiple places per child, multiple children), notification phones via checkboxes, optional AI task, and intended-use acknowledgement directly in Home Assistant.
- **Flexible Sources — Including Radar-Only Mode:** Works with Frigate over MQTT (`audio/crying`, `audio/yell`, `audio/scream`, `audio/cough`, `audio/dBFS`, `status/audio`, motion, person, pet in bed zone), plain Home Assistant entities, or a **radar/vital source alone** without camera or microphone.
- **Child State & Learned Noise Floor:** Tracks `asleep`, `restless`, `awake`, `crying`, `attended`, `not_in_bed`, and `unknown` based on durations rather than single blips, while adapting to continuous white noise automatically.
- **Three-Tier Alert Escalation:**
  - **Hint (`INFO`):** Minor notices (climate/humidity, wake-window notes, minor source hints) without waking parents.
  - **Warning:** Sent to the parent on duty first, escalating to everyone after a configurable timeout (default 3 min).
  - **Critical:** Bypasses Do Not Disturb (iOS Critical Alerts, Android `alarm_stream` + optional `TTS` over `alarm_stream_max`), ignores cooldowns, repeats every 30 s (less often after ten minutes), and drives a **local bedroom siren/light** after 60 s (or immediately when an internet sensor reports an outage).
  - Interactive push buttons (**Seen**, **Quiet for 5 min**, **Live**), optional lock-screen snapshot toggle (`push_image`), babysitter mode, and mirror notifications in Home Assistant's own bell menu.
- **Watchdog and outage buzzer.** Check the configured sources and test the optional [buzzer automation](blueprints/automation/checkbaby/outage_buzzer.yaml) separately. An optional source fault can remain informational.
- **Optional Privacy-First AI Assessment:** Asks Gemini Decision 2 with one OpenRouter key, or any Home Assistant `ai_task` (Google Gemini, OpenRouter, or local Ollama), with a strict JSON schema, hourly budget, timeout, and fallback chain. Reaches a warning on its own, critical only after a confirming second look, provides cross-modal context on `no_breathing` alerts (`no_breathing_ai`), **never suppresses deterministic alerts**, and sends **zero images in Privacy Mode**.
- **Experimental radar.** [Install it from the browser](https://puma7.github.io/HACheckBaby/), no ESPHome knowledge needed. [ESPHome](esphome/README.md) processes MR60BHA2 UART output on the XIAO ESP32-C6. [Rust](firmware-rs/README.md) provides a comparison. The zone cannot attribute a signal to a particular person. Leave the breathing-movement alert off.
- **Daily Helpers:** Sleep log, sleeping bag TOG suggestion, wake-window "Usually tired from" sensor, coughing counter, automated morning report with 7-night vital baselines, audio relay (VOX) to a speaker, guided function test, and privacy-safe diagnostics export.

---

## Hardware and cable safety

**Keep devices, adapters, batteries and the entire cable route at least 1 m from every part of the cot and out of reach.** Attach nothing to the cot. Use independent supports that cannot fall into it. If the sensing geometry conflicts with these limits, omit the sensor. [CPSC / JPMA](https://www.cpsc.gov/s3fs-public/5066.pdf) warns of strangulation from monitor cords.

The [3D models](hardware/3d-prints/README.md) are bench prototypes only. Never use them on or above a cot.

| Model | Local RTSP / ONVIF |
|---|---|
| Reolink E1 / E320 / E321 | Requires Reolink Home Hub or NVR. |
| Reolink E1 Pro / E330 | Standalone support. Check firmware and enable the required stream. |

Check the exact revision for Ethernet and test local video and audio in Frigate. See [Reolink](https://support.reolink.com/articles/900000617826-Which-Reolink-Products-Support-CGI-RTSP-ONVIF/).

---

## Honest Status & Limits

Read this before installing. CheckBaby is under active pre-v1.0 development:

| Component | Automated CI & Lab Verification | Real-Nursery / Infant Hardware Status |
|---|---|---|
| **Home Assistant** | Core tests, integration tests and simulated lab scenarios | Verify push delivery, real Frigate topics and configured AI providers in your environment. [Checklist](docs/development/phase-0-checklist.md) |
| **MR60BHA2** | Synthetic UART tests and C++/Rust comparison | Unvalidated on infants. Real accuracy, attribution and alert latency remain open. |
| **3D prints** | Nominal geometry tests and a script for mesh checks | Bench only. Assembly, cable retention and load capacity unverified. |
| **Camera Vital Engine** (`engine/`) | Full `pytest` + strict `mypy` suite + real-process Lab test against synthetic test patterns | Tested on synthetic patterns only; never run against a real camera or child |

---

## Requirements

- **Home Assistant 2026.2 or newer** (with HACS or Home Assistant 2026.11+ Marketplace)
- An **MQTT broker** and the Home Assistant MQTT integration (for Frigate and/or Vital Engine)
- **Frigate** with audio detection (`crying` and `yell` added to `audio.listen`) — *or* plain Home Assistant entities / a radar vital source alone
- The **Home Assistant Companion App** on parents' phones (plus strongly recommended: a local bedroom siren or smart light that works without internet)

---

## Installation

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Puma7&repository=HACheckBaby&category=integration)

1. **Add to HACS / Home Assistant Marketplace:**
   - **One-click HACS:** Click the button above → **Download** → restart Home Assistant.
   - **Manual HACS:** HACS → Integrations → `⋮` → **Custom repositories** → add `https://github.com/Puma7/HACheckBaby` (category: **Integration**) → **Download** → restart Home Assistant.
   - **HA 2026.11+ Marketplace:** **Settings → Marketplace → Add from link** → paste `https://github.com/Puma7/HACheckBaby`.
2. **Configure CheckBaby:** Go to **Settings → Devices & services → Add integration → CheckBaby** and complete the short pages (child, what equipment you have, sleep place, who is told, a test alert on your phones, optional AI assessment, intended-use notice).
3. **Test alert delivery.** With the phone silent and Do Not Disturb on, press **Test alert** on the device page. Verify the sound and inspect the delivery report in Home Assistant. This checks only the notification path. Keep the breathing-movement alert off.

Step-by-step instructions and the first function test are in [**Installation**](docs/en/installation.md).

---

## Documentation & Repository Map

### User Guides ([English](docs/en/README.md) · [Deutsch](docs/de/README.md))

| Guide | Topics Covered |
|---|---|
| [Installation](docs/en/installation.md) | Requirements, HACS/Marketplace install, guided setup, first function test |
| [Frigate](docs/en/frigate.md) | MQTT topics, Frigate audio config, running without Frigate |
| [How it works](docs/en/how-it-works.md) | Child states, alert levels, escalation, watchdog, noise floor, privacy mode |
| [Entities and actions](docs/en/entities-and-actions.md) | Complete reference of all entities, actions, and return values |
| [AI assessment](docs/en/ai-assessment.md) | Setting up `ai_task`, schema, safety guard rails, consent & privacy |
| [Vital sources](docs/en/vital-sources.md) | Breathing-movement hint, radar & vital engine rules, shadow mode, limits |
| [Hardware](docs/en/hardware.md) | Cameras, bill of materials, safe mounting & cable safety |
| [Safety and privacy](docs/en/safety-and-privacy.md) | Intended use, safe-sleep guidelines, network isolation, cloud AI |
| [Troubleshooting](docs/en/troubleshooting.md) | Every monitoring problem, silent push fixes, crying detection checks |

### Hardware, Firmware, Examples & Lab

| Directory | Contents |
|---|---|
| [`esphome/`](esphome/README.md) | Custom ESPHome C++ DSP firmware & flash config for the Seeed Studio MR60BHA2 Kit ([Deutsch](esphome/README.de.md)) |
| [`firmware-rs/`](firmware-rs/README.md) | Parallel `#![no_std]` Rust DSP crate, C FFI library & offline UART replay CLI ([Deutsch](firmware-rs/README.de.md)) |
| [`hardware/3d-prints/`](hardware/3d-prints/README.md) | Bench prototypes |
| [`engine/`](engine/README.md) | Standalone video micro-motion Vital Engine (Docker / Python / MQTT) ([Deutsch](engine/README.de.md)) |
| [`docs/examples/`](docs/examples) | English & German dashboards, Frigate camera YAML, dead-man buzzer YAML |
| [`blueprints/`](blueprints/automation/checkbaby) | Ready-to-use Home Assistant automation blueprints (quiet house, alert light, gentle soothing, standalone radar, outage buzzer) |
| [`lab/`](lab/README.md) | Real Home Assistant + Mosquitto acceptance & interactive UI lab ([Deutsch](lab/README.de.md)) |

---

## Development & Contributing

Contributions are warmly welcome! This repository uses **English as its primary language** with **German translations maintained in parallel**.

- Read [`CONTRIBUTING.md`](CONTRIBUTING.md) ([Deutsch](CONTRIBUTING.de.md)) and [`AGENTS.md`](AGENTS.md) for architecture rules and local test commands.
- See [`docs/development/audit-and-roadmap.md`](docs/development/audit-and-roadmap.md) ([Deutsch](docs/development/audit-and-roadmap.de.md)) for the full technical audit and roadmap.
- See [`docs/development/phase-0-checklist.md`](docs/development/phase-0-checklist.md) ([Deutsch](docs/development/phase-0-checkliste.md)) for real-hardware verification steps.
- Release notes and recent changes live in [`CHANGELOG.md`](CHANGELOG.md).

## License

Released under the [MIT License](LICENSE).
