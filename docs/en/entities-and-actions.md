# Entities and actions

[Deutsche Fassung](../de/entities-and-actions.md) · [Back to the index](README.md)

Each child is one device. All entities below belong to it. The entity IDs in the tables are those of a child named "baby" on a Home Assistant set to English.

## Entity IDs depend on the language

Home Assistant builds an entity ID from the device name and the entity name when the entity is first created. A child named "Emma" gets `sensor.emma_state`.

The entity name is taken in the language that is set under **Settings → System → General** at that moment. On a Home Assistant set to German the same sensor is created as `sensor.emma_zustand`. The German IDs are listed in the [German version of this page](../de/entities-and-actions.md). IDs do not change when you switch the language later; you can rename them by hand in the entity settings.

In automations and dashboards, check the real IDs on the device page before you copy an example.

## Sensors

| Name | Entity ID | Meaning |
|---|---|---|
| State | `sensor.baby_state` | The child's state: `empty` (Not in bed), `asleep`, `restless`, `awake`, `crying`, `attended`, `unknown`. Attribute `since`: when the state began. |
| Alert level | `sensor.baby_alert_level` | Highest level among the active alerts: `none`, `info` (Hint), `warning`, `critical`. Attribute `alerts`: every active alert with `kind`, `level`, `acknowledged`, `shadow` and `since`. Alerts that are only recorded (`shadow: true`) appear here and nowhere else. |
| Alert reason | `sensor.baby_alert_reason` | The alert that needs an answer most, or `none`: an unanswered one before one that has been seen, then the higher level. The attributes carry the details of that alert, for example `seconds`, `problems`, `sources`, `reason`, `hazards` or `temperature`. |
| Sound level | `sensor.baby_sound_level` | Latest sound level in dBFS. |
| Learned noise floor | `sensor.baby_learned_noise_floor` | Diagnostic. The learned level of the room in dBFS. |
| Last movement | `sensor.baby_last_movement` | Time of the last movement reported. |
| Asleep since | `sensor.baby_asleep_since` | Start of the current sleep. The sleep ends when the state becomes "Awake", "Crying", "Attended", "Not in bed" or "Unknown". If the child falls asleep again within 20 minutes, the first start still counts. |
| Usually tired from | `sensor.baby_usually_tired_from` | While the child is up after a sleep (also out of bed; empty while the state is unknown): the end of that sleep plus the usual wake window for the age (Sleep Foundation: 0–1 month 30–90 min, 1–4 months (until day 152) 1–3 h, 5–7 months 1.5–4.5 h, 7–10 months 1.5–6 h, 10–12 months 3–7.5 h, older 4–6 h). Attribute `window_end`: the end of that window. Wide guidance, not a schedule; every child differs. |
| Last sleep | `sensor.baby_last_sleep` | Minutes asleep in the last finished sleep, without short times awake in between. |
| Sleep today | `sensor.baby_sleep_today` | Hours asleep since midnight. |
| Crying today | `sensor.baby_crying_today` | Minutes in the state "Crying" since midnight. |
| Coughing tonight | `sensor.baby_coughing_tonight` | How often Frigate reported coughing since the most recent 18:00 (each change to "on" counts once). Only with `cough` in Frigate's `listen`; never an alert. |
| Wake-ups tonight | `sensor.baby_wake_ups_tonight` | How often the child went from asleep or restless to awake or crying since the most recent 18:00. |
| Breathing rate (estimate) | `sensor.baby_breathing_rate_estimate` | Breaths per minute as reported by a vital source that currently sees breathing movement. An estimate from an unvalidated source, not a measurement. |
| Heart rate (estimate) | `sensor.baby_heart_rate_estimate` | The value of the configured heart rate sensor. Display only; it never raises an alert. |
| Sleeping bag suggestion | `sensor.baby_sleeping_bag_suggestion` | A TOG value for the current room temperature, following the common chart (for example [South Tees NHS Trust](https://www.southtees.nhs.uk/?p=48625)): below 16 °C 3.5 TOG, below 18 °C 2.5 TOG plus an extra layer, below 20 °C 2.5 TOG, below 24 °C 1.0 TOG, below 27 °C 0.5 TOG, above that 0.2 TOG or less. At an edge the lighter bag is suggested. A guideline, not a rule: feel the child's neck or chest to check whether it is too warm or too cold. |
| AI assessment | `sensor.baby_ai_assessment` | Overall verdict of the last AI assessment: `ok`, `attention`, `warning`, `critical`. Attributes: `reason`, `position`, `airway_risk`, `face_visible`, `hazards`, `confidence`, `assessed_at`. The verdict is shown only; alerts follow from the individual fields. |
| Position | `sensor.baby_position` | Body position from the last AI assessment: `supine`, `prone`, `side`, `sitting`, `standing`, `unknown`. |
| Monitoring problems | `sensor.baby_monitoring_problems` | Diagnostic. Number of monitoring problems. Attribute `problems`: their names. |
| AI calls in the last hour | `sensor.baby_ai_calls_in_the_last_hour` | Diagnostic. How much of the hourly AI budget is used. |
| Last passed function test | `sensor.baby_last_passed_function_test` | Diagnostic. A timestamp; attributes `last_run` (last test, passed or not), `steps` (result per step: `true`, `false`, `null` for "does not apply") and `running`. |
| Age profile | `sensor.baby_age_profile` | Diagnostic. `newborn`, `infant` or `toddler`, from the birth date. |

## Binary sensors

| Name | Entity ID | Meaning |
|---|---|---|
| Crying | `binary_sensor.baby_crying` | Crying or screaming is being heard right now, before any duration is applied. |
| Movement | `binary_sensor.baby_movement` | Movement is being reported right now. |
| In bed | `binary_sensor.baby_in_bed` | The presence sensor of the bed. Unknown if none is configured. |
| Someone is with the child | `binary_sensor.baby_someone_is_with_the_child` | On while the state is "Attended". |
| Breathing movement | `binary_sensor.baby_breathing_movement` | On while a usable vital source sees breathing movement, off while the usable sources see none, **unknown while no source is usable**. Unknown is not "all fine". |
| Unanswered alert | `binary_sensor.baby_unanswered_alert` | On while a warning or critical alert has not been acknowledged. |
| Monitoring problem | `binary_sensor.baby_monitoring_problem` | Diagnostic. On while at least one monitoring problem exists. |
| AI assessment available | `binary_sensor.baby_ai_assessment_available` | Diagnostic. On after an AI answer that could be used, off after a failed attempt, unknown before the first attempt. |
| Quiet time | `binary_sensor.baby_quiet_time` | On while Monitoring is on, privacy mode is off and the child is asleep or restless. Made for your own automations. |
| Audio relay playing | `binary_sensor.baby_audio_relay_playing` | On while the audio relay has opened the stream on the speaker. |

## Switches

| Name | Entity ID | Default | Meaning |
|---|---|---|---|
| Monitoring | `switch.baby_monitoring` | off | Arms the monitor. While off, only smoke/CO and the test alert notify. |
| Privacy mode | `switch.baby_privacy_mode` | off | Pauses detection and notifications, see [How it works](how-it-works.md#privacy-mode). |
| AI assessment | `switch.baby_ai_assessment` | on | A pause button: switch it off to stop the automatic AI assessments. Being on does nothing by itself; the assessment runs once an AI is set up and the consent is given, in the setup or under Configure → AI assessment. |
| Breathing-movement alert | `switch.baby_breathing_movement_alert` | off | Shadow mode only records the rule. Enabling this switch can raise a critical alert. **Leave it off.** See [Vital sources](vital-sources.md). |
| Radar rate below 5 means no breathing | `switch.baby_radar_rate_below_5_means_no_breathing` | off | On: a radar rate above 0 and below 5 (the MR60BHA2's 1.0) counts as "no breathing movement" while a bed sensor says "in bed". Off: it is no reading. See [Vital sources](vital-sources.md). |
| Audio relay | `switch.baby_audio_relay` | off | Plays the room's audio stream on the speaker while there is noise. |
| Note: awake but calm | `switch.baby_note_awake_but_calm` | off | Sends a quiet note to the phone on duty when the child woke from sleep and stayed calm (no crying) for a minute. Not an alert. |
| Note: wake window begins | `switch.baby_note_wake_window_begins` | off | Sends a quiet note once the usual wake window begins (see "Usually tired from"), while monitoring is on: once per wake-up, also across a restart. Switched on during a window, it still comes for that window. Not an alert, and not sent again if the phone missed it. |
| Soothing sound playing | `switch.baby_soothing_sound_playing` | off | Set by the gentle-soothing blueprint while its white noise plays. While on, and for 30 s after, the room level does not count as noise or waking up and does not raise the learned noise floor; crying detection is unchanged. Off after a restart, and it masks for at most an hour even if nobody switches it off. |

## Numbers

| Name | Entity ID | Range | Default | Meaning |
|---|---|---|---|---|
| Crying before a warning | `number.baby_crying_before_a_warning` | 5 to 120 s | 15 s | Uninterrupted crying before the warning. Scaled by sensitivity and babysitter mode. |
| Unanswered crying before critical | `number.baby_unanswered_crying_before_critical` | 60 to 900 s | 180 s | How long a crying warning may stay unacknowledged before it becomes critical. |
| Loudness above the noise floor | `number.baby_loudness_above_the_noise_floor` | 3 to 40 dB | 15 dB | How far above the learned noise floor a level must be to count as noise. |
| No breathing movement before an alert | `number.baby_no_breathing_movement_before_an_alert` | 20 to 60 s | 20 s | Cannot be set below 20 seconds, see [Vital sources](vital-sources.md#why-20-seconds-is-the-floor). |
| AI routine check interval | `number.baby_ai_routine_check_interval` | 2 to 60 min | 10 min | Time between routine AI assessments. |
| Lowest room temperature | `number.baby_lowest_room_temperature` | 10 to 22 °C | 16 °C | Lower end of the range for the climate alert. |
| Highest room temperature | `number.baby_highest_room_temperature` | 18 to 30 °C | 22 °C | Upper end of the range. |
| Lowest humidity | `number.baby_lowest_humidity` | 20 to 50 % | 35 % | Lower end of the range for the humidity hint. |
| Highest humidity | `number.baby_highest_humidity` | 45 to 80 % | 60 % | Upper end of the range. With the lower end set above the upper end there is no hint. |
| Morning report hour | `number.baby_morning_report_hour` | 0 to 12 h | 7 | When the [morning report](#the-morning-report) is sent, in steps of a quarter hour (7.5 = 07:30). 0 switches it off. |
| Escalate to everyone after | `number.baby_escalate_to_everyone_after` | 60 to 600 s | 180 s | A warning nobody answers is sent to all phones after this long. |
| Remind again after "Seen" | `number.baby_remind_again_after_seen` | 0 to 60 min | 10 min | Crying, missing breathing movement, a pet in the bed or smoke that goes on this long after "Seen" notifies again. 0 switches this off. |
| Function test reminder | `number.baby_function_test_reminder` | 0 to 90 days | 30 days | After this many days without a passed function test a repair note appears. 0 switches the reminder off. |

## Selects

| Name | Entity ID | Options | Meaning |
|---|---|---|---|
| Mode | `select.baby_mode` | `night`, `nap`, `babysitter` | See [How it works](how-it-works.md#modes-and-sensitivity). |
| Sensitivity | `select.baby_sensitivity` | `low`, `medium`, `high` | Doubles, keeps or halves the crying time before a warning. |
| Switch Monitoring on by itself | `select.baby_switch_monitoring_on_by_itself` | `off` (Never, by hand only), `schedule` (By schedule), `in_bed` (When the child is in bed) | See [Monitoring that switches itself on](#monitoring-that-switches-itself-on). Default `off`. |
| Vital sources must agree | `select.baby_vital_sources_must_agree` | `any` (One source is enough), `all` (All sources) | How several vital sources combine. Default `all`. |
| On duty | `select.baby_on_duty` | `all` (Everyone) and each configured phone | Who gets warnings first. |
| Active sleep place | `select.baby_active_sleep_place` | The names of your sleep places | Which sleep place is monitored. |

## Times

| Name | Entity ID | Default | Meaning |
|---|---|---|---|
| Schedule: Monitoring from | `time.baby_schedule_monitoring_from` | 19:00 | Beginning of the daily schedule. |
| Schedule: Monitoring until | `time.baby_schedule_monitoring_until` | 07:00 | End of the schedule; past midnight if it is earlier than the beginning. The two must differ. |

## Monitoring that switches itself on

A forgotten switch is a night without monitoring. The select **Switch Monitoring on by itself** offers two ways out:

- **By schedule** switches on at the beginning of the schedule every day, also if Home Assistant only starts later. After its end Monitoring stays on until the child has been awake, attended or out of bed for ten minutes.
- **When the child is in bed** needs a sensor that tells so: a bed sensor, the radar distance or the vital status of the radar. It switches on after two minutes in bed, at once if the child cries there, and off after 15 minutes of an empty bed. If the sensor cannot be read for ten minutes, Monitoring switches on to be safe.

Both only switch off what they switched on themselves, and never while an alert is unanswered or the state is unknown. If you use the switch yourself, your choice stands until the next scheduled evening or until the child is put to bed again. A quiet note on the phone on duty tells about every change. Check it on the first evening. If privacy mode is on at that moment, the note says that **nothing** is being monitored: the automatic never ends privacy mode.

## Batteries that run out

A phone that has switched itself off takes no alert, and Home Assistant does not say so. CheckBaby therefore reads the battery level that the companion app reports:

- At 20 percent or less, and not on a charger, the page for parents says "Charge the phone" with the name and what is left. While Monitoring is on, the phone on duty also gets one message, and in babysitter mode the babysitters' phones do too. If that message cannot be sent, CheckBaby tries again after five minutes. The next one comes only after it was charged or above 30 percent.
- The app reports the level now and then, not every minute. If its battery sensors are switched off in the app, CheckBaby knows nothing about the battery and says nothing.
- The page also names sensors of the active sleep place and smoke detectors whose device reports 10 percent or less, or a low battery. This sends no message.

## Buttons

**On a phone**, Seen acknowledges only the incident shown. Quiet for 5 min pauses only that warning. Buttons on an older notification cannot dismiss a new incident. **In Home Assistant**, the buttons and services apply across the selected child's alerts. Review every open alert before using them.

| Name | Entity ID | What it does | Where the result appears |
|---|---|---|---|
| Seen | `button.baby_seen` | Acknowledges this child's active warnings and critical alerts. | Other children's alerts remain active. |
| Quiet for 5 minutes | `button.baby_quiet_for_5_minutes` | Holds warnings back for five minutes. | Warnings that are showing disappear from the phones and from Home Assistant's notifications. |
| Quick check | `button.baby_quick_check` | Sums up in one or two sentences how the child is right now. | In Home Assistant's notifications and on the phone on duty. |
| AI check now | `button.baby_ai_check_now` | Asks the AI about a fresh camera image, regardless of the switch "AI assessment", the budget and whether Monitoring is on. No image is sent while privacy mode is on. | In Home Assistant's notifications and on the phone on duty: the AI's verdict with confidence and reason, or the reason why no check ran. See [AI assessment](ai-assessment.md#the-result-of-ai-check-now). |
| Send night report | `button.baby_send_night_report` | Sums up the night since the most recent 18:00. | In Home Assistant's notifications and on the phone on duty. |
| Start function test | `button.baby_start_function_test` | Diagnostic. Starts the guided function test (see [Installation](installation.md)): a critical test alert and five minutes in which a played recording of crying should be detected. | Instructions and result in Home Assistant's notifications and on the phone on duty. |
| Test alert | `button.baby_test_alert` | Diagnostic. Starts a critical test alert. | On all phones and in Home Assistant's notifications, where a delivery report is written as well. The report stays after the test is answered. |

"Home Assistant's notifications" are the bell in the sidebar. A result is always written there, so that pressing a button shows something even when no phone is set up or reachable. A newer result of the same button replaces the older one, there and on the phone.

The delivery report of the test alert lists which notify services accepted the message, which could not be reached, which local alarm entities are set and which of them are unreachable. If the message was sent, it also says what to check on the phone when nothing showed up: the app's notification permission and, on iOS, critical alerts.

## Event

| Name | Entity ID | Meaning |
|---|---|---|
| Alert | `event.baby_alert` | Fires when an alert first sends a notification and when it rises to a higher level. The event type is the alert reason: `crying`, `no_breathing`, `airway_risk`, `prone_position`, `hazard`, `camera_view`, `left_bed`, `bed_empty_unseen`, `pet_in_bed`, `climate`, `humidity`, `smoke`, `monitoring_failure`, `internet_down`, `interruption`, `test`. The attribute `level` is `warning` or `critical`; the alert's details are further attributes. |

The event does not fire for hints, for repeats, for the repeat to all phones after the time set under "Escalate to everyone after", or for alerts that are only recorded. A warning that is held back by snooze fires when it is sent after the quiet time.

How to use this entity, the binary sensor "Unanswered alert" or the local alarm for a wall display is described under [Wall displays and tablets](how-it-works.md#wall-displays-and-tablets).

## Actions

Every action accepts the optional field `config_entry_id` (shown as "Child"). You only need it when more than one child is set up; with exactly one child it can be left out. If it is missing with several children, the action fails with "Choose the child". People with restricted rights in Home Assistant need the right to read the child's sensor "State" for `night_report` and `quick_check`, and the right to control it for everything else. With `notify: true` or `with_ai: true`, these two need the right to control it as well.

| Action | Fields | What it does | Returns |
|---|---|---|---|
| `checkbaby.acknowledge` | – | Marks all active warnings and critical alerts as seen. | Nothing |
| `checkbaby.snooze` | `minutes` (1 to 120, default 5) | Holds warnings back for that long. Critical alerts still come through. | Nothing |
| `checkbaby.test_alert` | `level`: `critical` (default) or `warning` | Runs the notification chain with a test alert until it is acknowledged, at most 10 minutes. Works while Monitoring is off. Writes the delivery report into Home Assistant's notifications, like the button. | Nothing |
| `checkbaby.start_sleep` | – | Sets the state to "Asleep" now. | Nothing |
| `checkbaby.end_sleep` | – | Sets the state to "Awake" now. | Nothing |
| `checkbaby.assess_now` | – | Asks the configured AI about a fresh camera image. Unlike the button, it shows nothing; it only returns the data. | `assessment` |
| `checkbaby.quick_check` | `with_ai` (default false): take a fresh AI look first (skipped while privacy mode is on). `notify` (default false): also send the summary to the phone on duty and write it into Home Assistant's notifications. | Reports how the child is right now. | See below |
| `checkbaby.night_report` | `notify` (default false): also send the summary to the phone on duty and write it into Home Assistant's notifications. | Reports the night since the most recent 18:00. | See below |

### What `assess_now` returns

`assessment` is empty (`null`) if no AI is configured, consent is missing, the sleep place has no camera entity, privacy mode is on, another assessment is running, or no AI gave a usable answer. Otherwise it contains:

| Key | Value |
|---|---|
| `presence` | `in_bed`, `not_visible` or `caregiver_present` |
| `position` | `supine`, `prone`, `side`, `sitting`, `standing`, `unknown` |
| `face_visible` | true, false or empty |
| `airway_risk` | `none`, `possible`, `likely` |
| `state` | `asleep`, `awake_calm`, `awake_restless`, `crying`, `unknown` |
| `view_ok` | false if the image is too dark, blocked or does not show a bed |
| `verdict` | `ok`, `attention`, `warning`, `critical` |
| `confidence` | 0 to 1 |
| `reason` | One sentence in the language of your Home Assistant |
| `hazards` | List of loose objects the AI named |
| `at` | Time of the assessment as a Unix timestamp |

### What `quick_check` returns

| Key | Value |
|---|---|
| `state` | The state as in the sensor, for example `asleep` |
| `state_text` | The state in words, in the language of your Home Assistant |
| `alert_level` | `none`, `info`, `warning`, `critical` |
| `alert` | The alert reason, or empty |
| `asleep_minutes` | Minutes since the current sleep began; empty unless the state is "Asleep" or "Restless" |
| `noise_level` | Latest sound level in dBFS, or empty |
| `breathing_movement` | true, false, or empty if no vital source is usable |
| `problems` | List of monitoring problems |
| `assessment`, `assessment_reason` | Verdict and sentence of the last AI assessment, or empty |
| `summary` | One or two sentences, for example "baby: asleep. Asleep for 42 min." The part about the sleep time only appears while the state is "Asleep" or "Restless". |

A voice command "How is the baby?" is not built in. You can call `checkbaby.quick_check` from a script and let your voice assistant speak `summary`.

### What `night_report` returns

| Key | Value |
|---|---|
| `since`, `until` | Start (the most recent 18:00) and end (now) as Unix timestamps |
| `slept_seconds` | Seconds asleep in that time |
| `cried_seconds` | Seconds in the state "Crying" |
| `wakeups` | Number of wake-ups |
| `coughs` | Number of coughing bouts |
| `sleep_phases` | Number of separate sleep phases |
| `longest_stretch_seconds` | Longest sleep without a break in seconds |
| `vital_sources` | How well the vital sources covered the sleep: under `sources`, per source (`radar`, `video`), `watched_seconds` (sleep during which the source was set up), `usable_percent` (share of it with a usable reading), `dropouts` and `longest_dropout_seconds`; plus `breathing_hints` (how often the rule "no breathing movement" held) and `breathing_hints_shadow` (of them only recorded). The sentence in `summary` names these numbers too. |
| `breath_rate_mean`, `heart_rate_mean` | Average radar breathing and heart rate while asleep this night, or `null` with fewer than 10 minutes of readings |
| `summary` | One sentence with these numbers |

A new sleep that starts less than 20 minutes after the last one ended counts as a continuation of the same sleep phase, unless CheckBaby could not see the child in between. The time awake is still not counted as sleep, and the longest sleep ends when the child wakes up.

### The morning report

At the hour set in "Morning report hour" (default 7:00, 0 = off) CheckBaby sends the night report on its own, to the phone on duty and into Home Assistant's notifications, if any sleep was recorded. It adds, compared with the child's own earlier nights (at most the 7 before, nights without recorded sleep left out):

- the coughing bouts, next to the average of the nights before;
- the average radar breathing and heart rate while asleep, next to the child's own average (from 3 earlier nights with readings on);
- a hint when this night was clearly above that average: the heart rate by more than 15 per minute, the breathing rate by more than a quarter. A warm room, a cold or a fever can cause that. It is information for the morning, never an alert, and CheckBaby is not a medical device.

The report covers the night so far. The night itself is recorded at noon, whatever the report hour, so an early report (for example 05:30 for a child who sleeps until 07:00) does not cut off the rest of the night in the record. A night that could not be recorded at noon (Home Assistant was down) is recorded when the next night begins at 18:00. If Home Assistant was down at the report time, a report more than 2 hours late is not sent. A report hour before the child wakes sends the report while the child is still asleep.

### Example: use a return value

```yaml
action: checkbaby.quick_check
data:
  with_ai: false
response_variable: check
```

After this step `{{ check.summary }}` holds the sentence.

## Diagnostics

**Download diagnostics** on the entry gives you the settings, the sleep places, the latest snapshot and the last 300 entries of the event log, which records every state change, alert, acknowledgement and AI answer with its cause. The child's name, the birth date, the audio stream address, the names of the sleep places and the AI's sentences are removed. The names of your notify services, the entity IDs, the Frigate camera, bed zone and engine ID are replaced by tokens such as `redacted_3` or `siren.redacted_4`; the same name gets the same token throughout the file. The dashboard path is removed.
