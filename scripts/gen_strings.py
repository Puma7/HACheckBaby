"""Writes strings.json, translations/en.json and translations/de.json from one paired source.

Run from the repository root:  python scripts/gen_strings.py custom_components/checkbaby
Edit the EN and DE tables below, never the JSON files: both languages then always carry the same keys.
"""
import json, pathlib, sys

KINDS = ["crying", "no_breathing", "airway_risk", "prone_position", "standing", "hazard", "camera_view", "left_bed", "bed_empty_unseen",
         "pet_in_bed", "climate", "humidity", "smoke", "monitoring_failure", "internet_down", "interruption", "test"]

def build(t):
    """t maps a key to text in one language."""
    place_data = {k: t[f"place.{k}"] for k in ["name", "frigate_camera", "camera_entity", "bed_zone", "door_entity",
        "person_is_caregiver", "presence_entity", "in_bed_states", "empty_states", "caregiver_states", "temperature_entity", "humidity_entity", "breath_rate_entity",
        "vital_status_entity", "vital_heartbeat_entity", "heart_rate_entity", "distance_entity", "bed_distance_min_cm", "bed_distance_max_cm", "engine_id",
        "audio_stream_url", "cry_entity", "motion_entity", "level_entity"]}
    place_desc = {k: t[f"place_desc.{k}"] for k in ["frigate_camera", "camera_entity", "bed_zone", "door_entity",
        "person_is_caregiver", "presence_entity", "in_bed_states", "empty_states", "caregiver_states", "breath_rate_entity", "vital_status_entity", "vital_heartbeat_entity", "distance_entity", "bed_distance_min_cm",
        "bed_distance_max_cm", "engine_id", "audio_stream_url", "cry_entity"]}
    notify_data = {k: t[f"opt.{k}"] for k in ["notify_services", "local_alarm_entities"]}
    notify_desc = {k: t[f"opt_desc.{k}"] for k in ["notify_services", "local_alarm_entities"]}
    opt_keys = ["notify_services", "local_alarm_entities", "babysitter_service", "push_image", "critical_tts_services",
        "heartbeat_buttons", "smoke_entities", "internet_entity", "vox_media_player", "ai_task_entities", "ai_consent",
        "ai_calls_per_hour", "frigate_topic_prefix", "dashboard_path"]
    sections = {
        "notify": ["notify_services", "local_alarm_entities", "babysitter_service", "push_image", "critical_tts_services",
                   "heartbeat_buttons"],
        "ai": ["ai_task_entities", "ai_consent", "ai_calls_per_hour"],
        "devices": ["smoke_entities", "internet_entity", "vox_media_player", "frigate_topic_prefix", "dashboard_path"],
    }
    assert sorted(sum(sections.values(), [])) == sorted(opt_keys)
    def page(keys, title, desc):
        return {"title": t[title], "description": t[desc], "data": {k: t[f"opt.{k}"] for k in keys},
                "data_description": {k: t[f"opt_desc.{k}"] for k in keys if f"opt_desc.{k}" in t}}
    place_errors = {"duplicate_place": t["err.duplicate_place"], "bad_engine_id": t["err.bad_engine_id"],
        "name_required": t["err.name_required"], "no_sound_source": t["err.no_sound_source"],
        "bad_distance_window": t["err.bad_distance_window"], "states_required": t["err.states_required"],
        "states_overlap": t["err.states_overlap"], "caregiver_needs_sensor": t["err.caregiver_needs_sensor"]}
    target_errors = {"no_alert_target": t["err.no_alert_target"], "only_babysitter": t["err.only_babysitter"],
        "ai_consent_required": t["err.ai_consent_required"]}
    def names(domain, keys):
        return {k: {"name": t[f"{domain}.{k}"]} for k in keys}
    def with_states(domain, key, states):
        return {"name": t[f"{domain}.{key}"], "state": {s: t[f"{domain}.{key}.{s}"] for s in states}}
    sensor = names("sensor", ["noise_level", "noise_floor", "last_motion", "asleep_since", "tired_window", "last_sleep_duration",
        "sleep_today", "crying_today", "wakeups_tonight", "coughs_tonight", "breathing_rate", "heart_rate", "monitoring_problems",
        "ai_calls_last_hour", "last_function_test"])
    sensor["state"] = with_states("sensor", "state", ["empty", "asleep", "restless", "awake", "crying", "attended", "unknown"])
    sensor["alert_level"] = with_states("sensor", "alert_level", ["none", "info", "warning", "critical"])
    sensor["alert_reason"] = {"name": t["sensor.alert_reason"], "state": {"none": t["kind.none"], **{k: t[f"kind.{k}"] for k in KINDS}}}
    sensor["sleeping_bag"] = with_states("sensor", "sleeping_bag", ["tog_3_5", "tog_2_5_plus_layer", "tog_2_5", "tog_1_0", "tog_0_5", "tog_0_2"])
    sensor["ai_assessment"] = with_states("sensor", "ai_assessment", ["ok", "attention", "warning", "critical"])
    sensor["position"] = with_states("sensor", "position", ["supine", "prone", "side", "sitting", "standing", "unknown"])
    sensor["age_profile"] = with_states("sensor", "age_profile", ["newborn", "infant", "toddler"])
    select = {
        "mode": with_states("select", "mode", ["night", "nap", "babysitter"]),
        "sensitivity": with_states("select", "sensitivity", ["low", "medium", "high"]),
        "vital_fusion": with_states("select", "vital_fusion", ["any", "all"]),
        "on_duty": with_states("select", "on_duty", ["all"]),
        "active_place": {"name": t["select.active_place"]},
    }
    services = {}
    for name, fields in {"acknowledge": [], "snooze": ["minutes"], "test_alert": ["level"], "start_sleep": [],
                         "end_sleep": [], "assess_now": [], "quick_check": ["with_ai", "notify"], "night_report": ["notify"]}.items():
        f = {"config_entry_id": {"name": t["svc.entry"], "description": t["svc.entry.desc"]}}
        for field in fields:
            f[field] = {"name": t[f"svc.{name}.{field}"], "description": t[f"svc.{name}.{field}.desc"]}
        services[name] = {"name": t[f"svc.{name}"], "description": t[f"svc.{name}.desc"], "fields": f}
    return {
        "config": {
            "step": {
                "user": {"title": t["user.title"], "description": t["user.desc"],
                         "data": {"child_name": t["user.child_name"], "birth_date": t["user.birth_date"]},
                         "data_description": {"child_name": t["user.child_name.desc"], "birth_date": t["user.birth_date.desc"]}},
                "place": {"title": t["place.title"], "description": t["place.desc"], "data": place_data, "data_description": place_desc},
                "notify": {"title": t["notify.title"], "description": t["notify.desc"], "data": notify_data, "data_description": notify_desc},
                "ai": page(["ai_task_entities", "ai_consent"], "ai.title", "ai.desc"),
                "disclaimer": {"title": t["disc.title"], "description": t["disc.desc"], "data": {"acknowledged": t["disc.ack"]}},
            },
            "error": {**place_errors, **target_errors, "must_acknowledge": t["err.must_acknowledge"]},
            "abort": {"already_configured": t["abort.already_configured"]},
            "create_entry": {"default": t["created"]},
        },
        "options": {
            "step": {
                "init": {"title": t["opt.title"], "description": t["opt.desc"],
                         "menu_options": {k: t[f"opt.menu.{k}"] for k in sections}},
                "notify": page(sections["notify"], "opt.menu.notify", "notify.desc"),
                "ai": page(sections["ai"], "ai.title", "ai.desc"),
                "devices": page(sections["devices"], "opt.menu.devices", "opt.devices.desc"),
            },
            "error": target_errors,
        },
        "config_subentries": {
            "sleep_place": {
                "entry_type": t["sub.entry_type"],
                "initiate_flow": {"user": t["sub.add"], "reconfigure": t["sub.reconfigure"]},
                "step": {
                    "user": {"title": t["sub.add"], "description": t["place.desc"], "data": place_data, "data_description": place_desc},
                    "reconfigure": {"title": t["sub.reconfigure"], "description": t["place.desc"], "data": place_data, "data_description": place_desc},
                },
                "error": place_errors,
                "abort": {"reconfigure_successful": t["sub.reconfigured"]},
            }
        },
        "entity": {
            "sensor": sensor,
            "binary_sensor": names("binary_sensor", ["crying", "motion", "in_bed", "attended", "breathing_movement",
                "alert_active", "monitoring_problem", "ai_available", "quiet_time", "audio_relay"]),
            "switch": names("switch", ["monitoring", "privacy_mode", "ai_assessment_enabled", "breathing_alert", "radar_low_rate", "audio_relay_enabled", "awake_note", "tired_note"]),
            "number": names("number", ["cry_warning_s", "cry_critical_s", "noise_margin_db", "no_breathing_s", "ai_interval_min", "temp_min", "temp_max", "humidity_min", "humidity_max", "escalate_s", "morning_report_hour", "function_test_days"]),
            "select": select,
            "button": names("button", ["acknowledge", "snooze", "quick_check", "assess_now", "night_report", "test_alert", "function_test"]),
            "event": {"alert": {"name": t["event.alert"], "state_attributes": {"event_type": {"state": {k: t[f"kind.{k}"] for k in KINDS}}}}},
        },
        "selector": {"test_level": {"options": {"warning": t["sensor.alert_level.warning"], "critical": t["sensor.alert_level.critical"]}}},
        "services": services,
        "issues": {k: {"title": t[f"issue.{k}"], "description": t[f"issue.{k}.desc"]} for k in ["no_alert_target", "no_sleep_place", "mqtt_missing", "function_test_due"]},
        "exceptions": {"entry_required": {"message": t["exc.entry_required"]}},
    }

EN = {
 "user.title": "Set up CheckBaby", "user.desc": "One entry per child. You can set this up before the birth: enter the expected due date and correct it later.",
 "user.child_name": "Name of the child", "user.birth_date": "Birth date or expected due date",
 "user.child_name.desc": "Used for the device, its entities and the notifications.", "user.birth_date.desc": "Sets the age profile, which decides which alerts apply (prone position, leaving the bed).",
 "place.title": "Sleep place", "place.desc": "Where the child sleeps, with its camera and sensors. At least one monitoring source is required: a Frigate camera with audio detection, a crying sensor, or a vital sensor (radar or vital engine). Everything else is optional. More sleep places can be added later.",
 "place.name": "Name of the sleep place", "place.frigate_camera": "Frigate camera name", "place.camera_entity": "Camera entity", "place.bed_zone": "Frigate zone of the bed",
 "place.door_entity": "Door contact", "place.person_is_caregiver": "A person seen by the camera counts as a caregiver", "place.presence_entity": "Presence sensor for the bed",
 "place.temperature_entity": "Room temperature", "place.humidity_entity": "Room humidity", "place.breath_rate_entity": "Breathing rate sensor (radar)",
 "place.vital_status_entity": "Vital status sensor (radar)", "place.vital_heartbeat_entity": "Vital heartbeat sensor (radar)", "place.heart_rate_entity": "Heart rate sensor (radar)", "place.engine_id": "Vital engine ID", "place.audio_stream_url": "Audio stream address",
 "place.cry_entity": "Crying sensor", "place.motion_entity": "Motion sensor", "place.level_entity": "Sound level sensor",
 "place.caregiver_states": "States for \"someone is with the child\"", "place_desc.caregiver_states": "Optional. The states that mean an adult is at the bed, for example: adult. Child-related alerts then pause as with an open door. Such a state also makes the bed unknown, not empty.",
 "number.escalate_s": "Escalate to everyone after",
 "place.in_bed_states": "States for \"in bed\"", "place.empty_states": "States for \"bed empty\"",
 "place_desc.in_bed_states": "Only for a presence sensor that is not simply on/off, for example the state classification of Frigate 0.17 (a sensor of the Frigate integration). The states that mean \"the child is in bed\", separated by commas, for example: baby_in_bed",
 "place_desc.empty_states": "The states that mean \"the bed is empty\", for example: empty. Any other state (an adult at the bed, a state the model is unsure of) makes the bed unknown, never empty.",
 "place.distance_entity": "Distance sensor (radar)", "place.bed_distance_min_cm": "Bed from (distance)", "place.bed_distance_max_cm": "Bed up to (distance)",
 "place_desc.distance_entity": "The distance from the radar to the person it sees, on the MR60BHA2 \"Distance to detection object\". Someone counts as in bed while it stays between the two values below: 10 seconds to count as in bed, 60 seconds to count as empty. Without a fresh reading the bed counts as unknown, never as empty.",
 "place_desc.bed_distance_min_cm": "Measure it: lie in the bed (or put a doll there) and read the distance the radar shows. Leave some room on both sides.",
 "place_desc.bed_distance_max_cm": "A parent next to the bed should be further away than this.",
 "place_desc.frigate_camera": "The camera's name in the Frigate configuration. Crying, sound level and motion are read from Frigate over MQTT.",
 "place_desc.camera_entity": "Used for the picture in notifications and for the AI assessment.",
 "place_desc.bed_zone": "If set, a cat or dog detected in this zone raises a warning.",
 "place_desc.door_entity": "While the door is open someone is with the child and child-related alerts pause.",
 "place_desc.person_is_caregiver": "Leave off if Frigate detects the child itself as a person.",
 "place_desc.presence_entity": "On while the child is in bed, for example a zone of a presence radar, or a sensor with named states such as the state classification of Frigate 0.17 (then fill in the two lists below). Not the \"Person Information\" of the MR60BHA2: it covers the whole room. Use its distance below instead.",
 "place_desc.breath_rate_entity": "Breaths per minute, for example from a 60 GHz radar sensor. Used for the breathing-movement hint.",
 "place_desc.vital_status_entity": "Optional text sensor reporting periodic, gross_motion, no_motion, bed_empty or unusable (for example from CheckBaby's custom MR60BHA2 ESPHome firmware). Preferred over raw breathing rate when set.",
 "place_desc.vital_heartbeat_entity": "Optional changing counter from the radar firmware (for example sensor.checkbaby_radar_crib_heartbeat). Proves the vital status sensor is alive while its text stays unchanged (Home Assistant drops repeated identical ESPHome text states).",
 "place_desc.engine_id": "Only with the CheckBaby vital engine: the ID configured there.",
 "place_desc.audio_stream_url": "Played on the parents' speaker by the audio relay, for example an audio stream from go2rtc.",
 "place_desc.cry_entity": "Alternative to Frigate, for example the crying detection of the camera itself.",
 "notify.title": "Who is told", "notify.desc": "Tick the phones that receive alerts and, if you have one, choose a local alarm that works without internet. At least one of the two is required.\n\nAfterwards, press \"Test alert\" on the device page: Home Assistant then shows in its notifications where the alert went.",
 "opt.title": "CheckBaby options", "opt.desc": "Pick what you want to change. Sleep places are managed on the page of the entry itself: add or change them there.",
 "opt.menu.notify": "Who is told", "opt.menu.ai": "AI assessment", "opt.menu.devices": "Other devices and settings",
 "opt.devices.desc": "Everything here is optional.",
 "ai.title": "AI assessment (optional)", "ai.desc": "An AI model can look at a camera picture and say whether the child lies on its back, whether the face is free and whether loose things are in the bed. Leave this page empty to skip it; everything else works without it.\n\nThe model itself is added once in Home Assistant, not here: Settings > Devices & services > Add integration > Google Gemini or OpenRouter (you enter the API key there). After that the AI task appears in the list below. A local model through Ollama works the same way.",
 "created": "Done. Two things before the first night: switch on \"Monitoring\" on the device page when the child sleeps, and press \"Test alert\" once to check that the alert arrives on every phone, also when it is muted.",
 "opt.notify_services": "Phones", "opt.local_alarm_entities": "Local alarm (siren, light, switch)", "opt.babysitter_service": "Babysitters' phones",
 "opt.push_image": "Show camera snapshot in push notifications", "opt.critical_tts_services": "Android alarm speech on critical alerts (optional)",
 "opt.heartbeat_buttons": "Sign of life for an outage buzzer (optional)", "opt.smoke_entities": "Smoke and CO detectors", "opt.internet_entity": "Internet connectivity sensor",
 "opt.vox_media_player": "Speaker for the audio relay", "opt.ai_task_entities": "AI model (an \"AI task\" of Home Assistant)", "opt.ai_consent": "Images of the child may be sent to these AI tasks",
 "opt.ai_calls_per_hour": "AI calls per hour at most", "opt.frigate_topic_prefix": "Frigate MQTT topic prefix", "opt.dashboard_path": "Dashboard opened from a notification",
 "opt_desc.notify_services": "Every phone with the Home Assistant app is listed by its name. A phone is missing? Open the Home Assistant app on it and sign in; it then appears here. Other notify services, for example a group, are listed as notify.… Critical alerts go to everyone ticked here.",
 "opt_desc.local_alarm_entities": "Switched on when an alert stays unanswered for a minute, or at once if the internet is down. Put it where you sleep, never in the child's room. The device has to be reachable in Home Assistant: a lamp that is off at the wall switch stays dark.",
 "opt_desc.babysitter_service": "For example grandparents or a babysitter. They receive alerts only while the mode is “Babysitter”, in addition to the phones above.",
 "opt_desc.push_image": "Switch off to keep camera snapshots off the lock screen (alerts still include the Live button to open Home Assistant).",
 "opt_desc.critical_tts_services": "Tick Android phones only. On critical alerts, CheckBaby sends an additional Companion App TTS message over alarm_stream_max so the alert is spoken loudly even if Android Do Not Disturb or silent mode mutes the regular alarm channel. Do not tick iPhones here.",
 "opt_desc.heartbeat_buttons": "Leave this empty unless you have built an outage buzzer (\"dead-man buzzer\"): a small device of its own that beeps when Home Assistant falls silent, for example after a crash or a power or Wi-Fi failure. CheckBaby presses the button chosen here every 30 seconds as a sign of life while monitoring is on and working; when the presses stop, the buzzer sounds. The documentation has a build example.",
 "opt_desc.smoke_entities": "Passed through as critical alerts, even while monitoring is off.",
 "opt_desc.internet_entity": "While it is off, the local alarm fires at once.",
 "opt_desc.ai_task_entities": "An \"AI task\" is Home Assistant's connection to an AI model. It appears in this list once you have added an AI integration under Settings > Devices & services, for example Google Gemini, OpenRouter or Ollama; it is usually named after the provider. An empty list means that no such integration is set up yet. If you choose several, they are asked in this order and the first one that answers is used. A cloud model receives camera pictures of the child; a local model keeps them at home.",
 "opt_desc.ai_consent": "Required to use the AI assessment. Check your provider's terms on how pictures are used. With this set, the assessment runs by itself while monitoring is on; the switch \"AI assessment\" pauses it.",
 "err.states_required": "A sensor as presence sensor needs both lists: the states for \"in bed\" and those for \"bed empty\".", "err.states_overlap": "A state cannot mean \"in bed\" and \"bed empty\" at once.", "err.caregiver_needs_sensor": "States for \"adult at the bed\" need a sensor with its own states as presence sensor, not a binary sensor.", "err.bad_distance_window": "\"Bed up to\" must be larger than \"Bed from\".", "err.duplicate_place": "Choose a unique name for this place.", "err.bad_engine_id": "Use 1 to 64 letters (A-Z), digits, underscores or hyphens.", "err.name_required": "Enter a name.", "err.no_sound_source": "Enter a Frigate camera, a crying sensor, or a vital sensor (radar or vital engine): otherwise CheckBaby has nothing to monitor.",
 "err.no_alert_target": "Tick at least one phone or choose a local alarm; otherwise no alert could reach anyone.",
 "err.only_babysitter": "The phone is ticked only under \"Babysitters' phones\" and would receive alerts in babysitter mode only. Tick at least one under \"Phones\", or choose a local alarm.", "err.ai_consent_required": "Confirm that images may be sent, or remove the AI tasks.",
 "err.must_acknowledge": "Confirm the notice to continue.", "abort.already_configured": "A child with this name is already set up.",
 "disc.title": "What CheckBaby is, and what it is not", "disc.desc": "CheckBaby is not a medical device. It cannot prevent sudden infant death and it can fail without warning. It supports your supervision and the rules for safe infant sleep; it does not replace either. Keep a simple baby monitor as a fallback.",
 "disc.ack": "I have read and understood this",
 "sub.entry_type": "Sleep place", "sub.add": "Add sleep place", "sub.reconfigure": "Change sleep place", "sub.reconfigured": "The sleep place was updated.",
 "sensor.state": "State", "sensor.state.empty": "Not in bed", "sensor.state.asleep": "Asleep", "sensor.state.restless": "Restless", "sensor.state.awake": "Awake",
 "sensor.state.crying": "Crying", "sensor.state.attended": "Attended", "sensor.state.unknown": "Unknown",
 "sensor.alert_level": "Alert level", "sensor.alert_level.none": "None", "sensor.alert_level.info": "Hint", "sensor.alert_level.warning": "Warning", "sensor.alert_level.critical": "Critical",
 "sensor.alert_reason": "Alert reason", "kind.none": "None", "kind.crying": "Crying", "kind.no_breathing": "No breathing movement", "kind.airway_risk": "Airway risk",
 "kind.prone_position": "Prone position", "kind.standing": "Standing in bed", "kind.hazard": "Loose objects in bed", "kind.camera_view": "Camera view blocked", "kind.left_bed": "Left the bed", "kind.bed_empty_unseen": "Bed empty, nobody seen",
 "kind.pet_in_bed": "Pet in bed", "kind.climate": "Room climate", "kind.humidity": "Humidity", "kind.smoke": "Smoke or CO", "kind.monitoring_failure": "Monitoring failure",
 "kind.internet_down": "No internet", "kind.interruption": "Monitoring was interrupted", "kind.test": "Test alert",
 "sensor.noise_level": "Sound level", "sensor.noise_floor": "Learned noise floor", "sensor.last_motion": "Last movement", "sensor.asleep_since": "Asleep since", "sensor.tired_window": "Usually tired from",
 "sensor.last_sleep_duration": "Last sleep", "sensor.sleep_today": "Sleep today", "sensor.crying_today": "Crying today", "sensor.wakeups_tonight": "Wake-ups tonight", "sensor.coughs_tonight": "Coughing tonight",
 "sensor.breathing_rate": "Breathing rate (estimate)", "sensor.heart_rate": "Heart rate (estimate)", "sensor.monitoring_problems": "Monitoring problems", "sensor.ai_calls_last_hour": "AI calls in the last hour",
 "sensor.sleeping_bag": "Sleeping bag suggestion", "sensor.sleeping_bag.tog_3_5": "3.5 TOG", "sensor.sleeping_bag.tog_2_5_plus_layer": "2.5 TOG plus an extra layer",
 "sensor.sleeping_bag.tog_2_5": "2.5 TOG", "sensor.sleeping_bag.tog_1_0": "1.0 TOG", "sensor.sleeping_bag.tog_0_5": "0.5 TOG", "sensor.sleeping_bag.tog_0_2": "0.2 TOG or less",
 "sensor.ai_assessment": "AI assessment", "sensor.ai_assessment.ok": "All fine", "sensor.ai_assessment.attention": "Take a look", "sensor.ai_assessment.warning": "Warning", "sensor.ai_assessment.critical": "Critical",
 "sensor.position": "Position", "sensor.position.supine": "On the back", "sensor.position.prone": "On the tummy", "sensor.position.side": "On the side",
 "sensor.position.sitting": "Sitting", "sensor.position.standing": "Standing", "sensor.position.unknown": "Unknown",
 "sensor.last_function_test": "Last passed function test", "number.function_test_days": "Function test reminder", "button.function_test": "Start function test",
 "issue.function_test_due": "Time for a CheckBaby function test for {child}", "issue.function_test_due.desc": "The last passed function test is longer ago than set in \"Function test reminder\". Press \"Start function test\" on the device page: it sends a critical test alert, which you answer with \"Seen\", and asks you to play a recording of a crying baby next to the camera. The note goes away once a test has passed. Set the reminder to 0 to switch it off.",
 "sensor.age_profile": "Age profile", "sensor.age_profile.newborn": "Newborn", "sensor.age_profile.infant": "Infant", "sensor.age_profile.toddler": "Toddler",
 "binary_sensor.crying": "Crying", "binary_sensor.motion": "Movement", "binary_sensor.in_bed": "In bed", "binary_sensor.attended": "Someone is with the child",
 "binary_sensor.breathing_movement": "Breathing movement", "binary_sensor.alert_active": "Unanswered alert", "binary_sensor.monitoring_problem": "Monitoring problem",
 "binary_sensor.ai_available": "AI assessment available", "binary_sensor.quiet_time": "Quiet time", "binary_sensor.audio_relay": "Audio relay playing",
 "switch.monitoring": "Monitoring", "switch.privacy_mode": "Privacy mode", "switch.ai_assessment_enabled": "AI assessment", "switch.breathing_alert": "Breathing-movement alert", "switch.radar_low_rate": "Radar rate below 5 means no breathing", "switch.audio_relay_enabled": "Audio relay", "switch.awake_note": "Note: awake but calm", "switch.tired_note": "Note: wake window begins",
 "number.cry_warning_s": "Crying before a warning", "number.cry_critical_s": "Unanswered crying before critical", "number.noise_margin_db": "Loudness above the noise floor",
 "number.no_breathing_s": "No breathing movement before an alert", "number.ai_interval_min": "AI routine check interval", "number.temp_min": "Lowest room temperature", "number.temp_max": "Highest room temperature", "number.humidity_min": "Lowest humidity", "number.humidity_max": "Highest humidity", "number.morning_report_hour": "Morning report hour",
 "select.mode": "Mode", "select.mode.night": "Night", "select.mode.nap": "Nap", "select.mode.babysitter": "Babysitter",
 "select.sensitivity": "Sensitivity", "select.sensitivity.low": "Low", "select.sensitivity.medium": "Medium", "select.sensitivity.high": "High",
 "select.vital_fusion": "Vital sources must agree", "select.vital_fusion.any": "One source is enough", "select.vital_fusion.all": "All sources",
 "select.on_duty": "On duty", "select.on_duty.all": "Everyone", "select.active_place": "Active sleep place",
 "button.acknowledge": "Seen", "button.snooze": "Quiet for 5 minutes", "button.quick_check": "Quick check", "button.assess_now": "AI check now", "button.night_report": "Send night report", "button.test_alert": "Test alert",
 "event.alert": "Alert",
 "svc.entry": "Child", "svc.entry.desc": "Only needed when more than one child is set up.",
 "svc.acknowledge": "Acknowledge alerts", "svc.acknowledge.desc": "Marks all active alerts as seen. Monitoring continues; an alert that gets worse notifies again.",
 "svc.snooze": "Snooze warnings", "svc.snooze.desc": "Holds warnings back for a while. Critical alerts still come through.",
 "svc.snooze.minutes": "Minutes", "svc.snooze.minutes.desc": "How long warnings are held back.",
 "svc.test_alert": "Send a test alert", "svc.test_alert.desc": "Runs the whole notification chain until it is acknowledged, at most 10 minutes.",
 "svc.test_alert.level": "Level", "svc.test_alert.level.desc": "A critical test checks that the alert sounds through Do Not Disturb.",
 "svc.start_sleep": "Start sleep", "svc.start_sleep.desc": "Marks the child as asleep now.", "svc.end_sleep": "End sleep", "svc.end_sleep.desc": "Marks the child as awake now.",
 "svc.assess_now": "AI assessment now", "svc.assess_now.desc": "Asks the configured AI task about a fresh camera image and returns the assessment.",
 "svc.quick_check": "Quick check", "svc.quick_check.desc": "Returns how the child is right now: state, alert, sleep time and a one-sentence summary.",
 "svc.quick_check.with_ai": "With AI assessment", "svc.quick_check.with_ai.desc": "Take a fresh AI look first.",
 "svc.quick_check.notify": "Send as notification", "svc.quick_check.notify.desc": "Also send the summary to whoever is on duty.",
 "svc.night_report": "Night report", "svc.night_report.desc": "Returns sleep time, wake-ups and crying since the evening.",
 "svc.night_report.notify": "Send as notification", "svc.night_report.notify.desc": "Also send the summary to whoever is on duty.",
 "issue.no_alert_target": "CheckBaby cannot alert anyone for {child}", "issue.no_alert_target.desc": "Neither a phone nor a local alarm is configured. Open the options of the CheckBaby entry and choose at least one.",
 "issue.no_sleep_place": "No sleep place is set up for {child}", "issue.no_sleep_place.desc": "Without a sleep place there is nothing to monitor. Add one to the CheckBaby entry.",
 "issue.mqtt_missing": "CheckBaby needs MQTT for {child}", "issue.mqtt_missing.desc": "The sleep place uses a Frigate camera or the vital engine, but the MQTT integration is not set up. Set up MQTT; CheckBaby then connects by itself.",
 "exc.entry_required": "Choose the child: no CheckBaby entry is loaded, or more than one.",
}

DE = {
 "user.title": "CheckBaby einrichten", "user.desc": "Ein Eintrag pro Kind. Die Einrichtung geht schon vor der Geburt: errechneten Termin eintragen und später korrigieren.",
 "user.child_name": "Name des Kindes", "user.birth_date": "Geburtsdatum oder errechneter Termin",
 "user.child_name.desc": "Wird für das Gerät, seine Entitäten und die Benachrichtigungen verwendet.", "user.birth_date.desc": "Bestimmt das Altersprofil und damit, welche Alarme gelten (Bauchlage, Bett verlassen).",
 "place.title": "Schlafplatz", "place.desc": "Wo das Kind schläft, mit Kamera und Sensoren. Mindestens eine Überwachungsquelle ist nötig: eine Frigate-Kamera mit Audio-Erkennung, ein Wein-Sensor oder ein Vitalsensor (Radar oder Vital-Engine). Alles andere ist optional. Weitere Schlafplätze lassen sich später hinzufügen.",
 "place.name": "Name des Schlafplatzes", "place.frigate_camera": "Name der Frigate-Kamera", "place.camera_entity": "Kamera-Entität", "place.bed_zone": "Frigate-Zone des Bettes",
 "place.door_entity": "Türkontakt", "place.person_is_caregiver": "Eine von der Kamera erkannte Person zählt als Betreuung", "place.presence_entity": "Präsenzsensor für das Bett",
 "place.temperature_entity": "Raumtemperatur", "place.humidity_entity": "Luftfeuchte", "place.breath_rate_entity": "Atemraten-Sensor (Radar)",
 "place.vital_status_entity": "Vitalstatus-Sensor (Radar)", "place.vital_heartbeat_entity": "Vital-Heartbeat-Sensor (Radar)", "place.heart_rate_entity": "Herzraten-Sensor (Radar)", "place.engine_id": "ID der Vital-Engine", "place.audio_stream_url": "Adresse des Ton-Streams",
 "place.cry_entity": "Wein-Sensor", "place.motion_entity": "Bewegungssensor", "place.level_entity": "Geräuschpegel-Sensor",
 "place.caregiver_states": "Zustände für „jemand ist beim Kind“", "place_desc.caregiver_states": "Optional. Die Zustände, die bedeuten, dass ein Erwachsener am Bett ist, zum Beispiel: erwachsener. Die Alarme, die das Kind betreffen, pausieren dann wie bei offener Tür. Ein solcher Zustand macht das Bett außerdem unbekannt, nicht leer.",
 "number.escalate_s": "Eskalation an alle nach",
 "place.in_bed_states": "Zustände für „im Bett“", "place.empty_states": "Zustände für „Bett leer“",
 "place_desc.in_bed_states": "Nur für einen Präsenzsensor, der nicht einfach an/aus ist, zum Beispiel die Zustandsklassifikation von Frigate 0.17 (ein Sensor der Frigate-Integration). Die Zustände, die „das Kind liegt im Bett“ bedeuten, durch Kommas getrennt, zum Beispiel: baby_im_bett",
 "place_desc.empty_states": "Die Zustände, die „das Bett ist leer“ bedeuten, zum Beispiel: leer. Jeder andere Zustand (ein Erwachsener am Bett, ein Zustand, bei dem das Modell unsicher ist) macht das Bett unbekannt, nie leer.",
 "place.distance_entity": "Abstandssensor (Radar)", "place.bed_distance_min_cm": "Bett ab (Abstand)", "place.bed_distance_max_cm": "Bett bis (Abstand)",
 "place_desc.distance_entity": "Der Abstand vom Radar zur erkannten Person, beim MR60BHA2 „Distance to detection object“. Jemand gilt als im Bett, solange der Wert zwischen den beiden Werten unten liegt: 10 Sekunden bis „im Bett“, 60 Sekunden bis „leer“. Ohne frischen Messwert gilt das Bett als unbekannt, nie als leer.",
 "place_desc.bed_distance_min_cm": "Miss es aus: leg dich ins Bett (oder eine Puppe) und lies den Abstand ab, den das Radar zeigt. Lass auf beiden Seiten etwas Luft.",
 "place_desc.bed_distance_max_cm": "Ein Elternteil neben dem Bett sollte weiter weg sein als dieser Wert.",
 "place_desc.frigate_camera": "Der Name der Kamera in der Frigate-Konfiguration. Weinen, Geräuschpegel und Bewegung kommen per MQTT aus Frigate.",
 "place_desc.camera_entity": "Für das Bild in Benachrichtigungen und für die KI-Bewertung.",
 "place_desc.bed_zone": "Wenn gesetzt, löst eine Katze oder ein Hund in dieser Zone eine Warnung aus.",
 "place_desc.door_entity": "Solange die Tür offen ist, ist jemand beim Kind und die kindbezogenen Alarme pausieren.",
 "place_desc.person_is_caregiver": "Ausgeschaltet lassen, wenn Frigate das Kind selbst als Person erkennt.",
 "place_desc.presence_entity": "An, solange das Kind im Bett liegt, zum Beispiel eine Zone eines Präsenzradars, oder ein Sensor mit benannten Zuständen wie die Zustandsklassifikation von Frigate 0.17 (dann die beiden Listen darunter ausfüllen). Nicht „Person Information“ des MR60BHA2: Die erfasst den ganzen Raum. Nimm stattdessen dessen Abstand weiter unten.",
 "place_desc.breath_rate_entity": "Atemzüge pro Minute, zum Beispiel von einem 60-GHz-Radarsensor. Dient dem Atembewegungs-Hinweis.",
 "place_desc.vital_status_entity": "Optionaler Text-Sensor, der periodic, gross_motion, no_motion, bed_empty oder unusable meldet (zum Beispiel von CheckBabys eigener MR60BHA2-ESPHome-Firmware). Hat Vorrang vor der reinen Atemrate.",
 "place_desc.vital_heartbeat_entity": "Optionaler fortlaufender Zähler der Radar-Firmware (zum Beispiel sensor.checkbaby_radar_crib_heartbeat). Belegt, dass der Vitalstatus-Sensor lebt, während sein Text unverändert bleibt (Home Assistant verwirft identische ESPHome-Textzustände).",
 "place_desc.engine_id": "Nur mit der CheckBaby-Vital-Engine: die dort eingestellte ID.",
 "place_desc.audio_stream_url": "Wird von der Ton-Weiterleitung auf dem Lautsprecher der Eltern abgespielt, zum Beispiel ein Ton-Stream aus go2rtc.",
 "place_desc.cry_entity": "Alternative zu Frigate, zum Beispiel die Wein-Erkennung der Kamera selbst.",
 "notify.title": "Wer benachrichtigt wird", "notify.desc": "Kreuze die Handys an, die Alarme bekommen, und wähle falls vorhanden einen lokalen Alarm, der ohne Internet funktioniert. Mindestens eines von beiden ist nötig.\n\nDrücke danach auf der Geräteseite „Testalarm“: Home Assistant zeigt dann in seinen Benachrichtigungen, wohin der Alarm gegangen ist.",
 "opt.title": "CheckBaby-Optionen", "opt.desc": "Wähle, was du ändern möchtest. Schlafplätze verwaltest du auf der Seite des Eintrags selbst: dort hinzufügen oder ändern.",
 "opt.menu.notify": "Wer benachrichtigt wird", "opt.menu.ai": "KI-Bewertung", "opt.menu.devices": "Weitere Geräte und Einstellungen",
 "opt.devices.desc": "Alles hier ist optional.",
 "ai.title": "KI-Bewertung (optional)", "ai.desc": "Ein KI-Modell kann ein Kamerabild ansehen und sagen, ob das Kind auf dem Rücken liegt, ob das Gesicht frei ist und ob lose Dinge im Bett liegen. Lass die Seite leer, um das zu überspringen; alles andere funktioniert auch ohne.\n\nDas Modell selbst wird einmal in Home Assistant hinzugefügt, nicht hier: Einstellungen > Geräte & Dienste > Integration hinzufügen > Google Gemini oder OpenRouter (dort trägst du den API-Schlüssel ein). Danach erscheint die KI-Aufgabe in der Liste unten. Ein lokales Modell über Ollama funktioniert genauso.",
 "created": "Fertig. Zwei Dinge vor der ersten Nacht: Schalte auf der Geräteseite „Überwachung“ ein, wenn das Kind schläft, und drücke einmal „Testalarm“, um zu prüfen, dass der Alarm auf jedem Handy ankommt, auch stumm geschaltet.",
 "opt.notify_services": "Handys", "opt.local_alarm_entities": "Lokaler Alarm (Sirene, Licht, Schalter)", "opt.babysitter_service": "Handys der Babysitter",
 "opt.push_image": "Kamerabild in Push-Nachrichten anzeigen", "opt.critical_tts_services": "Android-Sprachalarm bei kritischen Alarmen (optional)",
 "opt.heartbeat_buttons": "Lebenszeichen für einen Ausfall-Summer (optional)", "opt.smoke_entities": "Rauch- und CO-Melder", "opt.internet_entity": "Sensor für die Internetverbindung",
 "opt.vox_media_player": "Lautsprecher für die Ton-Weiterleitung", "opt.ai_task_entities": "KI-Modell (eine „KI-Aufgabe“ von Home Assistant)", "opt.ai_consent": "Bilder des Kindes dürfen an diese KI-Aufgaben gesendet werden",
 "opt.ai_calls_per_hour": "KI-Aufrufe pro Stunde höchstens", "opt.frigate_topic_prefix": "MQTT-Präfix von Frigate", "opt.dashboard_path": "Dashboard, das eine Benachrichtigung öffnet",
 "opt_desc.notify_services": "Jedes Handy mit der Home-Assistant-App steht hier mit seinem Namen. Fehlt ein Handy? Öffne auf ihm die Home-Assistant-App und melde dich an; danach erscheint es hier. Andere Benachrichtigungsdienste, zum Beispiel eine Gruppe, stehen als notify.… in der Liste. Kritische Alarme gehen an alle, die hier angekreuzt sind.",
 "opt_desc.local_alarm_entities": "Wird eingeschaltet, wenn ein Alarm eine Minute unbeantwortet bleibt, oder sofort, wenn das Internet ausgefallen ist. Gehört ins Elternschlafzimmer, nie ins Kinderzimmer. Das Gerät muss in Home Assistant erreichbar sein: Eine Lampe, die am Wandschalter aus ist, bleibt dunkel.",
 "opt_desc.babysitter_service": "Zum Beispiel Großeltern oder ein Babysitter. Sie bekommen Alarme nur, solange der Modus auf „Babysitter“ steht, zusätzlich zu den Handys oben.",
 "opt_desc.push_image": "Ausschalten, damit kein Kamerabild auf dem Sperrbildschirm erscheint (der Knopf „Live“ öffnet weiterhin Home Assistant).",
 "opt_desc.critical_tts_services": "Nur Android-Handys ankreuzen. Bei kritischen Alarmen sendet CheckBaby zusätzlich eine Companion-App-TTS-Ansage über alarm_stream_max, damit der Alarm auch dann laut vorgelesen wird, wenn „Nicht stören“ oder der Stumm-Modus den normalen Alarm-Kanal stummschaltet. Keine iPhones ankreuzen.",
 "opt_desc.heartbeat_buttons": "Lass das leer, wenn du keinen Ausfall-Summer („Dead-Man-Summer“) gebaut hast: ein kleines eigenes Gerät, das piept, sobald Home Assistant verstummt, zum Beispiel nach einem Absturz oder wenn Strom oder WLAN ausfallen. CheckBaby drückt die hier gewählte Taste alle 30 Sekunden als Lebenszeichen, solange die Überwachung an ist und funktioniert; bleibt das Drücken aus, schlägt der Summer Alarm. Ein Baubeispiel steht in der Dokumentation.",
 "opt_desc.smoke_entities": "Werden als kritische Alarme durchgereicht, auch wenn die Überwachung aus ist.",
 "opt_desc.internet_entity": "Solange er aus ist, löst der lokale Alarm sofort aus.",
 "opt_desc.ai_task_entities": "Eine „KI-Aufgabe“ ist der Anschluss von Home Assistant an ein KI-Modell. Sie erscheint in dieser Liste, sobald du unter Einstellungen > Geräte & Dienste eine KI-Integration hinzugefügt hast, zum Beispiel Google Gemini, OpenRouter oder Ollama; sie heißt meist wie der Anbieter. Eine leere Liste bedeutet, dass noch keine solche Integration eingerichtet ist. Wählst du mehrere, werden sie in dieser Reihenfolge gefragt, und die erste, die antwortet, wird verwendet. Ein Cloud-Modell erhält Kamerabilder des Kindes; ein lokales Modell behält sie im Haus.",
 "opt_desc.ai_consent": "Nötig, um die KI-Bewertung zu nutzen. Prüfe in den Bedingungen deines Anbieters, wie Bilder verwendet werden. Ist das gesetzt, läuft die Bewertung von selbst, solange die Überwachung an ist; der Schalter „KI-Bewertung“ pausiert sie.",
 "err.states_required": "Ein Sensor als Präsenzsensor braucht beide Listen: die Zustände für „im Bett“ und die für „Bett leer“.", "err.states_overlap": "Ein Zustand kann nicht zugleich „im Bett“ und „Bett leer“ bedeuten.", "err.caregiver_needs_sensor": "Zustände für „Erwachsener am Bett“ brauchen als Anwesenheitssensor einen Sensor mit eigenen Zuständen, keinen binären Sensor.", "err.bad_distance_window": "„Bett bis“ muss größer sein als „Bett ab“.", "err.duplicate_place": "Bitte einen eindeutigen Namen für den Schlafplatz wählen.", "err.bad_engine_id": "1 bis 64 Buchstaben (A-Z), Ziffern, Unterstriche oder Bindestriche verwenden.", "err.name_required": "Bitte einen Namen eingeben.", "err.no_sound_source": "Bitte eine Frigate-Kamera, einen Wein-Sensor oder einen Vitalsensor (Radar oder Vital-Engine) angeben: Sonst hat CheckBaby nichts zu überwachen.",
 "err.no_alert_target": "Bitte mindestens ein Handy ankreuzen oder einen lokalen Alarm wählen; sonst könnte kein Alarm jemanden erreichen.",
 "err.only_babysitter": "Das Handy ist nur unter „Handys der Babysitter“ angekreuzt und bekäme Alarme nur im Modus „Babysitter“. Kreuze mindestens eines unter „Handys“ an oder wähle einen lokalen Alarm.", "err.ai_consent_required": "Bitte bestätigen, dass Bilder gesendet werden dürfen, oder die KI-Aufgaben entfernen.",
 "err.must_acknowledge": "Bitte den Hinweis bestätigen, um fortzufahren.", "abort.already_configured": "Ein Kind mit diesem Namen ist bereits eingerichtet.",
 "disc.title": "Was CheckBaby ist und was nicht", "disc.desc": "CheckBaby ist kein Medizinprodukt. Es kann den plötzlichen Kindstod nicht verhindern und kann ohne Vorwarnung ausfallen. Es unterstützt deine Aufsicht und die Regeln für sicheren Babyschlaf, ersetzt aber beides nicht. Behalte ein einfaches Babyphone als Rückfallebene.",
 "disc.ack": "Ich habe das gelesen und verstanden",
 "sub.entry_type": "Schlafplatz", "sub.add": "Schlafplatz hinzufügen", "sub.reconfigure": "Schlafplatz ändern", "sub.reconfigured": "Der Schlafplatz wurde geändert.",
 "sensor.state": "Zustand", "sensor.state.empty": "Nicht im Bett", "sensor.state.asleep": "Schläft", "sensor.state.restless": "Unruhig", "sensor.state.awake": "Wach",
 "sensor.state.crying": "Weint", "sensor.state.attended": "Betreut", "sensor.state.unknown": "Unbekannt",
 "sensor.alert_level": "Alarmstufe", "sensor.alert_level.none": "Keine", "sensor.alert_level.info": "Hinweis", "sensor.alert_level.warning": "Warnung", "sensor.alert_level.critical": "Kritisch",
 "sensor.alert_reason": "Alarmgrund", "kind.none": "Keiner", "kind.crying": "Weinen", "kind.no_breathing": "Keine Atembewegung", "kind.airway_risk": "Risiko für die Atemwege",
 "kind.prone_position": "Bauchlage", "kind.standing": "Steht im Bett", "kind.hazard": "Lose Gegenstände im Bett", "kind.camera_view": "Kamerablick verdeckt", "kind.left_bed": "Bett verlassen", "kind.bed_empty_unseen": "Bett leer, niemand gesehen",
 "kind.pet_in_bed": "Haustier im Bett", "kind.climate": "Raumklima", "kind.humidity": "Luftfeuchte", "kind.smoke": "Rauch oder CO", "kind.monitoring_failure": "Überwachung gestört",
 "kind.internet_down": "Kein Internet", "kind.interruption": "Überwachung war unterbrochen", "kind.test": "Testalarm",
 "sensor.noise_level": "Geräuschpegel", "sensor.noise_floor": "Gelernter Grundpegel", "sensor.last_motion": "Letzte Bewegung", "sensor.asleep_since": "Schläft seit", "sensor.tired_window": "Meist müde ab",
 "sensor.last_sleep_duration": "Letzter Schlaf", "sensor.sleep_today": "Schlaf heute", "sensor.crying_today": "Weinen heute", "sensor.wakeups_tonight": "Aufgewacht heute Nacht", "sensor.coughs_tonight": "Husten heute Nacht",
 "sensor.breathing_rate": "Atemrate (Schätzung)", "sensor.heart_rate": "Herzrate (Schätzung)", "sensor.monitoring_problems": "Störungen der Überwachung", "sensor.ai_calls_last_hour": "KI-Aufrufe in der letzten Stunde",
 "sensor.sleeping_bag": "Schlafsack-Empfehlung", "sensor.sleeping_bag.tog_3_5": "3,5 TOG", "sensor.sleeping_bag.tog_2_5_plus_layer": "2,5 TOG plus eine Schicht",
 "sensor.sleeping_bag.tog_2_5": "2,5 TOG", "sensor.sleeping_bag.tog_1_0": "1,0 TOG", "sensor.sleeping_bag.tog_0_5": "0,5 TOG", "sensor.sleeping_bag.tog_0_2": "0,2 TOG oder weniger",
 "sensor.ai_assessment": "KI-Bewertung", "sensor.ai_assessment.ok": "Alles in Ordnung", "sensor.ai_assessment.attention": "Bitte ansehen", "sensor.ai_assessment.warning": "Warnung", "sensor.ai_assessment.critical": "Kritisch",
 "sensor.position": "Lage", "sensor.position.supine": "Rückenlage", "sensor.position.prone": "Bauchlage", "sensor.position.side": "Seitenlage",
 "sensor.position.sitting": "Sitzt", "sensor.position.standing": "Steht", "sensor.position.unknown": "Unbekannt",
 "sensor.last_function_test": "Letzter bestandener Funktionstest", "number.function_test_days": "Erinnerung an den Funktionstest", "button.function_test": "Funktionstest starten",
 "issue.function_test_due": "Zeit für einen CheckBaby-Funktionstest für {child}", "issue.function_test_due.desc": "Der letzte bestandene Funktionstest liegt länger zurück als unter „Erinnerung an den Funktionstest“ eingestellt. Drück auf der Geräteseite „Funktionstest starten“: Er sendet einen kritischen Testalarm, den du mit „Gesehen“ beantwortest, und bittet dich, neben der Kamera eine Aufnahme eines weinenden Babys abzuspielen. Der Hinweis verschwindet, sobald ein Test bestanden ist. Stell die Erinnerung auf 0, um sie abzuschalten.",
 "sensor.age_profile": "Altersprofil", "sensor.age_profile.newborn": "Neugeborenes", "sensor.age_profile.infant": "Säugling", "sensor.age_profile.toddler": "Kleinkind",
 "binary_sensor.crying": "Weinen", "binary_sensor.motion": "Bewegung", "binary_sensor.in_bed": "Im Bett", "binary_sensor.attended": "Jemand ist beim Kind",
 "binary_sensor.breathing_movement": "Atembewegung", "binary_sensor.alert_active": "Unbeantworteter Alarm", "binary_sensor.monitoring_problem": "Störung der Überwachung",
 "binary_sensor.ai_available": "KI-Bewertung verfügbar", "binary_sensor.quiet_time": "Ruhezeit", "binary_sensor.audio_relay": "Ton-Weiterleitung läuft",
 "switch.monitoring": "Überwachung", "switch.privacy_mode": "Privatmodus", "switch.ai_assessment_enabled": "KI-Bewertung", "switch.breathing_alert": "Atembewegungs-Alarm", "switch.radar_low_rate": "Radar-Rate unter 5 heißt keine Atembewegung", "switch.audio_relay_enabled": "Ton-Weiterleitung", "switch.awake_note": "Hinweis: wach, aber ruhig", "switch.tired_note": "Hinweis: Wachfenster beginnt",
 "number.cry_warning_s": "Weinen bis zur Warnung", "number.cry_critical_s": "Unbeantwortetes Weinen bis kritisch", "number.noise_margin_db": "Lautstärke über dem Grundpegel",
 "number.no_breathing_s": "Keine Atembewegung bis zum Alarm", "number.ai_interval_min": "Abstand der KI-Routineprüfung", "number.temp_min": "Niedrigste Raumtemperatur", "number.temp_max": "Höchste Raumtemperatur", "number.humidity_min": "Niedrigste Luftfeuchte", "number.humidity_max": "Höchste Luftfeuchte", "number.morning_report_hour": "Uhrzeit des Morgenberichts",
 "select.mode": "Modus", "select.mode.night": "Nacht", "select.mode.nap": "Nickerchen", "select.mode.babysitter": "Babysitter",
 "select.sensitivity": "Empfindlichkeit", "select.sensitivity.low": "Niedrig", "select.sensitivity.medium": "Mittel", "select.sensitivity.high": "Hoch",
 "select.vital_fusion": "Vitalquellen müssen übereinstimmen", "select.vital_fusion.any": "Eine Quelle genügt", "select.vital_fusion.all": "Alle Quellen",
 "select.on_duty": "Hat Dienst", "select.on_duty.all": "Alle", "select.active_place": "Aktiver Schlafplatz",
 "button.acknowledge": "Gesehen", "button.snooze": "5 Minuten Ruhe", "button.quick_check": "Schnell-Check", "button.assess_now": "KI-Check jetzt", "button.night_report": "Nachtbericht senden", "button.test_alert": "Testalarm",
 "event.alert": "Alarm",
 "svc.entry": "Kind", "svc.entry.desc": "Nur nötig, wenn mehr als ein Kind eingerichtet ist.",
 "svc.acknowledge": "Alarme quittieren", "svc.acknowledge.desc": "Markiert alle aktiven Alarme als gesehen. Die Überwachung läuft weiter; ein Alarm, der sich verschlimmert, meldet sich erneut.",
 "svc.snooze": "Warnungen pausieren", "svc.snooze.desc": "Hält Warnungen eine Zeit lang zurück. Kritische Alarme kommen trotzdem durch.",
 "svc.snooze.minutes": "Minuten", "svc.snooze.minutes.desc": "Wie lange Warnungen zurückgehalten werden.",
 "svc.test_alert": "Testalarm senden", "svc.test_alert.desc": "Durchläuft die ganze Benachrichtigungskette, bis quittiert wird, höchstens 10 Minuten.",
 "svc.test_alert.level": "Stufe", "svc.test_alert.level.desc": "Ein kritischer Test prüft, ob der Alarm trotz „Nicht stören“ ertönt.",
 "svc.start_sleep": "Schlaf beginnen", "svc.start_sleep.desc": "Markiert das Kind ab jetzt als schlafend.", "svc.end_sleep": "Schlaf beenden", "svc.end_sleep.desc": "Markiert das Kind ab jetzt als wach.",
 "svc.assess_now": "KI-Bewertung jetzt", "svc.assess_now.desc": "Fragt die eingerichtete KI-Aufgabe zu einem frischen Kamerabild und gibt die Bewertung zurück.",
 "svc.quick_check": "Schnell-Check", "svc.quick_check.desc": "Gibt zurück, wie es dem Kind gerade geht: Zustand, Alarm, Schlafdauer und eine Zusammenfassung in einem Satz.",
 "svc.quick_check.with_ai": "Mit KI-Bewertung", "svc.quick_check.with_ai.desc": "Zuerst einen frischen KI-Blick einholen.",
 "svc.quick_check.notify": "Als Benachrichtigung senden", "svc.quick_check.notify.desc": "Die Zusammenfassung zusätzlich an die Person im Dienst senden.",
 "svc.night_report": "Nachtbericht", "svc.night_report.desc": "Gibt Schlafdauer, Aufwachen und Weinen seit dem Abend zurück.",
 "svc.night_report.notify": "Als Benachrichtigung senden", "svc.night_report.notify.desc": "Die Zusammenfassung zusätzlich an die Person im Dienst senden.",
 "issue.no_alert_target": "CheckBaby kann für {child} niemanden alarmieren", "issue.no_alert_target.desc": "Es ist weder ein Handy noch ein lokaler Alarm eingerichtet. Öffne die Optionen des CheckBaby-Eintrags und wähle mindestens eines.",
 "issue.no_sleep_place": "Für {child} ist kein Schlafplatz eingerichtet", "issue.no_sleep_place.desc": "Ohne Schlafplatz gibt es nichts zu überwachen. Füge dem CheckBaby-Eintrag einen hinzu.",
 "issue.mqtt_missing": "CheckBaby braucht MQTT für {child}", "issue.mqtt_missing.desc": "Der Schlafplatz nutzt eine Frigate-Kamera oder die Vital-Engine, aber die MQTT-Integration ist nicht eingerichtet. Richte MQTT ein; CheckBaby verbindet sich dann von selbst.",
 "exc.entry_required": "Bitte das Kind wählen: Es ist kein CheckBaby-Eintrag geladen, oder mehr als einer.",
}

missing = set(EN) ^ set(DE)
assert not missing, missing
root = pathlib.Path(sys.argv[1])
en, de = build(EN), build(DE)
for path, data in ((root / "strings.json", en), (root / "translations/en.json", en), (root / "translations/de.json", de)):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("written")
