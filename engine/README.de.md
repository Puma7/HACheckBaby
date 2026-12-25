# CheckBaby Vital-Engine

[English version](README.md)

Ein kleiner eigenständiger Prozess, der einen niedrig aufgelösten RTSP-Sub-Stream (von go2rtc) beobachtet, in einer definierten Bildregion nach atemähnlichen Mikrobewegungen sucht und die Ergebnisse per MQTT veröffentlicht. Die CheckBaby-Integration in Home Assistant wertet diese Nachrichten aus.

**Dies ist ein Atembewegungs-Hinweis, kein medizinischer Monitor.** Er kann den plötzlichen Kindstod (SIDS) weder erkennen noch verhindern, kann Ereignisse übersehen und Fehlhinweise auslösen. Halte dich weiterhin an die Regeln für sicheren Babyschlaf und betreibe ein einfaches Audio-Babyphone als Rückfallebene. Die Schwellwerte in diesem Verzeichnis wurden ausschließlich an synthetischen Daten abgestimmt; eine Abstimmung an echten Aufnahmen steht noch aus. Jeder auf diesem Signal basierende Alarm ist in der Integration standardmäßig hinter dem „Schattenmodus" gesperrt (nur protokollieren, mindestens zwei Wochen auswerten, dann entscheiden).

## Was sie tut

- Liest den Stream mit PyAV in der Bildrate der Kamera, wandelt in Graustufen um, schneidet die Zielregion (ROI) aus und verkleinert sie auf ca. 64 Pixel Breite.
- Teilt das Bild in 8 × 8 Blöcke und verfolgt die Helligkeit jedes Blocks relativ zur mittleren Helligkeit der gesamten Region. Eine Brustbewegung im Subpixelbereich erzeugt eine kleine periodische Änderung in Blöcken mit Kanten oder Falten.
- Analysiert ca. einmal pro Sekunde die letzten 12 bis 25 Sekunden: Trendbereinigung, Hann-Fenster, FFT pro Block, gemitteltes Spektrum über die Blöcke, stärkste Komponente zwischen 0,3 und 1,5 Hz (18 bis 90 Atemzüge/min). Die Konfidenz gibt an, wie klar diese Komponente über dem Rauschboden liegt.
- Misst getrennt Grobbewegung: mittlere Blockänderung über eine halbe Sekunde. Kräftige Atmung kann diese Schwelle allein überschreiten. Sie zählt nicht als Grobbewegung, solange sie einen Rhythmus im Band hat und jedes Drittel der letzten 12 s innerhalb der Positionen der beiden anderen bleibt. Wurde kräftige Atmung erkannt, ist das Verlassen dieser Positionen Grobbewegung, auch wenn es langsam geschieht.
- Meldet genau einen von vier Zuständen — strikt nach dem Grundsatz: fehlende oder unbrauchbare Daten sind immer `unusable`, niemals `no_motion`.

## Was sie nicht tut

- Keine medizinische Messung, kein Sauerstoff, keine Herzfrequenz, keine Apnoe-Diagnose.
- Keine Eulerian Video Magnification, keine Posen- oder Gesichtserkennung, keine automatische Platzierung der Zielregion. Die Engine weiß nicht, ob ein Kind im Bild liegt; die Präsenz muss aus anderen Quellen kommen (Frigate-Zonen oder Bettradar in der Integration).
- Keine Aufzeichnung. Einzelbilder werden im Arbeitsspeicher analysiert und sofort verworfen. Außer den MQTT-Nachrichten wird nichts versendet.
- Keine Alarmlogik. Ob und wann alarmiert wird, entscheidet ausschließlich die Integration.

## MQTT-Schnittstelle

Aktualisiere Integration und Engine zusammen und synchronisiere beide Systemuhren. Ab Engine 0.2 ist das Feld `synthetic` Pflicht. Ältere Engines können die Live-Überwachung mit diesem Format nicht aktivieren. Das Präfix `checkbaby/engine` ist fest. Die ID enthält 1–64 ASCII-Buchstaben, Ziffern, `_` oder `-`.

| Topic | Nutzlast | Retained |
|---|---|---|
| `checkbaby/engine/<engine_id>/availability` | `online` / `offline` (`offline` auch als Last Will und beim sauberen Beenden) | ja |
| `checkbaby/engine/<engine_id>/state` | JSON (siehe unten), ca. alle 2 s sowie sofort bei Zustandswechsel | nein |

```json
{"status": "periodic", "rate": 41.3, "confidence": 0.87, "motion": 0.42, "ts": 1795280308.569, "synthetic": false}
```

`ts` bezeichnet die Unix-Zeit des jüngsten akzeptierten Bildes in Sekunden. Bei `unusable` gilt der Auswertungszeitpunkt. Home Assistant akzeptiert nur fortlaufende, aktuelle Live-Werte mit `synthetic: false`. Nach 15 Sekunden verfällt ein Messwert. Die Uhr der Engine darf höchstens 0,5 Sekunden vorgehen.

| Status | Bedeutung |
|---|---|
| `periodic` | Atemähnliche periodische Bewegung mit ausreichender Konfidenz. |
| `gross_motion` | Größere Bewegung jetzt oder innerhalb der letzten 12 s (`min_window_s`). Atmung ist dabei nicht messbar – völlig normal. Atmung mit einem Rhythmus aus der Nähe ist dagegen `periodic`. |
| `no_motion` | Mindestens 12 s gültige, regelmäßige Live-Frames ohne periodische Bewegung, ohne Grobbewegung, ohne langsamere regelmäßige und ohne unregelmäßige Bewegung. |
| `unusable` | Keine Aussage möglich: zu wenig Daten, Stream hängt/veraltet, Bild zu dunkel, überbelichtet, zu verrauscht, kontrastlos oder eingefroren, unregelmäßige Zeitstempel, eine regelmäßige Bewegung unterhalb des Bandes (`below_band`), eine Bewegung im Band ohne gleichmäßigen Rhythmus (`irregular`), ein Rhythmus, der vom Encoder stammen kann (`keyframes`), oder eine Region mit weniger als 8 Pixeln Breite oder Höhe (`roi_too_small`). |

## Konfiguration & Start mit Docker

Jede Einstellung kann per Umgebungsvariable (`CHECKBABY_` + Schlüssel in Großbuchstaben), per YAML/JSON-Datei (`--config DATEI` oder `CHECKBABY_CONFIG`) oder als Add-on-Option übergeben werden (vollständige Schlüssel-Tabelle in [`README.md`](README.md#configuration)). Zugangsdaten werden niemals geloggt. Viele Kameras nehmen das Passwort im Pfad oder in der Query der URL entgegen; Logs zeigen deshalb nur Schema, Host und Port (`rtsp://host:554/***`), und in Fehlertexten von FFmpeg wird jeder Teil von Benutzername, Passwort, Pfad und Query ersetzt.

```bash
cd engine
docker build -t checkbaby-engine .
docker run --rm \
  -e CHECKBABY_RTSP_URL=rtsp://go2rtc:8554/nursery_sub \
  -e CHECKBABY_ENGINE_ID=nursery \
  -e CHECKBABY_ROI_X=0.30 -e CHECKBABY_ROI_Y=0.35 -e CHECKBABY_ROI_W=0.40 -e CHECKBABY_ROI_H=0.30 \
  -e CHECKBABY_MQTT_HOST=mosquitto -e CHECKBABY_MQTT_USERNAME=checkbaby -e CHECKBABY_MQTT_PASSWORD=... \
  checkbaby-engine
```

Der Container startet als root, liest seine Konfiguration, wechselt zu UID 10001, bevor er eine Verbindung öffnet, und beendet sich, wenn das nicht gelingt. Mit `--user 10001:10001` ist er nie root; die Konfigurationsdatei muss dann für diesen Benutzer lesbar sein. **Mit `cap_drop: ALL` ist diese Einstellung nötig**, weil root ohne Capabilities den Benutzer nicht wechseln kann: Ergänze `user: "10001:10001"` in einer älteren Kopie der Compose-Datei. Ein fertiges Image gibt es noch nicht.

Zum Testen ohne Kamera dient `CHECKBABY_RTSP_URL=synthetic://40`. Das Testmuster verwendet eine eigene MQTT-Client-ID und die Topics `checkbaby/lab/engine/<engine_id>/state` und `/availability`. Die Integration zeigt einen Simulationshinweis und schließt die Testwerte von der Überwachung aus. Beende den Test, um den Hinweis zu löschen. Ohne Docker läuft die Engine mit `pip install -r requirements.txt && python -m checkbaby_engine --config engine.yaml` (Python 3.13).

`rtsp_url` nimmt `rtsp://`, `rtsps://`, `http://`, `https://` und `synthetic://` an, sonst nichts, auch keine Datei. Die Region (`roi_…`) muss mindestens 8 Pixel breit und hoch sein und sollte viel größer sein; darunter lässt sich Rauschen nicht von Bewegung unterscheiden. `fps` legt nur die Bildrate des Testmusters fest. Wähle die RTSP-Bildrate an der Kamera und prüfe die Rechenlast. `publish_interval_s` und `stale_after_s` liegen bei 0,5 bis 5 Sekunden. Alle Zahlen müssen endlich sein. Unbekannte Schlüssel in der Datei und unbekannte `CHECKBABY_`-Variablen sind ein Fehler. Setze Text in einer YAML-Datei in Anführungszeichen, wenn er als Zahl durchgehen könnte: `mqtt_password: 0123` käme als 83 an und wird abgelehnt. `frozen_after_s` muss unter `min_window_s` liegen. Das Frequenzband muss innerhalb von 0,1 bis 2 Hz liegen und im kürzesten Analysefenster mindestens drei FFT-Bins umfassen. Dieses Fenster muss mindestens drei Perioden der niedrigsten Frequenz enthalten. Das längste Fenster ist auf 60 Sekunden begrenzt.

Die Grenzen von `min_amplitude` (0,01 bis 0,05) und `periodic_confidence` (0,2 bis 0,4) wurden an synthetischen Szenen gemessen. In einem kontrastarmen Bild (Streuung 7 % des Mittelwerts) lauteten mit den Vorgaben 16 % der Meldungen zu einem atmenden Kind `no_motion`. Bei `min_amplitude` bleibt es bis 0,05 bei 16 %, bei 0,1 sind es 36 % und bei 0,2 81 %; bei `periodic_confidence` sind es 32 % bei 0,4 und 40 % bei 0,5. In der Gegenrichtung war ein stilles Bild in Clips mit 150 bis 400 kbit/s bei einer `periodic_confidence` von 0,2 in 0,4 % der Meldungen `periodic`, bei 0,1 in 5 %, und es wurde bei einer `min_amplitude` von 0,02 in 84 % der Meldungen als `no_motion` erkannt, bei 0,01 in 70 % und bei 0 in 32 %.

Bei fehlenden Zeitstempeln oder zu großer Verzögerung verwirft die Engine die Bilder. Bilder, die ein Server vorhält und nach dem Verbinden auf einmal schickt, zählen nicht, weil ihre Zeit unbekannt ist. Bleibt das Bild stehen, während der Ton desselben Streams weiterläuft, verbindet sich die Engine nach 5 s neu. Sobald der Rückstand aufgeholt ist, beginnt ein neues Messfenster. Eine bereits bei Verbindungsaufbau bestehende konstante Verzögerung lässt sich aus relativen Zeitstempeln nicht bestimmen. Unklare Spitzen am Bandrand, zu geringe Frequenzauflösung oder dominante schnelle Vibrationen können zu `unusable` führen.

Die Engine misst zunehmende Verzögerung mit einer monotonen Uhr. Hält der Rückstand 30 Sekunden oder zweimal `stale_after_s` an, gilt der längere Zeitraum. Dann verbindet sich die Engine neu. Bei einem Sprung der Systemzeit um mehr als 250 ms verwirft sie die bisherige Zeitzuordnung und das Messfenster. Halte die Uhren von Kamera, Engine und HA synchron. Nach einer Rückstellung kann HA ältere Unix-Zeitstempel zurückweisen, bis die Uhr aufgeholt hat. Prüfe, ob wieder aktuelle Meldungen ankommen.

### Home-Assistant-Add-on (ungetestet)

`config.yaml` in diesem Verzeichnis ist ein Add-on-Manifest. **Das Add-on wurde noch nie unter einem echten Supervisor installiert oder gestartet.** Bekannte offene Punkte:

- Ein Add-on-Repository braucht eine `repository.yaml` im Wurzelverzeichnis; diese Datei gibt es noch nicht.
- Der Supervisor schreibt die Optionen nach `/data/options.json`, lesbar nur für root. Die Engine liest sie als root und wechselt dann zu UID 10001. Getestet ist das mit einer Datei mit diesen Rechten und einem als root gestarteten Prozess, nicht mit einem echten Supervisor.
- `rtsp_url` hat keine Vorgabe und muss eingetragen werden; bis dahin beendet sich das Add-on mit einer Meldung. `127.0.0.1`, `localhost` und jeder andere Name des eigenen Rechners werden abgelehnt, denn das ist innerhalb des Add-ons das Add-on selbst. Nimm den Hostnamen des Add-ons, das den Stream liefert, zum Beispiel `rtsp://ccab4aaf-frigate:8554/nursery_sub` für das go2rtc im Frigate-Add-on (Hostname aus dem Gedächtnis, prüfe ihn auf der Seite des Add-ons), oder die Adresse der Kamera.
- Der Broker wird von Hand eingetragen (`mqtt_host` ist mit `core-mosquitto` vorbelegt); die MQTT-Erkennung des Supervisors wird nicht genutzt.
- Aufgeführt sind nur `amd64` und `aarch64`, weil es PyAV dafür fertig gebaut gibt.

## Bekannte Grenzen

- **Pucktücher, dicke Decken oder abgewandtes Kind** dämpfen oder verdecken die Brustbewegung.
- **Ventilator, Mobile, schwingende Wiege, Vorhang oder Haustier in der ROI** erscheinen als `periodic` oder `gross_motion`.
- **Flacher Kamerawinkel, IR-Nachtrauschen oder kontrastlose einfarbige Schlafsäcke** können Fehl- oder `unusable`-Meldungen auslösen.
- **Keyframe-Pulsieren:** Bei niedriger Bitrate springt das Bild bei jedem Keyframe ein wenig, meist alle ein bis vier Sekunden. Das ist periodisch und liegt im Band. Ein Rhythmus bei einem Vielfachen der halben Keyframe-Rate, der nicht stärker ist, als diese Sprünge ihn erzeugen können, und der ohne diese Sprünge verschwindet, ist `unusable` (`keyframes`); sehr schwache Atmung mit einer solchen Rate kann damit ebenfalls `unusable` sein. In 157 Clips eines stillen Bildes (H.264 und MPEG-4, 46 bis 403 kbit/s) blieben so 32 von 533 falschen `periodic`-Meldungen übrig. Der Rest stammt aus der Bitratensteuerung des Encoders, nur bei 100 kbit/s und darunter.
- **Niedrige Bitrate verdeckt Stopps:** Die langsamen Änderungen eines komprimierten stillen Bildes können wie eine Bewegung unterhalb des Bandes aussehen (`below_band`); ein Stopp zählt dann nicht. In synthetischen Clips (640 x 360, 10 Bilder/s, Region 40 x 30 % des Bildes) zählte die Regel von Home Assistant 3 von 23 Stopps bei 100 kbit/s, 7 von 24 bei 200 kbit/s und alle 12 bei 400 kbit/s.
- **Daraus folgende Kameraeinstellungen:** Stelle für einen Sub-Stream mit 640 x 360 und 10 Bildern/s mindestens 200 kbit/s ein, besser 400 kbit/s, und ein Keyframe-Intervall von etwa 0,5 s. Das sind 120 pro Minute und liegt außerhalb des Atembandes. Kann die Kamera das nicht, erhöhe eher die Bitrate, als das Intervall zu verlängern. Die Zahlen stammen von zwei Software-Encodern, nicht von echten Kameras.
- **Raten außerhalb von 18 bis 90 pro Minute** sollen nicht als `periodic` erscheinen. Regelmäßige Bewegung mit 6 bis 18 pro Minute ist `unusable` (`below_band`), nie `no_motion`. Unter 6 pro Minute ist sie nicht von Drift zu unterscheiden und kann `no_motion` ergeben.
- **Unregelmäßige Atmung:** Schwankt die Länge der Atemzüge um 20 % oder mehr, gibt es oft keine einzelne Rate. Ist mindestens die Hälfte der Leistung im Band während der letzten 12 s ein gemeinsames Muster über die Blöcke, lautet der Zustand `unusable` (`irregular`) statt `no_motion`. Das hat einen Preis: Home Assistant zählt einen Stopp nur, wenn zuvor `periodic` gemeldet wurde und nichts `unusable` dazwischen lag. Manche Stopps direkt nach unregelmäßiger Atmung werden deshalb übersehen. In 480 synthetischen Szenen (25 bis 75 pro Minute, 0,1 bis 1,2 px, Atemlänge um 0 bis 40 % schwankend) lösten atmende Kinder nach der 20-s-Regel von Home Assistant 4 Fehlalarme aus; ohne diese Prüfung waren es 22. Die Prüfung allein kostete 9 der 387 Stopps, die vorher innerhalb von 70 s gefunden wurden: 1 von 308 bei bis zu 20 % Schwankung, aber **8 von 79, also jeden zehnten, bei 30 bis 40 %.** Bei diesen Kindern werden überhaupt nur 82 von 130 Stopps gefunden. Schwache unregelmäßige Atmung in einem verrauschten Bild kann weiterhin `no_motion` ergeben.
- **Kräftige Atmung** (mehr als etwa 1 px), die stark schwankt, kann weiterhin `gross_motion` sein, etwa nach einem tiefen Atemzug; ein Stopp danach zählt dann nicht. In 300 synthetischen Szenen (1 bis 3 px, 25 bis 75 pro Minute) wurden 280 Stopps innerhalb von 70 s gefunden: 235 von 240 bei bis zu 15 % Schwankung der Atemlänge, 45 von 60 bei 20 %.
- **Eine langsame Drehung direkt nach kräftiger Atmung** wird meist erkannt, weil das Kind seine bisherige Position verlässt. In 7 von 200 synthetischen Szenen (Drehungen und Verschiebungen von 0,4 bis 8 s Dauer) war das nicht so, und das ruhige Bild danach sah wie ein Stopp aus. Nach schwacher Atmung wird eine Drehung, die langsamer als etwa 1 px pro Sekunde ist, gar nicht erkannt.
- **Latenz:** Zusammen mit der Wartezeit der Integration kann ein Hinweis 40 s oder mehr nach dem Ereignis erscheinen.

## Entwicklung & Tests

```bash
cd engine
python3.13 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/python -m mypy
```

Alle Tests laufen ohne Kamera, Broker oder Netzwerk gegen künstliche Testmuster (`SyntheticSource`). Niemals echtes Bild- oder Tonmaterial von Kindern committen. Details zu allen getesteten und noch ungetesteten Bereichen stehen in der [englischen Fassung](README.md#what-was-tested-and-what-was-not).
