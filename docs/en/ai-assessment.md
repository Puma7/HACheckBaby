# AI assessment

[Deutsche Fassung](../de/ai-assessment.md) · [Back to the index](README.md)

The AI assessment is optional. It looks at a still image of the bed and answers a fixed list of questions: is the child there, how is it lying, is the face free, are there loose objects in the bed. Everything else, including every crying alert and the watchdog, works without it and without the internet.

**What is verified and what is not.** The call path is verified in the project's lab with a scripted model: CheckBaby calls Home Assistant's real `ai_task` action, and the camera picture reaches the model as a JPEG file. The connection to OpenRouter's Decisions API is written from its documentation and tested with scripted answers. No real provider (Google Gemini, OpenRouter, Ollama) has been tried yet. Whether each of them accepts the picture attachment, and how well a model judges an infrared night image, is still open. Check the result with a doll before you give it any weight.

## What the AI is not used for

**The AI does not check breathing.** A language-and-image model sees single still images, takes seconds to answer and can be convincingly wrong. Breathing is a tiny periodic movement that needs a continuous signal. The [breathing-movement hint](vital-sources.md) therefore comes from a radar sensor or the vital engine, never from the AI. When "no breathing movement" is detected, CheckBaby does ask the AI for a look as additional information, but whatever the AI answers cannot clear or lower that alert.

The AI's own impression of whether the child is asleep or crying is stored with the answer and not used. The child's state comes from Frigate and your sensors.

## Two ways to connect an AI

**A key from OpenRouter (the short way).** Create an account at [openrouter.ai](https://openrouter.ai), load a few euros, copy a key from [openrouter.ai/keys](https://openrouter.ai/keys) and enter it in CheckBaby. CheckBaby then asks [Gemini Decision 2](https://openrouter.ai/google/gemini-decision-2). This is a decision model: it does not write a text, it answers fixed questions with a probability each. CheckBaby derives the verdict from those numbers itself and puts its sentence together from the findings. The pictures go to OpenRouter in the USA and on to Google; there is no processing within the EU. CheckBaby asks OpenRouter to use only providers that do not collect the data.

**An AI task of Home Assistant.** For any other model, and the only way to keep the pictures at home (a local model through Ollama). You can use both: the decision model is asked first, the AI tasks step in if it gives no answer.

## What an AI task is and where it comes from

An "AI task" is Home Assistant's connection to an AI model. CheckBaby hands the camera picture to an AI task, and Home Assistant passes it on to the model.

An AI task appears in CheckBaby's list once you have added an AI integration to Home Assistant under **Settings → Devices & services**, for example Google Gemini, OpenRouter or Ollama (for a local model). It is usually named after the provider. **If the list in CheckBaby is empty, no such integration is set up yet.**

## Setting it up with a key

1. Open **Settings → Devices & services → CheckBaby → Configure → AI assessment** (in the first setup the same page comes up by itself).
2. Paste the key into **OpenRouter key (for Gemini Decision 2)** and tick **Images of the child may be sent to this AI**. CheckBaby checks the key when you save; no picture is sent for that.
3. Press **AI check now** on the device page and read [the result](#the-result-of-ai-check-now).

The key is stored in Home Assistant like every other password there and is removed from the diagnostics download. At OpenRouter you can give a key a spending limit.

## Setting it up with an AI task

1. **Add the AI integration to Home Assistant.** Go to **Settings → Devices & services → Add integration**, choose **Google Gemini** or **OpenRouter** and enter the API key there. A local model through **Ollama** is added the same way. This is the one step that happens outside CheckBaby.
2. **Open the options of CheckBaby:** **Settings → Devices & services → CheckBaby → Configure → AI assessment**. While you set CheckBaby up for the first time, the same page appears as "AI assessment (optional)".
3. **Choose the model** in the field "Other AI model (an "AI task" of Home Assistant)".
4. **Confirm that pictures may be sent:** tick "Images of the child may be sent to this AI". Without the tick the page cannot be saved while a model is chosen.
5. **Press "AI check now"** on the device page and read the result in Home Assistant's notifications (the bell in the sidebar). See [The result of "AI check now"](#the-result-of-ai-check-now).

That is all. The assessment now runs by itself whenever Monitoring is on. You do not need the developer tools, an automation or any YAML.

Good to know:

- The sleep place needs a **Camera entity**. The picture is taken from it.
- If you choose several AI tasks, they are asked in that order and the first usable answer is used.
- **AI calls per hour at most** (1 to 120, default 30) is on the same options page.
- The switch **AI assessment** on the device is on by default. It is a pause button: switch it off to stop the automatic assessments for a while without removing the AI task.

## What is sent and what is asked

Each assessment is one call of `ai_task.generate_data` with:

- **one still image** from the camera entity of the active sleep place,
- instructions in English that tell the model to report only what is visible and to answer "unknown" instead of guessing,
- the age profile and the state the monitor currently reads,
- a fixed answer structure.

The model has to fill in these fields:

| Field | Possible answers |
|---|---|
| `presence` | `in_bed`, `not_visible`, `caregiver_present` |
| `position` | `supine`, `prone`, `side`, `sitting`, `standing`, `unknown` |
| `face_visible` | yes / no: nose and mouth are visible and uncovered |
| `airway_risk` | `none`, `possible`, `likely`; "likely" only if nose and mouth are clearly covered or pressed into bedding |
| `state` | `asleep`, `awake_calm`, `awake_restless`, `crying`, `unknown` |
| `hazards` | loose objects in the bed (blanket, pillow, toy, cord); optional |
| `view_ok` | no if the image is too dark, blocked or does not show a bed |
| `assessment` | overall verdict: `ok`, `attention`, `warning`, `critical` |
| `confidence` | 0 to 1 |
| `reason` | one short sentence in the language of your Home Assistant |

The answer is treated as untrusted. If a required field is missing, the whole answer is rejected. A value that is not in the list is replaced by the cautious choice: an unreadable airway value becomes "possible", never "none".

Each request returns one assessment. CheckBaby may request another look after 15 seconds. The provider interface cannot guarantee that the camera supplies a different frame.

**The decision model is asked the same things** as separate questions, plus one for each kind of loose object. What it answers is read like this:

- 50 % and more counts as seen. A covered airway or lying on the stomach is already a **hint** from 30 %, also if another answer is more likely.
- The confidence shown is the probability of the danger found. If none was found, it is the certainty that there is none, and never higher than how clearly the bed was seen.
- If a single question is refused, missing or answered with an impossible number, the whole answer is discarded. It never counts as "nothing found".

## When it runs

Automatic assessments need all of this: a key or an AI task, the consent (from the setup or the options), a camera entity, Monitoring on, privacy mode off, the switch "AI assessment" not switched off, and the child not "Attended".

| Trigger | When |
|---|---|
| State change | The state becomes "Crying" or "Awake". |
| No breathing movement | The breathing-movement rule starts to hold, also in shadow mode. |
| Routine | Every 10 minutes (number "AI routine check interval", 2 to 60 minutes), counted from the last automatic assessment. |
| Second look | Eligible 15 seconds after an airway or prone warning or a first camera obstruction hint, subject to the priority limits. A second look cannot schedule a third. |
| Manual | The button "AI check now", the action `checkbaby.assess_now`, or `checkbaby.quick_check` with `with_ai`. |

Only one assessment runs at a time.

Manual requests bypass the budget and AI assessment switch. They require consent, a key or an AI task, a camera at the active sleep place, privacy mode off and no other assessment running. When Monitoring is off, a result can be displayed but cannot raise an alert.

**Privacy mode blocks manual AI requests too.** A quick check uses only the result of its own request. A failed, skipped or blocked check omits any previous AI verdict from its current summary.

### The result of "AI check now"

“AI check now” reports results in Home Assistant and to the phone on duty. New results replace older ones. A result from a context that has changed is discarded.

- **If a check ran,** you read the AI's verdict, how sure it is and its reason in one sentence, for example "Looks fine (90 % sure). The child lies on its back and the face is free." The verdicts are "Looks fine", "Worth a look", "Please check" and "Possible danger".
- **If no check ran,** you read why: no AI is set up, sending pictures is not confirmed, privacy mode is on, the active sleep place has no camera entity, or a check is already running.
- **If the AI gave no usable answer,** you read that together with the error of the AI that was tried last: a timeout, the provider's error message, or "unusable answer".

The action `checkbaby.assess_now` behaves as before: it returns the data and shows nothing.

## Budget, timeout and fallback

- **Regular budget.** The configured limit applies to automatic routine and state-change checks over a rolling hour. Manual and priority calls count towards its usage.
- **Priority limits.** “No breathing movement” and second looks share a ceiling of four priority calls per rolling hour. Two calls for the same reason must be at least 120 seconds apart. These limits apply even with ordinary budget left. A denied check is logged as `ai_skipped` and discarded. A confirmation may never arrive. Deterministic alerts continue independently.
- **Fallback order:** the decision model first, if a key is entered. Then the AI tasks are asked in the order you chose. The first usable answer wins. This is how you put a cloud model first and a local model second, or the other way round.
- Each AI has 20 seconds. On timeout, error or unusable data, CheckBaby checks consent, privacy and the active sleep place again before contacting the next one.
- When no provider returns a usable answer, AI assessment available turns off. An outage gives no evidence that a problem has ended.

One assessment counts as one call towards the budget, however many AI tasks had to be tried.

## What the AI may do: the guard rails

The AI can only create, change and clear five alerts of its own: **Airway risk**, **Prone position**, **Standing in bed**, **Loose objects in bed** and **Camera view blocked**. It has no way to touch an alert from another source. An AI answer of "all fine" during crying, a monitoring failure or "no breathing movement" changes nothing about those alerts.

When a deterministic **"No breathing movement"** alert triggers an automatic priority AI check, CheckBaby sends the AI's one-sentence result straight to all parents as an additional context message — without clearing, lowering or delaying the critical alert.

“Confident” requires a usable view and confidence of at least 0.5. Missing, nonnumeric, nonfinite or out-of-range confidence values invalidate the answer. The valid range is 0 through 1 inclusive. A critical AI alert requires two consecutive assessments of the same sleep place that both meet these quality criteria and identify the same risk. The second must arrive strictly later and within 180 seconds of the first.

Before calling a provider, CheckBaby requests one additional still from the camera for local comparison. It keeps only a digest in memory between checks. If either comparison image is unavailable or both are byte-identical, a first warning can still be raised, but the result cannot confirm a critical risk or lower an existing warning. The AI service retrieves its own attachment separately. A changing timestamp overlay or compression noise can change the bytes of a frozen scene. This check can reject duplicates but cannot certify the age or independence of the provider's images.

| What the AI reports | Result |
|---|---|
| Child in bed, airway risk "likely" (or face hidden with `warning`/`critical` verdict), confident | **Warning** (drives local alarm after 60 s). **Critical** once confirmed by the second look. |
| Child in bed, airway risk "possible", face hidden or not confident | Hint |
| Child in bed, position "prone", newborn profile | **Warning** if confident, otherwise a hint. **Critical** once confirmed. |
| Child in bed, position "prone", infant profile | **Warning** if confident, otherwise a hint. Never critical: older infants may roll over on their own. |
| Position "prone", toddler profile | Nothing |
| Child in bed, position "standing", toddler profile | **Warning** if confident, otherwise a hint |
| Loose objects named | **Warning** in the newborn profile (when confident), otherwise a hint, with the objects in the alert details |
| Obstructed view or unreadable `view_ok` | Hint. Two such assessments more than zero and at most 180 seconds apart raise a camera **warning**. |

So on its own, with a single image, the AI reaches a warning at most. Critical needs two assessments in a row that see the same defined danger.

An obstructed, missing or uncertain view cannot clear or lower an existing AI warning or critical alert. A later usable and confident assessment can do so if it reports that the risk has disappeared or diminished. Turning Monitoring off, enabling privacy mode or attending the child resets AI alerts.

Once raised, an AI alert behaves like any other alert of its level: a critical one goes to all phones, repeats every 30 seconds (less often after ten minutes) and switches on the local alarm after a minute, until someone taps "Seen" (see [How it works](how-it-works.md#the-three-alert-levels)). The next routine assessment may be up to the routine interval away, so acknowledge it yourself after you have checked.

## Comparing AI models

**With a doll, without any configuration files.** Nobody has measured yet how well a model sees a covered face through *your* camera, at night and in infrared. You can find out in half an hour:

1. Put a doll (never a child) into the bed, as big as a baby if possible. Take about five pictures for each of these folders with the camera you use, some by day and some in the dark: `back`, `side`, `stomach`, `stomach_face_down`, `blanket_on_face`, `toy_on_face`, `blanket_over_head`, `loose_blanket`, `loose_toy`, `empty` and `too_dark`. Leave out folders you have nothing for.
2. Run in the folder of this repository (Python 3.13 or later, nothing else to install):

```bash
OPENROUTER_API_KEY=sk-or-... python scripts/benchmark_ai.py \
    --folder doll-pictures --decision-model google/gemini-decision-2 --markdown-out result.md
```

3. **Missed alerts** is the number that matters. Every missed one is listed with its picture. The pictures stay out of the result; do not publish them if your home can be seen on them.

To compare with an AI task, copy the same folder into Home Assistant's `/media/` and add `--ha-url`, `--token-file` and `--entity ai_task.…`.

**With a manifest,** for any other labels:

Use [`scripts/benchmark_ai.py`](../../scripts/benchmark_ai.py) only with test images of **a doll or an empty crib** in Home Assistant’s media folder. The summary scores first looks only. `expected_alerts` refers to actionable first-look findings. A model with no labelled fields has `N/A` field accuracy.

To opt in to a pair, add `"recheck_media_content_id": "media-source://media_source/local/bench/second.jpg"` to a case. In live mode this may make one extra billable request after 15 seconds if the policy requests another look and the priority budget permits it. The observations table reports the two results separately. The archive stores media IDs and timestamps. Offline scoring cannot confirm an observation without a matching second response. Different media IDs cannot establish that the pixels differ.

## Privacy and consent

- **Cloud or local is your choice.** With an OpenRouter key or a cloud AI task, an image of your child and its bed leaves your home with every assessment. With a local model, for example through Ollama on your own machine, it stays in your network.
- **Consent is required.** Neither a key nor an AI task can be saved without the tick, and without the tick no image is sent.
- **Check your provider's terms.** Depending on the plan, a provider may use submitted images to train its models. For Gemini, check whether you are on a paid plan and what it says about this.
- **CheckBaby does not store images.** It keeps the latest answer in memory (fields and the one-sentence reason) and shows it in the sensors "AI assessment" and "Position". The sentence appears in notifications. The planned debug archive for images is not implemented.
- **Home Assistant may keep the sentence in its history**, because it is an attribute of the sensor "AI assessment".
- **Context changes.** Changing the sleep place, privacy setting or consent, or unloading the integration, invalidates pending checks. An image already delivered to a provider cannot be recalled.
- **Privacy and notifications.** Scheduled morning reports and interruption notices are suppressed. Smoke and CO alerts remain active. Outgoing notifications, including explicitly requested tests, omit camera references.

See also [Safety and privacy](safety-and-privacy.md).
