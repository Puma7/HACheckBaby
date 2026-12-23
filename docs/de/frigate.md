# Frigate

[English version](../en/frigate.md) · [Zurück zur Übersicht](README.md)

Frigate hört und sieht: Es erkennt Weinen im Ton der Kamera, misst den Geräuschpegel und erkennt Bewegung. CheckBaby verarbeitet selbst weder Ton noch Bild. Es abonniert, was Frigate per MQTT veröffentlicht, und entscheidet, was das für das Kind bedeutet.

Die MQTT-Themen unten sind die aus dem Code. Sie folgen der Frigate-Dokumentation und wurden im Dezember 2026 mit dem Quelltext von Frigate 0.16.4, 0.17.2 und 0.18.4 verglichen, aber noch nicht an einem laufenden Frigate überprüft. Veröffentlicht deine Frigate-Version etwas anderes, meldet CheckBaby eine Störung der Überwachung, statt still zu bleiben. Thema und Nutzlast, die du dann siehst, sind die wichtigste Angabe für einen Fehlerbericht.

## Was CheckBaby liest

`<präfix>` ist das MQTT-Präfix von Frigate. Der Standard ist `frigate`; wenn du in Frigate `topic_prefix` geändert hast, trage denselben Wert in CheckBaby unter **Konfigurieren → Weitere Geräte und Einstellungen → MQTT-Präfix von Frigate** ein. `<kamera>` ist der **Name der Frigate-Kamera** des aktiven Schlafplatzes, `<zone>` dessen **Frigate-Zone des Bettes**.

| Thema | Erwartete Nutzlast | Was CheckBaby damit macht |
|---|---|---|
| `<präfix>/available` | `online`; alles andere zählt als offline | Ausfallüberwachung: Frigate läuft. |
| `<präfix>/<kamera>/audio/crying` | `ON` / `OFF` | Weinen ist zu hören. |
| `<präfix>/<kamera>/audio/yell` *(und `…/scream`)* | `ON` / `OFF` | Schreien ist zu hören. Frigates Standard-Audiokarte nennt Schreien `yell`; `scream` wird für eigene Karten weiter mitgehört. Es zählt wie Weinen, mit kürzerer Bestätigungszeit. |
| `<präfix>/<kamera>/audio/cough` | `ON` / `OFF` | Husten. Jeder Wechsel auf `ON` zählt als ein Hustenanfall für den Sensor „Husten heute Nacht“ und den Nachtbericht. Löst nie einen Alarm aus. |
| `<präfix>/<kamera>/audio/dBFS` | eine Zahl | Geräuschpegel. Speist den Pegelsensor, den gelernten Grundpegel und „laut“. Exakt `0.0` dBFS (Frigates Wert bei digitaler Stille / stummem Mikrofon) zählt nicht als laut, löst aber nach zehn Minuten `microphone` aus. Zugleich der Beleg für die Ausfallüberwachung, dass Ton ankommt. |
| `<präfix>/<kamera>/status/audio`, `<präfix>/<kamera>/audio/state` | `online` / `offline` / `disabled`, `ON` / `OFF` | Optional (ab Frigate 0.17): meldet `audio_level` sofort als gestört, sobald die Audio-Pipeline offline geht oder abgeschaltet wird. Für die Entwarnung braucht es weiterhin echte `dBFS`-Werte. Frigate sagt nur einmal `online`; wurde das verpasst, beenden auch zehn Sekunden mit echten `dBFS`-Werten die Störung. |
| `<präfix>/audio_detections` | JSON: was gerade zu hören ist, je Kamera | Optional (ab Frigate 0.17): die Antwort auf `<präfix>/onConnect`. Sie kann Weinen oder Schreien nur hinzufügen, nie beenden. |
| `<präfix>/<kamera>/motion` | `ON` / `OFF` | Bewegung im Bild. |
| `<präfix>/<kamera>/person` | eine Anzahl | Nur wenn „Eine von der Kamera erkannte Person zählt als Betreuung" an ist: Eine Anzahl über null heißt, jemand ist beim Kind. |
| `<präfix>/<zone>/cat`, `<präfix>/<zone>/dog` | eine Anzahl | Nur wenn eine Bett-Zone gesetzt ist: Eine Anzahl über null löst die Warnung „Haustier im Bett" aus. |

**CheckBaby sendet eine einzige Nachricht:** eine leere an `<präfix>/onConnect`, immer wenn Frigate `online` meldet oder Home Assistant sich verbindet. Frigate ab 0.17 antwortet mit dem, was es in diesem Moment hört. So ist auch Weinen bekannt, das begann, während Home Assistant oder die Verbindung weg war. Frigate 0.16 antwortet darauf nicht; dort fällt solches Weinen erst auf, wenn Frigate es neu meldet. Der gestiegene Geräuschpegel zählt trotzdem als „laut“.

**Wenn Frigate neu startet oder die Verbindung verliert,** vergisst CheckBaby, dass jemand weint, sich bewegt oder im Bett ist, bis Frigate es wieder meldet. Ein Alarm, auf den niemand reagiert hat, bleibt bestehen. „Haustier im Bett“ endet dann, wenn jemand auf „Gesehen“ tippt oder Frigate das Bett eine Minute lang als leer gemeldet hat: Direkt nach dem Start meldet Frigate ein leeres Bett, bevor es hingesehen hat.

Nutzlasten, die sich nicht lesen lassen (keine Zahl, wo eine Zahl erwartet wird), werden ignoriert.

CheckBaby liest **nicht**: andere Audio-Labels wie `speech` oder `bark`, `audio/rms`, `frigate/events`, `frigate/reviews`, Schnappschüsse oder Clips. Das Bild in einer Benachrichtigung kommt von der Kamera-Entität in Home Assistant, nicht von Frigate.

Abonniert wird nur der aktive Schlafplatz. Wenn du den Schlafplatz wechselst, beendet CheckBaby die alten Abonnements und abonniert die neue Kamera.

## Wofür Frigate eingerichtet sein muss

Ein Beispiel liegt in [`docs/examples/frigate-camera.yaml`](../examples/frigate-camera.yaml). Worauf es ankommt:

1. **MQTT ist in Frigate eingeschaltet** und nutzt denselben Broker wie Home Assistant.
2. **Der Kamerastream enthält Ton**, und ein Eingang der Kamera hat die Rolle `audio`. Viele günstige Kameras liefern RTSP ohne Ton; siehe [Hardware](hardware.md).
3. **Die Audio-Erkennung ist für die Kamera eingeschaltet**, und **`listen` enthält `crying` und `yell`**. Frigates Standardliste (`bark`, `fire_alarm`, `speech`, `yell`) enthält `crying` nicht; ohne `crying` meldet Frigate also nie Weinen. Ein eigenes Label `scream` existiert in Frigates Standard-Audiomodell nicht – Schreien fällt unter `yell`.
4. **Die Bewegungserkennung läuft** für die Kamera, damit `<kamera>/motion` veröffentlicht wird.
5. Optional, für die Haustier-Warnung: Frigate verfolgt `cat` und `dog`, und eine Zone deckt das Bett ab. Trage den Namen der Zone im Schlafplatz ein.
6. Optional, für die Husten-Zählung: `cough` in `listen` aufnehmen. Das Label kommt aus Frigates Audiomodell; wie zuverlässig es ein Baby husten hört, ist nicht gemessen.
7. Optional, für „Person zählt als Betreuung": Frigate verfolgt `person`. Lass die Option aus, wenn Frigate das Kind selbst als Person erkennt. Sonst würde das Kind als seine eigene Betreuung zählen, und die Alarme würden pausieren.

Frigates eigene Schwellen (`min_volume`, der `threshold` je Label, `max_not_heard`) entscheiden, wann `crying` auf `ON` und wieder auf `OFF` geht. CheckBaby legt danach seine eigenen Zeiten darüber, siehe [So funktioniert es](how-it-works.md).

Aufzeichnung und Aufbewahrung bleiben bei Frigate. Für eine Kamera in deinem eigenen Schlafzimmer überlege, nichts oder nur kurz aufzuzeichnen; siehe [Sicherheit und Datenschutz](safety-and-privacy.md).

## Was die Ausfallüberwachung von Frigate erwartet

Solange ein Schlafplatz eine Frigate-Kamera nutzt, werden diese Quellen überwacht. Jede, die ausfällt, erscheint mit ihrem Namen im Sensor **Störungen der Überwachung**:

| Störung | Bedeutung |
|---|---|
| `mqtt` | Die MQTT-Integration ist nicht geladen oder nicht mit dem Broker verbunden. |
| `frigate` | `<präfix>/available` meldet nicht `online`, oder dort kam in den zwei Minuten nach dem Start nichts an. |
| `audio_level` | Auf `<kamera>/audio/dBFS` kam länger als 60 Sekunden kein Geräuschpegel an, oder Frigate meldete `status/audio` `offline`/`disabled` bzw. `audio/state` `OFF`. |
| `microphone` | Pegel kommen aus Frigate an, aber der Wert hat sich zehn Minuten lang überhaupt nicht verändert. Das deutet auf ein totes Mikrofon oder einen stummgeschalteten Stream hin. |

`mqtt`, `frigate` und `audio_level` sind Kernquellen. Solange eine davon gestört ist, weiß CheckBaby nicht, wie es dem Kind geht, und der Zustand zeigt „Unbekannt" statt „Schläft".

## Das Bett mit der Zustandsklassifikation erkennen (ab Frigate 0.17)

Frigate kann ab Version 0.17 ein kleines eigenes Bildmodell auf einen festen Ausschnitt des Kamerabilds trainieren ([State Classification](https://docs.frigate.video/configuration/custom_classification/state_classification)). Es läuft lokal auf dem Prozessor, braucht eine CPU mit AVX und AVX2 und zum Trainieren einmal Internet für die Grundgewichte. Damit bekommt CheckBaby eine Bett-Präsenz aus der Kamera, ohne Cloud und ohne KI-Aufruf.

1. In Frigate unter **Classification** ein Modell anlegen, zum Beispiel `bett`, mit Klassen wie `leer`, `baby_im_bett` und `erwachsener`. Den Ausschnitt eng um die Matratze ziehen.
2. Beispielbilder zuordnen. Frigate rät zu abwechslungsreichen Bildern statt vieler fast gleicher: Tag und Nacht (Infrarot), mit und ohne Decke, Puppe in verschiedenen Lagen, leeres Bett mit Kuscheltier.
3. Frigate veröffentlicht den Zustand auf `frigate/<kamera>/classification/<modell>`, nur bei einer Änderung; die Frigate-Integration macht daraus einen Sensor.
4. In CheckBaby diesen Sensor im Schlafplatz unter **Präsenzsensor für das Bett** eintragen, unter **Zustände für „im Bett“** z. B. `baby_im_bett` und unter **Zustände für „Bett leer“** z. B. `leer`. Groß- und Kleinschreibung zählt nicht.

Was dabei gilt:

- Jeder Zustand, der in keiner Liste steht (hier `erwachsener`), macht das Bett **unbekannt, nicht leer**. Ein Erwachsener am Bett soll keine Alarme abschalten. Das gilt auch, wenn ein Radar-Abstand gleichzeitig „außerhalb des Betts“ meldet.
- Trag `erwachsener` außerdem unter **Zustände für „jemand ist beim Kind“** ein: CheckBaby behandelt das dann wie eine offene Tür (Zustand „Betreut“), und wenn das Kind danach herausgenommen wird, kommt keine Warnung „Bett leer, niemand gesehen“.
- „Bett leer“ pausiert die Alarme, die das Kind betreffen (der Zustand wird „Nicht im Bett“). Ein Modell, das ein Kind unter einer Decke für ein leeres Bett hält, ist deshalb gefährlich. Trag die Liste für „Bett leer“ erst ein, wenn das Modell ein paar Tage und Nächte lang richtig lag; bis dahin genügt es, den Sensor im Dashboard mitlaufen zu lassen.
- Frigate meldet nur Änderungen. Ein festhängender Klassifikator kann wie echte Betreuung aussehen. Nach 30 Minuten durchgehend gemeldeter Betreuung zeigt CheckBaby `caregiver_stale` und wertet Weinen wieder aus. Bei 30 Minuten durchgehender Bewegung erscheint `motion_stale`, bei 30 Minuten ununterbrochen gemeldetem Weinen oder Schreien `crying_stale`; ab dann schließen sie den Atembewegungs-Hinweis nicht mehr aus. Prüfe in beiden Fällen Kind und Sensor, auch während echter Betreuung. Geht Frigate offline oder bricht MQTT ab, verwirft CheckBaby gespeicherte Frigate-Meldungen zu Personen, Bewegung, Weinen, Schreien, Tieren und Husten, weil die Aus-Meldung verloren gegangen sein kann.
- Das Labor und die Tests prüfen nur, wie CheckBaby die Zustände liest, nicht ein echtes Frigate-Modell.

## Ohne Frigate (Entitäten oder reiner Radar-Betrieb)

Ein Schlafplatz funktioniert auch ganz ohne Frigate – entweder mit eigenen Ton-/Bewegungs-Entitäten **oder im reinen Radar-Betrieb** (ohne Kamera und Mikrofon). Lass **Name der Frigate-Kamera** leer und fülle mindestens eine dieser Quellen aus:

| Feld | Entität | Hinweise |
|---|---|---|
| Wein-Sensor | ein Binärsensor | Optional, wenn eine Vitalquelle eingetragen ist. An, solange das Kind weint, zum Beispiel die Wein-Erkennung der Kamera selbst. |
| Bewegungssensor | ein Binärsensor | Optional. An, solange sich etwas bewegt. |
| Geräuschpegel-Sensor | ein Sensor mit Zahlenwert | Optional. Er wird mit dem gelernten Grundpegel plus einem Abstand in dB verglichen, sollte also ein Pegel in dB sein. |
| Vitalstatus- oder Atemraten-Sensor (Radar) | Sensor | Ermöglicht reinen Radar-Betrieb ohne Tonquelle; fällt das Radar aus, wird `vital_sensor` zur Kernstörung und der Zustand „Unbekannt“. |

CheckBaby liest diese Entitäten alle zwei Sekunden und bei Änderungen am Wein-, Bewegungs- oder Vitalstatus-Sensor. Bei zugeordnetem Radar-Heartbeat löst dessen Änderung die Radar-Abfrage aus. Ein nicht verfügbarer Wein-Sensor führt zu `cry_sensor`. Im reinen Radar-Betrieb braucht CheckBaby eine aktuelle Radarmeldung. Bei Ausfall einer Kernquelle wechselt der Zustand zu „Unbekannt“.

Ein Pegelsensor darf denselben Wert wiederholt melden. CheckBaby benötigt eine endliche Zahl und eine Meldung innerhalb von 60 Sekunden. Meldet der Sensor nur Änderungen und bleibt es länger ruhig, erscheint `audio_level`. Prüfe, ob `last_reported` in Home Assistant fortschreitet. Die Prüfung auf ein stummes Mikrofon (`microphone`) gilt nur für Frigate.

Ohne Frigate gibt es kein Schrei-Signal, keine Haustier-Warnung und kein „Person zählt als Betreuung".

**Frigate hat Vorrang.** Sobald ein Schlafplatz den Namen einer Frigate-Kamera hat, werden sein Wein-Sensor, sein Bewegungssensor und sein Geräuschpegel-Sensor ignoriert; Weinen, Bewegung und Pegel kommen dann nur aus Frigate.
