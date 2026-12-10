# CheckBaby – Technical Project Audit, Falsification Findings & Roadmap

[Deutsche Fassung](audit-and-roadmap.de.md)

> **Scope & Safety Notice:** CheckBaby is an **awareness, comfort, and safe-sleep support system**, **not a medical device**. It provides a **breathing-movement hint**, not medical breathing monitoring and not SIDS protection. It can fail without warning and never replaces safe-sleep guidelines or a dedicated plain audio baby monitor as an independent fallback.

---

## 0. Implementation & Verification Status

| Work Package | Status | Verification |
|---|---|---|
| **Package 1 – Core Hardening (`custom_components/checkbaby/` & Blueprints)** | **Implemented** | `pytest` (Python 3.13 / HA 2026.2 & Python 3.14 / HA 2026.10, **100% coverage**), `mypy` strict & `pyright` strict (**0 errors**) |
| **Package 2 – Custom ESPHome Firmware (`esphome/components/checkbaby_mr60bha2/`)** | **Implemented & hardened** | C++17 unit tests (`g++ -Wall -Wextra -Werror` + ASan/UBSan in CI), real ESP32-C6 ESP-IDF 5.5.6 build with ESPHome 2026.11.2 (0 errors, 0 warnings); protocol hardening (`0x0A16` m/cm + 4-byte legacy, `0x0A17`, `(0,0)` slot filter, 256-byte `0x0A08` drain), rotated 2D crib zone (`bed_yaw_deg`) for corner mounting, and diagnostic entities (`Radar Firmware`, `Phase Frame Rate`, `UART Checksum Errors`) |
| **Package 2b – Parallel Rust DSP Branch (`firmware-rs/`)** | **Implemented** | `#![no_std]` crate `mr60bha2-dsp` (`#![deny(unsafe_code)]`, `libm` only), `riscv32imac-unknown-none-elf` cross-compile (`12.6 KiB` `.text+.rodata`, `6,960 B` RAM vs. C++ `7,040 B`), **0-diff C++/Rust conformance suite (31 checkpoints)**, C++ `staticlib` FFI link test, `mr60bha2-cli replay` (incl. `--bed-yaw`/`--bed-zone`) & 24h C++/Rust benchmark |
| **Package 3 – Notifications, Frigate 0.17, AI Benchmark, Examples & CI/Lab** | **Implemented** | `push_image` toggle, Android TTS fallback (`alarm_stream_max`), cross-modal `no_breathing_ai` context push, Frigate `status/audio` + `audio/state`, `scripts/benchmark_ai.py`, dashboards/examples, Lab fix (`ubuntu-24.04` + Mosquitto stderr), verified locally against real HA 2026.12 + Mosquitto |
| **Package 4 – 3D-Printable Corner & Wall Mounting Kit (`hardware/3d-prints/`)** | **Implemented** | 6 parametric support-free OpenSCAD models + shared M5 joints (`lib_joints.scad`), watertight 2-manifold STL verifier (`build_stls.sh --check`), 22/22 3D CSG zero-collision tilt checks (`0°–60°`), bilingual USB power & camera guides |
| **Phase C – Real Hardware & 14-Day Burn-In Validation** | Open | Adult desk test (`Adult (Desk Test)`), real phone pushes (iOS/Android DND & TTS), doll night images (`scripts/benchmark_ai.py`), dead-man buzzer, real-kit verification of `Radar Firmware` & `Phase Frame Rate` |
| **Phase D – Newborn Shadow Mode (≥ 14 Nights)** | Open | Evaluate `usable_percent`, dropouts, and `breathing_hints_shadow` before enabling live alerts |
| **Phase E – v1.0 & Community Standard** | Open | ESP Web Tools browser flasher, custom Lovelace card, 2×2 AI contact sheet, HACS default catalog, regulatory review, upstream Seeed PRs only after hardware validation |

---

## 1. Architecture Overview & Safety Invariants

CheckBaby strictly separates the Home-Assistant-free core ([`custom_components/checkbaby/monitor.py`](../../custom_components/checkbaby/monitor.py)) from the Home Assistant bridge ([`custom_components/checkbaby/coordinator.py`](../../custom_components/checkbaby/coordinator.py)):

- **Core:** Purely deterministic, no internal clock (`now` passed into every method), protected by a 100% test-coverage ratchet (`.coveragerc`) and full-night replay suites (`tests/core/`).
- **Safety Invariants:** AI may add to or raise an alert, never suppress or lower a deterministic warning/critical alert; privacy mode blocks all images to AI tasks; critical alerts ignore cooldowns; missing/unusable sources are never reported as "all fine"; local alarms strictly follow `AlertManager.local_wanted`.

---

## 2. MR60BHA2 Root-Cause Analysis & Custom ESPHome Firmware

Real-world symptoms observed on the stock Seeed Studio MR60BHA2 kit (*heart rate frozen at the last value such as 78 bpm all day*, *breathing rate stalling at 1.0 instead of 0 when holding breath*, *`Target Number` / `Person Information` rarely dropping to 0*) stem directly from the stock ESPHome component (`seeed_mr60bha2.cpp`):

1. **Silent deduplication (`if (state == new_val) break;`):** Calm regular breathing stops emitting updates → Home Assistant's `last_reported` ages past 120 s → CheckBaby flags a healthy radar as failed (`vital_sensor`).
2. **Dropping `0.0` in stock ESPHome:** `if (current_heart_rate_int != 0) publish_state(...)`. As long as `0x0F09` (`PEOPLE_EXIST`, 4–6 m range) stays `1`, `0.0` is never published and heart rate freezes indefinitely.
3. **Unreachable `NO_BREATHING`:** `1.0` is rejected as an invalid artifact, while suppressed `0.0` only times out after 120 s.
4. **Unused raw UART frames (`115200 8N1`, GPIO16/17):** `0x0A13` (`total_phase`, `breath_phase`, `heart_phase`, ~144°/mm at 60 GHz), `0x0A04` (2D tracked targets `(x, y, dop_index, cluster_index)`), `0x0A16` (distance), `0x0A17` (fallback 2D coordinates), `0x0F09` (presence), and `0xFFFF` (passive radar firmware version).

### Solution (`esphome/components/checkbaby_mr60bha2/`)

Without risky binary patching of the closed-source radar SoC (Andar ADT6101P), a custom ESPHome component runs on the open **XIAO ESP32-C6**:
- Live-switchable **Infant** (`20–90/min`, `90–200 bpm`) and **Adult (Desk Test)** (`9–36/min`, `48–120 bpm`) spectral bands via fast single-pass Goertzel resampling (`< 4 ms` per 2 s tick on RV32IMAC without hardware FPU).
- Rotatable **2D Crib Zone (`bed_yaw_deg`)** with `< 1.5 m` vital-mode `0x0A16`/`0x0A17` fallback so corner-mounted sensors cleanly exclude parents next to a co-sleeper.
- Explicit **`vital_status`** contract (`periodic`, `gross_motion`, `no_motion`, `bed_empty`, `unusable`) published every 2 s without deduplication, clearing stale rates to `NAN`/`unknown` when empty or unusable.

---

## 3. Summary of Resolved Findings (P0 / P1 / P2) & Falsification Fixes

All **5 P0**, **7 P1**, and **P2** core/integration findings — plus **11 additional bugs uncovered by falsification** against real ESPHome 2026.11.2 / ESP-IDF 5.5.6, Home Assistant 2026.12, and the real-time Lab — have been fixed and locked with regression tests (see the full itemized audit table in [`audit-and-roadmap.de.md`](audit-and-roadmap.de.md#3-vollst%C3%A4ndige-befundliste-p0--p1--p2--umsetzungsstatus)). Key highlights:

- **Frigate & Audio:** Subscribes to both `audio/yell` and `audio/scream` plus Frigate 0.17+ `status/audio` & `audio/state`; exact `0.0 dBFS` digital silence no longer triggers "loud" while still triggering `microphone` after 10 min.
- **Sensors & Watchdog:** Unavailable door/motion/smoke sensors fail safe; `DOOR_ATTENDED_MAX_S = 1800 s`; `RESTORE_HOLD_S = 15 s` protects restored rule alerts across HA restarts; `CRYING` overrides false `EMPTY`; conflicting presence sensors resolve to `unknown`, never `empty`.
- **Radar-Only Mode:** Sleep places work without camera/audio (`vital_status_entity` or `breath_rate_entity` promoted to core watchdog source; radar-only guided function test supported).
- **AI Hardening:** `recheck` and `no_breathing` bypass hourly budgets; `view_ok` fails closed; `face_visible: false`, newborn loose hazards, `AlertKind.STANDING`, `PET_IN_BED`/`AIRWAY_RISK` local alarms, and cross-modal `no_breathing_ai` parent context pushes.

---

## 4. Closed-Source Radar Research, `HLK-LD6002H` Fact-Check & Parallel Rust DSP

- **Closed-source radar SoC (`HLK-LD6002` / Andar ADT6101P):** Stock UART has no documented write commands; our firmware stays strictly **RX-only** (zero brick risk). **4-tier strategy:** (1) Safe passive stock UART (done), (2) Test unmodified `v1.6.10`/`v1.6.12` data-collection frames (`0x0A32`/`0x0A34`) if needed, (3) Optional R&D binary patch only on a spare unit with J-Link/SWD recovery (never commit vendor `.bin` files), (4) Long-term open hardware alternative such as **Acconeer A121** for v2.0.
- **`HLK-LD6002H` vs. `HLK-LD6002` (MR60BHA2) & "Baby Rolling":** `HLK-LD6002H` uses both different hardware (`38 × 40 mm`, 5 V) and infant-tuned firmware — **never cross-flash** (brick risk). Official Hi-Link docs list only *unoccupied / person / breathing & heart rate* — "Baby Rolling" is reseller copy. Single 60 GHz wide-angle radar detects turning impulses (`gross_motion`), while actual prone/face-covered detection remains the job of camera + optional Safe-Sleep AI.
- **3D-Printable Corner & Wall Mounting Kit ([`hardware/3d-prints/`](../../hardware/3d-prints/README.md)):** 6 parametric, support-free OpenSCAD models (wall-corner bracket recommended for all ages 0–24+ mo, crib-post clamp + rigid hardware-store rod for newborns 0–5 mo, RF-open MR60BHA2 cradle for `bare_pcb` & `seeed_case`, universal camera plate for UniFi G3/G4/G6 Instant, Tapo C110/C120, Reolink E1/E1 Pro, and `1/4"-20`).
- **Parallel Rust DSP (`firmware-rs/`) & 24h Benchmark:** `mr60bha2-dsp` (`#![no_std]`, `#![deny(unsafe_code)]`) matches C++ with **0 diff** across 31 conformance checkpoints, cross-compiles to ESP32-C6 (`12.6 KiB` `.text+.rodata`, `6,960 B` RAM), links via `extern "C"` FFI, and benchmarks within ~15% of `g++ -O2` (`< 0.1%` ESP32-C6 CPU load over 24h / `23.16 MB` UART + `43,200` ticks).

---

## 5. Roadmap (Phases C – E) & Upstream Policy

- **Phase C (Pre-birth real hardware burn-in):** Flash [`esphome/mr60bha2-checkbaby.yaml`](../../esphome/mr60bha2-checkbaby.yaml) (`Adult (Desk Test)`), validate `Radar Firmware`/`Phase Frame Rate`/breath-hold/bed-empty/corner-zone exclusion, complete [`phase-0-checklist.md`](phase-0-checklist.md) (Frigate crying/yell, iOS/Android DND & TTS pushes, doll night photos via `scripts/benchmark_ai.py`, dead-man buzzer), and run a 14-day soak test.
- **Phase D (Newborn shadow mode, ≥ 14 nights):** Keep breathing-movement alerts in shadow mode alongside a plain audio monitor; inspect morning `usable_percent` and `breathing_hints_shadow` reports before considering live alerts.
- **Phase E (v1.0):** ESP Web Tools browser flasher, custom Lovelace card, 2×2 AI contact sheet, HACS default catalog.
- **Upstream policy:** Do **not** open issues or PRs against `Seeed-Projects/Seeed-mmWave-library` or `limengdu/MR60BHA2_ESPHome_external_components` until every finding is reproduced on real MR60BHA2 hardware and backed by captured UART logs (`mr60bha2-cli replay`).
