# How it works

[Deutsche Fassung](../de/how-it-works.md) · [Back to the index](README.md)

CheckBaby looks at its signals every two seconds, and at once when a watched entity changes. Each time it does three things: it works out the child's state, it decides which alerts should be active, and it decides who has to be told now.

All durations on this page are the values in the code. Those you can change are marked; the entities that change them are listed in [Entities and actions](entities-and-actions.md). None of the timings have been tuned with a real child yet.

## The child's state

The sensor **State** has seven values. A change always depends on how long something has lasted, never on a single event.

| State | Meaning |
|---|---|
| Asleep | In bed and calm. |
| Restless | Movement or noise for a while, but not awake yet. |
| Awake | Awake, or just put down, and not crying. |
| Crying | Crying or screaming. |
| Attended | Someone is with the child. Child-related alerts pause. |
| Not in bed | The presence sensor says the bed is empty. |
| Unknown | CheckBaby cannot tell, because a core source is down or privacy mode is on. |

"Noise" here means that the sound level is above the learned noise floor by more than the margin you set (15 dB by default). "Calm" means no movement and no noise.

What nobody can tell is not calm. While the soothing sound plays (switch "Soothing sound playing"), the level says nothing about the child: movement alone decides then, and without a movement source the state stays as it is until the sound has ended, for an hour at most. While the movement sensor is unavailable and no vital source stands in for it, a child that is awake or restless does not become "Asleep" either.

The rules are checked in this order:

1. **Unknown** if a core source has a problem (see [the watchdog](#the-watchdog)) or privacy mode is on. A missing signal is never shown as "Asleep".
2. **Attended** while the door contact is open, the camera sees a person (if you turned that option on) or the bed sensor reports one of the states for "someone is with the child", and for 20 seconds after the door closed or the person left.
3. **Not in bed** while the presence sensor is off.
4. **Crying** once crying has been heard without a break for 8 seconds, or screaming for 3 seconds. If the crying time before a warning is shorter than 8 seconds (through "Sensitivity" or babysitter mode), the state follows that shorter time, so that it never lags behind the warning. The state stays "Crying" until neither has been heard for 60 seconds; then it becomes "Awake".
5. Otherwise the state moves like this:

| From | To | When |
|---|---|---|
| Asleep | Restless | Movement or noise without a break for 20 seconds |
| Restless | Asleep | Calm for 120 seconds |
| Restless | Awake | Still moving or noisy 180 seconds after becoming restless |
| Awake | Asleep | Calm for 300 seconds |
| Attended, Not in bed | Awake | As soon as the reason ends; the child counts as awake until it has been calm for 300 seconds |
| Unknown | Asleep or Awake | When the signal is back: asleep if there is neither movement nor noise at that moment, otherwise awake |

These seven durations are fixed in this version. The plan foresees setting them per age profile; that is not implemented.

The state is worked out even while Monitoring is off. Only the alerts depend on the switch.

With the actions `checkbaby.start_sleep` and `checkbaby.end_sleep` you can set the state to "Asleep" or "Awake" by hand; the rules continue from there.

## Which alerts exist

| Alert reason | Level | When |
|---|---|---|
| Crying | Warning, then critical | Crying or screaming without a break for 15 seconds (adjustable, scaled by sensitivity and mode). Critical once the warning has been unanswered for 180 seconds (adjustable). It ends when the state leaves "Crying", that is about a minute after the crying stopped, or when someone enters. |
| No breathing movement | Critical | See [Vital sources](vital-sources.md). Only recorded, not announced, while the switch "Breathing-movement alert" is off. |
| Airway risk, Prone position, Loose objects in bed, Camera view blocked | Hint to critical | From the AI assessment only, see [AI assessment](ai-assessment.md). |
| Left the bed | Warning | Toddler profile only: the presence sensor switches from on to off while nobody is with the child. This and the next alert only count what happens while Monitoring is on and privacy mode is off. A bed sensor that drops out afterwards does not end them. |
| Bed empty, nobody seen | Warning | Newborn and infant profiles: the presence sensor switches from on to off while nobody is with the child. A younger child cannot climb out, so either something is seriously wrong or the bed sensor is; a wrong "empty" pauses the alerts about the child. Ends when someone comes in or the bed reports the child again. |
| Pet in bed | Warning | Frigate sees a cat or dog in the bed zone. |
| Room climate | Hint or warning | The room temperature has been outside the range you set for 10 minutes. A warning if it is off by more than 3 °C, otherwise a hint. A warning becomes a hint again only once the room is within 2.5 °C. It stays while the sensor has no value, because a room does not cool down when the thermometer fails. The same holds for the humidity. |
| Humidity | Hint | The humidity has been outside the range you set (default 35–60 %) for 10 minutes. Never more than a hint: dry air dries the airways, damp air feeds mould, neither is urgent at night. |
| Smoke or CO | Critical | One of the configured detectors is on. Passed through even while Monitoring is off or privacy mode is on. A detector that becomes unavailable during the alarm does not end it. |
| Monitoring failure | Hint, or warning, then critical | At least one monitoring problem exists. A minor problem is a hint. Any other problem is a warning and becomes critical after 5 minutes. See [the watchdog](#the-watchdog). |
| No internet | Hint | The internet connectivity sensor is off. |
| Monitoring was interrupted | Warning | After a start: Monitoring was on and CheckBaby was not running for two minutes or longer. |
| Test alert | Critical (or warning) | You pressed "Test alert". |

Except for smoke and test alerts, monitoring must be on and privacy mode off. An attended state pauses new child-related alerts. While monitoring and live breathing-movement alerts stay enabled, a previously unanswered critical movement incident can remain active until acknowledged or fresh movement has been re-established by the original sources.

A crying alert that nobody has answered also survives a dropout of MQTT, Frigate or the crying sensor, and a restart. It ends when someone answers or comes in, or when the source works again and it stays quiet for about a minute. Until Frigate reports crying again, the room must be quiet as well.

Screaming does not go straight to critical. It is treated like crying with a shorter confirmation time; it becomes critical through the "unanswered for three minutes" rule.

## The three alert levels

The sensor **Alert level** shows the highest level among the active alerts, **Alert reason** shows the alert that needs you most: one that nobody has answered comes before one that somebody has seen, then the higher level counts.

### Hint

Nothing is sent. The alert shows in the two sensors and in the event log of the diagnostics download.

### Warning

1. **At once:** a notification to the phone that is on duty (to all phones if "On duty" is "Everyone", and always to all in babysitter mode). It carries the camera picture (unless you turned off "Show camera snapshot in push notifications" under **Configure → Who is told**) and three buttons: **Seen**, **Quiet for 5 min** and **Live**, which opens your dashboard. On iOS it is sent as time-sensitive.
2. **Local alarm.** Crying, leaving the bed, an unattended empty bed, a pet in bed or an airway risk can activate local devices after 60 seconds without a response. In local-only mode or when internet loss is detected, they are requested immediately.
3. **After 180 seconds without a reaction** (the number "Escalate to everyone after", 60 to 600 seconds): the notification is sent once more, now to all phones.

If a notified warning returns within 120 seconds of clearing or of becoming a hint, the first push can be deferred until the remaining cooldown expires. A continuing warning can still trigger the local alarm or escalate. A suppressed recurrence does not restart this interval.

### Critical

1. **At once:** a notification to all phones, whoever is on duty, with the buttons **Seen** and **Live**. A critical alert cannot be held back, so there is no button for it. On iOS it is sent as a critical alert at full volume, on Android on the channel `alarm_stream`, so that it sounds through silent mode and Do Not Disturb. For Android phones whose Do Not Disturb still mutes `alarm_stream`, you can additionally tick them under **Configure → Who is told → Android alarm speech on critical alerts (optional)** (`alarm_stream_max`). Both need permissions on the phone, see [Troubleshooting](troubleshooting.md#a-critical-alert-does-not-sound).
2. **Every 30 seconds** the notification is repeated until someone acknowledges it or the cause ends. After ten minutes it is repeated once a minute, and after an hour every five minutes, because the push service accepts only 500 messages per phone and day. The local alarm goes on without a break.
3. **Local alarm.** It normally switches on 60 seconds after the first notification that nobody answered. A preceding warning counts too. It switches on without this wait in three cases: there is no phone that Home Assistant can notify, no phone's notify service accepts the message within a few seconds, or your internet sensor reports that the connection is down. Test for yourself that you can hear or see the device.

   **CheckBaby often does not notice that a push has failed.** If Apple's or Google's servers cannot be reached or refuse a message, Home Assistant usually only writes this into its log. CheckBaby then believes that the message was sent, and the local alarm waits the full 60 seconds. We therefore strongly recommend two things: a **local alarm** in your bedroom, and an **internet sensor**, so that this alarm does not wait when the internet is down. How to set up both is under [Installation](installation.md#if-the-internet-fails).

Critical alerts are never held back by snooze or by the 120-second rule.

A shared siren or light stays active while any alert for any child still requires it. CheckBaby tracks the reported device state and retries failed commands. A reported state alone cannot confirm audible or visible output.

A local alarm that is already on stays on when its warning becomes critical.

### Example: crying that nobody answers

With the default settings, counted from the moment Frigate reports crying:

| Time | What happens |
|---|---|
| 8 s | State becomes "Crying". |
| 15 s | Warning to the phone on duty. |
| 75 s | Local alarm on. |
| 195 s | The alert becomes critical: notification to all phones. The local alarm stays on. |
| every 30 s after that | The critical notification is repeated, less often after ten minutes. |

The repeat to all phones after 180 seconds coincides with the step to critical here, so you see one notification, not two.

## Where an alert arrives

A warning or a critical alert can take three paths: the phone, the notifications of Home Assistant itself, and the local alarm. A hint takes none of them; it only shows in the sensors.

### The phone is the main alarm

The notification of the Home Assistant companion app is what is meant to wake you. A critical alert is sent so that it sounds although the phone is silent or on Do Not Disturb. The phone has to allow that, see [Troubleshooting](troubleshooting.md#a-critical-alert-does-not-sound).

A notification normally travels from Home Assistant through the servers of Apple or Google to the phone. It therefore needs the internet, at home and on the phone. According to its documentation, the companion app can also receive notifications directly over the home network: on Android with the setting "Persistent connection" in the app's settings, on iOS as "local push" while the phone is on a Wi-Fi network that is listed as internal in the app. This is a feature of the companion app that you switch on there. CheckBaby has not been tried with it.

### Home Assistant's own notifications

Every warning and every critical alert also appears in Home Assistant's own notifications (the bell in the sidebar). So something is always visible without a phone, for example on a tablet on the wall.

- The entry is created when the alert is first sent, and renewed when the alert rises a level.
- It is removed when the alert ends, when someone taps "Seen", or when the warning is held back with "Quiet for 5 min".
- The same goes for every phone that received the alert, also a babysitter's after babysitter mode has ended.
- A **test alert** writes a second entry, the delivery report. It lists which notify services accepted the message, which could not be reached, which local alarm devices are set and which of them are unreachable, and it says what to check on the phone if nothing showed up there. The report stays after the test is answered. "Accepted" means that Home Assistant took the message and reported no error to CheckBaby. If it got lost on the way to Apple or Google, only the log of Home Assistant says so. Whether it showed up on the phone is something only you can see.
- The results of the buttons "Quick check", "Send night report" and "AI check now" appear there too, see [Entities and actions](entities-and-actions.md#buttons).

These entries make no sound. They are a place to look, not an alarm.

### The local alarm

The field "Local alarm (siren, light, switch)" is for devices that Home Assistant switches itself. It is the path that works with no internet at all, as long as the device is controlled locally and not through its maker's cloud. When it switches on is described under [The three alert levels](#the-three-alert-levels).

The device has to be reachable in Home Assistant. A smart lamp that is switched off at the wall switch stays dark; the watchdog reports that as `local_alarm`, see [the watchdog](#the-watchdog).

When a child's entry is disabled, deleted or reloaded, CheckBaby switches off each local alarm it switched on, unless another child still needs it. A device that was already on before CheckBaby switched it is left alone. After a reload the alarm comes back on if a restored alert still needs it; between the two it is silent for a few seconds.

### Wall displays and tablets

A wall panel or a tablet that shows a Home Assistant dashboard can show alerts as well:

- **The CheckBaby page:** open **CheckBaby** in the sidebar, or put the CheckBaby card on your dashboard. It has the button "Seen" and says so if it loses the connection.
- **On a dashboard of standard cards:** a conditional card on the binary sensor "Unanswered alert" is visible only while a warning or critical alert is unanswered. The [example dashboard](../examples/dashboard.yaml) has such a card with the button "Seen".
- **As a local alarm:** if the panel has a relay, a light or a siren that Home Assistant can switch (an entity of the type switch, light or siren), you can choose it under "Local alarm".
- **A tone or a flashing light:** use the event entity "Alert" in an automation of your own, or the blueprint [`alert_light.yaml`](../../blueprints/automation/checkbaby/alert_light.yaml), which gives a light one colour for a warning and another for a critical alert.

None of this has been tried with a particular product. Whether a panel wakes its screen or can play a tone depends on the panel.

## Acknowledge and snooze

**On a phone**, Seen acknowledges only the incident shown. Quiet for 5 min pauses only that warning. Buttons on an older notification cannot dismiss a new incident. **In Home Assistant**, the buttons and services apply across the selected child's alerts. Review every open alert before using them.

| Control | Phone notification | HA button or service |
|---|---|---|
| Seen | One current incident | `checkbaby.acknowledge` acknowledges all active warnings and critical alerts for the selected child. |
| Quiet for 5 min | One current warning for five minutes | The button pauses warnings for five minutes. `checkbaby.snooze` pauses current and new warnings for 1 to 120 minutes. A warning that is still there afterwards starts over: first the phone on duty, and all phones only if nobody reacts again. |

Acknowledgement stops repeats for the affected alert. Monitoring continues. A test alert or interruption ends on acknowledgement. If another acknowledged alert rises in severity it can notify again. Only **Seen on the test notification** confirms the phone response during the guided function test.

**If it goes on after "Seen":** when crying, missing breathing movement, a pet in the bed or smoke goes on for 10 minutes after someone tapped **Seen**, the alert notifies again and starts from the beginning, with the local alarm and the step to critical. So a tap half asleep does not end the night watch. You can change the time with the number **Remind again after "Seen"** (0 switches it off). It does not happen while CheckBaby knows that someone is with the child. Alerts that a tap really settles, such as a child who has left the bed, are not repeated.

**Monitoring failure:** Seen covers the problems that were listed at that moment. If a further serious problem appears, you are notified again, first with a warning and after 5 minutes critically. A problem that only comes and goes within two minutes stays quiet, and so does one that follows from a known one (Frigate down, therefore no sound).

Snooze leaves the affected warning unanswered. If it persists it can notify again when the pause ends. For crying, the timer for critical escalation starts again after the pause. **Critical alerts cannot be snoozed.**

## On duty

The select **On duty** lists "Everyone" and each configured phone. It decides who gets a warning first. Critical alerts, the repeat after 180 seconds, and the removal of notifications always go to all phones. If Home Assistant does not know the phone on duty any more, for example after it was renamed in the app, a warning goes to all phones at once. The results of the quick check, the night report and "AI check now" also go to whoever is on duty.

## Modes and sensitivity

**Mode** has three values:

| Mode | Effect |
|---|---|
| Night | The normal case. |
| Nap | Behaves like "Night". The mode is stored with each sleep in the sleep log. |
| Babysitter | Every warning goes to all phones at once. The phones ticked under "Babysitters' phones" (options page "Who is told") are told in addition to the parents' phones; in the other modes they receive nothing. The crying time before a warning is halved. |

There is no "Off" mode; use the switch **Monitoring**.

**Sensitivity** scales the crying time before a warning: "Low" doubles it, "Medium" leaves it, "High" halves it. With the default of 15 seconds that is 30, 15 or 7.5 seconds, and half of that in babysitter mode.

## The watchdog

A monitor that fails silently is worse than none. Every source that the active sleep place uses is watched, and each one that fails becomes a named problem.

| Problem | Watched when | It means |
|---|---|---|
| `mqtt` | Frigate camera or vital engine | MQTT is not set up or not connected. |
| `frigate` | Frigate camera | Frigate does not report `online`. |
| `audio_level` | Frigate camera, or a sound level sensor without Frigate | No sound level for more than 60 seconds, or the level sensor has no value. |
| `microphone` | Frigate camera | The level from Frigate has not changed at all for 10 minutes. A sound level read from a sensor entity is exempt, because such a value may legitimately stay constant. |
| `cry_sensor` | Crying sensor without Frigate | The crying sensor is unavailable. |
| `camera` | Camera entity set | The camera entity is missing or unavailable. |
| `engine` | Vital engine ID set | The vital engine is offline or silent for more than 15 seconds. |
| `vital_sensor` | Breathing rate sensor or radar status set | The sensor has no usable value, or none for more than 15 seconds. |
| `breathing_unjudged` | Vital source set and the switch "Breathing-movement alert" on | For 10 minutes, the child is taken to be asleep and the vital sources report, but none of them could have noticed that breathing stopped: they see nothing but large movement, or have not seen any breathing since. |
| `breathing_patchy` | as above | In the last 30 minutes of sleep, a vital source could have noticed that breathing stopped for less than a quarter of the time. It is shown, but sends no message. It goes away once the share is above 40 percent, or when somebody was with the child. |
| `presence_sensor`, `distance_sensor` | Presence sensor or radar distance set | The entity is missing or has no usable value. The bed counts as unknown. |
| `motion_sensor` | Movement sensor without Frigate | The entity is missing or has no usable value. |
| `door_sensor` | Door contact set | The entity is missing or has no usable value. |
| `temperature_sensor`, `humidity_sensor` | Room temperature or humidity set | The entity is missing or has no numeric value. |
| `smoke_sensor` | Smoke or CO detectors set | At least one detector is missing or has no usable value. |
| `internet_sensor` | Internet connectivity sensor set | The entity is missing or has no usable value. |
| `notify` | Always | A configured notify service does not exist, or nobody could be alerted at all: no phone is configured, and no local alarm device is set or reachable. |
| `local_alarm` | Local alarm set | A local alarm entity is missing or `unavailable` in Home Assistant, for example a smart lamp that is switched off at the wall switch. |
| `sleep_place` | Always | No sleep place is active. |

Every problem is shown: the binary sensor **Monitoring problem** turns on and the sensor **Monitoring problems** lists the names. This also happens while Monitoring is off. What else follows depends on the grade of the problem.

**Minor problems** cost an extra, not the monitoring itself:

- `camera`: the picture in notifications and the AI assessment are missing. Crying is still detected.
- `engine` and `vital_sensor`, as long as the switch "Breathing-movement alert" is off: no alert depends on these sources then.
- `presence_sensor`, `distance_sensor`, `motion_sensor`, `door_sensor`, `temperature_sensor`, `humidity_sensor`, `smoke_sensor` and `internet_sensor`: what this one sensor contributes is missing. What it reported last is not taken back: an alert that it raised stays until there is a new value.
- `local_alarm`: a local alarm device would stay silent. The phones are still told. If no phone is configured and none of the local alarm devices can be reached, nobody could be alerted; that is reported as `notify`, which is serious.

A minor problem sends no notification and does not change the child's state. While Monitoring is on, the alert level shows "Hint" with the reason "Monitoring failure".

**All other problems are serious.** `engine` and `vital_sensor` also become serious as soon as the switch "Breathing-movement alert" is on, because an alert then depends on them.

- While Monitoring is on: a **warning** "Monitoring failure" with the reasons in the text, and a **critical alert** if the problem lasts 5 minutes.
- If the problem is in a **core source** (`mqtt` with a Frigate camera, `frigate`, `audio_level`, `cry_sensor`, `sleep_place`), the state also becomes "Unknown".

If you use an outage buzzer (see below): its sign of life stops only while a serious problem exists. A minor problem, for example a lost camera picture, does not make the buzzer sound.

After a start and after switching the sleep place there is a grace period of two minutes in which a source that has not reported yet, or is still "unknown", is not a problem. A source that actively reports "offline" or "unavailable" counts at once.

Two more things guard against a silent failure:

- **When Home Assistant shuts down** while Monitoring is on, the phone on duty receives "Home Assistant is stopping. (name) is not monitored until it is back." A warning before an update is planned, but not implemented.
- **An outage buzzer** (also called a dead-man buzzer) is an optional small device of your own that beeps when Home Assistant falls silent: after a crash, or when the power or the Wi-Fi fails. An example with an ESP32 is in [`esphome-deadman-buzzer.yaml`](../examples/esphome-deadman-buzzer.yaml). Such a device needs a regular sign of life. Choose its button under "Sign of life for an outage buzzer (optional)" on the options page "Who is told": CheckBaby presses it every 30 seconds while Monitoring is on and no serious problem exists. When the presses stop, the buzzer sounds. If you have no such device, leave the field empty.

If you configured an internet connectivity sensor, its "off" raises the hint "No internet" and makes the local alarm fire at once instead of after a minute, because the push notifications normally depend on the internet. Both last until the sensor reports "on" again, also while it is unavailable.

## The learned noise floor

A white-noise machine or a humidifier raises the sound level for hours. A fixed threshold would then count the whole night as loud. CheckBaby therefore learns the level of the room and counts as "noise" only what is above it by more than the margin (number **Loudness above the noise floor**, default 15 dB).

- The floor starts at the first level it receives and then follows the level slowly, with a time constant of ten minutes.
- It learns only from quiet moments and never while crying or screaming is heard, so crying does not raise it.
- Noise that simply stays for five minutes without any crying is taken for the room's own sound; from then on the floor follows it upwards.
- The floor is shown in the diagnostic sensor **Learned noise floor** and survives restarts.

The noise floor and the margin decide between "Asleep", "Restless" and "Awake" and open the audio relay. They do **not** trigger the crying alert: that comes only from Frigate's crying and scream detection (or your crying sensor).

## Audio relay

If you set a speaker on the options page "Other devices and settings", an audio stream address in the sleep place and turn on the switch **Audio relay**, CheckBaby plays the stream on the speaker after two seconds of noise or crying and stops it after 60 seconds of quiet. It works only while Monitoring is on and privacy mode is off. The relay also stops when CheckBaby is reloaded, disabled or removed, and starts again if the room is still loud. After a crash it is stopped as soon as the speaker can be reached. A speaker that CheckBaby did not start is left alone, and so is one that somebody has since given something else to play. CheckBaby can only tell that if the speaker reports the stream's address while it plays; any other speaker is stopped. Whether your speaker plays the stream, and with what delay, has to be tried; this is untested.

The relay lets you hear everyone in the nursery live, not only the child. Tell babysitters and visitors; see [Recording or listening to other people's speech](safety-and-privacy.md#recording-or-listening-to-other-peoples-speech).

## Privacy mode

The switch **Privacy mode** is meant for moments such as nursing in front of the camera.

While it is on:

- The state shows "Unknown".
- No alerts are raised and nothing is sent by itself, with one exception: smoke and CO. A button you press yourself ("Test alert", "Quick check", "Send night report") still shows its result.
- No image is sent to an AI: neither automatically nor with the button "AI check now" or the actions `checkbaby.assess_now` and `checkbaby.quick_check`. The button then only reports that privacy mode is on.
- The audio relay stops. "Quiet time" is off.
- The short video of a warning is deleted, also one that is still being recorded.

What privacy mode does **not** do:

- It does not switch off the camera, Frigate or Frigate's recording. CheckBaby has no control over them.
- It does not stop the sign of life for an outage buzzer.

## What survives a restart

Stored on disk in Home Assistant and restored at the start:

- every setting you make through the entities (Monitoring, privacy mode, mode, on duty, sensitivity, thresholds, the active sleep place, a running snooze),
- the active alerts including whether they were acknowledged, and how long a monitoring failure has lasted (time while CheckBaby was off does not count),
- the sleep log (sleep phases, wake-ups, crying times),
- the learned noise floor,
- whether the local alarm was on, so that it can still be switched off.

Not stored: the child's state and the latest signals. After a start the state is "Unknown" until the sources have reported, and the two-minute grace period applies.

If Monitoring was on and CheckBaby was away for two minutes or longer, you get the warning "Monitoring of (name) was interrupted for N min".

The data is saved about every 15 seconds and when Home Assistant stops. Removing the entry deletes it.
