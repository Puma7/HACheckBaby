# Installation

[Deutsche Fassung](../de/installation.md) · [Back to the index](README.md)

CheckBaby is not a medical device. Always keep an independent audio baby monitor as a fallback.

The setup described here is exercised in a lab: a real Home Assistant with simulated camera, phones and sensors, set up through the same interface that the dialogs use. A first installation on a real Home Assistant has taken place; what it showed led to changes in this version (phones are chosen with tick boxes, and results are visible in Home Assistant's notifications). It is not yet confirmed that a push arrives on a real phone, and nothing is known yet about a real Frigate, a real AI provider or a radar sensor. So treat the first evening as a test.

## The whole path

1. Install CheckBaby through HACS and restart Home Assistant.
2. Add the integration and answer a few short questions. The setup sends a test alert to your phones on the way.
3. Switch on **Monitoring** and press **Test alert** once.

That is all it takes. Everything else on this page explains these three steps. The AI assessment, a radar sensor, more sleep places and a dashboard can all be added later.

## Before you start

| You need | Why |
|---|---|
| Home Assistant 2026.2 or newer, with HACS | Older versions are not tested and HACS refuses the installation. |
| An MQTT broker and the MQTT integration in Home Assistant | Frigate publishes crying, sound level and motion over MQTT, and CheckBaby reads them there. |
| Frigate with audio detection for the camera at the bed | It recognises crying and reports the sound level. One setting matters: `crying` has to be added to Frigate's `listen` list. See [Frigate](frigate.md). |
| The Home Assistant companion app on each parent's phone, signed in to your Home Assistant | Alerts are sent as notifications of the companion app. A phone shows up in CheckBaby only after the app on it has signed in. |

Have two names ready, because the setup asks for them:

- the **name of the camera in Frigate**, for example `nursery`,
- the **camera entity in Home Assistant**, for example `camera.nursery`.

No Frigate? CheckBaby also runs with a binary sensor that turns on while the child cries. See [Frigate](frigate.md#without-frigate-entities-or-radar-only).

## Step 1: install through HACS

1. Open HACS in Home Assistant.
2. Open the menu at the top right and choose **Custom repositories**.
3. Enter `https://github.com/Puma7/HACheckBaby`, choose the type **Integration** and add it.
4. Search for **CheckBaby** in HACS, open it and choose **Download**.
5. Restart Home Assistant.

## Step 2: add CheckBaby

Go to **Settings → Devices & services → Add integration** and choose **CheckBaby**. A few short pages follow, and only those that fit what you have. Nothing is created until you confirm the last one.

### Page 1: the child

| Field | What to enter |
|---|---|
| Name of the child | Used for the device, the entity names and the notification texts. Each child is one entry; a second entry with the same name is refused. |
| Birth date or expected due date | Sets the age profile (newborn until about three months, infant until one year, toddler after that). You can set CheckBaby up before the birth with the due date and correct it afterwards: Settings > Devices & services > CheckBaby, menu of the entry, **Reconfigure**. The name can be changed there too. |

The age profile decides which alerts apply: how a prone position reported by the AI assessment is treated, and whether a child that leaves the bed on its own raises a warning (toddlers only). It does not change any threshold.

### Page 2: what do you have?

Tick what watches over the child: a camera in Frigate, another camera with a crying sensor, a radar, sensors in the room. What CheckBaby finds in Home Assistant is ticked already: the cameras of Frigate (through its integration or MQTT) and radar devices such as the Seeed MR60BHA2.

At least a camera or a radar is needed. A radar alone hears no crying: keep a separate audio monitor then.

### Page 3: the sleep place

Only the fields for your equipment appear, filled in as far as possible:

| You ticked | What is asked |
|---|---|
| Camera in Frigate | Which camera. The camera entity for the picture is taken over from the Frigate integration; it is asked for only if it is not known. |
| Another camera | The camera entity and a sensor that is on while the child cries. |
| Radar | Which radar. Its sensors are taken over by themselves. If none was found, you can pick the sensors by hand. CheckBaby's own firmware goes onto the MR60BHA2 kit [from the browser](https://puma7.github.io/HACheckBaby/). |
| Sensors in the room | On a page of its own: temperature, humidity, a door contact and a bed sensor. All optional. |

### All fields

**Show every field** on page 2, and later **Change sleep place** on the entry, open one page with everything in four groups:

| Optional field | What it does |
|---|---|
| Frigate zone of the bed | A cat or dog that Frigate sees in this zone raises a warning. |
| Door contact | While the door is open, someone is assumed to be with the child and the child-related alerts pause. |
| Speaker for talking to the child | A media player in the child's room. The CheckBaby page then has a button to [talk to the child](#talking-to-the-child). |
| A person seen by the camera counts as a caregiver | Turn on only if Frigate does not detect the child itself as a person. |
| Presence sensor for the bed | A binary sensor that is on while the child is in bed, or a sensor with named states such as the [state classification of Frigate](frigate.md#finding-the-bed-with-state-classification-frigate-017-and-later). |
| States for "in bed", States for "bed empty" | Only for such a sensor: which states mean what, separated by commas. Any other state counts as unknown. |
| States for "someone is with the child" | Optional, only for such a sensor: states that mean an adult is at the bed. They count like an open door. |
| Room temperature, Room humidity | Shown on the device; both are also checked against the ranges you set. The sensor may report degrees Celsius or Fahrenheit; Fahrenheit is converted before the comparison. |
| Breathing rate sensor (radar), Heart rate sensor (radar), Vital engine ID | For the breathing-movement hint, see [Vital sources](vital-sources.md). |
| Distance sensor (radar), Bed from, Bed up to | Finds the bed by the distance a radar such as the MR60BHA2 reports, see [Finding the bed by distance](vital-sources.md#finding-the-bed-by-distance). |
| Audio stream address | Played on a speaker by the audio relay, for example an audio stream from go2rtc. |
| Crying sensor, Motion sensor, Sound level sensor | The alternative to Frigate. They are ignored while a Frigate camera name is set. |

### Page 4: who is told

| Field | What to enter |
|---|---|
| Phones | Every phone with the Home Assistant companion app is listed by its device name, with a tick box. Tick the parents' phones; nothing has to be typed. Other notify services, for example a notify group, are listed as `notify.<name>`. |
| Local alarm (siren, light, switch) | Optional but recommended: a device that Home Assistant switches itself. It is switched on when an alert stays unanswered for a minute, or at once while your internet sensor reports an outage. Put it where you sleep, never in the child's room. The device has to be reachable in Home Assistant: a lamp that is off at the wall switch stays dark. |

You must tick at least one phone or choose a local alarm. Without either, no alert could reach anyone.

**A phone is missing from the list?** Open the Home Assistant app on that phone and sign in to your Home Assistant. The list is read when the page opens, so open the page again afterwards.

**The phone is the main alarm.** A critical alert is sent so that it sounds through Do Not Disturb. A push normally travels through the servers of Apple or Google and therefore needs the internet. The local alarm is the path that works with no internet at all. More on both, and on receiving notifications over the home network, is under [Where an alert arrives](how-it-works.md#where-an-alert-arrives).

#### If the internet fails

Without the internet a notification usually does not reach your phone, and CheckBaby often does not notice this by itself. We therefore strongly recommend two things:

1. **A local alarm.** Choose a siren, a light or a switch in your bedroom that Home Assistant can control without the internet. You can choose it on this page or later under **Configure → Who is told**.
2. **An internet sensor.** This is a binary sensor in Home Assistant that is on while the internet works. Many routers provide one, and so does the integration **Ping** of Home Assistant if you give it an address on the internet, for example `1.1.1.1`. Choose it after the setup under **Configure → Other devices and settings → Internet connectivity sensor**. The local alarm then switches on at once during an outage instead of after a minute.

### Page 5: did the test alert arrive?

CheckBaby sends a test to every ticked phone as soon as you continue. It is **as loud as a real alarm**, also on a muted phone. Look at each phone and choose what fits: go on, send again, choose other phones, or get help for a phone that stayed silent. The page also names phones that Home Assistant could not reach at all.

### Page 6: AI assessment (optional)

This page appears only with a camera.

**To skip it, leave the page empty and continue.** Everything else works without it, and you can come back to it later.

An AI model can look at a camera picture and say whether the child lies on its back, whether the face is free and whether loose things are in the bed. If you want that:

1. Choose one of two ways. **A key from OpenRouter:** create an account at [openrouter.ai](https://openrouter.ai), load a few euros, copy a key from [openrouter.ai/keys](https://openrouter.ai/keys) and paste it here. **Or an "AI task" of Home Assistant** that you have already set up, for example a local model through **Ollama** that keeps the pictures at home. An empty list means that there is none yet.
2. Tick **Images of the child may be sent to this AI**. With a cloud model, pictures of your child leave your home; read [AI assessment](ai-assessment.md#privacy-and-consent) first.

Nobody has measured yet how reliable the answers are. [Try it with a doll](ai-assessment.md#comparing-ai-models) before you give them any weight.

Nothing else is needed. From then on the assessment runs by itself while Monitoring is on.

### Last page: the intended-use notice

The last page says what CheckBaby is and what it is not. Tick "I have read and understood this" to finish.

## Step 3: switch on and test

Home Assistant confirms the setup with a short note: "Done. Two things before the first night: switch on "Monitoring" on the device page when the child sleeps, and press "Test alert" once to check that the alert arrives on every phone, also when it is muted." These are the two things:

1. **Open the device** of the child (Settings → Devices & services → CheckBaby). **Monitoring is off at first.**
2. **Silence your phone** and switch on Do Not Disturb. This is the case that matters at night.
3. **Press "Test alert"** on the device page (it is listed under Diagnostic). The test works even while Monitoring is off.
4. **Check what arrives.** Every ticked phone should receive a notification with the title "ALARM · (name)" and the text "Test alert. Tap “Seen” to end it." It should sound although the phone is silent. If you set a camera entity, it carries a picture.
5. **Look at the bell in Home Assistant** (the notifications in the sidebar). There are two entries: the test alert itself and a delivery report. The report says where the alert went: which notify services accepted the message, which could not be reached, and which local alarm devices are set or unreachable. If nothing arrived on a phone, start here.
6. **Wait a minute** if you chose a local alarm. The notification repeats every 30 seconds, and after 60 seconds without a reaction the local alarm switches on.
7. **Tap “Seen” on the test notification.** This acknowledges only this test. Other incidents stay open and can keep a shared siren sounding. The delivery report stays until you dismiss it. The test expires after ten minutes without acknowledgement.
8. **Switch on "Monitoring"** when the child sleeps.

If no notification arrives, see [Troubleshooting](troubleshooting.md#no-notification-arrives-on-the-phone). If the critical alert arrives but does not sound, see [Troubleshooting](troubleshooting.md#a-critical-alert-does-not-sound).

Two minutes after the setup, look at the binary sensor **Monitoring problem** on the device page. It must be off. If it is on, the sensor **Monitoring problems** names the reasons, and [Troubleshooting](troubleshooting.md) explains each one.

## Step 4: test with real crying

1. Make sure **Monitoring** is on.
2. Play a recording of a crying baby next to the camera at a realistic volume.
3. With the default settings the state changes to "Crying" after about 8 seconds of detected crying and a warning arrives after 15 seconds. Frigate's own detection delay comes on top.

Repeat the test from time to time, and after every update of Home Assistant, Frigate or the companion app, best as a **function test** (button "Start function test" under Diagnostic). It checks the whole chain in five minutes:

1. It sends a critical test alert. Answer it on the phone with **"Seen"**.
2. Play a recording of a crying baby next to the camera (phone, speaker) until it is detected.
3. The result then appears in Home Assistant's notifications and on the phone on duty, with ✓ or ✗ per step: sound arrives (a new level after the start), crying is detected (it must start after the test began), test alert answered with "Seen" on the phone (the acknowledge button in Home Assistant does not count), no monitoring problem.

The test ends as soon as the first three steps worked, otherwise after five minutes. If the last passed test is longer ago than set in **Function test reminder** (default 30 days, 0 switches it off), a note appears under Settings → Repairs.

## Later, when you need it

### Change a setting

Go to **Settings → Devices & services → CheckBaby** and choose **Configure**. A menu with three short pages opens. Saving one page keeps the settings of the other two.

| Page | What is on it |
|---|---|
| Who is told | Phones, local alarm, picture and short video in notifications, babysitters' phones, sign of life for an outage buzzer |
| AI assessment | OpenRouter key, other AI model (an "AI task" of Home Assistant), the consent to send images, AI calls per hour at most (default 30) |
| Other devices and settings | Smoke and CO detectors, internet connectivity sensor, speaker for the audio relay, Frigate MQTT topic prefix (default `frigate`), dashboard that a notification opens (default: the CheckBaby page) |

The page "Who is told" has two fields that the setup does not ask for:

- **Babysitters' phones:** tick boxes like "Phones", for example for grandparents or a babysitter. These phones receive alerts only while the mode is "Babysitter", in addition to the phones ticked under "Phones". If a phone is ticked only here and neither a phone under "Phones" nor a local alarm is chosen, the page is refused with a message of its own, because that phone would be told in babysitter mode only.
- **Sign of life for an outage buzzer (optional):** leave this empty unless you have built an outage buzzer (also called a dead-man buzzer). That is a small device of your own that beeps when Home Assistant falls silent, for example after a crash or when the power or the Wi-Fi fails. CheckBaby presses the button chosen here every 30 seconds as a sign of life while Monitoring is on and working. A build example for an ESP32 is in [`esphome-deadman-buzzer.yaml`](../examples/esphome-deadman-buzzer.yaml).

A phone or notify service that was ticked earlier and no longer exists in Home Assistant stays in the list with a "?" behind its name, so that you can untick it.

The thresholds and switches (for example how long crying lasts before a warning) are not in this menu. They are entities on the device page, see [Entities and actions](entities-and-actions.md).

### Add the AI assessment afterwards

Add the model's integration as described under [Setting it up with an AI task](ai-assessment.md#setting-it-up-with-an-ai-task), then open **Configure → AI assessment**, choose the model and tick the consent. Then press "AI check now" on the device page: the result appears in Home Assistant's notifications. If you use a key from OpenRouter instead, no integration is needed, see [Setting it up with a key](ai-assessment.md#setting-it-up-with-a-key).

### More sleep places

Use **Add sleep place** on the CheckBaby entry, and **Change sleep place** to edit one. Exactly one sleep place is monitored at a time; you choose it with the select **Active sleep place** on the device page.

Changing a setting or a sleep place reloads the entry. Your settings, active alerts and the sleep log survive that.

### The CheckBaby page

After the setup there is a page **CheckBaby** in the sidebar. It shows the picture of the camera, one sentence such as "Mia has been asleep for 40 minutes" and a big button **Seen** while an alert is unanswered. A tap on a notification opens it.

**The last nights** on this page shows two weeks: how long the child slept, how often it woke and how long it cried. Tap a night to read its numbers. **Print for the doctor** opens a table of the last four weeks with a column for your notes, **Table (CSV)** saves everything recorded (up to 60 nights) for a spreadsheet. A night counts from 18:00 to noon and only while monitoring was on; the rest shows as a gap. Breathing and heart rates are left out on purpose: the sensor has not been compared with a medical one. The times are estimates.

![The CheckBaby page: calm, crying, and a fault with what to do](../assets/screenshots/parents-view.en.png)

- **"All sensors are reporting"** appears only if every device you set up has reported since the start and none is faulty. Otherwise the page names what is missing and what you can do about it.
- **If the page itself is cut off**, it says "No connection to Home Assistant" instead of showing the last state. A picture older than 15 seconds is dimmed and shows its age.
- The picture is renewed about once a second. **Live with sound** opens the live view of your camera.
- What is still missing after the setup is listed there too: a phone, the function test, or Monitoring that switches itself on.
- **Settings** at the bottom holds what a family changes now and then. Administrators get to every setting and value from there.

The same view is available as a card for your own dashboards: **Edit dashboard → Add card → CheckBaby**. In the card you can choose one child, leave out the picture or show the settings.

![Talking to the child, the last nights, and the table for the doctor](../assets/screenshots/nights-and-talk.en.png)

### Talking to the child

If you chose a speaker in the room, the CheckBaby page has the button **Talk to the child**. Tap it, say something, tap **Send**. After 15 seconds it is sent by itself. **Cancel** throws the recording away.

- It is a message, not a phone call: the child hears it a moment later. You hear the room through **Live with sound**.
- The microphone works in the Home Assistant app or at an address that begins with `https`. The browser asks for permission once.
- Set the volume at the speaker first and try it without the child. If the speaker supports announcements, a lullaby goes on afterwards; otherwise it stops.
- "Sent to the speaker in the room" means that the speaker accepted it, not that the child heard it.
- The recording stays in the memory of Home Assistant for one minute and is never written to disk.

### Dashboard and automations

- An example dashboard is in [`docs/examples/dashboard.yaml`](../examples/dashboard.yaml). The file explains at its top how to use it.
- Seven blueprints are in [`blueprints/automation/checkbaby/`](../../blueprints/automation/checkbaby/). Copy them to `config/blueprints/automation/checkbaby/` on your Home Assistant, or use **Settings → Automations & scenes → Blueprints → Import blueprint** with the address of the file on GitHub. HACS does not install blueprints.
- With `gentle_soothing.yaml`, white noise can hide crying from the camera's microphone. Keep the speaker away from the camera and the volume low, and run the function test once while the white noise plays. Only crying that CheckBaby recognizes stops the soothing. Use a speaker and a light meant for the nursery (at the end the speaker is stopped and the light switched off, without restoring earlier settings) and a sound that lasts at least as long as "Stop after". A speaker must report a volume at or below your setting within two seconds for playback to start. A percentage does not guarantee a particular sound pressure level. Choose the child's switch "Soothing sound playing" in the blueprint: otherwise CheckBaby takes the white noise for the child, counts a wake-up, may send the note "awake but calm" and raises its noise floor for a while. With the switch, the sound also stops as usual after a reload of the automations; after a restart of Home Assistant, stop it by hand.
- Update the integration alongside `alert_light.yaml`. The light follows the highest unanswered severity in the Unanswered alert sensor’s `level` attribute. If the attribute is missing during an open alert, the light uses the critical colour as a precaution. It also turns off when the alert ended during a reload of CheckBaby, and after a restart of Home Assistant or a reload of automations it turns off a light that is still on in one of the two alert colours or very close to it.
- With `quiet_house.yaml`, the end actions also run when "Quiet time" is off after a restart or a reload, also of the automations, so a doorbell muted before does not stay muted. The start actions run when it comes back on. Use actions that are safe to repeat.
- For [`outage_buzzer.yaml`](../../blueprints/automation/checkbaby/outage_buzzer.yaml), pair one child’s Monitoring switch with Armed and Manual Hold from the [ESPHome example](../examples/esphome-deadman-buzzer.yaml). Assign Heartbeat exclusively to this child. The blueprint checks on startup, reconnection and every 30 seconds. Pressing BOOT on the buzzer blocks automatic arming until you explicitly turn off Manual Hold. Check Home Assistant notifications and test a disconnect and power cycle on the actual device. The buzzer needs independent power during a power cut.

### Updates

HACS offers an update when a new release of CheckBaby is published on GitHub. Version numbers follow the release tags (0.0.1, 0.0.2, …). Repeat the test alert after each update.
