# Vitalquellen: der Atembewegungs-Hinweis

[English version](../en/vital-sources.md) · [Zurück zur Übersicht](README.md)

CheckBaby kann Quellen einbinden, die melden, ob sie Atembewegung sehen, und einen Alarm auslösen, wenn eine Quelle, die vorher Bewegung gesehen hat, eine Zeit lang keine mehr sieht. Das ist ein **Atembewegungs-Hinweis**. Es ist keine medizinische Messung.

> **An Säuglingen ist das nicht validiert.** Nichts auf dieser Seite lief bisher an echter Hardware, und kein Radarmodul auf dem Markt ist für Säuglinge ausgelegt. Die Regel ist durch automatische Tests mit simulierten Messwerten abgedeckt; niemand hat bisher gemessen, wie oft sie eine echte Pause übersieht oder einen Fehlalarm auslöst. Für kein Überwachungsgerät ist belegt, dass es den plötzlichen Kindstod verhindert. Verlass dich nicht auf den Hinweis, lass ihn nicht das Nachsehen bei deinem Kind ersetzen, und halte dich weiter an die [Regeln für sicheren Schlaf](safety-and-privacy.md#grundregeln-für-sicheren-schlaf).

Der Alarm ist ausgeschaltet, wenn du CheckBaby installierst. In diesem Zustand läuft die Regel im **Schattenmodus**: Sie zeichnet auf, sagt aber niemandem Bescheid. Lass das so, bis du dir ihre Aufzeichnungen mindestens zwei Wochen lang angesehen hast.

## Die zwei Arten von Quellen

Ein Schlafplatz kann von jeder Art eine haben. Beide lassen sich zusammen nutzen.

### Ein Radarsensor (Vitalstatus- oder Atemraten-Entität)

Du kannst im Schlafplatz einen **Vitalstatus-Sensor (Radar)** (empfohlen bei CheckBabys eigener ESPHome-Firmware, siehe unten) und/oder einen **Atemraten-Sensor (Radar)** eintragen. Ein Schlafplatz funktioniert damit auch komplett im **reinen Radar-Betrieb** ohne Kamera und ohne Mikrofon (in diesem Fall wird `vital_sensor` als Kernquelle überwacht).

Ist ein **Vitalstatus-Sensor (Radar)** eingetragen, hat er Vorrang vor der reinen Atemrate und nutzt denselben Vertrag wie die Vital-Engine (`periodic` / `breathing`, `gross_motion`, `no_motion`, `bed_empty`, `unusable`). Bei `gross_motion` zeigt „Atembewegung“ **unbekannt** (nicht „aus“), und ohne Kamera/Bewegungssensor steuert `gross_motion` auch die Bewegungserkennung.

Ohne Vitalstatus-Sensor liest CheckBaby den **Atemraten-Sensor (Radar)** alle zwei Sekunden und deutet ihn so:

| Zustand der Entität | Bedeutung für CheckBaby |
|---|---|
| Eine Zahl ab 5 pro Minute | Brauchbar, Atembewegung gesehen. Die Zahl wird als „Atemrate (Schätzung)“ angezeigt (und im Attribut `sources` je Quelle aufgeschlüsselt). |
| Null, während der Präsenzsensor für das Bett (und, falls eingetragen, das Abstandsfenster) gerade „im Bett“ sagt | Brauchbar, keine Atembewegung gesehen. |
| Null ohne diese Bestätigung | Nicht brauchbar: So meldet der MR60BHA2, dass er niemanden sieht (siehe unten). Die Ausfallüberwachung meldet `vital_sensor`, außer ein Bett-Sensor sagt, dass das Bett leer ist. |
| Über null, aber unter 5 pro Minute | Nicht brauchbar. So langsam atmet niemand im Schlaf; der MR60BHA2 zeigt 1,0, wenn er keine Atembewegung sieht oder den Brustkorb verloren hat. Kurze Einbrüche sind keine Störung: `vital_sensor` kommt erst, wenn der Wert 60 Sekunden lang so bleibt. Mit dem Schalter **Radar-Rate unter 5 heißt keine Atembewegung** zählt er dagegen wie eine bestätigte Null (siehe unten). |
| `unavailable`, `unknown`, keine Zahl, oder die Entität fehlt | Nicht brauchbar. Die Ausfallüberwachung meldet `vital_sensor`, außer ein Bett-Sensor sagt, dass das Bett leer ist. |
| Jeder Wert, den der Sensor seit 120 Sekunden nicht erneut gemeldet hat | Nicht brauchbar, wie oben. Ein Sensor, der ausgefallen ist, während er eine Rate anzeigte, sähe sonst aus wie einer, der sie noch misst. |

In die Regel geht nur die Unterscheidung „Bewegung gesehen oder nicht“ ein. Die Rate selbst wird angezeigt und nicht bewertet, weil noch niemand weiß, ob ein für Erwachsene gebautes Modul bei einem Neugeborenen plausible Raten meldet.

Die 120 Sekunden zählen ab der letzten Meldung des Sensors, auch wenn er denselben Wert noch einmal gemeldet hat. Ein Sensor, der nur bei einer Änderung meldet und zwei Minuten lang eine gleichbleibende Rate hält, erscheint deshalb als Störung `vital_sensor`; dasselbe gilt für einen Filter in der Konfiguration des Sensors, der wiederholte Werte unterdrückt. „Atembewegung“ ist in dieser Zeit unbekannt.

Das Feld **Herzraten-Sensor (Radar)** wird als „Herzrate (Schätzung)“ angezeigt und löst nie einen Alarm aus. Werte außerhalb von 30–220/min (wie `0` oder `1,0`) sowie Werte bei leerem Bett werden verworfen und als „unbekannt“ angezeigt. Die Herzbewegung eines Babys ist noch einmal deutlich kleiner als seine Atembewegung, und der Wert ist nicht gegen ein Referenzgerät geprüft.

### Die Vital-Engine

Die Vital-Engine ist ein eigenes Programm im Ordner `engine/` des Repositorys. Sie liest den niedrig aufgelösten Stream der Kamera, betrachtet einen Bildausschnitt über dem Oberkörper des Kindes und veröffentlicht, ob sie dort eine periodische Bewegung im Bereich der Atmung sieht. Sie läuft bewusst außerhalb von Home Assistant: Video in Home Assistant zu dekodieren, würde bei einem Fehler deine gesamte Hausautomation gefährden.

Ihre Signalverarbeitung wurde nur mit künstlichen Signalen getestet. Sie hat noch nie eine echte Kamera, einen echten Raum oder ein echtes Kind gesehen, und ihre Schwellen sind an künstlichen Daten eingestellt. Die Verpackung als Home-Assistant-Add-on ist ungetestet. Wie du sie startest, was genau getestet wurde und ihre eigene Liste von Grenzen stehen in [`engine/README.md`](../../engine/README.md) (englisch).

Trage im Schlafplatz unter **ID der Vital-Engine** die ID der Engine ein. CheckBaby abonniert dann zwei MQTT-Themen. Das Präfix `checkbaby/engine` ist in der Integration fest; lass `topic_prefix` der Engine also auf dem Standardwert.

| Thema | Nutzlast |
|---|---|
| `checkbaby/engine/<id>/availability` | `online` oder `offline` |
| `checkbaby/engine/<id>/state` | JSON, etwa alle zwei Sekunden, zum Beispiel `{"status": "periodic", "rate": 38.0, "confidence": 0.6, "motion": 0.4, "ts": 1800000000.0}` |

CheckBaby liest `status` und `rate` und ignoriert die übrigen Schlüssel:

| `status` | Bedeutung für CheckBaby |
|---|---|
| `periodic` | Brauchbar, Atembewegung gesehen; `rate` wird als geschätzte Rate angezeigt. |
| `gross_motion` | Brauchbar, das Kind bewegt sich. Die Atmung ist nicht messbar, aber es gibt ein Lebenszeichen. |
| `no_motion` | Brauchbar, weder periodische noch grobe Bewegung. |
| alles andere, zum Beispiel `unusable` | Nicht brauchbar: verdeckt, Kind nicht im Bild, zu dunkel, zu viel Bildrauschen. |

Kommt 15 Sekunden lang keine Zustandsmeldung, gilt der letzte Messwert nicht mehr als brauchbar. Nach 30 Sekunden, oder wenn die Engine `offline` meldet, meldet die Ausfallüberwachung `engine`.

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

Der Alarm ist kritisch. Er endet, sobald eine Quelle wieder Bewegung sieht oder eine der Bedingungen nicht mehr zutrifft.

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

In all diesen Fällen bleibt die Regel still. Solange gar keine Quelle brauchbar ist, zeigt der Binärsensor „Atembewegung" **unbekannt**. Das ist Absicht: Ein unbrauchbares Signal ist ein sichtbarer Zustand, kein Alarm und nie „alles in Ordnung". Es heißt aber auch, dass der Hinweis über lange Strecken blind sein kann, ohne dass dich eine Benachrichtigung darauf hinweist. Schau auf den Sensor.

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
- **An:** Dieselbe Lage löst einen kritischen Alarm aus: alle Handys, Wiederholung alle 30 Sekunden, lokaler Alarm nach einer Minute.

Schaltest du den Alarm ein, während ein aufgezeichneter Alarm besteht, meldet er sich sofort. Schaltest du ihn aus, während er ertönt, wird die Benachrichtigung entfernt.

Der Schalter entscheidet auch, wie schwer eine ausgefallene Quelle wiegt. Solange er aus ist, wird ein Radarsensor ohne Messwert (`vital_sensor`) oder eine Vital-Engine, die offline ist (`engine`), in der Liste der Störungen und als Hinweis angezeigt, sendet aber keine Benachrichtigung. Solange er an ist, hängt ein Alarm an diesen Quellen: Fällt eine aus, entsteht die Warnung „Überwachung gestört", die nach fünf Minuten kritisch wird. Im reinen Radar-Betrieb ohne Tonquelle ist das Radar immer eine Kernquelle.

Ein sinnvoller Umgang mit dem Schattenmodus: mindestens 14 Nächte laufen lassen, jeden Morgen die Diagnose herunterladen oder den Sensor „Alarmstufe" mit seinen Attributen aufzeichnen, und zählen, wie oft die Regel galt, obwohl alles in Ordnung war. Dabei hilft der Nachtbericht (Taste „Nachtbericht senden“ oder Aktion `checkbaby.night_report`): Er nennt für jede Vitalquelle, während wie viel Prozent des Schlafs sie einen brauchbaren Messwert hatte, wie oft sie ausgesetzt hat und wie lange höchstens, und wie oft die Regel galt, davon wie oft nur aufgezeichnet. Eine Quelle, die nachts oft aussetzt, taugt nicht für den Alarm, gleich wie selten sie fehlalarmiert. Ob eine aufgezeichnete Regel ein Fehlalarm war, kann nur jemand beurteilen, der nachgesehen hat; das zählt CheckBaby nicht für dich.

### Warum 20 Sekunden die Untergrenze sind

Neugeborene atmen unregelmäßig. Pausen bis etwa zehn Sekunden gehören in den ersten Wochen zur normalen Atmung. Eine kürzere Zeit würde bei gesunden Kindern jede Nacht Alarme auslösen, und auf Alarme, die meist falsch sind, reagiert irgendwann niemand mehr. Die Zeit lässt sich deshalb nicht unter 20 Sekunden stellen.

## Bekannte Grenzen

- **Pucksack, Schlafsack und dicke Decken** verbergen die Bewegung vor einer Kamera.
- **Seitenlage mit dem Rücken zur Kamera**, ein flacher Kamerawinkel und Bildrauschen bei Infrarot schwächen das Videosignal.
- **Ein Ventilator oder ein Mobile im Bildausschnitt** der Engine erzeugt eine eigene periodische Bewegung.
- **Radarmodule sind für Erwachsene** bei bis zu 1,5 m ausgelegt. Ein Neugeborenes hat einen viel kleineren Brustkorb, atmet 30- bis 60-mal pro Minute und hat einen Puls von 100 bis 160. CheckBabys eigene MR60BHA2-ESPHome-Firmware wertet dafür direkt die rohen `0x0A13`-Phasenframes im Säuglings-Frequenzband (20–90/min, 90–200 bpm) aus – dennoch bleibt sie unvalidiert an echten Säuglingen.
- **Ein Ende der Atembewegung direkt nach einer großen Bewegung wird nicht erkannt**, bis die Quelle wieder Atembewegung gesehen hat. Siehe [oben](#stille-nach-einer-großen-bewegung-zählt-nicht).
- **Ein leeres Bett sieht aus wie ein Kind, das sich nicht bewegt.** Ein Radar, das null meldet, und eine Engine, die `no_motion` meldet, sagen für beides dasselbe. Das Herausheben des Kindes löst den Alarm normalerweise nicht aus, weil es eine große Bewegung ist und weil die Quellen vergessen, was sie gesehen haben, solange jemand beim Kind ist. Ein Präsenzsensor für das Bett (oder die 2D-Bettzone unserer MR60BHA2-Firmware) bleibt der verlässliche Weg, CheckBaby zu sagen, dass das Bett leer ist.
- **Eine Schwenkkamera, die bewegt wurde**, zeigt nicht mehr den Ausschnitt, für den die Engine eingerichtet wurde.
- **Ein Haustier in Bewegung, ein Vorhang oder der Arm eines Elternteils** kann als Lebenszeichen zählen.
- **Jede Quelle kann verspätet sein.** Die Regel legt ihre 20 Sekunden oder mehr auf die Verzögerung der Quelle obendrauf. Die Vital-Engine beurteilt ein Fenster von bis zu 25 Sekunden und meldet `no_motion` deshalb erst einige Zeit, nachdem die Atembewegung aufgehört hat: 18 bis 21 Sekunden in ihren Tests mit künstlichen Signalen. Über den Kameraweg liegt der Hinweis deshalb etwa 40 Sekunden oder mehr hinter dem Ereignis.
- **Die Vital-Engine meldet nur Raten zwischen 18 und 90 pro Minute** als Atembewegung, und nach jeder größeren Bewegung meldet sie etwa 12 Sekunden lang `gross_motion`, bevor sie wieder urteilen kann.

## Hinweise zur Hardware

### Seeed MR60BHA2

Ein 60-GHz-Radarmodul, als Kit mit einem XIAO ESP32-C6 erhältlich.

**Empfohlen: CheckBabys eigene ESPHome-Firmware ([`esphome/README.de.md`](../../esphome/README.de.md)).** Sie ersetzt Seeeds Standard-Komponente auf dem XIAO ESP32-C6 durch [`checkbaby_mr60bha2`](../../esphome/mr60bha2-checkbaby.yaml): Sie wertet die rohen `0x0A13`-Phasenframes im umschaltbaren Säuglings- und Erwachsenen-Band aus, filtert mit einer 2D-Bettzone (`0x0A04`), erkennt grobe Bewegung über Doppler/Phasengeschwindigkeit, sendet alle 2 s ohne Deduplizierung, setzt eingefrorene Werte bei leerem Bett auf `unknown` und schaltet die RGB-LED beim Start aus.

Wer stattdessen zunächst bei der Werks-Firmware von Seeed bleibt: Eine einfache Beispielkonfiguration liegt in [`esphome-mr60bha2.yaml`](../examples/esphome-mr60bha2.yaml); die bekannten Grenzen der Werks-Firmware stehen unten.

- Mit eigener CheckBaby-Firmware: „Vital Status“, „Breathing Rate“, „Heart Rate“, „In Bed“ und (optional) „Motion“ direkt im Schlafplatz eintragen.
- Mit Werks-Firmware: „Real-time respiratory rate“ unter „Atemraten-Sensor (Radar)“, „Real-time heart rate“ unter „Herzraten-Sensor (Radar)“ und „Distance to detection object“ unter „Abstandssensor (Radar)“ eintragen („Person Information“ erfasst den ganzen Raum).
- Vor dem Einsatz am Kind: an einem Erwachsenen (im Profil „Adult (Desk Test)“) gegen eine Smartwatch oder ein Pulsoximeter testen, 20 Sekunden die Luft anhalten und prüfen, ob `no_motion` gemeldet wird, sowie den Raum verlassen und prüfen, ob das Bett leer wird und der Puls auf `unknown` geht.

#### Erste Schritte mit dem Kit

Die Schritte stammen aus der [Anleitung von Seeed](https://wiki.seeedstudio.com/ha_with_mr60bha2/). Sie wurden im Dezember 2026 an einem echten Kit nachvollzogen und funktionierten wie beschrieben (Firmware des Kits: ESPHome 2024.12.2, Projekt `seeedstudio.mr60bha2_kit` 2.0; Home Assistant 2026.10.4).

1. Das Kit kommt laut Seeed mit ESPHome-Firmware. Für den Anfang musst du nichts flashen. Strom über USB-C genügt; ein Ladegerät reicht, ein Computer ist nicht nötig.
2. Das Gerät öffnet ein eigenes WLAN namens `seeedstudio-mr60bha2`. Verbinde ein Handy oder Notebook damit, öffne `192.168.4.1` und trage dein WLAN ein. Der ESP32-C6 funkt nur im 2,4-GHz-Band.
3. In Home Assistant erscheint es unter Einstellungen → Geräte & Dienste als entdecktes ESPHome-Gerät „Seeed Studio MR60BHA2 Kit …". Übernimm es.
4. Das Gerät bringt diese Entitäten mit: „Real-time respiratory rate" (Atemrate), „Real-time heart rate" (Herzrate), „Person Information" (Ziel vorhanden), „Distance to detection object", „Target Number", dazu einen Helligkeitssensor und eine RGB-LED als Licht. Schalte die LED aus, bevor das Gerät an ein Bett kommt.
5. Mach den Vortest an einem Erwachsenen (letzter Punkt der Liste oben), bevor du etwas in CheckBaby einträgst.
6. Trage dann im Schlafplatz „Real-time respiratory rate" unter „Atemraten-Sensor (Radar)" und „Real-time heart rate" unter „Herzraten-Sensor (Radar)" ein. Lass den Schalter „Atembewegungs-Alarm" aus.

Für den produktiven Einsatz im Kinderzimmer empfiehlt sich der Umstieg auf [`esphome/mr60bha2-checkbaby.yaml`](../../esphome/mr60bha2-checkbaby.yaml) (Anleitung in [`esphome/README.de.md`](../../esphome/README.de.md)).

#### Was Seeed zum Verhalten des Moduls angibt

Aus derselben Anleitung, für Radar-Firmware ab 1.6.12; nichts davon ist hier gemessen:

- Atem- und Herzrate gelten für **eine ruhig liegende Person in 0,5 bis 1,5 m Abstand**, bei fest montiertem Gerät ohne Erschütterung.
- **Kein Ziel in diesem Bereich: Atem- und Herzrate werden als 0 gemeldet.** Für CheckBaby ist das „niemand in Reichweite“, nicht „keine Atembewegung“; siehe den nächsten Abschnitt.
- **Ziel weiter als 1,5 m entfernt: Die Werte werden nicht mehr aktualisiert und bleiben auf dem letzten Stand.** Ein zu weit montiertes Modul kann also eine Atemrate anzeigen, die es nicht mehr misst. Meldet es den alten Wert dabei weiter, erkennt CheckBaby das nicht; die 120-Sekunden-Grenze greift nur, wenn das Modul verstummt. Bleib deshalb deutlich unter 1,5 m und prüfe den Abstand mit der Entität „Distance to detection object".
- Ventilator, Klimaanlage oder ein wehender Vorhang können ohne Person eine Herzrate ungleich null erzeugen; die Atemrate bleibt dabei laut Seeed 0.
- Die Zahl der Ziele nennt Seeed experimentell.
- Die Firmware des Radarmoduls selbst lässt sich nur über USB im Gehäuse mit einem Programm von Seeed aktualisieren, nicht über ESPHome.

#### Was die ESPHome-Komponente tatsächlich meldet

Laut [Quellcode der ESPHome-Komponente](https://api-docs.esphome.io/seeed__mr60bha2_8cpp_source) (Stand ESPHome 2024.12.2 und 2026.2):

- **Eine Atem- oder Herzrate von 0 wird nie veröffentlicht.** Meldet das Modul selbst 0, verwirft die Komponente den Wert. Hört die Atembewegung vor dem Sensor auf, bleibt in Home Assistant deshalb der letzte Wert stehen und wird nicht neu gemeldet. CheckBaby sieht das erst nach 120 Sekunden als Störung `vital_sensor`, nicht als „keine Atembewegung“.
- **Eine 0 kommt nur, wenn das Modul niemanden sieht.** Dann setzt die Komponente Atemrate, Herzrate und Abstand auf 0 und „Person Information“ auf aus. CheckBaby wertet eine 0 deshalb nur dann als „keine Atembewegung“, wenn ein anderer Bett-Sensor im selben Moment „im Bett“ sagt; sonst gilt die Quelle als unbrauchbar. Ohne diese Regel hätte ein leerer Raum nach dem Herausheben des Kindes wie ein Atemaussetzer ausgesehen.
- Das Kit nutzt eine eigene Fassung der Komponente von Seeed ([MR60BHA2_ESPHome_external_components](https://github.com/limengdu/MR60BHA2_ESPHome_external_components)), die dieselbe 0-Unterdrückung und Deduplizierung enthält. CheckBabys eigene Komponente [`checkbaby_mr60bha2`](../../esphome/README.de.md) ersetzt sie durch Rohphasen-DSP und einen expliziten `vital_status`-Sensor.

Wenn du zunächst auf Seeeds Standard-Firmware bleibst: Gemessen am Kit (Dezember 2026, ein Erwachsener) blieb der Wert beim Luftanhalten nicht stehen und fiel nicht auf 0 – nach etwa 20 bis 30 Sekunden sprang er auf **1,0 und blieb dort**, solange keine Atmung kam. Bei normaler Atmung fällt er aber auch zwischendurch für einige Sekunden auf 1,0. Eine 1,0 heißt also „keine Atembewegung“, wenn sie lange genug anhält.

Dafür gibt es den Schalter **Radar-Rate unter 5 heißt keine Atembewegung** (Standard aus). Ist er an, zählt eine Rate über 0 und unter 5 wie eine bestätigte Null: als „keine Atembewegung“, aber nur, solange ein Bett-Sensor im selben Moment „im Bett“ sagt. Den Alarm löst sie erst aus, wenn sie die Zeit **Keine Atembewegung bis zum Alarm** lang ohne Unterbrechung anhält; die Zeit zählt ab der letzten echten Rate. Stell diese Zeit auf **30 Sekunden** oder mehr, damit die kurzen Einbrüche keinen Alarm auslösen. Zusammen mit der Verzögerung des Moduls vergeht damit bei einem echten Aussetzer etwa eine Minute bis zum Alarm.

Lass den **Atembewegungs-Alarm** dabei zunächst aus: Dann wird jede „keine Atembewegung“ nur aufgezeichnet. Prüfe ein paar Nächte lang am echten Bett, wie oft das vorkommt, während alles in Ordnung ist. Das ist kein Medizinprodukt; das Modul ist für Erwachsene gebaut und am Säugling nicht geprüft.

#### Das Bett über den Abstand erkennen

„Person Information“ sieht den ganzen Raum. Der Abstand zur erkannten Person („Distance to detection object“) sagt dagegen, wo sie ist. Trag ihn im Schlafplatz unter **Abstandssensor (Radar)** ein und stell **Bett ab** und **Bett bis** ein (in Zentimetern, Standard 20 bis 120). Dann gilt:

- Liegt der Abstand 10 Sekunden lang ohne Unterbrechung im Fenster, gilt das Bett als belegt. Direkt nach dem Start zählt der erste Wert im Fenster sofort.
- Liegt er 60 Sekunden lang ohne Unterbrechung außerhalb, oder meldet das Modul 0 (niemand in Reichweite), gilt das Bett als leer. Die lange Zeit ist Absicht: Ein fälschlich leeres Bett pausiert die Alarme, die das Kind betreffen.
- Meldet das Modul zwei Minuten lang keinen Abstand, ist das Bett **unbekannt, nie leer**. Ein verstummtes Radar sagt nichts über das Bett.
- Ist zusätzlich ein Präsenzsensor für das Bett eingetragen, müssen beide „im Bett“ sagen; widersprechen sich beide (einer sagt „im Bett“, der andere „leer“), bleibt das Bett sicherheitshalber **unbekannt** statt „leer“.
- Solange das Bett als leer gilt, ist ein schweigendes Radar keine Störung. Die Atembewegung bleibt in dieser Zeit „unbekannt“.

So findest du das Fenster: Leg dich (oder eine Puppe mit einer Wärmflasche) ins Bett und lies den Abstand ab, steh dann neben dem Bett und lies ihn wieder ab. Das Fenster gehört zwischen beide Werte, mit etwas Luft. Ob das Modul ein Neugeborenes unter einem Schlafsack überhaupt als Ziel erkennt, ist nicht gemessen. Prüfe nach dem Einrichten ein paar Tage lang, ob „Im Bett“ stimmt, bevor du dich darauf verlässt.

#### Erste Erfahrungen mit einem echten Kit

Ein Kit, ein Erwachsener, ein Tag und eine Nacht im Dezember 2026. Das sind Beobachtungen, keine Messungen gegen eine Referenz:

- Die Entitäts-IDs folgen dem Gerätenamen, zum Beispiel `sensor.seeed_studio_mr60bha2_kit_<id>_real_time_respiratory_rate`, `…_real_time_heart_rate` und `binary_sensor.seeed_studio_mr60bha2_kit_<id>_person_information`. Das Kit nutzt keinen API-Schlüssel zur Verschlüsselung.
- **Die Herzrate** war der überzeugendste Wert. Sie bleibt manchmal eine Weile auf einem Wert stehen.
- **Die Atemrate** ist nur mittelmäßig. Schaut die Person nicht zum Sensor, zeigt sie oft **minutenlang 1,0** und springt dann wieder hoch. Beim Luftanhalten springt sie nach 20 bis 30 Sekunden auf 1,0 und bleibt dort. CheckBaby wertet eine Rate über 0 und unter 5 pro Minute deshalb als „kein Messwert“, mit dem Schalter **Radar-Rate unter 5 heißt keine Atembewegung** als „keine Atembewegung“ (siehe oben).
- **Das Modul verstummt, wenn niemand in Reichweite ist.** An einem Tag wurde die Vitalquelle 23-mal als Problem gemeldet, von wenigen Sekunden bis zu einer ganzen Nacht (10 Stunden), jedes Mal, weil die Atemrate zwei Minuten lang nicht gemeldet wurde. Das passt zur Angabe von Seeed, dass die Werte außerhalb der Reichweite nicht mehr aktualisiert werden. Solange niemand am Sensor ist, ist das zu erwarten; am Bett mit einem Kind in Reichweite darf es nicht passieren.
- **„Person Information" meldete den ganzen Tag „erkannt"**, auch wenn niemand vor dem Gerät saß. Die Präsenz reicht etwa 4 m weit und erfasst den ganzen Raum. Nutze sie nicht als „Präsenzsensor für das Bett", bis eine bessere Quelle gefunden ist, sonst hält CheckBaby das Kind für im Bett.
- Abstand und Helligkeit wirkten plausibel; „Target Number" stimmte nicht immer (Seeed nennt sie experimentell).
- Der Atembewegungs-Alarm sollte mit diesem Modul aus bleiben, bis der Test mit angehaltener Luft und leerem Bett am echten Bett gemacht ist.

#### Automations-Vorlagen für das Radar

Drei Vorlagen in [`blueprints/automation/checkbaby/`](../../blueprints/automation/checkbaby/) arbeiten direkt mit den Entitäten des Radars, auch ganz ohne die CheckBaby-Integration. Sie sind für den Vortest gedacht und für alle, die das Radar erst einmal allein ausprobieren wollen. Keine davon lief bisher an einem echten Gerät; sie wurden nur in der Testumgebung von Home Assistant 2026.2 mit simulierten Werten durchgespielt (`tests/test_blueprints.py`).

| Vorlage | Was sie tut |
|---|---|
| [`radar_no_breathing.yaml`](../../blueprints/automation/checkbaby/radar_no_breathing.yaml) | Alarm, wenn das Radar nach einer gemeldeten Atemrate für die eingestellte Zeit (mindestens 20 Sekunden) keine neue meldet, während „Person Information" an ist. Mit der Option **Rate unter 5 heißt keine Atmung** zählt auch eine 1,0, die so lange anhält. Wiederholt die Benachrichtigung, bis wieder eine Rate gemeldet wird, das Bett leer ist oder ein Lebenszeichen kommt, und nimmt sie dann vom Handy. |
| [`radar_reading_check.yaml`](../../blueprints/automation/checkbaby/radar_reading_check.yaml) | Hinweis, wenn das Radar für die eingestellte Zeit keinen brauchbaren Wert liefert, und wenn die geschätzte Rate ohne Unterbrechung außerhalb eines von dir gewählten Bereichs liegt. |
| [`radar_bed_presence.yaml`](../../blueprints/automation/checkbaby/radar_bed_presence.yaml) | Benachrichtigung oder eigene Aktionen, wenn „Person Information" für die eingestellte Zeit an oder aus ist. |

**Warum „keine neue Rate" und nicht „Rate 0":** Die ESPHome-Komponente des MR60BHA2 veröffentlicht eine Atemrate von 0 nie, solange das Modul jemanden sieht; sie verwirft solche Meldungen, und der letzte Wert bleibt einfach stehen. Eine 0 erscheint nur zusammen mit „kein Ziel" (Präsenz aus). Das steht im [Quellcode der Komponente](https://github.com/esphome/esphome/blob/dev/esphome/components/seeed_mr60bha2/seeed_mr60bha2.cpp); ob das Modul bei einer echten Pause aufhört zu melden, ist nicht gemessen. Prüfe es, indem du vor dem Sensor die Luft anhältst. Für Radare, die 0 als „keine Atmung" melden, zählt eine 0 genauso. Die Beispielkonfiguration [`esphome-mr60bha2.yaml`](../examples/esphome-mr60bha2.yaml) setzt die Rate nach 30 Sekunden ohne Meldung auf „unbekannt"; stell die Zeit der Vorlage darunter ein oder entferne diesen Filter.

Die Vorlage für „keine Atembewegung" folgt denselben Regeln wie die Integration: Stille zählt nur nach einer gemeldeten Rate über 0, nie nach „nicht verfügbar"; der Präsenzsensor muss schon 10 Sekunden vor dem Abfall an gewesen sein; jedes Lebenszeichen, das du einträgst (Kamerabewegung, Weinen, Türkontakt, ein Schalter „bin beim Kind"), sperrt den Alarm, solange es an ist und 10 Sekunden nach seiner letzten Änderung. Ein Radar, das während des Alarms ausfällt, beendet ihn nicht.

Die ersten beiden Vorlagen starten im **Aufzeichnungsmodus**: Sie schreiben ins Logbuch und sagen niemandem Bescheid. Lies das Logbuch mindestens zwei Wochen lang, bevor du die Benachrichtigungen einschaltest. Der Bereich der Atemrate ist kein medizinischer Richtwert; schau dir erst an, welche Raten das Modul bei deinem Kind überhaupt meldet.

„Person Information" erfasst den ganzen Raum (siehe „Erste Erfahrungen mit einem echten Kit" oben): In diesen Vorlagen sagt sie nur, dass jemand in Reichweite ist, nicht, dass das Kind im Bett liegt.

**Ist das Radar schon in einem CheckBaby-Schlafplatz eingetragen, wendet die Integration die Regel selbst an.** Lass dann nicht zusätzlich die Vorlage „keine Atembewegung" benachrichtigen, sonst kommt jeder Alarm doppelt.

### Aqara FP2

Der FP2 meldet Präsenz und Zonen lokal über HomeKit. Seine Atemrate, Herzrate und Schlafphase gibt es nur in der Aqara-Cloud; ein Community-Add-on (SleepRadar) liest sie von dort.

- Lokal ist er als **Präsenzsensor für das Bett** nützlich („liegt im Bett").
- Seine Vitaldaten über die Cloud sind bestenfalls experimentell: Sie hängen vom Internet ab, sind für Erwachsene ausgewertet, und ihre Verzögerung ist unbekannt. Nutze sie nicht als alleinigen Grund für einen Alarm.
- Ein Schlafplatz hat ein Feld für eine Atemraten-Entität. Du kannst MR60BHA2 und FP2 nicht als zwei Radarquellen desselben Schlafplatzes eintragen.
- Ob sich zwei 60-GHz-Sensoren am selben Bett gegenseitig stören, wurde nicht geprüft.

Andere Sensoren (Aqara FP300 und FP400) melden nur Präsenz und keine Vitaldaten. DFRobot C1001 und HLK-LD6002 melden Vitaldaten, brauchen aber eine eigene ESP32-Firmware; sie sind Alternativen, falls der MR60BHA2 nicht taugt.
