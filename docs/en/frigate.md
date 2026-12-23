# Frigate

[Deutsche Fassung](../de/frigate.md) · [Back to the index](README.md)

Frigate does the listening and watching: it detects crying in the camera's audio, measures the sound level and detects motion. CheckBaby does no audio or video processing itself. It subscribes to what Frigate publishes over MQTT and decides what that means for the child.

The MQTT topics below are the ones in the code. They follow the Frigate documentation and were compared with the source code of Frigate 0.16.4, 0.17.2 and 0.18.4 in December 2026, but not checked against a running Frigate yet. If your Frigate version publishes something different, CheckBaby reports a monitoring problem instead of staying silent, and the topic and payload you see are the most useful thing to put into a bug report.

## What CheckBaby reads

`<prefix>` is the Frigate MQTT topic prefix. The default is `frigate`; if you changed `topic_prefix` in Frigate, enter the same value in CheckBaby under **Configure → Other devices and settings → Frigate MQTT topic prefix**. `<camera>` is the **Frigate camera name** of the active sleep place, `<zone>` its **Frigate zone of the bed**.

| Topic | Expected payload | What CheckBaby does with it |
|---|---|---|
| `<prefix>/available` | `online`, anything else counts as offline | Watchdog: Frigate is running. |
| `<prefix>/<camera>/audio/crying` | `ON` / `OFF` | Crying is being heard. |
| `<prefix>/<camera>/audio/yell` *(and `…/scream`)* | `ON` / `OFF` | Screaming is being heard. Frigate's default audio label map calls screaming `yell`; `scream` is still subscribed for custom maps. Counts like crying, with a shorter confirmation time. |
| `<prefix>/<camera>/audio/cough` | `ON` / `OFF` | Coughing. Each change to `ON` counts as one coughing bout for the sensor "Coughing tonight" and the night report. Never raises an alert. |
| `<prefix>/<camera>/audio/dBFS` | a number | Sound level. Feeds the level sensor, the learned noise floor and "loud". Exact `0.0` dBFS (Frigate's value for digital silence / a muted microphone) does not count as loud, and triggers `microphone` after ten minutes. Also the watchdog's proof that sound is arriving. |
| `<prefix>/<camera>/status/audio`, `<prefix>/<camera>/audio/state` | `online` / `offline` / `disabled`, `ON` / `OFF` | Optional (Frigate 0.17+): marks `audio_level` unhealthy right away when the audio pipeline drops offline or is switched off. Clearing the fault still requires live `dBFS` values. Frigate says `online` only once; if that was missed, ten seconds of live `dBFS` values clear the fault too. |
| `<prefix>/audio_detections` | JSON: what is being heard, per camera | Optional (Frigate 0.17+): the answer to `<prefix>/onConnect`. It can only add crying or screaming, never end it. |
| `<prefix>/<camera>/motion` | `ON` / `OFF` | Movement in the picture. |
| `<prefix>/<camera>/person` | a count | Only if "A person seen by the camera counts as a caregiver" is on: a count above zero means someone is with the child. |
| `<prefix>/<zone>/cat`, `<prefix>/<zone>/dog` | a count | Only if a bed zone is set: a count above zero raises the warning "Pet in bed". |

**CheckBaby sends one message:** an empty one to `<prefix>/onConnect`, whenever Frigate reports `online` or Home Assistant connects. Frigate 0.17 and newer answers with what it hears at that moment, so crying that began while Home Assistant or the connection was down is known. Frigate 0.16 does not answer this; there, such crying is noticed only when Frigate reports it anew. The rising sound level still counts as "loud".

**When Frigate restarts or loses the connection,** CheckBaby forgets that somebody was crying, moving or in the bed until Frigate says so again. An alert that nobody has answered stays. "Pet in bed" then ends when somebody taps "Seen", or when Frigate has reported the bed as empty for a minute: right after its start Frigate reports an empty bed before it has looked.

Payloads that cannot be read (not a number where a number is expected) are ignored.

CheckBaby does **not** read: other audio labels such as `speech` or `bark`, `audio/rms`, `frigate/events`, `frigate/reviews`, snapshots or clips. The picture in a notification comes from the camera entity in Home Assistant, not from Frigate.

Only the active sleep place is subscribed. When you switch the sleep place, CheckBaby drops the old subscriptions and subscribes to the new camera.

## What Frigate has to be set up for

An example is in [`docs/examples/frigate-camera.yaml`](../examples/frigate-camera.yaml). The points that matter:

1. **MQTT is enabled in Frigate** and uses the same broker as Home Assistant.
2. **The camera stream contains audio**, and one input of the camera has the role `audio`. Many cheap cameras deliver RTSP without sound; see [Hardware](hardware.md).
3. **Audio detection is enabled for the camera** and **`listen` contains `crying` and `yell`**. Frigate's default list (`bark`, `fire_alarm`, `speech`, `yell`) does not include `crying`, so with the defaults Frigate never reports crying. Frigate's standard audio label map has no `scream` label — screaming maps to `yell`.
4. **Motion detection runs** for the camera, so that `<camera>/motion` is published.
5. Optional, for the pet warning: Frigate tracks `cat` and `dog`, and a zone covers the bed. Enter the zone's name in the sleep place.
6. Optional, for counting coughs: add `cough` to `listen`. The label comes from Frigate's audio model; how reliably it hears a baby cough has not been measured.
7. Optional, for "person counts as caregiver": Frigate tracks `person`. Leave the option off if Frigate detects the child itself as a person, otherwise the child would count as its own caregiver and the alerts would pause.

Frigate's own thresholds (`min_volume`, the per-label `threshold`, `max_not_heard`) decide when `crying` switches to `ON` and back to `OFF`. CheckBaby then applies its own durations on top, see [How it works](how-it-works.md).

Recording and retention stay with Frigate. For a camera in your own bedroom, consider recording nothing or only for a short time; see [Safety and privacy](safety-and-privacy.md).

## What the watchdog expects from Frigate

While a sleep place uses a Frigate camera, these sources are watched. Each one that fails shows up by name in the sensor **Monitoring problems**:

| Problem | Meaning |
|---|---|
| `mqtt` | The MQTT integration is not loaded or not connected to the broker. |
| `frigate` | `<prefix>/available` does not say `online`, or nothing was received on it within two minutes after the start. |
| `audio_level` | No sound level arrived on `<camera>/audio/dBFS` for more than 60 seconds, or Frigate reported `status/audio` `offline`/`disabled` or `audio/state` `OFF`. |
| `microphone` | Levels arrive from Frigate, but the value has not changed at all for ten minutes. That points to a dead microphone or a muted stream. |

`mqtt`, `frigate` and `audio_level` are core sources. While one of them is a problem, CheckBaby does not know how the child is, and the state shows "Unknown" instead of "Asleep".

## Finding the bed with state classification (Frigate 0.17 and later)

From version 0.17 Frigate can train a small image model of its own on a fixed crop of the camera picture ([State Classification](https://docs.frigate.video/configuration/custom_classification/state_classification)). It runs locally on the CPU, needs a CPU with AVX and AVX2, and needs internet once for training, to download the base weights. This gives CheckBaby a bed presence from the camera, without a cloud and without an AI call.

1. In Frigate, under **Classification**, create a model, for example `crib`, with classes such as `empty`, `baby_in_bed` and `adult`. Draw the crop tightly around the mattress.
2. Assign example pictures. Frigate advises varied pictures over many near-identical ones: day and night (infrared), with and without blanket, a doll in different positions, an empty bed with a soft toy.
3. Frigate publishes the state on `frigate/<camera>/classification/<model>`, only when it changes; the Frigate integration turns it into a sensor.
4. In CheckBaby, enter that sensor in the sleep place under **Presence sensor for the bed**, under **States for "in bed"** for example `baby_in_bed`, and under **States for "bed empty"** for example `empty`. Upper and lower case do not matter.

What applies:

- Any state that is in neither list (here `adult`) makes the bed **unknown, not empty**. An adult at the bed must not switch alerts off. This holds even while a radar distance says "outside the bed" at the same time.
- Enter `adult` under **States for "someone is with the child"** as well: CheckBaby then treats it like an open door (state "Attended"), and taking the child out afterwards raises no "bed empty, nobody seen" warning.
- "Bed empty" pauses the alerts about the child (the state becomes "Not in bed"). A model that takes a child under a blanket for an empty bed is therefore dangerous. Fill in the list for "bed empty" only once the model was right for a few days and nights; until then, keep the sensor on the dashboard and watch it.
- Frigate only publishes changes. A stuck classifier can therefore look like real care. After 30 minutes of uninterrupted caregiver presence, CheckBaby reports `caregiver_stale` and resumes evaluating crying. Continuous motion for 30 minutes raises `motion_stale`, and crying or screaming reported for 30 minutes without a break raises `crying_stale`; from then on they no longer rule out the breathing-movement hint. Check the child and detector whenever these appear, even during genuine ongoing care. CheckBaby discards remembered Frigate person, motion, crying, scream, pet and cough states when Frigate goes offline or MQTT disconnects, because the OFF may have been lost.
- The lab and the tests only check how CheckBaby reads the states, not a real Frigate model.

## Without Frigate (entities or radar-only)

A sleep place also works completely without Frigate — either using Home Assistant audio/motion entities **or in radar-only mode** (without any camera or microphone). Leave **Frigate camera name** empty and configure at least one of these sources:

| Field | Entity | Notes |
|---|---|---|
| Crying sensor | a binary sensor | Optional when a vital source is configured. On while the child cries, for example the crying detection of the camera itself. |
| Motion sensor | a binary sensor | Optional. On while there is movement. |
| Sound level sensor | a sensor with a numeric value | Optional. It is compared with the learned noise floor plus a margin in dB, so it should be a level in dB. |
| Vital status or breathing rate sensor (radar) | sensor | Enables radar-only monitoring without a sound source; if the radar drops out, `vital_sensor` becomes a core problem and the state becomes "Unknown". |

CheckBaby polls every two seconds and also reacts to changes of the crying, motion and radar status sensors. When a radar heartbeat is configured it triggers the radar read instead. An unavailable crying sensor triggers `cry_sensor`. A radar-only setup requires a fresh radar observation. Losing a core source changes the state to "Unknown".

A level sensor may report the same value repeatedly. CheckBaby requires a finite number and a report within 60 seconds. A change-only sensor that stops reporting during quiet periods triggers `audio_level`. Check that `last_reported` advances in Home Assistant. The flat microphone check (`microphone`) applies only to Frigate.

Without Frigate there is no screaming signal, no pet warning and no "person counts as caregiver".

**Frigate takes precedence.** As soon as a sleep place has a Frigate camera name, its crying sensor, motion sensor and sound level sensor are ignored; crying, movement and level then come from Frigate only.
