# CheckBaby Lab

[Deutsche Fassung](README.de.md)

A real Home Assistant instance where CheckBaby can be tried and tested without a camera, phone, or radar hardware. Built for two goals: finding bugs before real hardware arrives, and watching CheckBaby's real-time behavior instead of only reading code.

## What Is Real and What Is Simulated

| Real | Simulated |
|---|---|
| Home Assistant (latest release), with no mocks | Frigate: `frigate_sim.py` publishes the MQTT messages Frigate documents |
| The unmodified integration from this checkout | Phones: notify services that record every push message |
| Mosquitto as the MQTT broker + the MQTT integration | Sensors: radar, room climate, door, bed presence, smoke, internet |
| Setup through the same HTTP API the frontend uses | Camera: a simple drawing instead of real footage |
| Home Assistant's `ai_task` including camera image resolution | AI model: replies from a scripted test scenario |
| The real Vital Engine (`engine/`) as its own process | Engine video input: the built-in synthetic test pattern |
| Real time: one minute actually takes one minute | |

**What the lab therefore does not prove:** that a real Frigate instance publishes these exact topics and payloads, that a push reaches a real phone and breaks through Do Not Disturb, that a real AI provider judges real nursery imagery well, or that a radar or the vital engine produces useful breathing-movement hints on a real infant. See the [Phase 0 real-hardware checklist](../docs/development/phase-0-checklist.md) for those checks.

## Prerequisites

- Python 3.14 (required by current Home Assistant)
- Mosquitto: on Debian/Ubuntu `sudo apt-get install mosquitto`
- One-time virtual environment setup:

```bash
uv venv --python 3.14 .venv-lab
uv pip install --python .venv-lab/bin/python -r lab/requirements.txt
```

On first start, Home Assistant downloads any packages needed by the integrations it loads (`mqtt`, `conversation`, etc.).

## Headless Acceptance Run

```bash
.venv-lab/bin/python lab/check_lab.py
```

Takes about nine minutes because alert timings run in real time (for example, the local alarm waits one real minute). At the end it prints how many checks passed and writes the report to `lab/reports/latest.json`. Every run starts from a fresh, temporary Home Assistant instance.

| Scenario | What is verified |
|---|---|
| Setup | Every dialog through the frontend HTTP API: child, sleep place, targets as readable checkboxes, disclaimer, options, second sleep place sub-entry |
| Baseline | Audio arrives over MQTT, state settles to `asleep`, calm child triggers no alerts |
| Message flood | 40 MQTT messages/second do not stall or lag processing |
| Crying chain | Warning to the parent on duty, snapshot accessible, audio relay, local alarm after 1 minute, critical escalation to everyone, repeats, "Seen" acknowledge, clears after quiet |
| Frigate outage | Frigate offline, camera without audio — alert raised and recovered. A Frigate that restarts without saying so does not leave crying switched on, and crying that goes on across a lost connection is known again |
| Broker restart | MQTT problem reported; recovers automatically after Mosquitto restarts |
| AI assessment | Real `ai_task` call with camera image, warning, confirming second look, critical, clear, error handling, privacy mode |
| Breathing movement | Fresh samples arrive every second even at constant rates. With the bed still marked occupied, zero after gross movement does not alert. Only after renewed breathing movement can sustained zero readings trigger a critical alert. A missing reading reports a sensor problem. |
| Vital Engine | A real process publishes marked test signals on a separate topic. The private broker checks the live message format, rejects replay and keeps simulation out of monitoring after a source stops. |
| Smoke & internet | Smoke alerts even with monitoring off; local alarm fires immediately without internet |
| Reports & diagnostics | Quick check, AI check, and test alert post to Home Assistant notifications; delivery report; unreachable local alarm; night report, dead-man heartbeat, diagnostics without child's name |
| Restart | State persisted on disk, settings & sleep log survive restart, no false failure warnings during startup |

Use `--long` to also wait two minutes across a simulated outage and verify the "monitoring was interrupted" alert.
Use `--only crying_chain ai_assessment` to run only selected scenarios after setup and baseline. (`reports_and_diagnostics` depends on earlier scenarios such as sleep time and heartbeat and will fail if run alone.)

## Interactive Lab (Hands-On UI)

```bash
.venv-lab/bin/python lab/run_lab.py
```

Opens Home Assistant at `http://127.0.0.1:8123`. On first start, create a local user in the onboarding dialog. The child **"Baby"** is already set up and the **"CheckBaby"** dashboard appears in the sidebar. In your terminal, an interactive console lets you trigger events live:

```text
lab> monitor on        turn on the "Monitoring" switch
lab> cry on            Frigate hears crying
lab> tap seen          a parent taps "Seen" on the push notification
lab> breath 0          radar reports no breathing movement
lab> door open         someone enters the nursery
lab> ai risky          AI reports an airway risk on the next check
lab> offline           Frigate goes offline
lab> pushes            show notifications received by the simulated phones
lab> status            show what CheckBaby currently sees
```

Turn monitoring on first (`monitor on` or the **Monitoring** switch in the UI); otherwise CheckBaby only forwards smoke and test alerts. State lives in `lab/runtime` and persists across restarts — delete that folder to start clean.

`frigate_sim.py` can also run standalone against any MQTT broker, for example to feed a real Home Assistant without Frigate.

## Layout

- `labkit.py`: Mosquitto broker management, real Home Assistant boot, frontend HTTP client
- `frigate_sim.py`: standalone Frigate MQTT stand-in
- `custom_components/checkbaby_lab/`: simulated devices (phones, sensors, drawn camera, scripted AI) — lab-only, never ships
- `check_lab.py`: headless real-time acceptance suite
- `run_lab.py`: interactive Home Assistant + terminal console

## Real Bugs the Lab Already Caught

Issues that only showed up inside a real Home Assistant and have since been fixed:

- After every restart, the child state showed "Attended" for 20 seconds because an initial "door closed" state looked like a door that had just closed.
- A radar without a reading caused a monitoring problem that escalated to critical even when the breathing-movement alert was switched off.
- Escalating from warning to critical reset the one-minute timer before the local alarm turned on.
- With short warning delays, the notification text said "crying" while the child state still showed "asleep".
- Right after a restart, phones and devices from other integrations counted as missing while they were still loading, triggering a false monitoring problem.

The interactive lab also reproduced a bug from the first real installation: typing a phone name in the old search box failed to save it, which is why phones are now selected via checkboxes.
