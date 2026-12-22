# Vitalquellen: der Atembewegungs-Hinweis

[English version](../en/vital-sources.md) · [Zurück zur Übersicht](README.md)

CheckBaby kann Quellen einbinden, die melden, ob sie Atembewegung sehen, und einen Alarm auslösen, wenn eine Quelle, die vorher Bewegung gesehen hat, eine Zeit lang keine mehr sieht. Das ist ein **Atembewegungs-Hinweis**. Es ist keine medizinische Messung.

> **An Säuglingen nicht validiert.** Die Kit-Beobachtungen unten stammen von einem Erwachsenen. Unabhängige Nachweise für Messgenauigkeit, Empfindlichkeit und Alarmverzögerung bei Säuglingen fehlen. Behalte Aufsicht, [sicheren Babyschlaf](safety-and-privacy.md) und ein unabhängiges Audio-Babyphone bei.

**Lass den Atembewegungs-Alarm ausgeschaltet.** Im Schattenmodus wird die Regel ohne diesen Alarm aufgezeichnet. Der Nachtbericht misst die Abdeckung. Ruhige Nächte zeigen keine verpassten Ereignisse.

## Die zwei Arten von Quellen

Ein Schlafplatz kann von jeder Art eine haben. Beide lassen sich zusammen nutzen.

### Ein Radarsensor (Vitalstatus- oder Atemraten-Entität)

Im Schlafplatz kannst du einen **Vitalstatus-Sensor (Radar)** der experimentellen ESPHome-Firmware, einen **Atemraten-Sensor (Radar)** oder beide eintragen. Im **reinen Radar-Betrieb** gilt `vital_sensor` als zentrale Quelle. Ohne Mikrofon kann ein Radar kein Weinen erkennen. Behalte ein unabhängiges Audio-Babyphone.

Der Radarstatus hat Vorrang vor der Zahl. Ordne den zugehörigen Heartbeat zu. Ein veränderter Zähler bestätigt einen gleichbleibenden Status für höchstens 8 Sekunden. Ohne Zähler muss der Status selbst innerhalb von 15 Sekunden neu gemeldet werden. Periodische Bewegung, Grobbewegung, ausbleibende Bewegung, leere Zone und unbrauchbares Signal haben getrennte Zustände. Bei Grobbewegung bleibt der Atemhinweis unbekannt. Der Status `raw_low` zählt nur bei aktivierter Option für niedrige Werte und aktuell bestätigter Belegung als fehlende Bewegung. Widersprüche zu einer eingerichteten Präsenzquelle machen die Messung unbrauchbar. Bleibt der Konflikt bestehen, erscheint `radar_disagreement`.

Ohne Vitalstatus-Sensor liest CheckBaby den **Atemraten-Sensor (Radar)** alle zwei Sekunden und deutet ihn so:

| Zustand der Entität | Bedeutung für CheckBaby |
|---|---|
| 5 bis 120 pro Minute | Geschätzte Bewegung, abhängig von Aktualität und Belegung. |
| Null, während der Präsenzsensor für das Bett (und, falls eingetragen, das Abstandsfenster) gerade „im Bett“ sagt | Brauchbar, keine Atembewegung gesehen. |
| Null ohne diese Bestätigung | Nicht brauchbar: So meldet der MR60BHA2, dass er niemanden sieht (siehe unten). Die Ausfallüberwachung meldet `vital_sensor`, außer ein Bett-Sensor sagt, dass das Bett leer ist. |
| Größer als null und kleiner als 5 pro Minute | Mehrdeutig. Auch bei länger niedrigen Werten kann die Zielerfassung fehlen. Standardmäßig unbrauchbar. Die Option für niedrige Werte erfordert bestätigte Belegung. |
| `unavailable`, `unknown`, keine Zahl, oder die Entität fehlt | Nicht brauchbar. Die Ausfallüberwachung meldet `vital_sensor`, außer ein Bett-Sensor sagt, dass das Bett leer ist. |
| Über 120 pro Minute oder älter als 15 Sekunden | Unbrauchbar. |

In die Regel geht nur die Unterscheidung „Bewegung gesehen oder nicht“ ein. Die Rate selbst wird angezeigt und nicht bewertet, weil noch niemand weiß, ob ein für Erwachsene gebautes Modul bei einem Neugeborenen plausible Raten meldet.

Das Abfragen eines gespeicherten Werts erneuert dessen Zeitstempel nicht. Wiederholte Meldungen derselben Zahl können dennoch einen eingefrorenen Sensor verdecken. Für das getrennte Abstandsfenster gelten 120 Sekunden.

Das Feld **Herzraten-Sensor (Radar)** wird als „Herzrate (Schätzung)“ angezeigt und löst nie einen Alarm aus. Werte außerhalb von 30–220/min (wie `0` oder `1,0`) sowie Werte bei leerem Bett werden verworfen und als „unbekannt“ angezeigt. Die Herzbewegung eines Babys ist noch einmal deutlich kleiner als seine Atembewegung, und der Wert ist nicht gegen ein Referenzgerät geprüft.

### Die Vital-Engine

Die Vital-Engine ist ein eigenes Programm im Ordner `engine/` des Repositorys. Sie liest den niedrig aufgelösten Stream der Kamera, betrachtet einen Bildausschnitt über dem Oberkörper des Kindes und veröffentlicht, ob sie dort eine periodische Bewegung im Bereich der Atmung sieht. Sie läuft bewusst außerhalb von Home Assistant: Video in Home Assistant zu dekodieren, würde bei einem Fehler deine gesamte Hausautomation gefährden.

Ihre Signalverarbeitung wurde nur mit künstlichen Signalen getestet. Sie hat noch nie eine echte Kamera, einen echten Raum oder ein echtes Kind gesehen, und ihre Schwellen sind an künstlichen Daten eingestellt. Die Verpackung als Home-Assistant-App (früher Add-on genannt) ist ungetestet. Wie du sie startest, was genau getestet wurde und ihre eigene Liste von Grenzen stehen in [`engine/README.md`](../../engine/README.md) (englisch).

**Beim Wechsel von Engine 0.1.0** musst du Integration und Engine zusammen aktualisieren. Plane einen vorübergehenden Ausfall des Videohinweises ein und stelle die unabhängige Aufsicht sicher. Die Integration verwirft ältere Nachrichten ohne das Pflichtfeld `synthetic`. Baue das Container-Image der Engine mit Version 0.2.0 neu und starte es. Prüfe nach dem ersten Analysefenster (Standard 12 Sekunden), ob neue Messungen ankommen und Home Assistant keine Engine-Störung meldet. Beende ein eventuell laufendes Testmuster vor der Prüfung des Live-Betriebs.

Trage im Schlafplatz unter **ID der Vital-Engine** dieselbe ID wie in der Engine ein. Wähle 1–64 ASCII-Buchstaben, Ziffern, Unterstriche oder Bindestriche. Lass `topic_prefix` auf `checkbaby/engine` und setze `publish_interval_s` auf 0,5 bis 5 Sekunden. CheckBaby abonniert drei MQTT-Themen.

| Thema | Nutzlast |
|---|---|
| `checkbaby/engine/<id>/availability` | `online` oder `offline` |
| `checkbaby/engine/<id>/state` | JSON, etwa alle zwei Sekunden, zum Beispiel `{"status": "periodic", "rate": 38.0, "confidence": 0.6, "motion": 0.4, "ts": 1800000000.0, "synthetic": false}` |
| `checkbaby/lab/engine/<id>/availability` | `online` zeigt einen Simulationshinweis an. `offline` löscht ihn. Testwerte bleiben von der Live-Überwachung ausgeschlossen. |

Nutze einen streng steigenden UTC-Aufnahmezeitstempel in Sekunden. Ersetze den Beispielzeitstempel oben. HA verwirft Werte, die älter als 15 Sekunden sind oder mehr als 0,5 Sekunden in der Zukunft liegen, künstliche Daten und ungültige Nachrichten. Konfidenz (0–1) und Bewegung (ab null) sind Zahlen. Die Rate muss für `periodic` eine Zahl von 6 bis 120 sein, sonst null. Simulationen nutzen `checkbaby/lab/engine`.

| `status` | Bedeutung für CheckBaby |
|---|---|
| `periodic` | Brauchbar, Atembewegung gesehen; `rate` wird als geschätzte Rate angezeigt. |
| `gross_motion` | Bewegung im Bild. Atembewegung bleibt unbekannt. |
| `no_motion` | Brauchbar, weder periodische noch grobe Bewegung. |
| alles andere, zum Beispiel `unusable` | Nicht brauchbar: verdeckt, Kind nicht im Bild, zu dunkel, zu viel Bildrauschen. |

Veröffentliche die Verfügbarkeit mit dem MQTT-Flag `retain` und die Messwerte ohne dieses Flag. Eine abgemeldete Engine oder abgelaufene Messung kann das Signal nicht erneuern. Halte die Uhren der Engine und von Home Assistant synchron. Bei `unusable` gibt der Zeitstempel den Zeitpunkt der Auswertung an.

Der Plan beschreibt diesen Vertrag mit deutschen Namen; die Namen oben sind die, die Engine und Integration wirklich verwenden.

## Die Regel

„Keine Atembewegung" gilt, wenn **alles** Folgende zutrifft:

1. Die Überwachung ist an und der Privatmodus aus.
2. Der Zustand ist weder „Betreut" noch „Nicht im Bett", und der Präsenzsensor meldet kein leeres Bett.
3. Die Kamera meldet keine Bewegung, und es ist weder Weinen noch Schreien zu hören. Jedes davon ist ein Lebenszeichen und schließt den Alarm aus.
4. Mindestens eine Vitalquelle ist gerade brauchbar.
5. Diese Quelle **hat vorher schon Atembewegung gesehen**. Eine Quelle, die das Kind nie atmen gesehen hat, kann nicht sagen, dass etwas aufgehört hat.
6. **Diese Quelle hat mindestens 10 Sekunden nach der letzten großen Bewegung Atembewegung gesehen.** Eine große Bewegung ist: Die Kamera meldet Bewegung (Frigates Bewegungserkennung oder dein Bewegungssensor; auch der Moment, in dem sie endet, zählt), oder eine Vitalquelle meldet Körperbewegung (`gross_motion` der Engine oder des Radars).
7. Seit sie zuletzt Atembewegung gesehen hat, und solange ihr Signal ohne Unterbrechung brauchbar ist, hat die Quelle für die eingestellte Zeit weder Atembewegung noch Körperbewegung gesehen (Zahl „Keine Atembewegung bis zum Alarm", 20 bis 60 Sekunden, Standard 20).

Bei weiterhin aktiver Überwachung und eingeschaltetem Live-Alarm bleibt ein unquittierter kritischer Vorfall bei Signalverlust bestehen. Erst neue, gültige periodische Bewegung aller auslösenden Quellen kann ihn automatisch auflösen. Die manuelle Quittierung ist davon unabhängig.

Solange der Zustand „Betreut" ist, vergisst jede Quelle, dass sie Atembewegung gesehen hat. Nachdem die Person gegangen ist, muss jede Quelle erst wieder Atembewegung sehen, bevor ihre Stille zählen kann.

### Stille nach einer großen Bewegung zählt nicht

Punkt 6 gibt es wegen des häufigsten Fehlalarms: Du hebst das Kind aus dem Bett. Das ist eine große Bewegung, auf die ein Bett folgt, in dem nichts atmet, und keine Quelle kann das von etwas Schlimmerem unterscheiden. CheckBaby zählt Stille nach einer großen Bewegung deshalb nie. Die Quelle muss erst wieder Atembewegung sehen.

**Der Preis, klar gesagt: Hört die Atembewegung direkt nach einer großen Bewegung auf, bevor die Quelle wieder Atmung gesehen hat, bemerkt der Hinweis das nicht.** Bei der Vital-Engine sind das mindestens die etwa 12 Sekunden, in denen sie nach jeder größeren Bewegung `gross_motion` meldet, dazu die Zeit, bis sie wieder `periodic` meldet. Ein Kind, das sich bewegt und dann still unter einem dicken Schlafsack liegt, sodass die Quelle nie wieder Atmung sieht, ist gar nicht abgedeckt, bis wieder Atmung gesehen wird.

### Was nie als „keine Bewegung" zählt

- Eine Quelle, die nicht verfügbar oder offline ist oder „unusable" meldet.
- Ein Messwert, der älter als 15 Sekunden ist.
- Eine Quelle, die das Kind noch nicht atmen gesehen hat.
- Stille nach einer großen Bewegung, bis die Quelle wieder Atembewegung gesehen hat.
- Stille, nachdem jemand beim Kind war, bis die Quelle wieder Atembewegung gesehen hat.
- Die Zeit, in der das Signal unbrauchbar war: Kommt ein Signal zurück, beginnt die Zählung in diesem Moment neu.

Diese Fälle lösen keinen neuen Bewegungsalarm aus. Der Hinweis kann länger unbekannt bleiben. Eine separate Überwachungsstörung ist möglich. Für bereits aktive kritische Alarme gelten eigene Regeln zur Entwarnung.

### Mehrere Quellen: „eine" oder „alle"

Die Auswahl **Vitalquellen müssen übereinstimmen** entscheidet, was bei zwei Quellen geschieht:

| Option | Die Regel gilt, wenn | Charakter |
|---|---|---|
| Alle Quellen (Standard) | jede gerade brauchbare Quelle keine Bewegung sieht | weniger Fehlalarme |
| Eine Quelle genügt | mindestens eine brauchbare Quelle keine Bewegung sieht | empfindlicher |

„Alle Quellen" heißt: alle *brauchbaren* Quellen. Eine Quelle, die in dem Moment unbrauchbar ist, hat keine Stimme: Ist das Radar nicht verfügbar und die Engine sieht keine Bewegung, gilt die Regel allein aufgrund der Engine.

### Schattenmodus

Der Schalter **Atembewegungs-Alarm** ist standardmäßig aus.

- **Aus:** Gilt die Regel, wird der Alarm nur aufgezeichnet. Keine Benachrichtigung, kein lokaler Alarm, keine Änderung der Alarmstufe. Du findest ihn im Attribut `alerts` des Sensors „Alarmstufe" mit `shadow: true`, solange er besteht, und danach im Ereignisprotokoll des Diagnose-Downloads. Ist die KI-Bewertung an, wird ein KI-Blick angefordert.
- **An.** Die Regel kann einen kritischen Vorfall auslösen. Zeitpunkt und Zustellung hängen von der Konfiguration und den verfügbaren Kanälen ab. Prüfe jede Ausgabe separat.

Schaltest du den Alarm ein, während ein aufgezeichneter Alarm besteht, meldet er sich sofort. Schaltest du ihn aus, während er ertönt, wird die Benachrichtigung entfernt.

Bei funktionierendem Ton und ausgeschaltetem Atembewegungs-Alarm (Standard) kann ein optionales Radar ausfallen und nur einen INFO-Eintrag (`vital_sensor`) auslösen, ohne Push oder lokalen Alarm. Im reinen Radar-Betrieb oder bei eingeschaltetem Atembewegungs-Alarm zählt ein erkannter Ausfall bei aktiver Überwachung als Überwachungsstörung. Die Zustellung hängt von HA, den eingerichteten Kanälen und der Stromversorgung ab. Prüfe Trennung und Wiederverbindung am Prüfstand. Behalte ein unabhängiges Audio-Babyphone.

Nutze ein unabhängig gesteuertes Testziel, synchronisierte Zeitstempel und eine separate Referenz. Prüfe Stillstand, Schwingungen, ein zweites Ziel, Ausfälle, Wiederverbindung und verspätete Meldungen. Verwende weder Kinder noch Atemversuche zur Abnahme. [Prüfplan](../../hardware/README.de.md).

### Warum 20 Sekunden die Untergrenze sind

Die Untergrenze von 20 Sekunden ist eine Softwareeinstellung. Mess- und Zustellzeiten kommen hinzu. Sie ist klinisch nicht validiert.

## Bekannte Grenzen

- **Pucksack, Schlafsack und dicke Decken** verbergen die Bewegung vor einer Kamera.
- **Seitenlage mit dem Rücken zur Kamera**, ein flacher Kamerawinkel und Bildrauschen bei Infrarot schwächen das Videosignal.
- **Ein Ventilator oder ein Mobile im Bildausschnitt** der Engine erzeugt eine eigene periodische Bewegung.
- **Frequenzbänder** grenzen mögliche Spitzen ein. Aus dem Profilnamen folgt keine Genauigkeit für eine Altersgruppe.
- **Ein Ende der Atembewegung direkt nach einer großen Bewegung wird nicht erkannt**, bis die Quelle wieder Atembewegung gesehen hat. Siehe [oben](#stille-nach-einer-großen-bewegung-zählt-nicht).
- **Eine leere Szene kann wie ein regloses Ziel aussehen.** Weder Zone noch Abstand ordnen das Signal einer bestimmten Person zu.
- **Eine Schwenkkamera, die bewegt wurde**, zeigt nicht mehr den Ausschnitt, für den die Engine eingerichtet wurde.
- **Ein Haustier in Bewegung, ein Vorhang oder der Arm eines Elternteils** kann als Lebenszeichen zählen.
- **Verzögerungen summieren sich.** Miss vom physischen Ereignis über Erfassung, Auswertung und HA-Regel bis zum lokalen Alarm und zum Telefon.
- **Die Vital-Engine meldet nur Raten zwischen 18 und 90 pro Minute** als Atembewegung, und nach jeder größeren Bewegung meldet sie etwa 12 Sekunden lang `gross_motion`, bevor sie wieder urteilen kann.

## Hinweise zur Hardware

### Seeed MR60BHA2

Ein 60-GHz-Radarmodul, als Kit mit einem XIAO ESP32-C6 erhältlich.

[ESPHome](../../esphome/README.de.md) auf dem XIAO ESP32-C6 liest das geschlossene Radarmodul per UART aus. Die eigene Komponente ist experimentell. Die [Installationsseite](https://puma7.github.io/HACheckBaby/) bringt sie aus dem Browser auf das Kit. Ein Update des XIAO ändert die Firmware des Radarmoduls nicht.

Wer stattdessen zunächst bei der Werks-Firmware von Seeed bleibt: Eine einfache Beispielkonfiguration liegt in [`esphome-mr60bha2.yaml`](../examples/esphome-mr60bha2.yaml); die bekannten Grenzen der Werks-Firmware stehen unten.

- Bei eigener Firmware Vital Status und Heartbeat desselben Geräts zuordnen. Raten, Präsenz und Bewegung bei Bedarf ergänzen.
- Mit Werks-Firmware: „Real-time respiratory rate“ unter „Atemraten-Sensor (Radar)“, „Real-time heart rate“ unter „Herzraten-Sensor (Radar)“ und „Distance to detection object“ unter „Abstandssensor (Radar)“ eintragen („Person Information“ erfasst den ganzen Raum).
- [Seeed](https://wiki.seeedstudio.com/getting_started_with_mr60bha2_mmwave_kit/#installation-method-and-sensing-range) warnt vor Messungen am Schreibtisch. [MR60BHA2 §7](https://files.seeedstudio.com/wiki/mmwave-for-xiao/mr60/datasheet/MR60BHA2_Breathing_and_Heartbeat_Module.pdf#page=10) setzt eine einzelne Person voraus. Keine Montagevorgabe garantiert die Trennung von Zielen.

#### Erste Schritte mit dem Kit

Die Schritte stammen aus der [Anleitung von Seeed](https://wiki.seeedstudio.com/ha_with_mr60bha2/). Sie wurden im Dezember 2026 an einem echten Kit nachvollzogen und funktionierten wie beschrieben (Firmware des Kits: ESPHome 2024.12.2, Projekt `seeedstudio.mr60bha2_kit` 2.0; Home Assistant 2026.10.4).

1. Das Kit kommt laut Seeed mit ESPHome-Firmware. Für den Anfang musst du nichts flashen. Strom über USB-C genügt; ein Ladegerät reicht, ein Computer ist nicht nötig.
2. Das Gerät öffnet ein eigenes WLAN namens `seeedstudio-mr60bha2`. Verbinde ein Handy oder Notebook damit, öffne `192.168.4.1` und trage dein WLAN ein. Der ESP32-C6 funkt nur im 2,4-GHz-Band.
3. In Home Assistant erscheint es unter Einstellungen → Geräte & Dienste als entdecktes ESPHome-Gerät „Seeed Studio MR60BHA2 Kit …". Übernimm es.
4. Entitäten prüfen und kontrollieren, wie Trennung und Wiederverbindung angezeigt werden.
5. Nutze ein unabhängig gesteuertes Testziel, synchronisierte Zeitstempel und eine separate Referenz. Prüfe Stillstand, Schwingungen, ein zweites Ziel, Ausfälle, Wiederverbindung und verspätete Meldungen. Verwende weder Kinder noch Atemversuche zur Abnahme. [Prüfplan](../../hardware/README.de.md).
6. Trage dann im Schlafplatz „Real-time respiratory rate" unter „Atemraten-Sensor (Radar)" und „Real-time heart rate" unter „Herzraten-Sensor (Radar)" ein. Lass den Schalter „Atembewegungs-Alarm" aus.

**Halte Geräte, Netzteile, Akkus und den gesamten Kabelweg mindestens 1 m von jedem Teil des Bettes entfernt und außer Reichweite.** Befestige nichts am Bett. Verwende nur unabhängige Halterungen, die nicht ins Bett fallen können. Wenn die Messgeometrie das nicht zulässt, lass den Sensor weg. [CPSC / JPMA](https://www.cpsc.gov/s3fs-public/5066.pdf) warnt vor Strangulation durch Babyphone-Kabel.

#### Was Seeed zum Verhalten des Moduls angibt

Aus derselben Anleitung, für Radar-Firmware ab 1.6.12; nichts davon ist hier gemessen:

- Atem- und Herzrate gelten für **eine ruhig liegende Person in 0,5 bis 1,5 m Abstand**, bei fest montiertem Gerät ohne Erschütterung.
- Fehlt ein Ziel im Messbereich, kann das Modul Raten von null melden. Das kann auf verlorene Zielerfassung hindeuten. Wie die Software eine Null wertet, hängt von der Belegungsbestätigung ab, siehe unten.
- Ein eingefrorener Wert kann plausibel wirken. Prüfe Aktualisierung, Signalqualität und Verbindung getrennt.
- Ventilator, Klimaanlage oder ein wehender Vorhang können ohne Person eine Herzrate ungleich null erzeugen; die Atemrate bleibt dabei laut Seeed 0.
- Die Zahl der Ziele nennt Seeed experimentell.
- Die Firmware des Radarmoduls selbst lässt sich nur über USB im Gehäuse mit einem Programm von Seeed aktualisieren, nicht über ESPHome.

#### Was die ESPHome-Komponente tatsächlich meldet

Laut [Quellcode der ESPHome-Komponente](https://api-docs.esphome.io/seeed__mr60bha2_8cpp_source) (Stand ESPHome 2024.12.2 und 2026.2):

- Manche Standardversionen unterdrücken Nullwerte. HA kann den alten Stand behalten. CheckBaby begrenzt das Alter einer nicht erneuerten Rate auf 15 Sekunden.
- Erkennt die Standard-Komponente kein Ziel, kann sie Atemrate, Herzrate und Abstand auf 0 setzen und „Person Information“ ausschalten. Bei reiner Ratenauswertung kann CheckBaby eine frische Null bei bestätigter Belegung als fehlende Bewegung werten. Die Belegung kann verlorene Zielerfassung und fehlende Bewegung nicht unterscheiden, besonders wenn beide Werte vom selben Gerät stammen.
- Das Kit nutzt eine eigene Fassung der Komponente von Seeed ([MR60BHA2_ESPHome_external_components](https://github.com/limengdu/MR60BHA2_ESPHome_external_components)), die dieselbe 0-Unterdrückung und Deduplizierung enthält. CheckBabys eigene Komponente [`checkbaby_mr60bha2`](../../esphome/README.de.md) ersetzt sie durch Rohphasen-DSP und einen expliziten `vital_status`-Sensor.

Ein niedriger Wert kann einen Verlust der Zielerfassung bedeuten. Die Option für Raten unter 5 ist standardmäßig aus. Ein positiver Wert unter 5 zählt nur bei aktivierter Option und bestätigter Belegung wie null. Lass Live-Alarme ausgeschaltet.

#### Das Bett über den Abstand erkennen

Raumpräsenz erfasst einen großen Bereich. Ein Abstandswert liefert nur die Entfernung. Wähle für den Prüfstand den Abstandssensor und die Grenzen in Zentimetern (Standard 20 und 120).

- Liegt der Abstand 10 Sekunden lang ohne Unterbrechung im Fenster, gilt das Bett als belegt. Direkt nach dem Start zählt der erste Wert im Fenster sofort.
- Liegt er 60 Sekunden lang ohne Unterbrechung außerhalb, oder meldet das Modul 0 (niemand in Reichweite), gilt das Bett als leer. Die lange Zeit ist Absicht: Ein fälschlich leeres Bett pausiert die Alarme, die das Kind betreffen.
- Meldet das Modul zwei Minuten lang keinen Abstand, ist das Bett **unbekannt, nie leer**. Ein verstummtes Radar sagt nichts über das Bett.
- Ist zusätzlich ein Präsenzsensor für das Bett eingetragen, müssen beide „im Bett“ sagen; widersprechen sich beide (einer sagt „im Bett“, der andere „leer“), bleibt das Bett sicherheitshalber **unbekannt** statt „leer“.
- Bei reiner Ratenauswertung kann ein bestätigt leeres Bett die Warnung vor fehlender Rate unterdrücken. Die Atembewegung bleibt unbekannt. Prüfe Ausfallmeldungen bei leerem und belegtem Bett sowie bei unbekannter Belegung getrennt.

Prüfe das Abstandsfenster am Prüfstand mit bekannten Zielen innerhalb und außerhalb der Zone, auch mit zwei gleich weit entfernten Zielen. Protokolliere unklare Fälle. Der Abstand allein identifiziert das Ziel nicht.

#### Erste Erfahrungen mit einem echten Kit

Ein Kit, ein Erwachsener, ein Tag und eine Nacht im Dezember 2026. Das sind Beobachtungen, keine Messungen gegen eine Referenz:

- Die Entitäts-IDs folgen dem Gerätenamen, zum Beispiel `sensor.seeed_studio_mr60bha2_kit_<id>_real_time_respiratory_rate`, `…_real_time_heart_rate` und `binary_sensor.seeed_studio_mr60bha2_kit_<id>_person_information`. Das Kit nutzt keinen API-Schlüssel zur Verschlüsselung.
- **Die Herzrate** war der überzeugendste Wert. Sie bleibt manchmal eine Weile auf einem Wert stehen.
- Niedrige Werte um 1,0 traten auch bei ungünstiger Ausrichtung auf. Die Dauer lässt keinen sicheren Rückschluss auf die Ursache zu.
- **Das Modul verstummt, wenn niemand in Reichweite ist.** An einem Tag wurde die Vitalquelle 23-mal als Problem gemeldet, von wenigen Sekunden bis zu einer ganzen Nacht (10 Stunden), jedes Mal, weil die Atemrate zwei Minuten lang nicht gemeldet wurde. Das passt zur Angabe von Seeed, dass die Werte außerhalb der Reichweite nicht mehr aktualisiert werden. Solange niemand am Sensor ist, ist das zu erwarten; am Bett mit einem Kind in Reichweite darf es nicht passieren.
- **„Person Information" meldete den ganzen Tag „erkannt"**, auch wenn niemand vor dem Gerät saß. Die Präsenz reicht etwa 4 m weit und erfasst den ganzen Raum. Nutze sie nicht als „Präsenzsensor für das Bett", bis eine bessere Quelle gefunden ist, sonst hält CheckBaby das Kind für im Bett.
- Abstand und Helligkeit wirkten plausibel; „Target Number" stimmte nicht immer (Seeed nennt sie experimentell).
- Diese Beobachtungen betreffen eine ältere Standardversion und frühere Zeitgrenzen. Lass den Atembewegungs-Alarm aus.

#### Automations-Vorlagen für das Radar

Drei Vorlagen in [`blueprints/automation/checkbaby/`](../../blueprints/automation/checkbaby/) arbeiten direkt mit den Entitäten des Radars, auch ganz ohne die CheckBaby-Integration. Sie sind für den Vortest gedacht und für alle, die das Radar erst einmal allein ausprobieren wollen. Keine davon lief bisher an einem echten Gerät; sie wurden nur in der Testumgebung von Home Assistant 2026.2 mit simulierten Werten durchgespielt (`tests/test_blueprints.py`).

| Vorlage | Was sie tut |
|---|---|
| [`radar_no_breathing.yaml`](../../blueprints/automation/checkbaby/radar_no_breathing.yaml) | Fortlaufend frische Nullwerte oder optional Werte über 0 und unter 5 können einen Hinweis auslösen. Bleibt ein positiver oder niedriger Wert nach der Qualifikation stehen, folgt eine Datenstörung. |
| [`radar_reading_check.yaml`](../../blueprints/automation/checkbaby/radar_reading_check.yaml) | Hinweis, wenn das Radar für die eingestellte Zeit keinen brauchbaren Wert liefert, und wenn die geschätzte Rate ohne Unterbrechung außerhalb eines von dir gewählten Bereichs liegt. |
| [`radar_bed_presence.yaml`](../../blueprints/automation/checkbaby/radar_bed_presence.yaml) | Benachrichtigung oder eigene Aktionen, wenn „Person Information" für die eingestellte Zeit an oder aus ist. |

Die Standardkomponente kann Nullwerte unterdrücken. Fehlende Meldungen sind mehrdeutig. Behalte Aktualitätsprüfungen bei und teste mit simulierten Eingängen, einschließlich Ausfall und verspäteter Rückkehr.

Die eigenständige Vorlage für Atembewegung erfordert 10 Sekunden stabile Präsenz ohne störende Aktivität vor einer Rate von 5–120/min. Nur eine neue Meldung in diesem Bereich kann die Rückkehr einer Rate anzeigen. Die Eingabegrenzen haben keine medizinische Bedeutung. Fehlende Daten belegen keine fehlende Bewegung. Im Benachrichtigungs- und Aufzeichnungsmodus prüft die Vorlage unabhängig vom Wiederholungsintervall alle fünf Sekunden, ob wieder gleichlautende Messwerte eintreffen.

Bei der separaten Messwertprüfung unterbricht ein Nullwert, ein nicht verfügbarer oder ein veralteter Messwert die Wartezeit für den Bereichshinweis. Die Vorlage prüft alle fünf Sekunden, ob wieder gleichlautende Messwerte eintreffen. Nach einer Lücke beginnt die volle Wartezeit erneut. Ein bereits aktiver Hinweis bleibt über solche Lücken hinweg offen. Erst ein frischer Wert im Bereich, ein leeres Bett oder das Abschalten der Überwachung beendet ihn. Ein Hinweis auf fehlende Daten kann gleichzeitig bestehen. Ein zusätzliches Neuladeereignis verdoppelt keine laufende Prüfung. Ein vollständiger Neustart beendet die laufenden Prüfungen und kann eine fortbestehende Störung erneut melden.

Das [Beispiel](../examples/esphome-mr60bha2.yaml) setzt `force_update: true` für Atemrate, Herzrate und Abstand. Werte in den HA-Entwicklerwerkzeugen zweimal `{{ states.sensor.bed_radar_breathing_rate.last_reported }}` mit deiner Entitäts-ID aus. Prüfe, ob der Zeitstempel zwischen zwei gleichlautenden Messungen weiterläuft.

Belasse die ersten beiden Vorlagen im Aufzeichnungsmodus. Ihre Schwellen sind experimentell. Ein ruhiges Logbuch belegt keine Empfindlichkeit.

„Person Information" erfasst den ganzen Raum (siehe „Erste Erfahrungen mit einem echten Kit" oben): In diesen Vorlagen sagt sie nur, dass jemand in Reichweite ist, nicht, dass das Kind im Bett liegt.

**Ist das Radar schon in einem CheckBaby-Schlafplatz eingetragen, wendet die Integration die Regel selbst an.** Lass dann nicht zusätzlich die Vorlage „keine Atembewegung" benachrichtigen, sonst kommt jeder Alarm doppelt.

### Aqara FP2

Der FP2 meldet Präsenz und Zonen lokal über HomeKit. Seine Atemrate, Herzrate und Schlafphase gibt es nur in der Aqara-Cloud; eine Community-App (früher Add-on genannt), SleepRadar, liest sie von dort.

- Lokal ist er als **Präsenzsensor für das Bett** nützlich („liegt im Bett").
- Seine Vitaldaten über die Cloud sind bestenfalls experimentell: Sie hängen vom Internet ab, sind für Erwachsene ausgewertet, und ihre Verzögerung ist unbekannt. Nutze sie nicht als alleinigen Grund für einen Alarm.
- Ein Schlafplatz hat ein Feld für eine Atemraten-Entität. Du kannst MR60BHA2 und FP2 nicht als zwei Radarquellen desselben Schlafplatzes eintragen.
- Ob sich zwei 60-GHz-Sensoren am selben Bett gegenseitig stören, wurde nicht geprüft.

Andere Sensoren (Aqara FP300 und FP400) melden nur Präsenz und keine Vitaldaten. DFRobot C1001 und HLK-LD6002 melden Vitaldaten, brauchen aber eine eigene ESP32-Firmware; sie sind Alternativen, falls der MR60BHA2 nicht taugt.
