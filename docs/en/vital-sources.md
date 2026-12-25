# Vital sources: the breathing-movement hint

[Deutsche Fassung](../de/vital-sources.md) · [Back to the index](README.md)

CheckBaby can take in sources that report whether they see breathing movement, and raise an alert when a source that saw movement before sees none for a while. This is a **breathing-movement hint**. It is not a medical measurement.

> **Unvalidated on infants.** The kit observations below describe one adult. There is no independent evidence of infant accuracy, sensitivity or alarm latency. Continue direct supervision, [safe sleep practices](safety-and-privacy.md#safe-sleep-basics) and an independent audio monitor.

**Leave the breathing-movement alert off.** Shadow mode records the rule without sending this alert. A night report measures coverage. Quiet nights cannot reveal missed events.

## The two kinds of source

A sleep place can have one of each. Both can be used together.

### A radar sensor (vital status or breathing rate entity)

The sleep place accepts a **Vital status sensor (radar)** from the experimental ESPHome firmware, a **Breathing rate sensor (radar)**, or both. In **radar-only** mode `vital_sensor` is a core source. A radar without a microphone cannot detect crying. Keep a separate audio monitor.

The radar status takes priority over a numeric rate. Connect its matching heartbeat. A changed counter renews a steady status for up to 8 seconds. Without it, the status must itself be freshly reported within 15 seconds. Periodic movement, gross motion, no motion, an empty zone and an unusable signal have separate states. Gross motion leaves the breathing hint unknown. The custom status `raw_low` requires both the low-rate opt-in and current occupancy confirmation to count as no movement. Contradictions with a configured occupancy source invalidate the observation and persistent conflicts raise `radar_disagreement`.

Without a vital status sensor, CheckBaby reads **Breathing rate sensor (radar)** every two seconds and interprets it like this:

| State of the entity | Meaning for CheckBaby |
|---|---|
| 5 to 120 per minute | Reported movement estimate, subject to freshness and occupancy checks. |
| Zero, while the presence sensor for the bed (and the distance window, if set) says "in bed" right now | Usable, no breathing movement seen. |
| Zero without that confirmation | Not usable: this is how the MR60BHA2 reports that it sees nobody (see below). The watchdog reports `vital_sensor`, unless a bed sensor says the bed is empty. |
| Above zero but below 5 per minute | Ambiguous. A sustained low value may also mean lost tracking. By default unusable. The low-rate option requires confirmed occupancy. |
| `unavailable`, `unknown`, not a number, or the entity is missing | Not usable. The watchdog reports `vital_sensor`, unless a bed sensor says the bed is empty. |
| Over 120 per minute or more than 15 seconds old | Unusable. |

Only the distinction "movement seen or not" enters the rule. The rate itself is displayed and not judged, because nobody knows yet whether a module built for adults reports plausible rates for a newborn.

Polling a cached value does not refresh its timestamp. Repeated reports of the same number can still hide a frozen sensor. The separate distance window has a 120-second limit.

The field **Heart rate sensor (radar)** is displayed as "Heart rate (estimate)" and never raises an alert. Readings outside 30–220 bpm (such as `0` or `1.0`) and readings while the bed is empty are rejected and shown as "unknown". A baby's heart movement is far smaller than its breathing movement, and the value has not been checked against a reference device.

### The vital engine

The vital engine is a separate program in the folder `engine/` of the repository. It reads the camera's low-resolution stream, looks at a region over the child's upper body and publishes whether it sees a periodic movement in the range of breathing. It runs outside Home Assistant on purpose: decoding video inside Home Assistant would put your whole home automation at risk if it fails.

Its signal processing has been tested with artificial signals only. It has never seen a real camera, a real room or a real child, and its thresholds are tuned on artificial data. Packaging it as a Home Assistant app (formerly called add-on) is untested. How to run it, what exactly was tested and its own list of limits are in [`engine/README.md`](../../engine/README.md).

**Upgrading from engine 0.1.0** requires updating the integration and engine together. Plan for a temporary loss of the video hint and keep independent supervision in place. The integration rejects older messages without the mandatory `synthetic` field. Rebuild the engine image from version 0.2.0 and restart it. After the initial analysis window (12 seconds by default), verify that new observations arrive and that Home Assistant reports no engine fault. If you also use a test pattern, stop it before checking live operation.

Enter the same **Vital engine ID** at the sleep place and in the engine settings. Choose 1–64 ASCII letters, digits, underscores or hyphens. Keep `topic_prefix` at `checkbaby/engine` and set `publish_interval_s` between 0.5 and 5 seconds. CheckBaby subscribes to three topics.

| Topic | Payload |
|---|---|
| `checkbaby/engine/<id>/availability` | `online` or `offline` |
| `checkbaby/engine/<id>/state` | JSON, about every two seconds, for example `{"status": "periodic", "rate": 38.0, "confidence": 0.6, "motion": 0.4, "ts": 1800000000.0, "synthetic": false}` |
| `checkbaby/lab/engine/<id>/availability` | `online` shows a simulation notice. `offline` clears it. Test values stay out of live monitoring. |

Use a strictly increasing UTC capture timestamp in seconds. Replace the illustrative timestamp above. HA rejects samples older than 15 seconds or over 0.5 seconds in the future, synthetic data and invalid payloads. Use numeric confidence (0–1) and nonnegative motion. Rate must be numeric (6–120) for `periodic` and null otherwise. Simulated streams use `checkbaby/lab/engine`.

| `status` | Meaning for CheckBaby |
|---|---|
| `periodic` | Usable, breathing movement seen; `rate` is shown as the estimated rate. |
| `gross_motion` | Movement in the image. Breathing remains unknown. |
| `no_motion` | Usable, neither periodic nor gross movement. |
| anything else, for example `unusable` | Not usable: covered, child not in the picture, too dark, too noisy. |

Publish availability as retained and states without retention. An offline engine or expired observation cannot renew a usable signal. Keep the engine and Home Assistant clocks synchronized. If an engine reports `unusable`, its timestamp indicates evaluation time.

The plan describes this contract with German names; the names above are the ones the engine and the integration actually use.

## The rule

"No breathing movement" holds when **all** of the following are true:

1. Monitoring is on and privacy mode is off.
2. The state is neither "Attended" nor "Not in bed", and the presence sensor does not say the bed is empty.
3. The camera reports no movement, and neither crying nor screaming is heard. Any of these is a sign of life and rules the alert out.
4. At least one vital source is usable right now.
5. That source **has seen breathing movement before**. A source that has never seen the child breathe cannot say that something stopped.
6. **That source has seen breathing movement at least 10 seconds after the last large movement.** A large movement is: the camera reports movement (Frigate's motion or your motion sensor; the moment it ends counts too), or a vital source reports body movement (`gross_motion` from the engine or radar).
7. Since it last saw breathing movement, and for as long as its signal has been usable without a break, the source has seen neither breathing movement nor body movement for the configured time (number "No breathing movement before an alert", 20 to 60 seconds, default 20).

While monitoring and the live alert remain on, an unanswered critical incident survives signal loss. A return to valid, fresh periodic movement from all sources that raised it can resolve it. Acknowledgement is a separate operator action.

While the state is "Attended", every source forgets that it has seen breathing movement. After the person has left, each source has to see breathing movement anew before its silence can count.

### Silence after a large movement is not counted

Point 6 exists because of the most common false alarm: you lift the child out of bed. That is a large movement followed by a bed in which nothing breathes, and no source can tell this apart from anything worse. CheckBaby therefore never counts silence that follows a large movement. The source has to see breathing movement again first.

**The price, stated plainly: if breathing movement stops directly after a large movement, before the source has seen breathing again, the hint does not notice it.** With the vital engine that window is at least the roughly 12 seconds it reports `gross_motion` after any larger movement, plus the time until it reports `periodic` again. A child that moves and then lies still under a thick sleeping bag, so that the source never sees breathing again, is not covered at all until breathing is seen again.

### What never counts as "no movement"

- A source that is unavailable, offline or reports "unusable".
- A reading that is older than 15 seconds.
- A source that has not yet seen the child breathe.
- Silence after a large movement, until the source has seen breathing movement again.
- Silence after someone was with the child, until the source has seen breathing movement again.
- The time while the signal was unusable: when a signal comes back, the count starts again from that moment.

These cases cannot start a movement alarm. The hint may be unknown for extended periods. A separate monitoring failure can be reported. An existing critical alert has its own recovery rules.

### Several sources: "any" or "all"

The select **Vital sources must agree** decides what happens with two sources:

| Option | The rule holds when | Character |
|---|---|---|
| All sources (default) | every source that is usable right now sees no movement | fewer false alarms |
| One source is enough | at least one usable source sees no movement | more sensitive |

"All sources" means all *usable* sources. A source that is unusable at that moment has no vote: if the radar is unavailable and the engine sees no movement, the rule holds on the engine alone.

### Shadow mode

The switch **Breathing-movement alert** is off by default.

- **Off:** when the rule holds, the alert is only recorded. No notification, no local alarm, no change of the alert level. You find it in the attribute `alerts` of the sensor "Alert level" with `shadow: true` while it lasts, and afterwards in the event log of the diagnostics download. If the AI assessment is on, one AI look is requested.
- **On.** The rule can start a critical incident. Notification and local alarm timing depend on configuration and available channels. Test each output independently.

If you switch the alert on while a recorded alert is active, it notifies at once. If you switch it off while it is sounding, the notification is removed.

With working audio and the breathing-movement alert off (default), a lost optional radar can cause only an INFO entry (`vital_sensor`) with no push or local alarm. In radar-only mode or with the alert enabled, a detected outage while monitoring is active counts as a monitoring failure. Delivery depends on HA, the configured channels and power. Test a disconnection and recovery on the bench. Keep a separate audio monitor.

Use an independently driven test target, synchronized timestamps and a separate reference. Include stillness, vibration, a second target, dropouts, reconnection and late reports. Never involve a child or breathing exercises in acceptance testing. [Bench protocol](../../hardware/README.md).

### Why 20 seconds is the floor

The 20-second minimum is a software setting. It excludes upstream measurement and downstream delivery delays. It has no clinical validation.

## Known limits

- **Swaddling, sleeping bags and thick blankets** hide the movement from a camera.
- **Lying on the side with the back to the camera**, a flat camera angle and infrared noise at night weaken the video signal.
- **A fan or a mobile in the region** the engine looks at produces a periodic movement of its own.
- **Frequency bands** select candidate peaks. Their names do not establish accuracy for any age group.
- **A stop of breathing movement directly after a large movement is not detected** until the source has seen breathing movement again. See [above](#silence-after-a-large-movement-is-not-counted).
- **An empty scene can look like a motionless target.** A zone or range estimate cannot identify whose signal was recorded.
- **A pan-tilt camera that was moved** no longer shows the region the engine was set up for.
- **A moving pet, a curtain or a parent's arm** can count as a sign of life.
- **Latency adds up.** Measure from the physical change through acquisition, analysis, HA rules, local output and phone delivery.
- **The vital engine only reports rates between 18 and 90 per minute** as breathing movement, and after any larger movement it reports `gross_motion` for about 12 seconds before it can judge again.

## Hardware notes

### Seeed MR60BHA2

A 60 GHz radar module sold as a kit with a XIAO ESP32-C6.

[ESPHome](../../esphome/README.md) on the XIAO ESP32-C6 reads the closed radar module over UART. Its custom component is experimental. The [installer page](https://puma7.github.io/HACheckBaby/) puts it on the kit from a browser. Flashes of the XIAO leave the radar module unchanged.

If you start with Seeed's stock firmware first: a simple example configuration is in [`esphome-mr60bha2.yaml`](../examples/esphome-mr60bha2.yaml); the known limitations of the stock firmware are listed below.

- With custom firmware, configure Vital Status and Heartbeat from the same device. Add rate, presence and motion entities as needed.
- With stock firmware: enter "Real-time respiratory rate" under "Breathing rate sensor (radar)", "Real-time heart rate" under "Heart rate sensor (radar)", and "Distance to detection object" under "Distance sensor (radar)" ("Person Information" covers the whole room).
- [Seeed](https://wiki.seeedstudio.com/getting_started_with_mr60bha2_mmwave_kit/#installation-method-and-sensing-range) warns against desk readings. [MR60BHA2 §7](https://files.seeedstudio.com/wiki/mmwave-for-xiao/mr60/datasheet/MR60BHA2_Breathing_and_Heartbeat_Module.pdf#page=10) specifies a single person. No installation preset guarantees target separation.

#### First steps with the kit

These steps come from [Seeed's guide](https://wiki.seeedstudio.com/ha_with_mr60bha2/). They were followed on a real kit in December 2026 and worked as described (kit firmware: ESPHome 2024.12.2, project `seeedstudio.mr60bha2_kit` 2.0; Home Assistant 2026.10.4).

1. According to Seeed the kit ships with ESPHome firmware. You do not have to flash anything to begin. Power over USB-C is enough; a charger will do, no computer is needed.
2. The device opens a Wi-Fi network of its own called `seeedstudio-mr60bha2`. Connect a phone or notebook to it, open `192.168.4.1` and enter your Wi-Fi. The ESP32-C6 uses the 2.4 GHz band only.
3. In Home Assistant it appears under Settings → Devices & services as a discovered ESPHome device "Seeed Studio MR60BHA2 Kit …". Add it.
4. Check the discovered entities and verify that the device disconnects and reconnects as expected.
5. Use an independently driven test target, synchronized timestamps and a separate reference. Include stillness, vibration, a second target, dropouts, reconnection and late reports. Never involve a child or breathing exercises in acceptance testing. [Bench protocol](../../hardware/README.md).
6. Then enter "Real-time respiratory rate" under "Breathing rate sensor (radar)" and "Real-time heart rate" under "Heart rate sensor (radar)" in the sleep place. Leave the switch "Breathing-movement alert" off.

**Keep devices, adapters, batteries and the entire cable route at least 1 m from every part of the cot and out of reach.** Attach nothing to the cot. Use independent supports that cannot fall into it. If the sensing geometry conflicts with these limits, omit the sensor. [CPSC / JPMA](https://www.cpsc.gov/s3fs-public/5066.pdf) warns of strangulation from monitor cords.

#### What Seeed states about the module's behaviour

From the same guide, for radar firmware 1.6.12 and later; none of it has been measured here:

- Breathing and heart rate apply to **one person lying still at 0.5 to 1.5 m**, with the device mounted firmly and free of vibration.
- With no target in range, the module may report zero rates. This can indicate loss of tracking. The software rule for zero depends on occupancy confirmation, as described below.
- A frozen value can look plausible. Check updates, source quality and communications separately.
- A fan, an air conditioner or a moving curtain can produce a heart rate other than zero with no person present; according to Seeed the breathing rate stays 0.
- Seeed calls the number of targets experimental.
- The firmware of the radar module itself can only be updated over USB inside the case with a program from Seeed, not through ESPHome.

#### What the ESPHome component actually reports

According to the [source code of the ESPHome component](https://api-docs.esphome.io/seeed__mr60bha2_8cpp_source) (ESPHome 2024.12.2 and 2026.2):

- Some stock builds suppress zero values. HA can retain the previous state. CheckBaby limits the age of an unrefreshed rate to 15 seconds.
- When the stock component reports no target, it can set the breathing rate, heart rate and distance to 0 and turn off "Person Information". For rate-only input, CheckBaby can interpret a fresh zero as absent movement when occupancy is confirmed. Occupancy cannot distinguish lost tracking from absent movement, especially when both readings come from the same device.
- The kit uses Seeed's own copy of the component ([MR60BHA2_ESPHome_external_components](https://github.com/limengdu/MR60BHA2_ESPHome_external_components)), which has the same 0-suppression and deduplication. CheckBaby's custom component [`checkbaby_mr60bha2`](../../esphome/README.md) replaces it with raw-phase DSP and an explicit `vital_status` sensor.

A low rate can represent lost tracking. The optional switch for rates below 5 is off by default. A positive value under 5 only counts like zero if the switch is on and occupancy is confirmed. Leave live alerts off.

#### Finding the bed by distance

Room presence covers a large area. A range measurement gives distance only. For a bench test, configure the distance entity and the lower and upper bounds in centimetres (defaults 20 and 120).

- If the distance stays inside the window for 10 seconds without a break, the bed counts as occupied. Right after start the first value inside the window counts at once.
- If it stays outside for 60 seconds without a break, or the module reports 0 (nobody in range), the bed counts as empty. The long time is on purpose: a bed wrongly taken as empty pauses the alerts about the child.
- If the module reports no distance for two minutes, the bed is **unknown, never empty**. A silent radar says nothing about the bed.
- If a presence sensor for the bed is set as well, both must say "in bed"; if they disagree (one says "in bed", the other says "empty"), the bed safely stays **unknown** instead of "empty".
- For a rate-only input, a confirmed empty bed can suppress the missing-rate warning. Breathing movement stays unknown. Test outage reporting separately with the bed empty, occupied and unknown.

Test the distance window on a fixture with known inside and outside targets, including two targets at equal range. Record ambiguous cases. A distance alone cannot identify the target.

#### First experience with a real kit

One kit, one adult, one day and night, December 2026. These are observations, not measurements against a reference:

- The entity IDs follow the device name, for example `sensor.seeed_studio_mr60bha2_kit_<id>_real_time_respiratory_rate`, `…_real_time_heart_rate` and `binary_sensor.seeed_studio_mr60bha2_kit_<id>_person_information`. The kit uses no API encryption key.
- **Heart rate** was the most convincing value. It sometimes stays on one value for a while.
- Low rates around 1.0 also occurred with poor alignment. Their duration cannot establish what caused them.
- **The module falls silent when nobody is in range.** Over one day the vital source was reported as a problem 23 times, from a few seconds up to a whole night (10 hours), each time because the breathing rate had not been reported for two minutes. This matches Seeed's statement that the values stop updating out of range. It is expected while nobody is at the sensor; at a bed with a child in range it must not happen.
- **"Person Information" showed "detected" all day**, also while nobody sat in front of the device. Presence reaches about 4 m and covers the whole room. Do not use it as "Presence sensor for the bed" until a better source is found, because CheckBaby would then believe that the child is in bed.
- Distance and light level looked plausible; "Target Number" was not always right (Seeed calls it experimental).
- These observations concern an older stock build and earlier timeout settings. Leave the breathing-movement alert off.

#### Blueprints for the radar

Three blueprints in [`blueprints/automation/checkbaby/`](../../blueprints/automation/checkbaby/) work directly with the radar's entities, even without the CheckBaby integration. They are meant for the pre-test and for anyone who wants to try the radar on its own first. None of them has run on a real device; they were only played through in Home Assistant 2026.2's test environment with simulated values (`tests/test_blueprints.py`).

| Blueprint | What it does |
|---|---|
| [`radar_no_breathing.yaml`](../../blueprints/automation/checkbaby/radar_no_breathing.yaml) | Continuous fresh zero readings or opt-in values above 0 and below 5 can trigger a hint. A stalled positive or low reading after qualification triggers a missing-data warning. |
| [`radar_reading_check.yaml`](../../blueprints/automation/checkbaby/radar_reading_check.yaml) | Hint when the radar has no usable value for the time you set, and when the estimated rate stays outside a range you choose without a break. |
| [`radar_bed_presence.yaml`](../../blueprints/automation/checkbaby/radar_bed_presence.yaml) | Notification or your own actions when "Person Information" has been on or off for the time you set. |

The stock component can withhold zeroes. A missing update is ambiguous. Keep freshness checks and test with simulated inputs, including outages and delayed recovery.

The standalone movement blueprint requires stable presence and no interfering activity for 10 seconds before a qualifying rate of 5–120/min. Only a new report in that range can indicate rate recovery. These are technical input limits without medical significance. A data outage cannot establish missing movement. Both notification and record-only modes check for renewed identical samples every five seconds, independently of the notification interval.

In the separate reading check, a zero, an unavailable reading or expiry of the last report interrupts the range hold. The check looks for resumed identical samples every five seconds. A new full hold starts after a gap. An active range hint stays open across gaps until a fresh in-range reading, an empty bed or switching monitoring off ends it. A missing-data hint can coexist with it. An extra reload event cannot duplicate a running check. A full restart discards the active runs and may report a continuing fault again.

The stock [example](../examples/esphome-mr60bha2.yaml) sets `force_update: true` on breathing, heart rate and distance. In HA Developer Tools, render `{{ states.sensor.bed_radar_breathing_rate.last_reported }}` twice, using your entity ID. Confirm that the timestamp advances between identical repeated samples.

Keep the first two blueprints in record-only mode. Their thresholds are experimental. A quiet logbook cannot demonstrate sensitivity.

"Person Information" covers the whole room (see "First experience with a real kit" above): in these blueprints it only says that someone is in range, not that the child is in bed.

**If the radar is already entered in a CheckBaby sleep place, the integration applies the rule itself.** Do not let the "no breathing movement" blueprint notify you as well, or every alarm arrives twice.

### Aqara FP2

The FP2 reports presence and zones locally through HomeKit. Its breathing rate, heart rate and sleep stage exist only in Aqara's cloud; a community app (formerly called add-on), SleepRadar, reads them from there.

- Locally it is useful as the **presence sensor for the bed** ("is lying in bed").
- Its vital data through the cloud is experimental at best: it depends on the internet, is evaluated for adults, and its delay is unknown. Do not use it as the only reason for an alert.
- A sleep place has one field for a breathing rate entity. You cannot enter the MR60BHA2 and the FP2 as two radar sources of the same sleep place.
- Whether two 60 GHz sensors at the same bed disturb each other has not been checked.

Other sensors (Aqara FP300 and FP400) report presence only and no vital data. DFRobot C1001 and HLK-LD6002 report vital data but need their own ESP32 firmware; they are alternatives if the MR60BHA2 does not work out.
