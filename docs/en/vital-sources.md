# Vital sources: the breathing-movement hint

[Deutsche Fassung](../de/vital-sources.md) · [Back to the index](README.md)

CheckBaby can take in sources that report whether they see breathing movement, and raise an alert when a source that saw movement before sees none for a while. This is a **breathing-movement hint**. It is not a medical measurement.

> **This is unvalidated on infants.** Nothing on this page has run on real hardware, and no radar module on the market is specified for infants. The rule is covered by automated tests with simulated readings; nobody has yet measured how often it misses a real pause or raises a false alarm. No monitor has been shown to prevent sudden infant death. Do not rely on the hint, do not let it replace looking in on your child, and keep following the [rules for safe sleep](safety-and-privacy.md#safe-sleep-basics).

The alert is switched off when you install CheckBaby. In that state the rule runs in **shadow mode**: it records, but tells nobody. Leave it that way until you have looked at its record for at least two weeks.

## The two kinds of source

A sleep place can have one of each. Both can be used together.

### A radar sensor (breathing rate entity)

Enter a sensor under **Breathing rate sensor (radar)** in the sleep place. CheckBaby reads its state every two seconds and interprets it like this:

| State of the entity | Meaning for CheckBaby |
|---|---|
| A number other than zero | Usable, breathing movement seen. The number is shown as "Breathing rate (estimate)". |
| Zero, while the presence sensor for the bed (and the distance window, if set) says "in bed" right now | Usable, no breathing movement seen. |
| Zero without that confirmation | Not usable: this is how the MR60BHA2 reports that it sees nobody (see below). The watchdog reports `vital_sensor`, unless a bed sensor says the bed is empty. |
| Above zero but below 5 per minute | Not usable. Nobody asleep breathes that slowly; the MR60BHA2 shows 1.0 when it sees no breathing movement or has lost the chest. Short dips are not a problem: `vital_sensor` comes only when the value stays like that for 60 seconds. With the switch **Radar rate below 5 means no breathing** it counts like a confirmed zero instead (see below). |
| `unavailable`, `unknown`, not a number, or the entity is missing | Not usable. The watchdog reports `vital_sensor`, unless a bed sensor says the bed is empty. |
| Any value that the sensor has not reported again for 120 seconds | Not usable, as above. A sensor that died while showing a rate would otherwise look like one that still measures it. |

Only the distinction "zero or not" enters the rule. The rate itself is displayed and not judged, because nobody knows yet whether a module built for adults reports plausible rates for a newborn.

The 120 seconds count from the last time the sensor reported, also if it reported the same value again. A sensor that only reports when its value changes, and holds a constant rate for two minutes, therefore shows up as the problem `vital_sensor`; the same goes for a filter in the sensor's own configuration that suppresses repeated values. "Breathing movement" is unknown during that time.

Any entity with a numeric breathing rate fits here, whatever its manufacturer. A radar source never reports body movement to CheckBaby; movement comes from the camera.

The field **Heart rate sensor (radar)** is displayed as "Heart rate (estimate)" and never raises an alert. A baby's heart movement is far smaller than its breathing movement, and the value has not been checked against a reference device.

### The vital engine

The vital engine is a separate program in the folder `engine/` of the repository. It reads the camera's low-resolution stream, looks at a region over the child's upper body and publishes whether it sees a periodic movement in the range of breathing. It runs outside Home Assistant on purpose: decoding video inside Home Assistant would put your whole home automation at risk if it fails.

Its signal processing has been tested with artificial signals only. It has never seen a real camera, a real room or a real child, and its thresholds are tuned on artificial data. Packaging it as a Home Assistant add-on is untested. How to run it, what exactly was tested and its own list of limits are in [`engine/README.md`](../../engine/README.md).

Enter the engine's ID under **Vital engine ID** in the sleep place. CheckBaby then subscribes to two MQTT topics. The prefix `checkbaby/engine` is fixed in the integration, so leave the engine's `topic_prefix` at its default.

| Topic | Payload |
|---|---|
| `checkbaby/engine/<id>/availability` | `online` or `offline` |
| `checkbaby/engine/<id>/state` | JSON, about every two seconds, for example `{"status": "periodic", "rate": 38.0, "confidence": 0.6, "motion": 0.4, "ts": 1800000000.0}` |

CheckBaby reads `status` and `rate` and ignores the other keys:

| `status` | Meaning for CheckBaby |
|---|---|
| `periodic` | Usable, breathing movement seen; `rate` is shown as the estimated rate. |
| `gross_motion` | Usable, the child is moving. Breathing cannot be measured, but there is a sign of life. |
| `no_motion` | Usable, neither periodic nor gross movement. |
| anything else, for example `unusable` | Not usable: covered, child not in the picture, too dark, too noisy. |

If no state message arrives for 15 seconds, the last reading no longer counts as usable. After 30 seconds, or when the engine reports `offline`, the watchdog reports `engine`.

The plan describes this contract with German names; the names above are the ones the engine and the integration actually use.

## The rule

"No breathing movement" holds when **all** of the following are true:

1. Monitoring is on and privacy mode is off.
2. The state is neither "Attended" nor "Not in bed", and the presence sensor does not say the bed is empty.
3. The camera reports no movement, and neither crying nor screaming is heard. Any of these is a sign of life and rules the alert out.
4. At least one vital source is usable right now.
5. That source **has seen breathing movement before**. A source that has never seen the child breathe cannot say that something stopped.
6. **That source has seen breathing movement at least 10 seconds after the last large movement.** A large movement is: the camera reports movement (Frigate's motion or your motion sensor; the moment it ends counts too), or a vital source reports body movement (the engine's `gross_motion`).
7. Since it last saw breathing movement, and for as long as its signal has been usable without a break, the source has seen neither breathing movement nor body movement for the configured time (number "No breathing movement before an alert", 20 to 60 seconds, default 20).

The alert is critical. It ends as soon as a source sees movement again or one of the conditions no longer holds.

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

In all these cases the rule stays silent. While no source is usable at all, the binary sensor "Breathing movement" shows **unknown**. That is deliberate: an unusable signal is a visible state, not an alert, and never "all fine". It also means that the hint can be blind for long stretches without telling you by a notification. Look at the sensor.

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
- **On:** the same situation raises a critical alert: all phones, repeated every 30 seconds, local alarm after a minute.

If you switch the alert on while a recorded alert is active, it notifies at once. If you switch it off while it is sounding, the notification is removed.

The switch also decides how much a lost source matters. While it is off, a radar sensor without a reading (`vital_sensor`) or a vital engine that is offline (`engine`) is shown in the list of monitoring problems and as a hint, but sends no notification. While it is on, an alert depends on these sources: losing one raises the warning "Monitoring failure", which becomes critical after five minutes.

A sensible way to use shadow mode: let it run for at least 14 nights, download the diagnostics each morning or record the sensor "Alert level" with its attributes, and count how often the rule held although everything was fine. The night report helps (button "Send night report" or the action `checkbaby.night_report`): for each vital source it gives the share of the sleep with a usable reading, how often the source dropped out and for how long at most, and how often the rule held, and how many of those were only recorded. A source that drops out often at night is not fit for the alert, however rarely it raises a false one. Whether a recorded rule was a false alarm can only be judged by someone who looked; CheckBaby does not count that for you.

### Why 20 seconds is the floor

Newborns breathe irregularly. Pauses of up to about ten seconds are part of normal breathing in the first weeks. A shorter delay would raise alarms on healthy children every night, and alarms that are usually wrong stop being answered. The delay can therefore not be set below 20 seconds.

## Known limits

- **Swaddling, sleeping bags and thick blankets** hide the movement from a camera.
- **Lying on the side with the back to the camera**, a flat camera angle and infrared noise at night weaken the video signal.
- **A fan or a mobile in the region** the engine looks at produces a periodic movement of its own.
- **Radar modules are designed for adults** at up to 1.5 m. A newborn has a much smaller chest, breathes 30 to 60 times a minute and has a pulse of 100 to 160. Whether a module's firmware reports plausible values for that, or cuts the range off, is not documented anywhere and has to be measured.
- **A stop of breathing movement directly after a large movement is not detected** until the source has seen breathing movement again. See [above](#silence-after-a-large-movement-is-not-counted).
- **An empty bed looks like a child that does not move.** A radar that reports zero and an engine that reports `no_motion` say the same for both. Lifting the child out normally does not raise the alert, because it is a large movement and because the sources forget what they saw while someone is with the child. This protection has gaps: it needs the movement to be seen (a sleep place with only a radar, without camera motion and without a door contact, has no such signal), and breathing movement only counts as seen again when a source reports it at least 10 seconds after the last large movement, because a radar can keep showing its last rate for a few seconds after the child is gone. A radar that holds a stale rate for longer than that can still make the rule hold. A presence sensor for the bed remains the reliable way to tell CheckBaby that the bed is empty. What the radar modules actually report for an empty bed, and how fast, has not been measured.
- **A pan-tilt camera that was moved** no longer shows the region the engine was set up for.
- **A moving pet, a curtain or a parent's arm** can count as a sign of life.
- **Every source can be late.** The rule adds its 20 seconds or more on top of whatever delay the source has. The vital engine judges a window of up to 25 seconds, so it reports `no_motion` only some time after breathing movement has stopped: 18 to 21 seconds in its tests with artificial signals. Over the camera path the hint is therefore roughly 40 seconds or more behind the event.
- **The vital engine only reports rates between 18 and 90 per minute** as breathing movement, and after any larger movement it reports `gross_motion` for about 12 seconds before it can judge again.

## Hardware notes

### Seeed MR60BHA2

A 60 GHz radar module sold as a kit with a XIAO ESP32-C6. With ESPHome it reports breathing rate, heart rate, distance and the number of targets locally, without a cloud. An example configuration is in [`esphome-mr60bha2.yaml`](../examples/esphome-mr60bha2.yaml); it is untested.

- Enter its breathing rate entity under "Breathing rate sensor (radar)" and its heart rate entity under "Heart rate sensor (radar)".
- Its presence entity ("Person Information") covers the whole room and is no "Presence sensor for the bed". Use the distance instead (see "Finding the bed by distance").
- The plan is to use only the robust statement "target present and breathing movement seen: yes or no" at first, not the exact rate. That is how the integration treats it.
- Before use with a child: test it on an adult against a smartwatch or pulse oximeter, hold your breath for 20 seconds and note what the sensor reports, and note what it reports for an empty bed.

#### First steps with the kit

These steps come from [Seeed's guide](https://wiki.seeedstudio.com/ha_with_mr60bha2/). They were followed on a real kit in December 2026 and worked as described (kit firmware: ESPHome 2024.12.2, project `seeedstudio.mr60bha2_kit` 2.0; Home Assistant 2026.10.4).

1. According to Seeed the kit ships with ESPHome firmware. You do not have to flash anything to begin. Power over USB-C is enough; a charger will do, no computer is needed.
2. The device opens a Wi-Fi network of its own called `seeedstudio-mr60bha2`. Connect a phone or notebook to it, open `192.168.4.1` and enter your Wi-Fi. The ESP32-C6 uses the 2.4 GHz band only.
3. In Home Assistant it appears under Settings → Devices & services as a discovered ESPHome device "Seeed Studio MR60BHA2 Kit …". Add it.
4. The device brings these entities: "Real-time respiratory rate", "Real-time heart rate", "Person Information" (target present), "Distance to detection object", "Target Number", plus a light sensor and an RGB LED as a light. Switch the LED off before the device goes near a bed.
5. Do the test on an adult (last item of the list above) before you enter anything in CheckBaby.
6. Then enter "Real-time respiratory rate" under "Breathing rate sensor (radar)" and "Real-time heart rate" under "Heart rate sensor (radar)" in the sleep place. Leave the switch "Breathing-movement alert" off.

You need the example configuration [`esphome-mr60bha2.yaml`](../examples/esphome-mr60bha2.yaml) only once you want to manage the firmware yourself, for example to leave the LED out altogether.

#### What Seeed states about the module's behaviour

From the same guide, for radar firmware 1.6.12 and later; none of it has been measured here:

- Breathing and heart rate apply to **one person lying still at 0.5 to 1.5 m**, with the device mounted firmly and free of vibration.
- **No target in that range: breathing and heart rate are reported as 0.** For CheckBaby that means "nobody in range", not "no breathing movement"; see the next section.
- **Target further away than 1.5 m: the values stop updating and keep their last state.** A module mounted too far away can therefore show a breathing rate it no longer measures. If it keeps reporting the old value, CheckBaby cannot tell; the 120-second limit only applies when the module falls silent. Stay well below 1.5 m and check the distance with the entity "Distance to detection object".
- A fan, an air conditioner or a moving curtain can produce a heart rate other than zero with no person present; according to Seeed the breathing rate stays 0.
- Seeed calls the number of targets experimental.
- The firmware of the radar module itself can only be updated over USB inside the case with a program from Seeed, not through ESPHome.

#### What the ESPHome component actually reports

According to the [source code of the ESPHome component](https://api-docs.esphome.io/seeed__mr60bha2_8cpp_source) (ESPHome 2024.12.2 and 2026.2):

- **A breathing or heart rate of 0 is never published.** If the module itself reports 0, the component drops the value. If breathing movement in front of the sensor stops, Home Assistant therefore keeps the last value and it is not reported again. CheckBaby sees that only after 120 seconds, as the problem `vital_sensor`, not as "no breathing movement".
- **A 0 only comes when the module sees nobody.** The component then sets breathing rate, heart rate and distance to 0 and "Person Information" to off. CheckBaby therefore takes a 0 as "no breathing movement" only if another bed sensor says "in bed" at the same moment; otherwise the source counts as unusable. Without this rule an empty room after lifting the child out would have looked like a pause in breathing.
- The kit uses Seeed's own copy of the component ([MR60BHA2_ESPHome_external_components](https://github.com/limengdu/MR60BHA2_ESPHome_external_components)). That it behaves the same is not verified. Check it with the pre-test: hold your breath in front of the sensor (does the value stay, drop to 0, or jump to 1.0?) and leave the room (does a 0 arrive?).

Measured on the kit with Seeed's firmware (December 2026, one adult): holding the breath, the value did not stay and did not drop to 0. After about 20 to 30 seconds it jumped to **1.0 and stayed there** as long as no breathing came. During normal breathing it also dips to 1.0 for some seconds now and then. So a 1.0 means "no breathing movement" when it lasts long enough.

That is what the switch **Radar rate below 5 means no breathing** is for (off by default). When it is on, a rate above 0 and below 5 counts like a confirmed zero: as "no breathing movement", but only while a bed sensor says "in bed" at the same moment. It raises the alert only once it has lasted for **No breathing movement until the alert** without a break; the time counts from the last real rate. Set that time to **30 seconds** or more, so that the short dips raise nothing. Together with the module's delay, a real pause then takes about a minute to raise the alert.

Leave the **Breathing-movement alert** off at first: then every "no breathing movement" is only recorded. Check for a few nights at the real bed how often it happens while all is well. This is not a medical device; the module is built for adults and not validated on infants.

#### Finding the bed by distance

"Person Information" sees the whole room. The distance to the detected person ("Distance to detection object") says where that person is. Enter it in the sleep place under **Distance sensor (radar)** and set **Bed from** and **Bed up to** (in centimetres, default 20 to 120). Then:

- If the distance stays inside the window for 10 seconds without a break, the bed counts as occupied. Right after start the first value inside the window counts at once.
- If it stays outside for 60 seconds without a break, or the module reports 0 (nobody in range), the bed counts as empty. The long time is on purpose: a bed wrongly taken as empty pauses the alerts about the child.
- If the module reports no distance for two minutes, the bed is **unknown, never empty**. A silent radar says nothing about the bed.
- If a presence sensor for the bed is set as well, both must say "in bed"; if one says "empty", the bed counts as empty.
- While the bed counts as empty, a silent radar is not a problem. Breathing movement stays "unknown" during that time.

How to find the window: lie in the bed (or put a doll with a hot-water bottle there) and read the distance, then stand next to the bed and read it again. The window belongs between the two, with some room. Whether the module detects a newborn under a sleeping bag as a target at all has not been measured. After setting it up, check for a few days that "In bed" is right before you rely on it.

#### First experience with a real kit

One kit, one adult, one day and night, December 2026. These are observations, not measurements against a reference:

- The entity IDs follow the device name, for example `sensor.seeed_studio_mr60bha2_kit_<id>_real_time_respiratory_rate`, `…_real_time_heart_rate` and `binary_sensor.seeed_studio_mr60bha2_kit_<id>_person_information`. The kit uses no API encryption key.
- **Heart rate** was the most convincing value. It sometimes stays on one value for a while.
- **Breathing rate** is only fair. When the person does not face the sensor it often shows **1.0 for minutes** and then jumps back up. Holding the breath, it jumps to 1.0 after 20 to 30 seconds and stays there. CheckBaby therefore treats a rate above 0 and below 5 per minute as "no reading", and with the switch **Radar rate below 5 means no breathing** as "no breathing movement" (see above).
- **The module falls silent when nobody is in range.** Over one day the vital source was reported as a problem 23 times, from a few seconds up to a whole night (10 hours), each time because the breathing rate had not been reported for two minutes. This matches Seeed's statement that the values stop updating out of range. It is expected while nobody is at the sensor; at a bed with a child in range it must not happen.
- **"Person Information" showed "detected" all day**, also while nobody sat in front of the device. Presence reaches about 4 m and covers the whole room. Do not use it as "Presence sensor for the bed" until a better source is found, because CheckBaby would then believe that the child is in bed.
- Distance and light level looked plausible; "Target Number" was not always right (Seeed calls it experimental).
- The breathing-movement alert should stay off with this module until the test with held breath and the empty bed has been done at the real bed.

#### Blueprints for the radar

Three blueprints in [`blueprints/automation/checkbaby/`](../../blueprints/automation/checkbaby/) work directly with the radar's entities, even without the CheckBaby integration. They are meant for the pre-test and for anyone who wants to try the radar on its own first. None of them has run on a real device; they were only played through in Home Assistant 2026.2's test environment with simulated values (`tests/test_blueprints.py`).

| Blueprint | What it does |
|---|---|
| [`radar_no_breathing.yaml`](../../blueprints/automation/checkbaby/radar_no_breathing.yaml) | Alarm when, after a reported breathing rate, the radar reports no new one for the time you set (at least 20 seconds) while "Person Information" is on. With the option **Rate below 5 means no breathing**, a 1.0 that lasts that long counts too. Repeats the notification until a rate is reported again, the bed is empty or a sign of life comes, then takes it off the phone. |
| [`radar_reading_check.yaml`](../../blueprints/automation/checkbaby/radar_reading_check.yaml) | Hint when the radar has no usable value for the time you set, and when the estimated rate stays outside a range you choose without a break. |
| [`radar_bed_presence.yaml`](../../blueprints/automation/checkbaby/radar_bed_presence.yaml) | Notification or your own actions when "Person Information" has been on or off for the time you set. |

**Why "no new rate" and not "rate 0":** the ESPHome component of the MR60BHA2 never publishes a breathing rate of 0 while the module sees someone; it drops such frames, and the last value simply stays. A 0 only appears together with "no target" (presence off). This is in the [component's source](https://github.com/esphome/esphome/blob/dev/esphome/components/seeed_mr60bha2/seeed_mr60bha2.cpp); whether the module stops reporting during a real pause has not been measured. Check it by holding your breath in front of the sensor. For radars that report 0 for "no breathing", a 0 counts the same way. The example configuration [`esphome-mr60bha2.yaml`](../examples/esphome-mr60bha2.yaml) turns the rate "unknown" after 30 seconds without a report; set the blueprint's time below that or remove the filter.

The "no breathing movement" blueprint follows the same rules as the integration: silence only counts after a reported rate above 0, never after "unavailable"; the presence sensor must have been on 10 seconds before the drop; every sign of life you add (camera motion, crying, a door contact, an "I am with the child" switch) blocks the alarm while it is on and for 10 seconds after it last changed. A radar that drops out during the alarm does not end it.

The first two start in **record-only mode**: they write to the logbook and tell nobody. Read the logbook for at least two weeks before you switch notifications on. The breathing-rate range is not a medical reference; look at which rates the module reports for your child at all first.

"Person Information" covers the whole room (see "First experience with a real kit" above): in these blueprints it only says that someone is in range, not that the child is in bed.

**If the radar is already entered in a CheckBaby sleep place, the integration applies the rule itself.** Do not let the "no breathing movement" blueprint notify you as well, or every alarm arrives twice.

### Aqara FP2

The FP2 reports presence and zones locally through HomeKit. Its breathing rate, heart rate and sleep stage exist only in Aqara's cloud; a community add-on (SleepRadar) reads them from there.

- Locally it is useful as the **presence sensor for the bed** ("is lying in bed").
- Its vital data through the cloud is experimental at best: it depends on the internet, is evaluated for adults, and its delay is unknown. Do not use it as the only reason for an alert.
- A sleep place has one field for a breathing rate entity. You cannot enter the MR60BHA2 and the FP2 as two radar sources of the same sleep place.
- Whether two 60 GHz sensors at the same bed disturb each other has not been checked.

Other sensors (Aqara FP300 and FP400) report presence only and no vital data. DFRobot C1001 and HLK-LD6002 report vital data but need their own ESP32 firmware; they are alternatives if the MR60BHA2 does not work out.
