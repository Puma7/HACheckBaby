"""Texts that the integration writes itself: notifications and summaries. Pure.

Entity names and the setup dialogs are translated by Home Assistant; a push
notification is composed here, in the language of the Home Assistant instance.
"""

from __future__ import annotations

from typing import Any

from .auto_arm import ArmAction
from .types import AlertKind, AlertLevel, ChildState
from .view_texts import VIEW_DE, VIEW_EN

_EN: dict[str, str] = {
    **VIEW_EN,
    "settings_title": "CheckBaby · Review settings (entry …{entry})",
    "settings_review": (
        "CheckBaby could not restore these settings as saved or they still need review. "
        "Check and set each one in [CheckBaby](/config/integrations/integration/checkbaby) before use. "
        "Verify monitoring and privacy mode first. Privacy mode pauses monitoring and blocks AI images.\n\n{fields}"
    ),
    "setting_rejected": (
        "Setting unchanged. Check the value type and allowed range. The lower limit must not exceed the upper limit."
    ),
    "place_rejected": "Answer the active alert first, then choose one of the sleep places.",
    "title_critical": "ALARM · {child}",
    "title_warning": "CheckBaby · {child}",
    "crying_warning": "{child} is crying ({seconds} s).",
    "crying_critical": "{child} has been crying for several minutes and nobody has responded.",
    "no_breathing": "No breathing movement detected for {child}. Check now.",
    "airway_risk": "Possible airway risk for {child}: {reason}",
    "prone_position": "{child} may be lying face down: {reason}",
    "standing": "{child} is standing in bed: {reason}",
    "hazard": "Loose objects in {child}'s bed: {hazards}",
    "camera_view": "The camera view of {child}'s bed is blocked or too dark.",
    "left_bed": "{child} has left the bed.",
    "bed_empty_unseen": "{child}: the bed reports empty, but nobody was seen with the child. Check on the child and the bed sensor.",
    "pet_in_bed": "A pet is in {child}'s bed.",
    "climate": "The room is at {temperature} °C, outside the set range.",
    "humidity": "The humidity in the room is {humidity} %, outside the set range. Not urgent; air or humidify when it suits.",
    "smoke": "Smoke or CO alarm near {child}!",
    "monitoring_failure_warning": "Monitoring of {child} is impaired: {problems}.",
    "monitoring_failure_critical": "Monitoring of {child} has been down for over 5 minutes: {problems}.",
    "internet_down": "No internet: alerts reach you through local channels only.",
    "interruption": "Monitoring of {child} was interrupted for {minutes} min.",
    "test": "Test alert. Tap “Seen” to end it.",
    "setup_test": "This is a test. An alarm sounds like this, also on a muted phone. Go back to the setup and say whether it arrived.",
    "default_place": "Crib",
    "stopping": "Home Assistant is stopping. {child} is not monitored until it is back.",
    "action_ack": "Seen",
    "action_snooze": "Quiet for 5 min",
    "action_live": "Live",
    "problem_mqtt": "MQTT disconnected",
    "problem_frigate": "Frigate offline",
    "problem_audio_level": "no sound from the camera",
    "problem_microphone": "microphone signal flat",
    "problem_camera": "camera unavailable",
    "problem_engine": "vital engine offline",
    "problem_engine_simulated": "simulated video source excluded from monitoring",
    "problem_radar_disagreement": "radar and bed occupancy disagree",
    "problem_caregiver_stale": "caregiver presence needs confirmation",
    "problem_motion_stale": "motion detection needs confirmation",
    "problem_crying_stale": "crying detection needs confirmation",
    "problem_vital_sensor": "radar sensor unavailable",
    "problem_distance_sensor": "radar distance unavailable",
    "problem_door_sensor": "door contact unavailable",
    "problem_presence_sensor": "bed occupancy sensor unavailable",
    "problem_motion_sensor": "movement sensor unavailable",
    "problem_temperature_sensor": "room temperature unavailable",
    "problem_humidity_sensor": "humidity unavailable",
    "problem_internet_sensor": "internet sensor unavailable",
    "problem_breathing_unjudged": "breathing movement cannot be judged",
    "problem_breathing_patchy": "breathing movement can be judged only now and then",
    "problem_smoke_sensor": "smoke detector unavailable",
    "problem_notify": "a notification target is missing",
    "problem_sleep_place": "no sleep place is active",
    "problem_cry_sensor": "crying sensor unavailable",
    "problem_local_alarm": "local alarm unreachable",
    "delivery_sent": "Sent to: {names}.",
    "delivery_failed": "Could NOT be sent to: {names}. Open the options of CheckBaby and check “Who is told”.",
    "delivery_none": "No phone is chosen, so no push was sent.",
    "delivery_local": "Local alarm: {names}. It switches on after a minute without “Seen”.",
    "delivery_local_down": "Local alarm NOT reachable: {names}.",
    "delivery_no_local": "No local alarm is set up.",
    "delivery_hint": (
        "Nothing on the phone? Check that the Home Assistant app is allowed to notify, "
        "and on iOS that critical alerts are allowed."
    ),
    "ai_result": "{verdict} ({confidence} % sure). {reason}",
    "ai_verdict_ok": "Looks fine",
    "ai_verdict_attention": "Worth a look",
    "ai_verdict_warning": "Please check",
    "ai_verdict_critical": "Possible danger",
    "ai_off_none": "No AI check: no AI is set up. Open the options of CheckBaby, “AI assessment”.",
    "ai_off_consent": "No AI check: sending pictures is not confirmed in the options, “AI assessment”.",
    "ai_off_privacy": "No AI check: privacy mode is on, so no picture leaves the house.",
    "ai_off_camera": "No AI check: the active sleep place has no camera entity.",
    "ai_off_busy": "An AI check is already running.",
    "ai_dropped": "The AI check was dropped, because the sleep place or a setting was changed meanwhile.",
    "ai_failed": "The AI gave no usable answer: {error}",
    # What a decision model found, one sentence each.
    "openrouter_401": "OpenRouter does not accept the key. Enter it again in the options, “AI assessment”.",
    "openrouter_402": "the credit at OpenRouter is used up.",
    "openrouter_403": "OpenRouter refused the request. Look there whether the key has reached its spending limit or a rule of your account blocks the model.",
    "openrouter_429": "OpenRouter had too many requests; the next check tries again.",
    "decision_view": "The camera does not show the bed clearly enough.",
    "decision_airway_likely": "Something seems to cover the nose or mouth.",
    "decision_airway_possible": "The nose or mouth may be covered.",
    "decision_face": "The face cannot be seen.",
    "decision_prone": "The child seems to be lying on its stomach.",
    "decision_standing": "The child seems to be standing.",
    "decision_position": "How the child lies cannot be made out.",
    "decision_objects": "In the bed: {names}.",
    "decision_blanket": "loose blanket",
    "decision_pillow": "pillow or bumper",
    "decision_toy": "soft toy or loose object",
    "decision_cord": "cord or cable",
    "decision_clear": "The face is free and nothing stands out.",
    "decision_not_visible": "No child can be seen in the bed.",
    "decision_caregiver_present": "Someone is with the child.",
    "state_empty": "not in bed",
    "state_asleep": "asleep",
    "state_restless": "restless",
    "state_awake": "awake",
    "state_crying": "crying",
    "state_attended": "someone is with the child",
    "state_unknown": "unknown (signal unusable)",
    "quick": "{child}: {state}.",
    "quick_alert": " Active alert: {alert}.",
    "quick_asleep": " Asleep for {minutes} min.",
    "quick_ai": " {reason}",
    "quick_problems": " Monitoring problems: {problems}.",
    "report": (
        "{child}: slept {hours} h {minutes} min since the evening, woke {wakeups} time(s), "
        "cried {cried} min, longest stretch {longest} min."
    ),
    "report_none": "{child}: no sleep recorded since the evening.",
    "report_coughs": " Coughing heard {coughs} time(s).",
    "awake_note": "{child} is awake but calm.",
    "tired_note": "{child} has been awake for {minutes} min. The usual wake window at this age begins now; watch for yawning, rubbing eyes or looking away.",
    "phone_battery": "This phone has {percent} % battery left. Charge it, so that alerts for {child} reach you.",
    "auto_arm_schedule": "Monitoring of {child} is on (schedule).",
    "auto_arm_in_bed": "Monitoring of {child} is on: in bed.",
    "auto_arm_crying": "Monitoring of {child} is on: crying.",
    "auto_arm_bed_unknown": "Monitoring of {child} is on to be safe: the bed sensor does not say whether the bed is empty.",
    "auto_arm_child_up": "Monitoring of {child} is off: the scheduled time is over and {child} is up.",
    "auto_arm_bed_empty": "Monitoring of {child} is off: the bed has been empty for a while.",
    "auto_arm_privacy": "Monitoring of {child} should start now, but privacy mode is on: NOTHING is being monitored. Switch privacy mode off.",
    "auto_arm_no_bed_sensor": "The active sleep place has no sensor that tells whether the child is in bed. Choose “By schedule” instead, or add a bed sensor to the sleep place.",
    "morning_title": "Good morning. ",
    "morning_coughs": " The {nights} nights before: {mean} on average.",
    "morning_rate": " Average {name} while asleep: {value} per minute (own average {mean}).",
    "morning_rate_new": " Average {name} while asleep: {value} per minute (too few nights yet for an own average).",
    "morning_breath": "breathing rate",
    "morning_heart": "heart rate",
    "morning_high": " That is clearly above {child}'s own average. A warm room, a cold or a fever can cause it. CheckBaby is not a medical device; if you are worried, ask your paediatrician.",
    "function_test_started": (
        "Function test running for {minutes} min. 1) A critical test alert is on its way: answer it on the phone"
        " with “Seen”. 2) Play a recording of a crying baby next to the camera until it is detected."
        " The result follows here."
    ),
    "function_test_passed": "{child}: function test passed.",
    "function_test_failed": "{child}: function test NOT passed. Check the steps marked ✗.",
    "function_test_step_sound": "Sound reaches CheckBaby",
    "function_test_step_crying": "Crying is detected",
    "function_test_step_push_seen": "Test alert answered with “Seen”",
    "function_test_step_no_problems": "No monitoring problem",
    "report_vital": " {source}: usable reading for {percent} % of the sleep, {dropouts} dropout(s), longest {longest} min.",
    "report_hints": " Breathing-movement hints: {hints}, of them {shadow} only recorded (shadow mode).",
    "vital_radar": "Radar",
    "vital_video": "Vital engine",
}

_DE: dict[str, str] = {
    **VIEW_DE,
    "settings_title": "CheckBaby · Einstellungen prüfen (Eintrag …{entry})",
    "settings_review": (
        "CheckBaby konnte diese Einstellungen nicht wie gespeichert laden oder ihre Prüfung steht noch aus. "
        "Prüfe und setze sie vor der Nutzung einzeln in [CheckBaby](/config/integrations/integration/checkbaby). "
        "Kontrolliere zuerst Überwachung und Privatsphäre. Der Privatsphärenmodus pausiert die Überwachung "
        "und sperrt die Bildübertragung an die KI.\n\n{fields}"
    ),
    "setting_rejected": (
        "Einstellung unverändert. Prüfe Datentyp und Wertebereich. Die Untergrenze darf die Obergrenze nicht überschreiten."
    ),
    "place_rejected": "Beantworte zuerst den aktiven Alarm und wähle dann einen der Schlafplätze.",
    "title_critical": "ALARM · {child}",
    "title_warning": "CheckBaby · {child}",
    "crying_warning": "{child} weint ({seconds} s).",
    "crying_critical": "{child} weint seit mehreren Minuten und niemand hat reagiert.",
    "no_breathing": "Keine Atembewegung bei {child} erkannt. Bitte sofort nachsehen.",
    "airway_risk": "Mögliches Risiko für die Atemwege bei {child}: {reason}",
    "prone_position": "{child} liegt möglicherweise auf dem Bauch: {reason}",
    "standing": "{child} steht im Bett: {reason}",
    "hazard": "Lose Gegenstände im Bett von {child}: {hazards}",
    "camera_view": "Der Kamerablick auf das Bett von {child} ist verdeckt oder zu dunkel.",
    "left_bed": "{child} hat das Bett verlassen.",
    "bed_empty_unseen": "{child}: Das Bett meldet leer, aber niemand wurde beim Kind gesehen. Schau nach dem Kind und dem Bett-Sensor.",
    "pet_in_bed": "Ein Haustier ist im Bett von {child}.",
    "climate": "Im Zimmer sind es {temperature} °C, außerhalb des eingestellten Bereichs.",
    "humidity": "Die Luftfeuchte im Zimmer liegt bei {humidity} %, außerhalb des eingestellten Bereichs. Nicht dringend; lüften oder befeuchten, wenn es passt.",
    "smoke": "Rauch- oder CO-Alarm bei {child}!",
    "monitoring_failure_warning": "Die Überwachung von {child} ist gestört: {problems}.",
    "monitoring_failure_critical": "Die Überwachung von {child} ist seit über 5 Minuten ausgefallen: {problems}.",
    "internet_down": "Kein Internet: Alarme erreichen dich nur über lokale Kanäle.",
    "interruption": "Die Überwachung von {child} war {minutes} min unterbrochen.",
    "test": "Testalarm. Mit „Gesehen“ beenden.",
    "setup_test": "Das ist ein Test. So klingt ein Alarm, auch bei stummem Handy. Geh zurück zur Einrichtung und sag, ob er angekommen ist.",
    "default_place": "Kinderbett",
    "stopping": "Home Assistant wird beendet. {child} wird nicht überwacht, bis es wieder läuft.",
    "action_ack": "Gesehen",
    "action_snooze": "5 min Ruhe",
    "action_live": "Live",
    "problem_mqtt": "MQTT getrennt",
    "problem_frigate": "Frigate offline",
    "problem_audio_level": "kein Ton von der Kamera",
    "problem_microphone": "Mikrofonsignal flach",
    "problem_camera": "Kamera nicht verfügbar",
    "problem_engine": "Vital-Engine offline",
    "problem_engine_simulated": "Simulierte Videoquelle von der Überwachung ausgeschlossen",
    "problem_radar_disagreement": "Radar und Bettbelegung widersprechen sich",
    "problem_caregiver_stale": "Anwesenheit einer Betreuungsperson prüfen",
    "problem_motion_stale": "Bewegungsmeldung prüfen",
    "problem_crying_stale": "Weinerkennung prüfen",
    "problem_vital_sensor": "Radarsensor nicht verfügbar",
    "problem_distance_sensor": "Radar-Abstand nicht verfügbar",
    "problem_door_sensor": "Türkontakt nicht verfügbar",
    "problem_presence_sensor": "Bettbelegungssensor nicht verfügbar",
    "problem_motion_sensor": "Bewegungssensor nicht verfügbar",
    "problem_temperature_sensor": "Raumtemperatur nicht verfügbar",
    "problem_humidity_sensor": "Luftfeuchte nicht verfügbar",
    "problem_internet_sensor": "Internet-Sensor nicht verfügbar",
    "problem_breathing_unjudged": "Atembewegung nicht beurteilbar",
    "problem_breathing_patchy": "Atembewegung nur ab und zu beurteilbar",
    "problem_smoke_sensor": "Rauchmelder nicht verfügbar",
    "problem_notify": "ein Benachrichtigungsziel fehlt",
    "problem_sleep_place": "kein Schlafplatz aktiv",
    "problem_cry_sensor": "Wein-Sensor nicht verfügbar",
    "problem_local_alarm": "lokaler Alarm nicht erreichbar",
    "delivery_sent": "Gesendet an: {names}.",
    "delivery_failed": (
        "NICHT gesendet an: {names}. Öffne die Optionen von CheckBaby und prüfe „Wer benachrichtigt wird“."
    ),
    "delivery_none": "Es ist kein Handy gewählt, deshalb wurde kein Push gesendet.",
    "delivery_local": "Lokaler Alarm: {names}. Er schaltet nach einer Minute ohne „Gesehen“ ein.",
    "delivery_local_down": "Lokaler Alarm NICHT erreichbar: {names}.",
    "delivery_no_local": "Es ist kein lokaler Alarm eingerichtet.",
    "delivery_hint": (
        "Nichts auf dem Handy? Prüfe, ob die Home-Assistant-App Mitteilungen senden darf, "
        "und unter iOS, ob kritische Hinweise erlaubt sind."
    ),
    "ai_result": "{verdict} ({confidence} % sicher). {reason}",
    "ai_verdict_ok": "Sieht gut aus",
    "ai_verdict_attention": "Einen Blick wert",
    "ai_verdict_warning": "Bitte nachsehen",
    "ai_verdict_critical": "Mögliche Gefahr",
    "ai_off_none": "Kein KI-Check: Es ist keine KI eingerichtet. Öffne die Optionen von CheckBaby, „KI-Bewertung“.",
    "ai_off_consent": (
        "Kein KI-Check: In den Optionen unter „KI-Bewertung“ ist nicht bestätigt, dass Bilder gesendet werden dürfen."
    ),
    "ai_off_privacy": "Kein KI-Check: Der Privatmodus ist an, deshalb verlässt kein Bild das Haus.",
    "ai_off_camera": "Kein KI-Check: Der aktive Schlafplatz hat keine Kamera-Entität.",
    "ai_off_busy": "Es läuft bereits ein KI-Check.",
    "ai_dropped": "Der KI-Check wurde abgebrochen, weil inzwischen der Schlafplatz oder eine Einstellung geändert wurde.",
    "ai_failed": "Die KI hat keine brauchbare Antwort gegeben: {error}",
    # What a decision model found, one sentence each.
    "openrouter_401": "OpenRouter nimmt den Schlüssel nicht an. Trag ihn in den Optionen unter „KI-Bewertung“ neu ein.",
    "openrouter_402": "Das Guthaben bei OpenRouter ist aufgebraucht.",
    "openrouter_403": "OpenRouter hat die Anfrage abgelehnt. Schau dort nach, ob der Schlüssel sein Ausgabenlimit erreicht hat oder eine Regel deines Kontos das Modell sperrt.",
    "openrouter_429": "OpenRouter hatte zu viele Anfragen; die nächste Prüfung versucht es wieder.",
    "decision_view": "Die Kamera zeigt das Bett nicht deutlich genug.",
    "decision_airway_likely": "Etwas scheint Nase oder Mund zu bedecken.",
    "decision_airway_possible": "Nase oder Mund könnten bedeckt sein.",
    "decision_face": "Das Gesicht ist nicht zu sehen.",
    "decision_prone": "Das Kind scheint auf dem Bauch zu liegen.",
    "decision_standing": "Das Kind scheint zu stehen.",
    "decision_position": "Wie das Kind liegt, ist nicht zu erkennen.",
    "decision_objects": "Im Bett: {names}.",
    "decision_blanket": "lose Decke",
    "decision_pillow": "Kissen oder Nestchen",
    "decision_toy": "Kuscheltier oder loser Gegenstand",
    "decision_cord": "Schnur oder Kabel",
    "decision_clear": "Das Gesicht ist frei und nichts fällt auf.",
    "decision_not_visible": "Im Bett ist kein Kind zu sehen.",
    "decision_caregiver_present": "Jemand ist beim Kind.",
    "state_empty": "nicht im Bett",
    "state_asleep": "schläft",
    "state_restless": "unruhig",
    "state_awake": "wach",
    "state_crying": "weint",
    "state_attended": "jemand ist beim Kind",
    "state_unknown": "unbekannt (Signal unbrauchbar)",
    "quick": "{child}: {state}.",
    "quick_alert": " Aktiver Alarm: {alert}.",
    "quick_asleep": " Schläft seit {minutes} min.",
    "quick_ai": " {reason}",
    "quick_problems": " Störungen: {problems}.",
    "report": (
        "{child}: seit dem Abend {hours} h {minutes} min geschlafen, {wakeups}-mal aufgewacht, "
        "{cried} min geweint, längster Schlaf am Stück {longest} min."
    ),
    "report_none": "{child}: seit dem Abend kein Schlaf aufgezeichnet.",
    "report_coughs": " {coughs}-mal Husten gehört.",
    "awake_note": "{child} ist wach, aber ruhig.",
    "tired_note": "{child} ist seit {minutes} min wach. Das übliche Wachfenster in diesem Alter beginnt jetzt; achte auf Gähnen, Augenreiben oder Wegschauen.",
    "phone_battery": "Dieses Handy hat noch {percent} % Akku. Lade es, damit Alarme für {child} dich erreichen.",
    "auto_arm_schedule": "Die Überwachung von {child} ist an (Zeitplan).",
    "auto_arm_in_bed": "Die Überwachung von {child} ist an: Das Kind liegt im Bett.",
    "auto_arm_crying": "Die Überwachung von {child} ist an: Weinen erkannt.",
    "auto_arm_bed_unknown": "Die Überwachung von {child} ist vorsichtshalber an: Der Bettsensor sagt nicht, ob das Bett leer ist.",
    "auto_arm_child_up": "Die Überwachung von {child} ist aus: Die geplante Zeit ist vorbei und {child} ist wach.",
    "auto_arm_bed_empty": "Die Überwachung von {child} ist aus: Das Bett ist schon eine Weile leer.",
    "auto_arm_privacy": "Die Überwachung von {child} sollte jetzt starten, aber der Privatmodus ist an: Es wird NICHTS überwacht. Schalte den Privatmodus aus.",
    "auto_arm_no_bed_sensor": "Der aktive Schlafplatz hat keinen Sensor, der sagt, ob das Kind im Bett liegt. Wähle stattdessen „Nach Zeitplan“ oder ergänze am Schlafplatz einen Bettsensor.",
    "morning_title": "Guten Morgen. ",
    "morning_coughs": " In den {nights} Nächten davor im Schnitt {mean}-mal.",
    "morning_rate": " Mittlere {name} im Schlaf: {value} pro Minute (eigener Schnitt {mean}).",
    "morning_rate_new": " Mittlere {name} im Schlaf: {value} pro Minute (noch zu wenige Nächte für einen eigenen Schnitt).",
    "morning_breath": "Atemfrequenz",
    "morning_heart": "Herzfrequenz",
    "morning_high": " Das liegt deutlich über dem eigenen Schnitt von {child}. Das kann an einem warmen Zimmer, einer Erkältung oder Fieber liegen. CheckBaby ist kein Medizinprodukt; wenn du dir Sorgen machst, frag die Kinderärztin oder den Kinderarzt.",
    "function_test_started": (
        "Funktionstest läuft {minutes} min. 1) Ein kritischer Testalarm ist unterwegs: Beantworte ihn auf dem Handy"
        " mit „Gesehen“. 2) Spiel neben der Kamera eine Aufnahme eines weinenden Babys ab, bis sie erkannt wird."
        " Das Ergebnis erscheint hier."
    ),
    "function_test_passed": "{child}: Funktionstest bestanden.",
    "function_test_failed": "{child}: Funktionstest NICHT bestanden. Prüfe die mit ✗ markierten Schritte.",
    "function_test_step_sound": "Ton kommt bei CheckBaby an",
    "function_test_step_crying": "Weinen wird erkannt",
    "function_test_step_push_seen": "Testalarm mit „Gesehen“ beantwortet",
    "function_test_step_no_problems": "Keine Störung der Überwachung",
    "report_vital": " {source}: brauchbarer Messwert während {percent} % des Schlafs, {dropouts} Aussetzer, längster {longest} min.",
    "report_hints": " Atembewegungs-Hinweise: {hints}, davon {shadow} nur aufgezeichnet (Schattenmodus).",
    "vital_radar": "Radar",
    "vital_video": "Vital-Engine",
}

_TEXTS = {"en": _EN, "de": _DE}


def text(language: str, key: str, **values: Any) -> str:
    """Return a text in the given language, English if the language is unknown."""
    table = _TEXTS.get(language.split("-")[0].lower(), _EN)
    return table.get(key, _EN[key]).format(**values)


def problem_names(language: str, problems: list[str] | tuple[str, ...]) -> str:
    """Readable list of monitoring problems."""
    names = [text(language, f"problem_{name}") if f"problem_{name}" in _EN else name for name in problems]
    return ", ".join(names)


def problem_fix(language: str, problem: str) -> str:
    """What somebody without technical knowledge can do about a fault."""
    key = f"fix_{problem}"
    return text(language, key if key in _EN else "fix_other")


def duration_text(language: str, seconds: float) -> str:
    """A time span the way people say it."""
    minutes = max(0, int(seconds // 60))
    if minutes >= 60:
        return text(language, "duration_hours", hours=minutes // 60, minutes=minutes % 60)
    return text(language, "duration_minute" if minutes == 1 else "duration_minutes", minutes=minutes)


def function_test_text(language: str, child: str, result: dict[str, Any]) -> str:
    """The result of a function test: a verdict and one line per step (✓ passed, ✗ failed, – not applicable)."""
    lines = [text(language, "function_test_passed" if result["passed"] else "function_test_failed", child=child)]
    marks = {True: "✓", False: "✗", None: "–"}
    for step, value in result["steps"].items():
        lines.append(f"{marks[value]} {text(language, f'function_test_step_{step}')}")
    return "\n".join(lines)


def auto_arm_text(language: str, child: str, action: ArmAction, *, privacy: bool) -> str:
    """Say that Monitoring switched by itself, and why."""
    return text(language, "auto_arm_privacy" if privacy else f"auto_arm_{action.reason.value}", child=child)


def state_name(language: str, state: ChildState) -> str:
    """Readable child state."""
    return text(language, f"state_{state.value}")


def alert_message(language: str, child: str, kind: AlertKind, level: AlertLevel, detail: dict[str, Any]) -> str:
    """The sentence a notification carries."""
    key = kind.value
    if kind in (AlertKind.CRYING, AlertKind.MONITORING_FAILURE):
        key += "_critical" if level is AlertLevel.CRITICAL else "_warning"
    seconds = detail.get("seconds", 0)
    return text(
        language,
        key,
        child=child,
        seconds=seconds,
        minutes=max(1, round(float(seconds) / 60)),
        reason=detail.get("reason", ""),
        hazards=", ".join(detail.get("hazards", [])),
        temperature=detail.get("temperature", "?"),
        humidity=detail.get("humidity", "?"),
        problems=problem_names(language, detail.get("problems", [])),
    ).strip()


def alert_title(language: str, child: str, level: AlertLevel) -> str:
    """The notification title."""
    key = "title_critical" if level is AlertLevel.CRITICAL else "title_warning"
    return text(language, key, child=child)


def delivery_report(
    language: str, *, sent: list[str], failed: list[str], local: list[str], local_down: list[str]
) -> str:
    """Where a test alert went, so that a silent phone is not a riddle."""
    lines = []
    if sent:
        lines.append(text(language, "delivery_sent", names=", ".join(sent)))
    if failed:
        lines.append(text(language, "delivery_failed", names=", ".join(failed)))
    if not sent and not failed:
        lines.append(text(language, "delivery_none"))
    reachable = [name for name in local if name not in local_down]
    if reachable:
        lines.append(text(language, "delivery_local", names=", ".join(reachable)))
    if local_down:
        lines.append(text(language, "delivery_local_down", names=", ".join(local_down)))
    if not local:
        lines.append(text(language, "delivery_no_local"))
    if sent:
        lines.append(text(language, "delivery_hint"))
    return "\n".join(lines)


def assessment_text(language: str, verdict: str, confidence: float, reason: str) -> str:
    """What the AI said, in one sentence."""
    key = f"ai_verdict_{verdict}"
    return text(
        language,
        "ai_result",
        verdict=text(language, key) if key in _EN else verdict,
        confidence=round(confidence * 100),
        reason=reason,
    ).strip()
