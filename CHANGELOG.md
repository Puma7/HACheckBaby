# Changelog

## 0.2.1

**In short:** this version repairs what a review of the whole project found. Alerts stay as they are after **Seen**, after a pause and after a restart; nothing goes on sounding or recording that should have stopped; and a camera or radar that cannot judge says so more often. After updating, restart Home Assistant and press **Test alert** once. HACS does not update blueprints: if you use `gentle_soothing.yaml`, `alert_light.yaml` or `quiet_house.yaml`, import them again. If you run the video engine, rebuild it too; its camera address has to begin with `rtsp://`, `rtsps://`, `http://` or `https://`. New in everyday use: the name and the birth date can be corrected (menu of the entry, **Reconfigure**). If you update from 0.0.6, read the sections for 0.2.0, 0.1.0 and 0.0.7 as well. Keep the breathing-movement alert off: these changes were tested only with simulated devices, the radar misses many stops when breathing is irregular (#151), and the video engine misses them at a low bitrate (#152).

### Fixed

- **Alerts do not start over for somebody who has answered them.** An airway risk or a newborn on the tummy that two pictures have confirmed stays critical at the next routine check, instead of dropping to a warning and sounding the full alarm again (#169). A thermometer that toggles by 0.1 °C at the limit, and a source that flaps while another minor problem exists, no longer send a message each time (#220). After **Seen** the local alarm waits its full minute again if the alert gets worse (#185).
- **After "Quiet for 5 min" a warning starts over** (#184): first the phone on duty, and everybody only if nobody reacts again. Until now everybody was woken at the same moment, or, if everybody had already been told before the pause, never again.
- **Unanswered crying does not end because a source is gone.** That happened when Frigate restarted within seconds (#170), when the crying went on for so long after an outage that it was taken for the sound of the room (#171), and when the source was lost in the last minute of quiet (#172). Crying from before monitoring was switched off no longer raises an alert after it is switched on again (#210).
- **A radar that waits for its confirmation** no longer turns the child's state into "Unknown" while the camera and the microphone work (#172). Lifting the child out of the bed no longer reports a Seeed MR60BHA2 with its original firmware as broken (#188).
- After a change of the sleep place, **Seen** from the other bed no longer covers a failure at the new one (#173).
- Messages that the MQTT broker kept from earlier no longer count as crying, coughing or a pet now (#191).
- **Time awake is not counted as sleep** when the child falls asleep again within 20 minutes (#221). It is still one sleep phase. "Longest" now means the longest sleep without a break.
- The audio relay also starts for screaming, and a prone infant no longer costs a second AI look every time (#210). A second look at a possibly covered face is no longer lost when the child wakes up at that moment (#225).
- **Seen also switches off a siren that has not reported "on" yet** (#174). A slow Zigbee or Wi-Fi siren could start after the alert was answered and then sound without end. A siren that a disabled or failed child left on is switched off when that child is deleted, and its last video is deleted too (#190).
- **Settings survive a reload.** A notification that was cut short by a reload could write the old state back 15 seconds later, for example with privacy mode off, or bring back the stored data of a deleted child (#175).
- **Audio relay** (#176, #189): a speaker that Home Assistant cannot reach is no longer taken for stopped or playing. It is stopped as soon as it is back, for up to ten minutes. No speaker starts any more while CheckBaby stops, a relay without a speaker or address is shown as "off", and after another speaker was chosen the old one is stopped first.
- **The short video of a warning** is deleted once no warning waits for an answer any more (#186). Until now a hint such as "dry air" could keep it all night.
- **Choosing the sleep place that is already active** changes nothing (#222). An automation that does so every evening made CheckBaby forget the sleep and what the sensors had seen.
- **While CheckBaby stands still**, the page for parents no longer shows monitoring and privacy mode as switches that are off (#194).
- Talking to the child works with speakers that first ask for the type of the recording, such as some DLNA speakers (#223). A recording that could not be played is not kept, and only the last few are (#213).
- **Sensor "State"** no longer reports a change every two seconds, because its attribute `since` moved by a microsecond (#224). This made the database of Home Assistant grow.
- An AI check that is overtaken by privacy mode or another sleep place says so, instead of repeating an old error, and a key of only spaces counts as no key (#212).
- The automatic "when in bed" rests at a sleep place without a bed sensor, a function test that ran out of time is shown at once, a setup that fails leaves nothing running, and a subscription that the MQTT broker refuses is tried again (#211).
- CheckBaby starts without Home Assistant's camera component and its image library (#214).
- **The birth date can be corrected** once the child is born (menu of the entry, Reconfigure), and so can the name (#198). A child renamed in Home Assistant has the new name everywhere (#215).
- **Talking to the child**: the recording is prepared with the tap itself, because browsers such as Safari may leave it silent otherwise, and a recording that does not start is said at once (#177). It ends after 15 seconds of sound, also in a tab in the background, instead of growing too long to be accepted (#196). The button is shown only to people who may use the speaker (#197).
- **A CheckBaby that never answers** is said on the page and on the card after 50 seconds, instead of "…" for ever (#195).
- **Rights**: a child without a "State" entity, for example one whose setup never worked, is no longer shown to people who may not see everything (#192).
- **Setup** (#193, #215): the camera of Frigate is found when its name has capital letters or hyphens, a further sleep place looks under your own Frigate topic, the options no longer announce a loud test that never comes, and a group called `notify.all` is not offered twice as "Everyone".
- **Page in the sidebar** (#216): the menu button is there when the sidebar is always hidden, the table of the nights is saved without a new window, which iPhones blocked, and an error is shown once.
- **"Pet in bed" stays until somebody answers**, also when Frigate or Home Assistant restarts or the connection is lost (#160). Until now the restart took an unanswered alert off the phones and switched the local alarm off, although the cat could still be there.
- **Privacy mode deletes the short video of a warning at once**, also while a test or smoke alert goes on, and also if privacy mode was on only for a moment during the recording (#158).
- **The page for parents hides the camera picture while it is offline** (#159). Until now it went on showing the camera it knew last, although another bed could be active or privacy mode could be on by then.
- **Low phone batteries** (#163): a phone whose app reports nothing for a moment is not told a second time, in babysitter mode the babysitters' phones are told as well, and after a change of the sleep place the page names the right sensors at once.
- If a sleep place is deleted while its sound plays on the speaker, the speaker is stopped and follows the place that is left (part of #161).
- **Local alarm** is no longer reported as "on" for a moment when none is configured any more (#162).
- Diagnostics name the level of the shown alert instead of a number (#164). A second radar without `update_guard` no longer lists one in its log (#165).
- The documentation says that critical alerts are repeated less often after ten minutes, and which right `notify` and `with_ai` need (#167).
- **An outage buzzer that is offline or deleted is reported** (#187). Home Assistant skips such a button without an error, so CheckBaby took the sign of life for delivered and even withdrew its own warning.
- **Blueprints, please import them again:**
  - `gentle_soothing.yaml` plays on speakers that report 15 % as 0.15000000596, such as ESPHome and Google Cast. It leaves the light off if the child is calm or cries by then, and after a reload of the automations it still stops the sound (#207).
  - `alert_light.yaml` recognises its own colours on lamps that cannot show them exactly, such as Philips Hue, and switches a light left on after a restart off there too (#208).
  - `quiet_house.yaml` keeps the end actions when automations are reloaded during the delay, and runs the start actions when CheckBaby comes back while the child already sleeps (#209).
- The benchmark for AI models asks decision models the same question as CheckBaby after missing breathing movement, and the Lab works with a newborn on every date (#219). It also no longer fails when a run crosses 18:00, where a new night begins.

### MR60BHA2 controller 0.1.0-alpha.5 · bench only

- **Old evidence no longer turns into "no movement".** Breathing seen before counts for one 12 s window without a clear answer. While the two phase channels disagreed or the samples came too slowly it did not expire, so a quiet moment hours later became `no_motion` (#183). In 1497 synthetic stops as many are found as before.
- **An empty bed is `bed_empty` also while two people stand beside it.** It was `unusable`, which Home Assistant reported as a failed radar (#206). With a child in bed several targets stay `unusable`.
- **Motion is unknown instead of "off"** while the radar is silent, contradicts itself or sees several targets with the child in bed (#203). Home Assistant took a dead radar for a calm child, although its other values were missing.
- With `use_2d_zone: false` movements are looked for in the distance window, not in the rectangle that is switched off (#204).
- A phase value that no radar sends, for example from a damaged packet that passes the checksum, is dropped. It could make the phase unusable until the next restart of the measurement (#182).
- `update_guard`: `safe_mode: boot_is_good_after` must exceed the deadline by `publish_interval` and 10 s. A closer value let safe_mode keep a bad image a moment before the return to the old one (#205). The supplied file has 15 minutes and is not affected.
- After a movement a raw breathing rate needs two reports from after the pause, the largest distance is judged the same way everywhere, and very long times in the update guard no longer overflow (#218).
- Rust DSP and CLI 0.1.4 include the same changes.

### Video engine 0.2.3

- **A stream that loses pictures** is no longer reported as "no movement" while the last 12 seconds are too patchy to judge (#178). Old pictures that a server sends at once after the connection are left out, also with the real clock (#179).
- **A region of less than 8 pixels** in height or width is `unusable` (`roi_too_small`). The noise of the picture could pass there for breathing or for movement (#180).
- **Weak breathing with a camera that sends a keyframe every ten seconds** is recognised. It was taken for the pulsing of the encoder, and now and then for "no movement" (#181).
- **When the picture stops but the sound goes on**, the engine connects again after 5 seconds. It could wait for ever (#200).
- **Passwords with special characters** no longer appear in the log in parts (#199).
- The engine is not left as "online" at the broker when it is stopped at the moment of connecting or while the broker hangs (#202). The first picture after a gap counts in Home Assistant, although its time is a little before that of the last message (#201).
- Settings: only addresses of cameras are accepted, in capital letters too, all names of the own machine are refused in the add-on, and a test pattern needs a real number (#217).
- **After a dark, frozen or missing picture**, strong breathing seen before it is forgotten (#157). A still scene could be reported as `gross_motion` for up to three seconds.
- No more warnings about an "empty slice" in the log for streams that consist only of keyframes (#166).

- **The radar firmware installs from a browser.** The [installer page](https://puma7.github.io/HACheckBaby/) puts CheckBaby's firmware on the MR60BHA2 kit over USB and asks for the Wi-Fi. The firmware contains no password, opens no port for uploads and shows new versions as an update in Home Assistant. It is built automatically and not yet tried on a real kit; the breathing-movement alert stays off.

## 0.2.0

**In short:** this version is about nights in which something goes wrong. Alerts reach you after a tap half asleep, after a restart and with an almost empty phone; nothing stays switched on that nobody needs; and CheckBaby says more often what it cannot know. After updating, restart Home Assistant and press **Test alert** once. New in everyday use: crying that goes on warns again 10 minutes after **Seen**. If you run the video engine as a container of your own, read "Before upgrading" in its section. If you update from 0.0.6, read the sections for 0.1.0 and 0.0.7 as well. Keep the breathing-movement alert off: nothing here has been tried on a child, and most of it was tested only with simulated devices.

### Alerts that arrive

- **Crying that goes on after "Seen" warns again**, after 10 minutes by default. Until now one tap half asleep silenced the alert for as long as the child cried. The same holds for missing breathing movement, a pet in the bed and smoke. New number **Remind again after "Seen"**; 0 brings back the old behaviour.
- **A warning raised while Home Assistant starts** reaches the phone as soon as the companion app has loaded. "Monitoring was interrupted" often reached nobody.
- **If the phone on duty no longer exists** in Home Assistant, for example after it was renamed in the app, a warning goes to all phones at once instead of after three minutes.
- A new alert is shown first, on the CheckBaby page and in **Alert reason**, although a more severe one is still active that somebody has seen.
- A critical alert that nobody answers is repeated every 30 seconds for ten minutes, then every minute, and after an hour every five minutes. At 30 seconds all night, the 500 messages a phone may get per day were gone after about four hours, and new alerts would have been lost with them. The local alarm goes on without a break.

### Batteries that run out

- **The phone on duty is told once to be charged** when it has 20 percent or less left while Monitoring is on. A phone that is empty takes no alert, and nothing said so until now. The page for parents names the phone, and also sensors of the sleep place and smoke detectors with an almost empty battery. It uses what the companion app and the sensors report to Home Assistant; there is nothing to set up.

### Nothing stays on, nothing stays dark

- **A siren that is taken out of the options while it sounds** is switched off. Until now it went on, and CheckBaby no longer knew about it.
- **A lamp that was on before the alert** stays on after "Seen".
- **If the active sleep place is deleted**, the only one that is left takes over. With several, CheckBaby asks you to choose (new repair notice) and an unanswered alert no longer blocks the choice. Until now the child was not monitored and the notice named the wrong reason.
- **The audio relay** follows the sleep place, is tried again every 30 seconds when the speaker did not start, is shown as "off" meanwhile, and stops when Home Assistant shuts down.
- A deleted child takes its alerts off the phones and out of Home Assistant's notifications.
- A video that was being recorded when privacy mode was switched on is deleted at once.
- **Actions such as `checkbaby.night_report` and `checkbaby.acknowledge`** ask whether the person may read or control the child's state in Home Assistant. This matters only if you have restricted users.
- Diagnostics also hide the names you chose for the states of a bed sensor. The setup no longer fails if another integration uses numbers as IDs. A key from OpenRouter that has reached its limit is no longer called wrong.

### Frigate restarts

- **Crying no longer stays switched on for half an hour** when Frigate is restarted while it hears crying. Frigate up to 0.17 leaves without a word, so the end of the crying was never reported, and meanwhile the breathing-movement hint was held back.
- **Crying that began while Home Assistant or the connection was down** is known at once with Frigate 0.17 or newer. CheckBaby now asks Frigate what it hears.
- "No sound from the camera" goes away after ten seconds of live sound, even if Frigate's all-clear was missed. Until now it could stay until CheckBaby was reloaded.
- The topics were compared with the source code of Frigate 0.16.4, 0.17.2 and 0.18.4, not yet with a running Frigate.

### Radar and breathing movement

- **A sensor that can judge breathing only now and then is shown.** One readable moment used to end the notice "breathing movement cannot be judged", although a stop could have gone unnoticed in all the minutes around it. The new notice compares half an hour of sleep and does not wake anybody, because restless sleep alone can cause it.
- **Two radars on one controller:** the one without `update_guard` could undo a firmware update that the other had already confirmed. A second guard in the same image is refused now. Nobody has to act with one radar.

### Fixed: the page for parents after a restart

- **The page comes back by itself** after a restart of Home Assistant or of CheckBaby. Until now it could stay without data until somebody loaded it again.
- After a lost connection the page shows nothing old as current: it waits for a new message first.
- If the **Seen** button is switched off in Home Assistant, the page says so and points to the phone. Until now a press looked successful and did nothing.
- **Talk to the child** records at the microphone's own rate, which Firefox needs, and no longer blames the microphone permission for other faults. Tested with a generated microphone in Chrome, not yet in Firefox.
- Small buttons and error messages are easier to read, and people who use a keyboard or a screen reader keep their place when the page updates.

### Video engine 0.2.2

- **Irregular breathing is `unusable`, not `no_motion`.** Newborns breathe irregularly, and the engine could take that for a stop. In 480 synthetic scenes false stops fell from 22 to 4. Price: some stops right after very irregular breathing are reported as `unusable` instead, about one in ten when the rhythm varies by 30 to 40 percent.
- **Strong breathing close to the camera** no longer has to be regular to be recognised. In 300 synthetic scenes the engine now finds 280 stops instead of 154. A slow turn counts as movement, not as breathing.
- **A still picture that pulses with the keyframes of the camera** is no longer taken for breathing. The README recommends camera settings that avoid it.
- **The add-on can read its options.** It starts as root, reads them, and then gives up root for good before it opens a connection. Its camera address is empty until you enter one, because `127.0.0.1` is the add-on itself. Not yet tested in a real Supervisor.
- Logs show only scheme, host and port of the camera address.
- **Before upgrading:** a container that runs with `cap_drop: ALL` now needs `user: "10001:10001"`. Unknown `CHECKBABY_` variables, text settings without quotes in YAML that look like a number, and thresholds that would switch the detection off are refused at the start: `min_amplitude` has to be 0.01 to 0.05, `periodic_confidence` 0.2 to 0.4, and `frozen_after_s` below `min_window_s`.
- All numbers come from synthetic scenes. Keep the breathing-movement alert off.

### Documentation

- New section [If the internet fails](docs/en/installation.md#if-the-internet-fails): a push message can get lost without CheckBaby noticing. It explains why a local alarm in your bedroom and an internet sensor belong together.
- The guides use the names that the app shows today, list the pages of the setup and all repair notices, and state the 15 seconds after which a radar rate counts as missing. A test now checks links, anchors and quoted labels.

## 0.1.0

**In short:** CheckBaby becomes easier for people who do not know Home Assistant. There is one page for parents in the sidebar, a setup that asks only about what you have, and a look back at the last nights. After updating, restart Home Assistant, open **CheckBaby** in the sidebar and press **Test alert** once. Automatic switching, the video with a warning, talking to the child and Gemini Decision 2 stay off until you set them up. If you update from 0.0.6, read the section for 0.0.7 as well. Keep the breathing-movement alert off: it has not been tested on babies.

### Easier every day

- **A page for parents.** "CheckBaby" in the sidebar shows the camera picture, one sentence ("Mia has been asleep for 40 minutes"), a big **Seen** button and, for every fault, what to do about it. The same view is a dashboard card. It says "All sensors are reporting" only if that is true, and says so when it loses the connection or the picture stands still. Notifications open this page; if you had entered a dashboard of your own in the options, that one stays (`/lovelace`, the old default, now leads to the page too).
- **The setup asks what you have** and then shows only the fields for it, instead of 24 at once. Frigate cameras (through the integration or MQTT) and radar devices (CheckBaby's or Seeed's firmware) are found by themselves, a radar's sensors are taken over in one step, and a **test alert goes to the phones before the setup ends**, with help for a phone that stayed silent. All fields remain available in four groups, also under **Change sleep place**. See [Installation](docs/en/installation.md#step-2-add-checkbaby).
- **Gemini Decision 2 with one key.** Enter a key from OpenRouter and CheckBaby asks this decision model whether nose and mouth are covered, how the child is lying and whether loose things are in the bed. It answers with probabilities instead of a text; a refused or incomplete answer never counts as "nothing found". AI tasks of Home Assistant step in if it gives no answer. The connection is tested with scripted answers only. How well it sees a covered face is not measured yet: `scripts/benchmark_ai.py --folder` compares models with pictures of a doll, sorted into folders.
- **The last nights at a glance.** The page in the sidebar shows two weeks of sleep, waking and crying, and an average night of this week next to the week before. It can be printed for the paediatrician, with a column for notes, or saved as a table. Nights without monitoring stay visible as gaps. Breathing and heart rates are left out, because the sensor has not been compared with a medical one.
- **Talk to the child.** Choose a speaker in the room and the CheckBaby page gets a button: speak, send, and the speaker plays it. If the speaker did not take it, the page says so.
- **A short video with a warning** (off by default). A silent second message brings 10 seconds of video about 15 seconds after the warning. Critical alerts come without one. The video is deleted when the alert has ended and is never recorded in privacy mode. Only those who may see the child in Home Assistant can open it. Tested with a generated video stream, not yet with a real camera.
- The notice at the end of the setup now says plainly that the breathing-movement alert has not been tested on babies, and that parents of children born early or with a health condition should rely on their clinic's monitor.
- **Monitoring can switch itself on**, by schedule or when the child is in bed. It switches off only what it switched on itself, never with an unanswered alert or an unknown state, and tells the phone on duty about every change. New select **Switch Monitoring on by itself** and two times for the schedule; off by default. See [Monitoring that switches itself on](docs/en/entities-and-actions.md#monitoring-that-switches-itself-on).

### Fixed: what a second review of merged changes found

- A warning that ended while a phone could not be reached is cleared there later, also after a restart. Until now it stayed on that phone.
- A speaker that neither stops nor starts again is still remembered as the audio relay, so the child's room does not stay audible.
- A siren that somebody switched off by hand is no longer switched off again when the child is deleted.
- A fault that was acknowledged, ended for a while and came back during a broker outage is reported once the broker is back.
- A scream that the detector reports as over no longer raises a crying warning only because the room is loud.
- "Left the bed" looks further back for a parent only when the reading really is late, not when a bed sensor reports at once.
- The function test starts listening again when the sleep place changes while it runs.
- Gemini Decision 2: a toddler who stands and looks away no longer raises the airway warning.
- `gentle_soothing.yaml` switches "Soothing sound playing" off at once if no speaker could start. Import the blueprint again.
- Diagnostics also hide entity names inside AI error messages.

## 0.0.7

**In short:** this release makes alerts harder to lose. A sensor that drops out no longer ends an alert, further faults after "Seen" are reported again, and every configured sensor is watched. After updating, press **Test alert** once and look at **Monitoring problems**: a sensor that has been missing unnoticed now shows up there. Leave the breathing-movement alert off. Read [Before upgrading](#before-upgrading) if you use the video engine or a radar.

### Home Assistant integration: what is lost is not over

- **A dropout no longer ends an alert.** Crying, room climate, smoke, an empty bed and the internet hint stay until their source reports something new. Crying that lost its source needs an answer, a visit or a quiet minute, and a room that simply stays loud raises the alert ([#116](https://github.com/Puma7/HACheckBaby/issues/116), [#119](https://github.com/Puma7/HACheckBaby/issues/119)).
- **A further failure after "Seen" notifies again**, first as a warning and after its own five minutes critically. Time and acknowledgements survive a restart ([#117](https://github.com/Puma7/HACheckBaby/issues/117), [#126](https://github.com/Puma7/HACheckBaby/issues/126)).
- **Every configured entity is watched.** New minor problems: `presence_sensor`, `motion_sensor`, `temperature_sensor`, `humidity_sensor` and `internet_sensor`. If one of your sensors has been missing, a hint appears after this update and the function test does not pass ([#119](https://github.com/Puma7/HACheckBaby/issues/119)).
- **New serious problem `breathing_unjudged`.** With the breathing-movement alert on, it reports vital sources that are healthy but could not have noticed a stop for ten minutes of sleep ([#120](https://github.com/Puma7/HACheckBaby/issues/120)).
- Silence is not read into missing data: neither a lost movement sensor nor the soothing sound lets the child fall asleep on the dashboard ([#119](https://github.com/Puma7/HACheckBaby/issues/119), [#125](https://github.com/Puma7/HACheckBaby/issues/125)). Only a child that leaves the bed while Monitoring is on has "left the bed" ([#122](https://github.com/Puma7/HACheckBaby/issues/122)).
- The audio relay ends with the incident, a reload and a shutdown, also after a crash ([#123](https://github.com/Puma7/HACheckBaby/issues/123)). Every phone that received a notification gets it cleared ([#127](https://github.com/Puma7/HACheckBaby/issues/127)). Critical pushes offer "Seen" and "Live" only, because Snooze never applied to them ([#128](https://github.com/Puma7/HACheckBaby/issues/128)).

### Video engine 0.2.1

- Strong, regular breathing close to the camera is no longer discarded as `gross_motion`. The new option `max_breathing_motion` limits how strong it may be ([#120](https://github.com/Puma7/HACheckBaby/issues/120)).
- Slow regular movement below the breathing band, from 6 per minute up, is now `unusable` instead of `no_motion`, which could raise a critical alert while the child breathed ([#121](https://github.com/Puma7/HACheckBaby/issues/121)).
- Both were measured on the synthetic scene only. Keep the breathing-movement alert off.

### MR60BHA2 controller 0.1.0-alpha.4 · bench only

- **A stop is no longer lost while it happens.** Breathing that fades out of the window used to erase the evidence that it had been there, so `vital_status` stayed `unusable` instead of `no_motion`. In a synthetic sweep that was the case after every stop with sensor noise from 0.01 rad or a residual heartbeat. The evidence now survives up to one 12 s window without a clear answer, and only movement inside the breathing band speaks against `no_motion` ([#115](https://github.com/Puma7/HACheckBaby/issues/115)). Shallow breathing from 0.03 rad stays `unusable`. The limits come from synthetic signals and still need the bench.
- A child in a far corner of the default zone is no longer a position conflict: a range that matches a point inside the zone confirms it, and `bed_distance_max_cm` now defaults to 130. The build warns when the radial window does not reach the corners. Existing YAML files keep their value ([#118](https://github.com/Puma7/HACheckBaby/issues/118)).
- One damaged position packet of a stream that then falls silent no longer blocks the radar until a restart ([#124](https://github.com/Puma7/HACheckBaby/issues/124)).
- Rust DSP and CLI 0.1.3 include the same changes. The processor grew by 32 bytes on top of earlier changes: rebuild FFI consumers and query the storage requirement.

### MR60BHA2 controller 0.1.0-alpha.3 · bench only

- **Fail-safe wireless updates.** A new controller image starts on probation. The radar hub keeps it only after 60 s uptime, 20 valid radar frames and 30 s of uninterrupted Home Assistant connection. Otherwise, or after any reset before that, the bootloader returns to the previous image within 10 minutes. The new **Firmware Update Status** entity shows `Checking new firmware`, `Update confirmed` or `Last update rolled back`. A restart during the check counts as a failure.
- **Install 0.1.0-alpha.3 or later once over USB.** OTA never replaces the bootloader, and an older one may be unable to roll back (`Updated without rollback protection`). Back up the whole flash with `esptool` first and run the rollback drill once. See [Update safely](docs/development/ota-and-runtime.md#update-safely).
- `safe_mode` now waits 15 minutes, does not count an orderly restart as success and enters after 5 failed boots. The component refuses an `update_guard` that safe_mode, a restart or missing rollback support could overrule. The build check fails when the image uses more than 90 % of an OTA slot or when the template enables an eFuse option that could end USB recovery.
- The OTA guide names the ESPHome 2027.3.0 removal of the plaintext fallback and documents the single-install migration to encrypted OTA ([#91](https://github.com/Puma7/HACheckBaby/issues/91)).
- The radar module's own firmware is not covered by the rollback. The guide now explains why to leave it unchanged.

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
