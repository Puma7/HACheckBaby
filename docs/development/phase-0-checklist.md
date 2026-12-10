# Phase 0: Checklist for Real-Hardware Verification

[Deutsche Fassung](phase-0-checkliste.md)

These checks require your real Frigate instance, camera, phones, and sensors. Configuration examples in this repository are based on vendor documentation and lab tests and must be verified against real hardware; if anything behaves differently, record the exact error message, topic/payload, and software versions.

## 0. Prerequisites

- [ ] Note Frigate version, Home Assistant version, and MQTT broker version.
- [ ] Note GPU on the Frigate host (model & VRAM, e.g. `nvidia-smi`).
- [ ] If using UniFi Protect: confirm a UniFi Protect console is running and note the exact camera model (`G3` / `G4` / `G6 Instant`).
- [ ] Hardware ready: Seeed Studio MR60BHA2 Kit (XIAO ESP32-C6), optional door contact, temperature/humidity sensor, local alarm (siren/smart light).

## 1. Frigate: Audio & Crying Detection

Goal: verify audio arrives, Frigate detects crying/yell, measure latency, and capture real MQTT topics.

1. Configure your nursery camera in Frigate with audio enabled (`listen: [crying, yell]` — see [`docs/examples/frigate-camera.yaml`](../examples/frigate-camera.yaml)).
2. Record live MQTT traffic:
   ```bash
   mosquitto_sub -h BROKER -u USER -P PASSWORD -v \
     -t 'frigate/nursery/audio/#' -t 'frigate/nursery/status/#' \
     -t 'frigate/events' -t 'frigate/reviews'
   ```
3. Play a baby-crying recording at realistic volume near the crib.

Record:
- [ ] Exact topics and sample payloads (`audio/crying`, `audio/yell`, `audio/dBFS`, `status/audio`).
- [ ] Seconds from crying start until `crying` turns `ON`.
- [ ] `dBFS` values during silence, crying, and white noise.
- [ ] Update rate of `dBFS` messages per second.
- [ ] Detection reliability at 2–3 m distance and with a closed door.

## 2. AI Assessment via Home Assistant `ai_task`

Goal: verify `ai_task` accepts camera snapshots, returns structured JSON, and handles night IR images cleanly.

- [ ] Test `ai_task.generate_data` with a camera attachment in **Developer Tools → Actions** (example payload in [`phase-0-checkliste.md`](phase-0-checkliste.md#2-ki-bewertung-%C3%BCber-ai-task)).
- [ ] Evaluate a doll in daylight and night IR (supine, prone, cloth over face, plush toy in crib, empty crib) using [`scripts/benchmark_ai.py`](../../scripts/benchmark_ai.py) against CheckBaby's exact prompt and guard rails.
- [ ] Record accuracy per scene (day vs. night) and response latency per model.

## 3. Camera, go2rtc & Audio Relay

- [ ] Open go2rtc (`http://FRIGATE:1984`) and verify video/audio codecs.
- [ ] Measure glass-to-glass latency (clap in front of camera).
- [ ] Inspect night IR image at ~0.8–1.2 m (glare, focus, noise).
- [ ] Verify audio relay to bedroom media player (`media_player.play_media`) and measure delay.
- [ ] Run a 14-day soak test counting stream dropouts.

## 4. Radar: Adult Pre-Test (MR60BHA2)

- [ ] Flash [`esphome/mr60bha2-checkbaby.yaml`](../../esphome/mr60bha2-checkbaby.yaml) onto the Seeed MR60BHA2 Kit, select **`Adult (Desk Test)`**, mount 0.5–1.0 m above a lying adult (or test corner mount with `Bed Zone Yaw`).
- [ ] Verify diagnostic entities: `Radar Firmware`, `Phase Frame Rate` (Hz), `UART Checksum Errors` (expect `0`).
- [ ] Compare estimated breathing & heart rate against a smartwatch or pulse oximeter.
- [ ] Hold breath for 20–25 s: verify `vital_status` transitions cleanly to `no_motion`.
- [ ] Leave the bed: verify `vital_status` switches to `bed_empty` (and breathing/heart rates clear to `unknown`), and verify a person next to the crib stays outside the rotated 2D zone.

## 5. CheckBaby End-to-End on Real Home Assistant

1. Install CheckBaby via HACS / Home Assistant Marketplace, restart HA, and complete the 5-step setup dialog.
2. Allow Critical Alerts in the Companion App (iOS: approve on first critical alert; Android: allow `alarm_stream` to bypass DND, or enable opt-in Android TTS via `alarm_stream_max` under **Configure → Who is told**).
3. Switch **Monitoring** on and test with a doll + crying recording:
   - [ ] **Test alert:** arrives on all muted/DND phones; image toggle works; **Seen** & **Quiet for 5 min** buttons respond.
   - [ ] **Local alarm:** leave test alert unanswered for 1 min — siren/light turns on and clears on **Seen**.
   - [ ] **Crying chain:** warning after configured delay, critical escalation after 3 min without response.
   - [ ] **Noise floor:** white noise stops counting as loud after ~5–10 min.
   - [ ] **Outage & restart:** unplugging camera or stopping Frigate raises monitoring failure; HA restart sends shutdown & interruption alerts.
   - [ ] **Internet loss:** disconnecting router fires local alarm immediately (when internet sensor is configured).
   - [ ] **Diagnostics:** download diagnostics and confirm event log is complete without child personal details.
