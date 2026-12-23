# Troubleshooting

[Deutsche Fassung](../de/troubleshooting.md) · [Back to the index](README.md)

Start with two places:

- The sensor **Monitoring problems** on the device. Its attribute `problems` lists what the watchdog has found.
- **Settings → System → Repairs** for the five repair issues.

For anything unexpected, use **Download diagnostics** on the CheckBaby entry. The file contains the event log with the cause of every decision.

CheckBaby has been installed on a real Home Assistant once so far. Nothing is confirmed yet about a real Frigate, a push on a real phone, a real AI provider or the custom radar firmware, so a mismatch with any of them is a real possibility. If something does not behave as described here, the MQTT topic and payload, or the error from the Home Assistant log, are the most useful things for a bug report.

## Monitoring problems

The names are the ones in the attribute `problems`. In a notification they appear in words.

| Problem | In the notification | Cause | What to do |
|---|---|---|---|
| `mqtt` | MQTT disconnected | The MQTT integration is not loaded or has lost the broker. | Check the broker and the MQTT integration. CheckBaby subscribes by itself once MQTT is back. |
| `frigate` | Frigate offline | `<prefix>/available` does not say `online`, or nothing arrived on it within two minutes after the start. | Check that Frigate is running, that MQTT is enabled in Frigate, and that the topic prefix in the CheckBaby options matches Frigate's `topic_prefix`. |
| `audio_level` | no sound from the camera | No valid level report within 60 seconds or the audio role failed. | Check the audio track, camera ID and Frigate audio detection. For an entity source check `last_reported`. |
| `microphone` | microphone signal flat | Levels arrive, but the value has not changed at all for 10 minutes. | The microphone may be dead or muted in the camera's settings. Listen to the stream. This check applies to Frigate's level only, not to a sound level sensor entity. |
| `cry_sensor` | crying sensor unavailable | Without Frigate: the crying sensor is unavailable or unknown. | Check the device that provides it. |
| `camera` | camera unavailable | The camera entity does not exist or is unavailable. | Check the camera integration in Home Assistant. Alerts still work; the picture and the AI assessment do not. |
| `engine` | vital engine offline | Offline, invalid message or over 15 seconds old. | Check connectivity, engine ID, UTC clock and [message format](vital-sources.md). |
| `engine_simulated` | simulation active | A lab engine is running with the same ID. | Separate test and live sources. CheckBaby excludes simulated measurements. |
| `caregiver_stale` / `motion_stale` / `crying_stale` | confirmation needed | Continuous caregiver presence, motion, or crying/screaming for 30 minutes. `crying_stale` is a hint; the stuck crying no longer rules out the breathing-movement hint. | Check in person and verify that the detector clears when activity ends. |
| `radar_disagreement` | inconsistent occupancy | The radar status and configured bed detector disagree or lack confirmation for at least four seconds. | Check the presence detector and range settings. CheckBaby excludes contradictory readings. |
| `vital_sensor` | radar sensor unavailable | Rate or status unusable or over 15 seconds old. With a configured heartbeat the counter must advance within eight seconds. | Check the device and Wi-Fi. Select the matching heartbeat and verify that it advances regularly. |
| `breathing_unjudged` | breathing movement cannot be judged | The breathing-movement alert is on and the vital sources are healthy, but for 10 minutes of sleep none of them saw breathing. | Check the region of the camera or the position of the radar: something else may be moving in it, or the breathing is too weak to be seen. Until it is solved, do not count on this alert. |
| `breathing_patchy` | breathing movement can be judged only now and then | The breathing-movement alert is on, but in the last 30 minutes of sleep it could have worked for less than a quarter of the time. It is shown without a message to the phone. | Restless sleep can cause this. If it stays, check the same things as for `breathing_unjudged`. Until it is solved, do not count on this alert. |
| `presence_sensor` / `motion_sensor` / `distance_sensor` / `door_sensor` | the sensor is unavailable | The entity is missing, `unavailable` or `unknown`. | Check the device, its battery and its integration, and the entity chosen for the sleep place. |
| `temperature_sensor` / `humidity_sensor` | room temperature or humidity unavailable | The entity is missing or has no numeric value. | As above. Until then the room is not checked against your ranges. |
| `smoke_sensor` / `internet_sensor` | smoke detector or internet sensor unavailable | At least one chosen entity is missing, `unavailable` or `unknown`. | Check the device and the options page "Other devices and settings". |
| `notify` | a notification target is missing | A configured phone's notify service does not exist; or no phone is configured and no local alarm device is set or reachable. | See [No notification arrives on the phone](#no-notification-arrives-on-the-phone). |
| `local_alarm` | local alarm unreachable | An entity chosen under "Local alarm" is missing or `unavailable` in Home Assistant, for example a smart lamp that is switched off at the wall switch. | Give the device power and check its integration. The delivery report of "Test alert" names the device. A lamp used as an alarm must stay switched on at the wall. |
| `sleep_place` | no sleep place is active | The entry has no sleep place. | Add one with "Add sleep place". |

The problems have two grades:

- **Minor** problems include `camera`, `local_alarm`, `engine_simulated`, `crying_stale` and the sensors for bed, movement, door, room, smoke and internet. With an audio source, `engine` and `vital_sensor` are also minor while the breathing-movement alert is off. These show as hints on the dashboard.
- **Serious** problems include the remaining failures. While monitoring is armed, these trigger a warning and become critical after five minutes. The child state shows “Unknown” when a core input is missing.

If you use an outage buzzer (dead-man buzzer): its sign of life stops only while a serious problem exists. A minor problem does not make the buzzer sound.

In the first two minutes after a start, a source that has simply not reported yet, or is still `unknown`, is not a problem.

## Repair issues

| Issue | Cause | What to do |
|---|---|---|
| CheckBaby cannot alert anyone for (name) | Neither a phone nor a local alarm is configured. | Open **Configure → Who is told** on the entry and tick a phone or choose a local alarm. |
| No sleep place is set up for (name) | The entry has no sleep place, for example because you deleted the only one. | Add one on the entry with "Add sleep place". |
| Choose where (name) sleeps | The active sleep place was deleted and more than one is left. Nothing is monitored until you choose. | Choose the place with "Active sleep place" on the device page. An unanswered alert does not block this choice. |
| CheckBaby needs MQTT for (name) | The active sleep place uses a Frigate camera or the vital engine, but the MQTT integration is not set up. | Set up MQTT. CheckBaby notices within seconds, subscribes to its topics and removes the issue. If the issue stays, reload the CheckBaby entry. |
| Time for a CheckBaby function test for (name) | The last passed function test, or the setup if none has passed yet, is longer ago than set in "Function test reminder" (default 30 days). | Press "Start function test" on the device page and follow the steps. The issue disappears once a test has passed. To switch the reminder off, set it to 0. See [Test with real crying](installation.md#step-4-test-with-real-crying). |

## No notification arrives on the phone

Start with the test alert, because it reports where it went.

### The test alert does not arrive

1. **Press "Test alert"** on the device page (it is listed under Diagnostic). It works even while Monitoring is off.
2. **Read the delivery report.** Open Home Assistant's notifications (the bell in the sidebar). Besides the alert itself there is a second entry that says where the alert went:

   | The report says | What to do |
   |---|---|
   | "No phone is chosen, so no push was sent." | Open **Configure → Who is told** on the CheckBaby entry and tick the phone under "Phones". |
   | "Could NOT be sent to: notify.…" | Home Assistant does not have this notify service any more, or the service reported an error. This happens for example after a phone was renamed or the app was installed again. Open **Configure → Who is told**: a target that no longer exists is still listed, with a "?" behind its name. Untick it and tick the phone under its current name. |
   | "Sent to: notify.…" | Home Assistant took the message and reported no error. If nothing shows on the phone, the reason is on the phone or on the way to it; continue at 4. |
   | "Local alarm NOT reachable: …" | See `local_alarm` in the table above. |

3. **The phone is not in the list under "Phones"?** Open the Home Assistant app on that phone and sign in to your Home Assistant. The phone then appears in the list under its device name. The documentation of the companion app says that a restart of Home Assistant can be needed before a new phone shows up.
4. **The report says "Sent", but nothing shows on the phone:**
   - Check in the phone's settings that the Home Assistant app is allowed to send notifications.
   - On iOS, also allow critical alerts, see [A critical alert does not sound](#a-critical-alert-does-not-sound).
   - On Android, check Do Not Disturb and the battery optimisation: allow the app to override Do Not Disturb and exclude it from battery optimisation, so that the phone does not put it to sleep.
   - Check the connection. A push normally needs the internet, at home and on the phone. If Home Assistant could not pass the message on to Apple or Google, only its log says so; look there for `mobile_app`.
   - Check whether the phone has reached its daily limit, see [The limit of 500 messages per day](#the-limit-of-500-messages-per-day).
5. **Look at the log.** Switch on debug logging: **Settings → Devices & services → CheckBaby**, then **Enable debug logging** in the menu of the entry. Or put this into `configuration.yaml` and restart:

   ```yaml
   logger:
     logs:
       custom_components.checkbaby: debug
   ```

   Press "Test alert" again and look at the full log under **Settings → System → Logs**. If you used the menu, switching debug logging off again offers the log as a download. It contains lines such as `Alert test (critical, first) goes to ['mobile_app_annas_iphone']`, or `goes to no phone` if none is chosen, and `Local alarm on: [...]` when the local alarm is switched. A notify service that failed is logged with its error.

### The test alert arrives, but a real alert does not

The path to the phone is fine then, and the reason is in the rules.

1. **Is Monitoring on, and privacy mode off?** While Monitoring is off or privacy mode is on, only smoke/CO and the test alert notify.
2. **Who is on duty?** A warning goes only to the phone selected in "On duty" at first, and to all phones after three minutes.
3. **Is the phone ticked only under "Babysitters' phones"?** Those phones receive alerts only while the mode is "Babysitter".
4. **Is a warning paused?** The phone action affects one warning. HA buttons and services can pause all warnings for this child.
5. **Was it only a hint?** Hints (for example loose objects in the bed, a room slightly too warm, no internet) are never sent. They show in the sensors "Alert level" and "Alert reason".
6. **Did someone count as being with the child?** While the door contact is open, or the camera sees a person and you turned that option on, the state is "Attended" and child-related alerts pause. If the state is "Attended" without anyone in the room, Frigate probably detects the child as a person: turn the option off.
7. **Did this warning just end?** It may be deferred until the 120-second cooldown ends.

If the notification arrives without a picture: check that **Show camera snapshot in push notifications** is enabled under **Configure → Who is told**, the sleep place has a camera entity, and the phone can reach your Home Assistant (away from home through the external address).

**On a phone**, Seen acknowledges only the incident shown. Quiet for 5 min pauses only that warning. Buttons on an older notification cannot dismiss a new incident. **In Home Assistant**, the buttons and services apply across the selected child's alerts. Review every open alert before using them.

If Seen has no effect, check the return connection to HA. Open the latest notification. A previous notification can become invalid after a restart, a new incident or a severity change.

## A critical alert does not sound

A critical alert is meant to sound although the phone is silent or on Do Not Disturb. The phone only allows that if the companion app has the permission. What follows is taken from the companion app's documentation and not from our own test.

**iPhone**

- Open the phone's **Settings → Notifications → Home Assistant** and turn on **Critical Alerts**. iOS asks for this permission the first time a critical alert arrives; if you declined then, turn it on here.
- Critical alerts have their own volume. CheckBaby sends them at full volume.

**Android**

- CheckBaby sends critical alerts on the channel `alarm_stream`, which plays over the alarm volume. Check that the **alarm volume** is not at zero.
- Allow the Home Assistant app to **override Do Not Disturb** (the phone's settings for Do Not Disturb access), and exclude the app from **battery optimisation**.
- If Do Not Disturb on your phone (e.g. Pixel or Samsung One UI) still keeps `alarm_stream` silent, tick that Android phone under **Configure → Who is told → Android alarm speech on critical alerts (optional)**. CheckBaby then sends an additional Home Assistant Companion App `TTS` command over `alarm_stream_max` (maximum alarm volume). Tick **only Android phones** here — an iPhone does not understand `TTS` and would display a literal "TTS" push.
- Warnings use a separate channel named "CheckBaby". Its sound and importance can be changed in the app's notification settings; make sure it is not muted.

Then repeat the test: phone silent, Do Not Disturb on, press "Test alert".

If it still stays silent, rely on the local alarm and your fallback monitor, and report what you found.

## Many copies of a critical alert on an iPhone

CheckBaby repeats a critical alert until someone answers: every 30 seconds at first, once a minute after ten minutes, and every five minutes after an hour. An Android phone replaces the old message with the new one. An iPhone does not do this for critical alerts, so the messages pile up. When the alert ends, only the newest one is removed. This is a limit of the iPhone app, described in its documentation, and not a fault.

Swipe the old messages away yourself. An old message does not mean that the alert is still open. To see what is open now, look at the CheckBaby page.

## The limit of 500 messages per day

The push service of the Home Assistant app accepts at most 500 messages per phone per day. The count starts again at midnight UTC. According to the app's documentation, critical alerts on an iPhone do not count. For loud alerts on Android it does not say so clearly, so assume that they count.

Normal use stays far below this limit. A critical alert that nobody answers is repeated less and less often: about 350 messages in 24 hours. If the phone also reads critical alerts aloud, each one counts twice, and an Android phone could reach the limit after about 16 hours. After that the phone gets no more messages until the count starts again, and CheckBaby does not notice it. The [local alarm](installation.md#if-the-internet-fails) does not depend on this limit.

## Crying is not detected

1. **Does Frigate report crying?** Watch the topic with an MQTT tool while you play a recording of a crying baby next to the camera:

   ```bash
   mosquitto_sub -h BROKER -u USER -P PASSWORD -v -t 'frigate/+/audio/#'
   ```

   You should see `frigate/<camera>/audio/dBFS` with changing numbers and `frigate/<camera>/audio/crying` switching to `ON`.
2. **No `dBFS` at all:** the stream has no sound or the audio role is missing. See [Frigate](frigate.md).
3. **`dBFS` arrives, `crying` never turns `ON`:** `crying` is missing in Frigate's `listen` list (it is not a default), or Frigate's thresholds (`min_volume`, the label's `threshold`) are too strict for your room.
4. **`crying` turns `ON` in MQTT, but the binary sensor "Crying" stays off:** the "Frigate camera name" in the sleep place or the topic prefix under **Configure → Other devices and settings** does not match, or a different sleep place is active.
5. **The binary sensor "Crying" turns on, but no warning comes:** the crying has to last without a break. Check "Crying before a warning" and "Sensitivity". If Frigate switches `crying` off and on again every few seconds, the count restarts each time; look at Frigate's `max_not_heard`.
6. **Then check the list under [No notification arrives on the phone](#no-notification-arrives-on-the-phone).**

If a sleep place has both a Frigate camera name and a crying sensor, only Frigate is used and the crying sensor is ignored. To use the crying sensor, clear the Frigate camera name.

## The state is "Unknown"

"Unknown" means CheckBaby does not know how the child is. The reasons: privacy mode is on; a core source has a problem (look at "Monitoring problems"); or CheckBaby has just started and the sources have not reported yet.

## The AI assessment does nothing

- **Press "AI check now"** on the device page and read the result in Home Assistant's notifications (the bell in the sidebar). It shows the AI's verdict, or it says why no check ran: no AI set up, sending pictures not confirmed, privacy mode on, the sleep place has no camera entity, a check is already running, or the AI gave no usable answer (with the provider's error).
- An OpenRouter key or another AI model **and** the consent tick are needed, from the setup or under **Configure → AI assessment**. The list under "Other AI model (an "AI task" of Home Assistant)" is empty until an AI integration has been added to Home Assistant (Google Gemini, OpenRouter, Ollama); see [AI assessment](ai-assessment.md#what-an-ai-task-is-and-where-it-comes-from).
- The switch "AI assessment" is on by default. If someone switched it off, the automatic assessments pause.
- The sleep place needs a camera entity.
- Automatic assessments run only while Monitoring is on, privacy mode is off and nobody is with the child.
- The sensor "AI calls in the last hour" shows whether the budget is used up.
- If "AI assessment available" is off, the last attempt failed: every AI timed out after 20 seconds, returned an error or gave an answer without the required fields. The result of "AI check now" and the event log in the diagnostics name the error. Some providers may not accept a camera image through AI Task; that has not been tried yet.

## "Breathing movement" stays unknown

No vital source is usable. Check the age of the radar reports and the heartbeat. Darkness, an obstructed view or lost connectivity can prevent a valid video reading. See [Vital sources](vital-sources.md).

## The entity IDs in the examples do not exist

The examples use a child named "baby". Your IDs contain your child's name, and on a Home Assistant set to German they are built from the German entity names. See [Entities and actions](entities-and-actions.md#entity-ids-depend-on-the-language).

## The local alarm does not switch off

A shared siren or light stays active while any alert for any child still requires it. CheckBaby tracks the reported device state and retries failed commands. A reported state alone cannot confirm audible or visible output. Quiet for 5 min cannot silence a critical alarm.

Check all children and active alarms before intervening. If the device and HA state disagree, check power, connectivity, device feedback and the HA log. Keep the independent monitor available.
