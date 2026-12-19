# Changelog

## Unreleased

### MR60BHA2 controller 0.1.0-alpha.6 · isolated bench

- Count overdue evaluations interrupted by a UART discard and reject a paired record that crosses the deadline during publication. Individual sensor updates remain separate.
- Reproduce the [HA USB kit](esphome/BENCH.md) from source. Validate both OTA modes with disposable settings and include a read-only backup helper.
- Document [delivery lag](research/campaign/deadlines/delivery.md) and the [first hardware run](hardware/first-run.md). No change to live estimates or alarm rules.

### MR60BHA2 controller 0.1.0-alpha.5 · isolated bench

- Search around the prior first and reuse common R4 residuals. Keep the existing loop budget, publication interval and live signal processing.
- [Deadline and source checks](research/campaign/deadlines/README.md) found zero misses at eight steps per pass. Reduced budgets still caused misses. Timely results can follow a stopped source. Measure R2 before adding R4 on the fixture.

### MR60BHA2 controller 0.1.0-alpha.4 · isolated bench

- Defer the R3 fallback and discard uncompetitive R4 fits early. Keep the 1.5 ms cooperative budget and the two-second default publication interval.
- [Held-out synthetic schedules](research/campaign/deadlines/README.md) still showed three missed deadlines. Start with R2 on the mechanical fixture. Verify stack, latency and source attribution independently.

### MR60BHA2 controller 0.1.0-alpha.3 · isolated bench

- Add optional R2 and R4 comparisons for accepted total phase in band I. Preserve A–E and v1. Lab defaults to Off. No changes to the normal DSP, CheckBaby inputs or alarm policy.
- Record lab ticks and paired v2 estimates with controller timestamps. Add [model replay](research/campaign/bench_parity.py), CSV validation and a [private USB build](esphome/BENCH.md).
- R5 remains offline. Agreement cannot identify which source moved. Board timing, memory and independent mechanical tests are outstanding.

### MR60BHA2 controller 0.1.0-alpha.2 · bench only

- Both processors invalidate motion evidence after a target swap across a brief range fallback. The two planar position streams must agree in the existing sensor coordinate system. Verify that convention on the actual module, especially for the alternate position frame.
- A primary peak also strongly supported by the dedicated secondary track can now be withheld. A secondary estimate from that track requires recent support. These changes apply with the lab off. They can increase abstentions and cannot establish the source of a measurement. The independent harmonic leakage case in [#82](https://github.com/Puma7/HACheckBaby/issues/82) remains open.
- Rust DSP and CLI 0.1.2 include the same checks. Rebuild FFI consumers and query the updated storage requirement. Keep movement alerts disabled pending independent bench validation.

### MR60BHA2 controller 0.1.0-alpha.1 · bench only

- Compare five movement estimates without reflashing. The ESPHome device page exposes Lab Algorithms, individual switches, three live parameters and paired diagnostic records. Reboot disables experiments. See the [experiment guide](docs/development/radar-lab.md) and [controller OTA instructions](docs/development/ota-and-runtime.md).
- The underlying live DSP from #79 also applies with the lab off. It checks ambiguous weak motion, unsupported interpolation peaks, harmonic collisions and interruptions in position evidence. Expect more withheld values. The [Rust library](firmware-rs/README.md) is now 0.1.1. Controller, library, Home Assistant package and radar module versions are independent.
- [Offline benchmarks](research/README.md) use synthetic signals. Physical timing, source attribution and accuracy remain unverified. Keep movement alerts off.

### Before upgrading

- **Withdrawn guidance.** This section supersedes earlier claims about crib mounting, camera fit, collision checks, radar accuracy and alert readiness. Keep all devices, power supplies and the entire cable path at least 1 m from every part of the cot and out of reach. Attach nothing to the cot. Use independent supports that cannot fall into it. Retire previous prints. The revised [models](hardware/3d-prints/README.md) are bench prototypes only. The basic Reolink E1 requires a Home Hub or NVR for RTSP. Verify the exact camera revision.
- **Keep the breathing-movement alert off.** No physical validation of this revision has been completed. Synthetic inputs and C++/Rust agreement cannot establish target attribution, accuracy on infants, clinical safety, cable retention, load capacity or real phone and siren delivery. Neither coverage nor a quiet trial establishes sensitivity. Continue direct supervision, safe sleep practices and an independent audio monitor. See the [bench protocol](hardware/README.md).
- **Upgrade the optional video engine to 0.2.0 together with the integration.** Earlier payloads cannot establish a live source. Synchronize clocks and use the fixed `checkbaby/engine` prefix with a 0.5–5 s publish interval. State messages require the latest accepted frame's UTC timestamp, the boolean `synthetic: false`, valid status, confidence, motion and rate fields. Lab streams use `checkbaby/lab/engine`. Stale, repeated, malformed and simulated observations cannot renew live evidence. See [MQTT migration](engine/README.md).
- **Check older radar sensors and saved settings.** Rate reports and status without a heartbeat expire after 15 s. For a deduplicated status, select the matching heartbeat counter and verify that it advances within 8 s. A standalone distance sensor still uses a separate 120 s limit. Check that repeated values reach HA. A frozen display or missing report cannot establish that movement stopped. With working audio, loss of optional radar in shadow mode can appear as INFO without waking anyone.
- **XIAO ESP32-C6.** Back up the current settings before any bench upgrade. Put durable calibration in the YAML hub. Live control changes are temporary and revert on restart or OTA. Radial limits are independent of Y bounds. The experimental ESPHome component processes UART data without replacing the closed radar firmware. See [device checks](docs/development/radar-validation.md).

### Behavior changes

- The radar processing checks sampling cadence, signal ambiguity, malformed frames, multiple targets and position conflicts. Expect more unknown readings. Fresh evidence must be established after interruptions. Low positive fallback rates require explicit opt-in and occupancy confirmation before they count as no movement. Untimed Rust replay reports diagnostic counts only.
- An unanswered live critical movement alert can survive signal loss. Phone **Seen** and **Quiet for 5 min** apply only to the incident on that notification. Old actions cannot acknowledge a new incident. The HA buttons and services still apply across the selected child's alerts. Snooze cannot silence a critical alert.
- Shared local alarms track demand across children. Failed commands are retried against reported device state. Local-only operation and unsuccessful critical push attempts can trigger the local path immediately. A successful service call cannot confirm that a sound was heard. Repeat the end-to-end function and outage tests after upgrading.
- Privacy and sleep-place changes invalidate pending AI results. Quick checks no longer reuse an old assessment after a failed request. Privacy mode suppresses scheduled reports and camera references in pushes. Data already sent cannot be recalled.
- The video engine rejects degraded capture windows and reports loss of fresh data. Standalone radar automations distinguish lost data from sustained low readings. Reimport changed blueprints and check their inputs, including the optional [outage buzzer](blueprints/automation/checkbaby/outage_buzzer.yaml).

## 0.0.6

- **Default branch `main` & full HACS / Home Assistant Marketplace readiness:**
  - Switched repository default branch to `main`, set GitHub repository description & topics, added official Home Assistant integration `categories` (`health_wellbeing`, `security_safety`) to `manifest.json`, and enabled full `hacs/action` validation with zero ignores and zero warnings.
  - Added native Home Assistant brand assets under `custom_components/checkbaby/brand/` (`icon.png`, `icon@2x.png`, `logo.png`, `logo@2x.png`, and dark-mode variants) verified live on Home Assistant 2026.12.
- **English-first repository & overhauled READMEs:**
  - Completely refreshed `README.md` (English primary) and `README.de.md` (German mirror) with light/dark brand logos, real screenshots from the live CheckBaby Lab, architecture diagram, one-click HACS install button, and 3D-print showcase.
  - Added English-first docs with German translations across `lab/`, `engine/`, `esphome/`, `firmware-rs/`, `hardware/3d-prints/`, `docs/development/`, `CONTRIBUTING.md`, and GitHub issue/PR templates.
- **3D-Printable Corner & Wall Mounting Kit (`hardware/3d-prints/`):**
  - Added 6 parametric, support-free OpenSCAD mounting models (wall-corner bracket, crib-corner clamp + hardware-store round rod, rod-top dual head, 60 GHz RF-open MR60BHA2 cradle for bare PCB / Seeed case, universal camera mount for UniFi G3/G4/G6 Instant / Tapo C110/C120 / Reolink E1/E1 Pro / `1/4"-20`, external cable clips), watertight 2-manifold STL verification (`build_stls.sh --check`), and 0–60° CSG collision checks.
- **MR60BHA2 Protocol Hardening, Corner Mounting (`bed_yaw_deg`) & Parallel Rust DSP (`firmware-rs/`):**
  - Added rotatable 2D crib zone (`bed_yaw_deg`), `0x0A16` m/cm + 4-byte legacy normalization, `0x0A17` fallback, `(0,0)` slot filter, `0xFFFF` firmware version + `Phase Frame Rate` / `UART Checksum Errors` diagnostic entities, and a `#![no_std]` Rust DSP crate (`mr60bha2-dsp`) + FFI + `mr60bha2-cli` with 0-diff C++/Rust conformance across 31 checkpoints.
- **Lab reliability fix (`lab/check_lab.py`):** fixed a 2-second monitor-tick race in `vital_engine()` so all 96/96 real-time Lab checks pass reliably in CI.

## 0.0.3 – 0.0.5

- Notification hardening & privacy options (under **Configure → Who is told**):
  - New toggle **Attach camera picture to notifications** (default on): lets you omit camera snapshots from push notifications and lock screens while keeping the camera entity for live view and AI assessment.
  - New opt-in **Android phones: also read critical alerts aloud (TTS)**: on critical alerts, sends an additional Home Assistant Companion App `TTS` payload over `media_stream: alarm_stream_max` to selected Android phones to bypass Do Not Disturb issues on devices where `alarm_stream` alone stays silent.
- Cross-modal AI context on **"No breathing movement"**: when a deterministic `no_breathing` critical alert triggers a priority AI check, the AI's one-sentence assessment is pushed straight to all parents as an additional context message (`no_breathing_ai`) without ever clearing, lowering or delaying the critical alert.
- Frigate 0.17+ audio health topics: subscribes to `<camera>/status/audio` (`online`/`offline`/`disabled`) and `<camera>/audio/state` (`ON`/`OFF`) to flag `audio_level` immediately when audio drops or is turned off, while still requiring live `dBFS` readings to recover.
- Safe-Sleep AI Benchmark CLI (`scripts/benchmark_ai.py`): evaluates one or more Home Assistant `ai_task` entities against labeled test photos of a doll or empty crib using CheckBaby's exact prompt, schema and `evaluate_assessment()` guard rails (plus offline JSON replay mode and Markdown comparison output).
- Updated dashboards (`docs/examples/dashboard.yaml`, `dashboard.de.yaml`), ESPHome examples (`esphome-mr60bha2.yaml`, `esphome-deadman-buzzer.yaml`), `radar_reading_check.yaml`, and bilingual documentation; added C++17 MR60BHA2 DSP tests to CI (`.github/workflows/ci.yml`), fixed the `Lab` workflow on `ubuntu-24.04` with Mosquitto stderr diagnostics (`lab/labkit.py`), and switched `lab/frigate_sim.py` to publish `audio/yell`.
- Custom ESPHome component `esphome/components/checkbaby_mr60bha2/` with ready-to-flash configuration `esphome/mr60bha2-checkbaby.yaml` and bilingual guide (`esphome/README.md`, `esphome/README.de.md`) for the Seeed Studio MR60BHA2 Kit (XIAO ESP32-C6): parses raw `0x0A13` phase frames with live-switchable Infant (20–90/min, 90–200 bpm) and Adult (9–36/min, 48–120 bpm) spectral bands, uses `0x0A04` 2D crib coordinates with `0x0A16` fallback, detects Doppler and phase-velocity gross motion, publishes every 2 s without deduplication, clears frozen rates to `unknown` when empty, turns off the onboard RGB LED on boot, and is verified by a C++17 unit test suite (`esphome/tests/test_mr60bha2_dsp.cpp`).
- Radar-only mode and `vital_status_entity`: a sleep place can now be set up with a vital source alone (radar breathing/vital-status sensor or vital engine) without a camera or sound source. When no sound source is configured, the vital source is treated as a core watchdog source (an unusable or stale radar moves the child state to "Unknown"). The new optional sleep-place field "Vital status sensor (radar)" reads `periodic`, `gross_motion`, `no_motion`, `bed_empty` and `unusable` directly.
- Safety hardening across Frigate, sensors, state machine, alerts, AI, and storage:
  - Frigate screaming now subscribes to both `audio/yell` (Frigate's actual audio label) and `audio/scream`; exact `0.0` dBFS (digital silence / muted mic) no longer triggers "loud" or drifts the noise floor while still tripping `microphone` after 10 min.
  - Unavailable door contacts and motion sensors clear their flags immediately instead of freezing "Attended" or suppressing breathing alerts; unavailable door contacts and smoke detectors raise `door_sensor` / `smoke_sensor` monitoring problems; a door left ajar stops pausing alerts after 30 minutes.
  - Restored rule alerts survive the first 15 seconds after a Home Assistant restart while sources reconnect; crying now overrides a false "Not in bed" state; conflicting bed-presence sensors stay "Unknown" instead of silencing alerts as "Empty"; presence flicker through `None` still catches an unattended empty bed.
  - Heart rates outside 30–220 bpm (and while the bed is empty) are filtered to `unknown`; `climate_level()` guards non-finite temperatures and inverted limits; `breathing_rate` exposes deterministic per-source rates in its `sources` attribute; `gross_motion` displays "Breathing movement" as `unknown` rather than `off`.
  - AI safety: `recheck` and `no_breathing` calls bypass an exhausted hourly budget; unreadable `view_ok` fails closed (`False`); hidden face (`face_visible: false`), loose objects in newborn cribs (`WARNING`), and toddler standing (`AlertKind.STANDING`) are acted on; `PET_IN_BED` and `AIRWAY_RISK` warnings now drive the local alarm; prompts pass full language names and room/trigger context.
  - Shutdown saves monitor state before sending the stopping notification (with a 5 s timeout), and idle ticks while disarmed no longer write to disk every 15 seconds.
- New switch "Radar rate below 5 means no breathing" (off by default), and the same option in the blueprint `radar_no_breathing.yaml` (where rates below 5 also never count as breathing or cancel a running alarm). Measured on a real MR60BHA2 kit: holding the breath, the rate jumps to 1.0 after 20 to 30 seconds and stays there. Switched on, a rate above 0 and below 5 counts as "no breathing movement" while a bed sensor says "in bed"; the alert still needs "No breathing movement until the alert" without a break (30 s or more recommended, because the kit also dips to 1.0 for some seconds while someone breathes).
- A radar rate of 1.0 that lasts less than 60 seconds is no longer reported as the problem `vital_sensor`. The short dips of the MR60BHA2 made the problem come and go every 10 to 15 seconds.
- New blueprint `gentle_soothing.yaml`: after the child has been restless for a while (default 30 s), plays white noise quietly and/or turns on a dim night light; stops when the child cries, falls asleep, someone comes in, the bed is empty, or after a set time (default 15 min). It does not change any alert. It is checked in Home Assistant's test environment with simulated devices (`tests/test_blueprints.py`).
- Two gentle notes, both off by default: "Note: awake but calm" tells the phone on duty when the child woke from sleep and stayed calm for a minute; "Note: wake window begins" tells it when the usual wake window for the age begins. The new sensor "Usually tired from" shows that time (attribute `window_end`) while the child is awake. Neither is an alert.
- Morning report: at the new "Morning report hour" (default 7:00, 0 = off) the night report is sent on its own, with the coughing bouts and the average radar breathing and heart rate while asleep next to the child's own average of up to 7 earlier nights. A night clearly above that average (heart rate +15/min, breathing rate +25 %) gets a hint that a warm room, a cold or a fever can cause it; never an alert. The record of earlier nights survives restarts. The action `checkbaby.night_report` also returns `breath_rate_mean` and `heart_rate_mean`.
- Humidity is now checked, not only shown: outside the range of the new numbers "Lowest humidity" and "Highest humidity" (default 35–60 %) for 10 minutes, a hint `humidity` appears. It is never pushed as a warning. Children's hospitals advise 35–50 % in the nursery; the upper default leaves room for a normal bedroom at night.
- New warning "Bed empty, nobody seen" for the newborn and infant profiles: the bed sensor switches from "in bed" to "empty" while nobody was seen with the child (door, person, adult at the bed). Before, only the toddler profile was warned ("Left the bed"); a younger child's bed that suddenly reports empty is either serious or a wrong sensor, and a wrong "empty" pauses the alerts about the child. Like "Left the bed", it switches the local alarm on after 60 seconds without an answer.
- New optional field in the sleep place: "States for "someone is with the child"" for a bed sensor with named states (such as `adult` from a Frigate state classification). Such a state counts like an open door: the state becomes "Attended".
- New number "Escalate to everyone after" (60–600 s, default 180 s): how long a warning nobody answers stays with the phone on duty before it goes to all phones.
- Guided function test: the new button "Start function test" sends a critical test alert and then waits up to five minutes for four things: a sound level arrives, a played recording of crying is detected, the test alert is answered with "Seen", and no monitoring problem is left. The result, with ✓/✗ per step, appears in Home Assistant's notifications and on the phone on duty. The new sensor "Last passed function test" keeps the time and the steps. If no test has passed for the days set in "Function test reminder" (default 30, 0 = off), a repair note appears.
- Coughing is counted: with `cough` in Frigate's `listen`, each coughing bout Frigate reports counts for the new sensor "Coughing tonight" and for the night report (`coughs`). It never raises an alert.
- The presence sensor for the bed may now also be a sensor with named states, such as the state classification of Frigate 0.17 (a small local image model of the bed). Two new fields say which states mean "in bed" and which "bed empty"; every other state, for example an adult at the bed, makes the bed unknown, never empty.
- The night report now says, for each vital source (radar, vital engine), for how much of the sleep it had a usable reading, how often it dropped out and for how long at most, and how often the rule "no breathing movement" held (and how many of those were only recorded in shadow mode). The action `checkbaby.night_report` returns the numbers under `vital_sources`. They survive restarts. Meant for the two weeks of shadow mode before deciding whether a source may raise the alert.
- A radar breathing rate of 0 no longer counts as "no breathing movement" unless a bed sensor says "in bed" at that moment. The ESPHome component of the Seeed MR60BHA2 never publishes a rate of 0 while it sees someone; it publishes 0 only when it sees nobody. Before, an empty room after lifting the child out looked like a pause in breathing and could raise the breathing-movement alert.
- New optional fields in the sleep place: "Distance sensor (radar)" with "Bed from" and "Bed up to" (cm). The bed counts as occupied after 10 seconds inside this window and as empty after 60 seconds outside it; without a fresh distance it is unknown, never empty. Meant for the MR60BHA2, whose presence entity covers the whole room.
- A radar without a reading is no longer a monitoring problem while a bed sensor says the bed is empty.
- Radar breathing rates above 0 and below 5 per minute are no longer taken as breathing. The Seeed MR60BHA2 shows 1.0 for minutes when it has lost the chest; such a value now makes the vital source unusable (problem `vital_sensor`) instead of counting as "breathing movement seen".
- The heart rate shown by CheckBaby follows the radar within a tick instead of once a minute, and becomes unknown when the radar has not reported it for two minutes, like the breathing rate. Before, it kept the radar's last value forever.
- The guide for the Seeed MR60BHA2 now describes what a real kit did: setup as described by Seeed, a breathing rate that often sits at 1.0, a presence entity that reports "detected" all day, and a module that falls silent while nobody is in range.
- Setup: a new optional page for the AI assessment, with a note on where the model itself is added (Google Gemini, OpenRouter or a local model, as their own Home Assistant integrations).
- Options: three short pages (who is told, AI assessment, other devices) instead of one long form.
- The switch "AI assessment" is on by default and only pauses the assessment; it runs once an AI task and the consent are set.
- After setup, a note says to switch on "Monitoring" and to press "Test alert" once.
- The version number now follows the release tags.
- Who is told: the phones are chosen with tick boxes. Every phone with the Home Assistant companion app is listed by its device name; other notify services are listed as `notify.<name>`; a target that no longer exists stays in the list with a "?" so that it can be unticked. In the first installation on a real Home Assistant, a phone chosen in the earlier search field was not saved.
- Several babysitter phones: the field is now "Babysitters' phones", with tick boxes. They are told only while the mode is "Babysitter", in addition to the parents' phones. A phone ticked only there is refused with a message of its own.
- The field for the heartbeat buttons of a dead-man buzzer is now called "Sign of life for an outage buzzer (optional)" and explains what such a buzzer is.
- The heartbeat for an outage buzzer continues when only minor problems exist (a lost camera picture, an unused vital source, an unreachable local alarm while a phone is set up). It stops for serious problems only.
- New monitoring problem `local_alarm` ("local alarm unreachable"): a local alarm entity is missing or unavailable, for example a smart lamp switched off at the wall. It is a minor problem. If no phone is set up and no local alarm entity can be reached, `notify` is raised instead, which is serious.
- Alerts also appear in Home Assistant's own notifications (the bell in the sidebar): created when an alert is first sent or rises a level, removed when it ends or is answered.
- "Test alert" writes a delivery report there that stays after the test is answered: which notify services accepted the message, which could not be reached, which local alarm entities are set or unreachable, and what to check on the phone.
- The buttons "Quick check", "Send night report" and "AI check now" show their result in Home Assistant's notifications and send it to the phone on duty. "AI check now" shows the verdict with confidence and reason, or says why no check ran. The actions `checkbaby.quick_check` and `checkbaby.night_report` write the notification too when called with `notify: true`; `checkbaby.assess_now` is unchanged.
- The AI field is now labelled "AI model (an "AI task" of Home Assistant)" and explains where an AI task comes from.
- Fixed: an ended hint or snoozed warning no longer swallows the first notification of the next real warning.
- Fixed: right after a restart of Home Assistant, phones and devices of other integrations that were still loading counted as missing and raised a monitoring warning. They are judged once Home Assistant has finished starting.
- Fixed: a second test alert at warning level within two minutes of the first was raised without a notification.
- Three blueprints for a radar such as the Seeed MR60BHA2 that work without the integration: "no breathing movement" (no new breathing rate while someone is in bed, because the MR60BHA2's ESPHome component never publishes 0 then; the same rules as the integration, record-only by default, repeats until it ends), "radar reading check" (no reading; estimated rate outside a range, debounced) and "someone in bed / bed empty" (debounced). Played through with simulated values in `tests/test_blueprints.py`; untested on a real radar. Not a medical device.
- Documentation: the phone as the main alarm and the local alarm as the path without internet, wall displays and tablets, a checklist "No notification arrives on the phone", what an AI task is.

## 0.0.2

Fixes found by the lab (a real Home Assistant with simulated devices): a false "attended" state for 20 seconds after every start, a critical monitoring failure for a radar without a reading while the breathing-movement alert was off, a local alarm that came late after the step to critical, and a state that lagged behind the crying warning.

## 0.0.1

First version that monitors. Everything listed is covered by automated tests against Home Assistant 2026.2 and 2026.10. Nothing has run against a real Frigate, camera, phone or radar sensor yet. CheckBaby is not a medical device.

### Integration

- Setup dialog: child (name, birth date or due date), first sleep place, who is told, intended-use notice. Further sleep places as sub-entries. Options for the babysitter's phone, heartbeat buttons, smoke/CO detectors, internet sensor, speaker, AI tasks with consent and budget, Frigate topic prefix and dashboard path.
- Sources: Frigate over MQTT (`audio/crying`, `audio/scream`, `audio/dBFS`, `motion`, `person`, cat/dog in the bed zone, `available`), or entities for crying, motion and sound level. Optional door contact, bed presence, room temperature and humidity, smoke/CO, internet connectivity.
- Child state from durations: asleep, restless, awake, crying, attended, not in bed, unknown.
- Alerts in three levels (hint, warning, critical) for crying, pet in bed, left the bed (toddlers), room climate, smoke/CO, monitoring failure, no internet and an interruption of monitoring.
- Notifications for the iOS and Android companion apps in one message, with a camera picture and the actions "Seen", "Quiet for 5 min" and "Live". Critical alerts as iOS critical alerts and on the Android alarm channel, repeated every 30 seconds. Warnings go to whoever is on duty first and to everyone after three minutes. Local alarm (siren, light, switch) after one minute, at once while the internet is down.
- Acknowledge and snooze; babysitter mode; sensitivity; adjustable thresholds.
- Watchdog for MQTT, Frigate, sound level, a flat microphone, crying sensor, camera, vital engine, radar sensor, notification targets and a missing sleep place. The state shows "unknown" when a core source is down. Message on shutdown, alert after an interruption, heartbeat buttons for an external dead-man buzzer. Repair issues for a missing alert target, a missing sleep place and missing MQTT.
- Learned noise floor that follows the room's own sound.
- Optional AI assessment through `ai_task` with one camera image and a fixed answer structure; fallback order, 20-second timeout, hourly budget, consent. Guard rails: a warning at most on its own, critical only after a confirming second look, no way to clear or lower alerts from other sources, prone rules by age profile.
- Optional breathing-movement hint from a radar breathing-rate entity and the vital engine: fusion "any" or "all", a floor of 20 seconds, shadow mode by default. Unvalidated on infants.
- Audio relay to a speaker, sleeping bag suggestion, sleep log with wake-ups and crying time, quick check and night report as buttons and as actions with return values, a "Quiet time" sensor and an alert event entity for automations.
- Settings, active alerts, the sleep log and the noise floor survive restarts. Diagnostics download with the event log and without the child's details.
- Translations in English and German.

### Vital engine (`engine/`)

- Separate program that looks for breathing-like movement in a camera sub-stream and publishes it over MQTT. Tested with artificial signals only; never run against a real camera. See `engine/README.md`.

### Documentation and examples

- User documentation in English and German (`docs/en`, `docs/de`).
- Examples: dashboard in two language variants, Frigate camera configuration, ESPHome for the Seeed MR60BHA2 and for a dead-man buzzer, two automation blueprints (quiet house, alert light). All untested on real hardware.
