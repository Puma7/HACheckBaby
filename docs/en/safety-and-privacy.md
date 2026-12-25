# Safety and privacy

[Deutsche Fassung](../de/safety-and-privacy.md) · [Back to the index](README.md)

## Intended use

CheckBaby is an attention and convenience system for parents. It tells you when your child cries, when something in the bed looks wrong to an AI model, when the room is too warm or cold, and when its own monitoring has failed.

**CheckBaby is not a medical device.** It makes no diagnosis and it guarantees no detection.

- **It cannot prevent sudden infant death.** No monitoring device has been shown to do that. The American Academy of Pediatrics advises in its [2022 recommendations](https://www.aap.org/en/news-room/news-releases/aap/2022/american-academy-of-pediatrics-updates-safe-sleep-recommendations-back-is-best) against using home monitors as a strategy to reduce that risk: there is no evidence that commercial devices reduce these deaths, and they may give caregivers a false sense of security. CheckBaby does not replace the measures that are proven to help, nor looking in on your child.
- **It can fail without warning.** It depends on a camera, Wi-Fi, Frigate, an MQTT broker, Home Assistant, your phone and usually the internet. The watchdog reports many failures, but not a failure of Home Assistant itself unless you build an outage buzzer (dead-man buzzer), and not a phone that is switched off.
- **It can be wrong in both directions.** Crying can go undetected, and alerts can be false. The AI assessment can describe a picture convincingly and incorrectly.
- **The breathing-movement hint is unvalidated on infants** and is switched off by default. See [Vital sources](vital-sources.md).
- **It has hardly run on real hardware yet.** The integration is covered by automated tests and by a lab with a real Home Assistant and simulated devices. A first installation on a real Home Assistant has taken place; it is not yet confirmed that a push arrives on a real phone, and the checks with a real camera, Frigate, AI provider and sensor are still to be done.

What follows for you:

- Keep an independent audio monitor. A quiet trial cannot establish reliable detection.
- Never let a quiet phone stand in for looking in on your child.
- Repeat the test alert regularly.
- It is not a travel solution. Away from home, a simple device remains the sensible choice.

The project uses the words "breathing-movement hint" on purpose. Software that is advertised as monitoring physiological processes or preventing illness can fall under the EU Medical Device Regulation. A legal review of the intended use is planned before version 1.0 and has not happened yet.

## Safe-sleep basics

These measures are the ones with evidence behind them. No device replaces them.

- Put your baby to sleep **on the back**.
- Use a **firm, flat** surface.
- Let the baby sleep in **its own bed in your room**.
- **No loose blankets, pillows or soft toys** in the bed.
- **Do not overheat** the baby or the room.
- Keep the surroundings **smoke-free**.

This list is a short summary and not medical advice. Your midwife or paediatrician is the right person for questions about your child.

CheckBaby can support some of these points, if you use the optional parts: the AI assessment can point out a prone position, a covered face and loose objects in the bed, and the room temperature is checked against the range you set. These are hints from a system that can err. An empty hint list does not mean the bed is safe.

Cables and devices near the cot are a danger of their own; see [Hardware](hardware.md#mounting-and-cable-safety).

## Privacy

### Where the data is

Everything is processed in your home, with one exception that you have to switch on yourself: the AI assessment with a cloud provider.

| Data | Where it is |
|---|---|
| Camera picture and sound | In the camera, in Frigate and in Home Assistant. Recording and retention are Frigate's settings; CheckBaby records only the short video of a warning, if you switch that on. |
| Video of a warning (off by default) | In a cache folder of Home Assistant until the last alert has ended, at most one per child. Only those who may see the child in Home Assistant can open it. It is not part of backups. |
| What you say to the child | In memory for one minute. |
| The child's name and birth date | In the configuration of Home Assistant. |
| Settings, active alerts, sleep log, learned noise floor | In a file in Home Assistant's storage folder. Deleted when you remove the entry. |
| Event log (the last 300 decisions with their cause) | In memory only; lost at a restart. Included in the diagnostics download. |
| Images for the AI assessment | Not stored by CheckBaby. Sent to the AI you chose. |
| Alerts and results in Home Assistant's notifications (the bell in the sidebar) | In Home Assistant, visible to everyone who is signed in there. Text only, no picture; the result of an AI check contains the AI's sentence. An alert's entry is removed when the alert ends or is answered; results and the delivery report of a test alert stay until you dismiss them or a newer one replaces them. |

The sensors' history is kept by Home Assistant's recorder like that of any other entity.

### No telemetry

CheckBaby sends nothing to the project or to third parties, and it contacts a server on the internet itself only if you enter an OpenRouter key. The only data that can leave your home through CheckBaby are the notifications to your phones and, if you enable it, the images for a cloud AI.

### Keep the camera off the internet

- Give the camera **no internet access**: a firewall rule or a separate network segment.
- Open **no ports** to the camera or to Frigate.
- Keep the RTSP credentials **only in Frigate**.
- Reach the picture from outside **only through your secured Home Assistant access**.

### Pictures in notifications

If the sleep place has a camera entity, each alert notification carries a current picture by default. The phone loads it from your Home Assistant; away from home this needs your external address. The picture can appear on the lock screen. To leave pictures out of push notifications while keeping the camera entity for live view and AI assessment, turn off **Show camera snapshot in push notifications** under **Configure → Who is told**.

**A short video** can follow each warning if you tick **Add a short video to warnings** on the same page. About 15 seconds after the warning a silent second message replaces it and brings 10 seconds of video. It needs a camera that can stream in Home Assistant. Critical alerts come without one: they are there to make somebody go. The video is deleted once no warning waits for an answer any more. In privacy mode nothing is recorded.

Push notifications normally travel through Apple's or Google's servers.

### Cloud AI needs your consent

With a cloud provider, an image of your child and its bed leaves your home with every assessment. CheckBaby does not send any image until you have entered an OpenRouter key or chosen an AI task and ticked "Images of the child may be sent to this AI", in the setup or in the options. Depending on the plan, a provider may use images for training; read its terms. With an OpenRouter key the pictures go to OpenRouter in the USA and to Google; there is no processing within the EU. A local model keeps the images at home. Details are in [AI assessment](ai-assessment.md#privacy-and-consent).

### A camera in your own bedroom

In the first months the child usually sleeps in the parents' bedroom, and so the camera hangs there too.

- Use **privacy mode** for moments in front of the camera. While it is on, CheckBaby's detection and notifications pause and no image is sent to an AI, not even on request. Be aware of its limit: it does not switch off the camera or Frigate's recording.
- Set Frigate to record **nothing or only for a short time** for this camera.

### Recording or listening to other people's speech

A camera with a microphone picks up everyone in the room, not only the child. In Germany, recording another person's non-publicly spoken words without authorisation, and listening in to them with a listening device, can be a criminal offence (§ 201 StGB). This also concerns the [audio relay](how-it-works.md#audio-relay), which plays the room's sound live on a speaker even when nothing is recorded. Babysitters, grandparents and visitors must know that camera and microphone are running. Tell them before they are in the room.

Babysitter mode changes who is notified and how fast. It does not show such a notice by itself; telling people is up to you.

This is a pointer, not legal advice. Other countries have their own rules.

### The diagnostics download

The diagnostics download removes the child's name, the birth date, the audio stream address, the names of the sleep places and the AI's sentences. Notify service names, entity IDs, the Frigate camera, bed zone and engine ID are replaced by stable tokens, and the dashboard path is removed. Free text you typed elsewhere, such as state lists for the presence sensor, stays in. Read it before you attach it to a public bug report.
