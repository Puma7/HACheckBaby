# So funktioniert es

[English version](../en/how-it-works.md) · [Zurück zur Übersicht](README.md)

CheckBaby schaut alle zwei Sekunden auf seine Signale, und sofort, wenn sich eine beobachtete Entität ändert. Jedes Mal tut es drei Dinge: Es bestimmt den Zustand des Kindes, es entscheidet, welche Alarme aktiv sein sollen, und es entscheidet, wem jetzt Bescheid gegeben wird.

Alle Zeiten auf dieser Seite sind die Werte im Code. Die einstellbaren sind gekennzeichnet; die Entitäten dazu stehen in [Entitäten und Aktionen](entities-and-actions.md). Keine der Zeiten wurde bisher an einem echten Kind abgestimmt.

## Der Zustand des Kindes

Der Sensor **Zustand** hat sieben Werte. Ein Wechsel hängt immer davon ab, wie lange etwas schon dauert, nie an einem einzelnen Ereignis.

| Zustand | Bedeutung |
|---|---|
| Schläft | Im Bett und ruhig. |
| Unruhig | Seit einer Weile Bewegung oder Geräusch, aber noch nicht wach. |
| Wach | Wach oder gerade hingelegt, und weint nicht. |
| Weint | Weint oder schreit. |
| Betreut | Jemand ist beim Kind. Kindbezogene Alarme pausieren. |
| Nicht im Bett | Der Präsenzsensor meldet ein leeres Bett. |
| Unbekannt | CheckBaby kann es nicht sagen, weil eine Kernquelle ausgefallen oder der Privatmodus an ist. |

„Geräusch" heißt hier: Der Geräuschpegel liegt um mehr als den eingestellten Abstand (Standard 15 dB) über dem gelernten Grundpegel. „Ruhig" heißt: keine Bewegung und kein Geräusch.

Was niemand beurteilen kann, gilt nicht als ruhig. Solange das Beruhigungsgeräusch läuft (Schalter „Beruhigungsgeräusch läuft"), sagt der Pegel nichts über das Kind: Dann entscheidet allein die Bewegung, und ohne Bewegungsquelle bleibt der Zustand, wie er ist, bis das Geräusch zu Ende ist, höchstens eine Stunde. Auch solange der Bewegungssensor nicht verfügbar ist und keine Vitalquelle für ihn einspringt, wird ein waches oder unruhiges Kind nicht zu „Schläft".

Die Regeln werden in dieser Reihenfolge geprüft:

1. **Unbekannt**, wenn eine Kernquelle gestört ist (siehe [Ausfallüberwachung](#die-ausfallüberwachung)) oder der Privatmodus an ist. Ein fehlendes Signal wird nie als „Schläft" angezeigt.
2. **Betreut**, solange der Türkontakt offen ist, die Kamera eine Person sieht (falls du diese Option eingeschaltet hast) oder der Bett-Sensor einen der Zustände für „jemand ist beim Kind“ meldet, und noch 20 Sekunden, nachdem die Tür geschlossen wurde oder die Person gegangen ist.
3. **Nicht im Bett**, solange der Präsenzsensor aus ist.
4. **Weint**, sobald 8 Sekunden lang ununterbrochen Weinen oder 3 Sekunden lang Schreien zu hören war. Ist die Wein-Dauer bis zur Warnung kürzer als 8 Sekunden (durch „Empfindlichkeit" oder den Babysitter-Modus), folgt der Zustand dieser kürzeren Zeit, damit er nie hinter der Warnung zurückbleibt. Der Zustand bleibt „Weint", bis 60 Sekunden lang keines von beiden zu hören war; dann wird er „Wach".
5. Sonst bewegt sich der Zustand so:

| Von | Nach | Wann |
|---|---|---|
| Schläft | Unruhig | 20 Sekunden ununterbrochen Bewegung oder Geräusch |
| Unruhig | Schläft | 120 Sekunden ruhig |
| Unruhig | Wach | 180 Sekunden nach Beginn der Unruhe immer noch Bewegung oder Geräusch |
| Wach | Schläft | 300 Sekunden ruhig |
| Betreut, Nicht im Bett | Wach | Sobald der Grund endet; das Kind gilt als wach, bis es 300 Sekunden ruhig war |
| Unbekannt | Schläft oder Wach | Wenn das Signal zurück ist: schläft, wenn in diesem Moment weder Bewegung noch Geräusch da ist, sonst wach |

Diese sieben Zeiten sind in dieser Version fest. Der Plan sieht vor, sie je Altersprofil einstellbar zu machen; das ist nicht umgesetzt.

Der Zustand wird auch bei ausgeschalteter Überwachung bestimmt. Nur die Alarme hängen am Schalter.

Mit den Aktionen `checkbaby.start_sleep` und `checkbaby.end_sleep` kannst du den Zustand von Hand auf „Schläft" oder „Wach" setzen; die Regeln laufen von dort weiter.

## Welche Alarme es gibt

| Alarmgrund | Stufe | Wann |
|---|---|---|
| Weinen | Warnung, dann kritisch | 15 Sekunden ununterbrochen Weinen oder Schreien (einstellbar, skaliert durch Empfindlichkeit und Modus). Kritisch, sobald die Warnung 180 Sekunden unbeantwortet ist (einstellbar). Er endet, wenn der Zustand „Weint" verlässt, also etwa eine Minute nach dem Ende des Weinens, oder wenn jemand hereinkommt. |
| Keine Atembewegung | Kritisch | Siehe [Vitalquellen](vital-sources.md). Wird nur aufgezeichnet und nicht gemeldet, solange der Schalter „Atembewegungs-Alarm" aus ist. |
| Risiko für die Atemwege, Bauchlage, Lose Gegenstände im Bett, Kamerablick verdeckt | Hinweis bis kritisch | Nur aus der KI-Bewertung, siehe [KI-Bewertung](ai-assessment.md). |
| Bett verlassen | Warnung | Nur im Profil Kleinkind: Der Präsenzsensor wechselt von an auf aus, während niemand beim Kind ist. Für diesen und den nächsten Alarm zählt nur, was bei eingeschalteter Überwachung und ausgeschaltetem Privatmodus geschieht. Fällt der Bett-Sensor danach aus, beendet das sie nicht. |
| Bett leer, niemand gesehen | Warnung | Profile Neugeborenes und Säugling: Der Präsenzsensor wechselt von an auf aus, während niemand beim Kind ist. Ein jüngeres Kind kann nicht herausklettern; entweder ist etwas Ernstes passiert oder der Bett-Sensor irrt, und ein falsches „leer“ pausiert die Alarme, die das Kind betreffen. Endet, wenn jemand hereinkommt oder das Bett das Kind wieder meldet. |
| Haustier im Bett | Warnung | Frigate sieht eine Katze oder einen Hund in der Bett-Zone. |
| Raumklima | Hinweis oder Warnung | Die Raumtemperatur liegt seit 10 Minuten außerhalb des eingestellten Bereichs. Warnung bei mehr als 3 °C Abweichung, sonst Hinweis. Aus einer Warnung wird erst wieder ein Hinweis, wenn die Abweichung höchstens 2,5 °C beträgt. Der Alarm bleibt, solange der Sensor keinen Wert hat, denn ein Zimmer kühlt nicht ab, weil das Thermometer ausfällt. Dasselbe gilt für die Luftfeuchte. |
| Luftfeuchte | Hinweis | Die Luftfeuchte liegt seit 10 Minuten außerhalb des eingestellten Bereichs (Standard 35–60 %). Nie mehr als ein Hinweis: Trockene Luft trocknet die Atemwege aus, feuchte Luft fördert Schimmel, beides ist nachts nicht dringend. |
| Rauch oder CO | Kritisch | Einer der eingerichteten Melder ist an. Wird durchgereicht, auch wenn die Überwachung aus oder der Privatmodus an ist. Ein Melder, der während des Alarms ausfällt, beendet ihn nicht. |
| Überwachung gestört | Hinweis, oder Warnung, dann kritisch | Es gibt mindestens eine Störung der Überwachung. Eine leichte Störung ist ein Hinweis. Jede andere Störung ist eine Warnung und wird nach 5 Minuten kritisch. Siehe [Ausfallüberwachung](#die-ausfallüberwachung). |
| Kein Internet | Hinweis | Der Sensor für die Internetverbindung ist aus. |
| Überwachung war unterbrochen | Warnung | Nach einem Start: Die Überwachung war an, und CheckBaby lief zwei Minuten oder länger nicht. |
| Testalarm | Kritisch (oder Warnung) | Du hast „Testalarm" gedrückt. |

Außer für Rauch und Testalarme muss die Überwachung an und der Privatmodus aus sein. Bei Betreuung pausieren neue kindbezogene Alarme. Solange Überwachung und Atembewegungs-Alarm aktiv sind, kann ein bereits ausgelöster unbeantworteter kritischer Atembewegungs-Alarm bestehen bleiben, bis er quittiert wurde oder die ursprünglichen Quellen wieder gültige Bewegung melden.

Auch ein Wein-Alarm, auf den niemand reagiert hat, übersteht einen Aussetzer von MQTT, Frigate oder dem Wein-Sensor und einen Neustart. Er endet, wenn jemand quittiert oder hereinkommt oder wenn die Quelle wieder arbeitet und es etwa eine Minute ruhig bleibt. Solange Frigate noch kein neues Weinen gemeldet hat, muss dafür auch der Raum ruhig sein.

Schreien wird nicht sofort kritisch. Es zählt wie Weinen mit kürzerer Bestätigungszeit; kritisch wird es über die Regel „seit drei Minuten unbeantwortet".

## Die drei Alarmstufen

Der Sensor **Alarmstufe** zeigt die höchste Stufe unter den aktiven Alarmen, **Alarmgrund** zeigt den Alarm, der dich am dringendsten braucht: Ein unbeantworteter geht vor einem, den schon jemand gesehen hat, danach zählt die höhere Stufe.

### Hinweis

Es wird nichts gesendet. Der Alarm erscheint in den beiden Sensoren und im Ereignisprotokoll des Diagnose-Downloads.

### Warnung

1. **Sofort:** eine Benachrichtigung an das Handy, das Dienst hat (an alle Handys, wenn „Hat Dienst" auf „Alle" steht, und im Babysitter-Modus immer an alle). Sie enthält das Kamerabild (außer du hast „Kamerabild in Push-Nachrichten anzeigen" unter **Konfigurieren → Wer benachrichtigt wird** ausgeschaltet) und drei Knöpfe: **Gesehen**, **5 min Ruhe** und **Live**, der dein Dashboard öffnet. Unter iOS wird sie als zeitkritisch („time-sensitive") gesendet.
2. **Lokaler Alarm.** Weinen, Verlassen des Betts, ein unbeaufsichtigt leeres Bett, ein Haustier im Bett oder ein Risiko für die Atemwege können nach 60 Sekunden ohne Reaktion lokale Geräte aktivieren. Bei rein lokalem Betrieb oder erkanntem Internetausfall werden sie sofort angefordert.
3. **Nach 180 Sekunden ohne Reaktion** (die Zahl „Eskalation an alle nach“, 60 bis 600 Sekunden): Die Benachrichtigung wird noch einmal gesendet, jetzt an alle Handys.

Kehrt eine bereits gemeldete Warnung innerhalb von 120 Sekunden zurück, nachdem sie geendet hat oder zum Hinweis geworden ist, kann der erste Push bis zum Ende der verbleibenden Sperrzeit warten. Eine anhaltende Warnung kann weiterhin den lokalen Alarm auslösen oder eskalieren. Eine unterdrückte Wiederholung startet die Frist nicht neu.

### Kritisch

1. **Sofort:** eine Benachrichtigung an alle Handys, egal wer Dienst hat, mit den Knöpfen **Gesehen** und **Live**. Ein kritischer Alarm lässt sich nicht zurückhalten, deshalb gibt es dafür keinen Knopf. Unter iOS wird sie als kritischer Hinweis in voller Lautstärke gesendet, unter Android über den Kanal `alarm_stream`, damit sie trotz Stummschaltung und „Nicht stören" ertönt. Für Android-Handys, auf denen „Nicht stören" `alarm_stream` trotzdem stumm lässt, kannst du sie zusätzlich unter **Konfigurieren → Wer benachrichtigt wird → Android-Sprachalarm bei kritischen Alarmen (optional)** anhaken (`alarm_stream_max`). Beides braucht eine Berechtigung auf dem Handy, siehe [Fehlersuche](troubleshooting.md#ein-kritischer-alarm-ertönt-nicht).
2. **Alle 30 Sekunden** wird die Benachrichtigung wiederholt, bis jemand quittiert oder die Ursache endet. Nach zehn Minuten kommt sie einmal pro Minute und nach einer Stunde alle fünf Minuten, weil der Push-Dienst nur 500 Nachrichten pro Handy und Tag annimmt. Der lokale Alarm läuft ohne Pause weiter.
3. **Lokaler Alarm.** Er schaltet normalerweise 60 Sekunden nach der ersten Benachrichtigung ein, auf die niemand reagiert hat. Eine vorausgehende Warnung zählt mit. Ohne diese Wartezeit schaltet er in drei Fällen ein: Es gibt kein Handy, das Home Assistant benachrichtigen kann, kein Benachrichtigungsdienst eines Handys nimmt die Nachricht innerhalb weniger Sekunden an, oder dein Internet-Sensor meldet, dass die Verbindung ausgefallen ist. Prüfe selbst, ob du das Gerät hörst oder siehst.

   **CheckBaby merkt oft nicht, dass eine Push-Nachricht gescheitert ist.** Sind die Server von Apple oder Google nicht erreichbar oder lehnen sie eine Nachricht ab, schreibt Home Assistant das meist nur in sein Protokoll. CheckBaby hält die Nachricht dann für gesendet, und der lokale Alarm wartet die vollen 60 Sekunden. Wir empfehlen dir deshalb dringend zwei Dinge: einen **lokalen Alarm** in deinem Schlafzimmer und einen **Internet-Sensor**, damit dieser Alarm bei einem Internetausfall nicht wartet. Wie du beides einrichtest, steht unter [Installation](installation.md#wenn-das-internet-ausfällt).

Kritische Alarme werden nie durch Schlummern oder die 120-Sekunden-Regel zurückgehalten.

Eine gemeinsam genutzte Sirene oder Leuchte bleibt aktiv, solange noch ein Alarm eines Kindes sie benötigt. CheckBaby prüft den gemeldeten Gerätezustand und wiederholt fehlgeschlagene Befehle. Der gemeldete Zustand allein belegt keine hörbare oder sichtbare Ausgabe.

Ein lokaler Alarm, der schon an ist, bleibt an, wenn seine Warnung kritisch wird.

### Beispiel: Weinen, auf das niemand reagiert

Mit den Standardwerten, gezählt ab dem Moment, in dem Frigate Weinen meldet:

| Zeit | Was passiert |
|---|---|
| 8 s | Der Zustand wird „Weint". |
| 15 s | Warnung an das Handy, das Dienst hat. |
| 75 s | Lokaler Alarm an. |
| 195 s | Der Alarm wird kritisch: Benachrichtigung an alle Handys. Der lokale Alarm bleibt an. |
| danach alle 30 s | Die kritische Benachrichtigung wird wiederholt, nach zehn Minuten seltener. |

Die Wiederholung an alle Handys nach 180 Sekunden fällt hier mit dem Schritt zu kritisch zusammen; du siehst also eine Benachrichtigung, nicht zwei.

## Wo ein Alarm ankommt

Eine Warnung oder ein kritischer Alarm kann drei Wege nehmen: das Handy, die Benachrichtigungen von Home Assistant selbst und den lokalen Alarm. Ein Hinweis nimmt keinen davon; er steht nur in den Sensoren.

### Das Handy ist der Hauptalarm

Die Benachrichtigung der Home-Assistant-App ist das, was dich wecken soll. Ein kritischer Alarm wird so gesendet, dass er ertönt, obwohl das Handy stumm ist oder „Nicht stören" eingeschaltet hat. Das Handy muss das erlauben, siehe [Fehlersuche](troubleshooting.md#ein-kritischer-alarm-ertönt-nicht).

Eine Benachrichtigung läuft normalerweise von Home Assistant über die Server von Apple oder Google zum Handy. Sie braucht deshalb das Internet, zu Hause und am Handy. Laut ihrer Dokumentation kann die Home-Assistant-App Benachrichtigungen auch direkt über das Heimnetz empfangen: unter Android mit der Einstellung „Persistent connection" (dauerhafte Verbindung) in den Einstellungen der App, unter iOS als „Local Push", solange das Handy in einem WLAN ist, das in der App als intern eingetragen ist. Das ist eine Funktion der App, die du dort einschaltest. CheckBaby wurde damit nicht ausprobiert.

### Die Benachrichtigungen von Home Assistant

Jede Warnung und jeder kritische Alarm erscheint zusätzlich in den Benachrichtigungen von Home Assistant selbst (die Glocke in der Seitenleiste). So ist auch ohne Handy immer etwas zu sehen, zum Beispiel auf einem Tablet an der Wand.

- Der Eintrag entsteht, wenn der Alarm zum ersten Mal gesendet wird, und wird erneuert, wenn der Alarm eine Stufe steigt.
- Er verschwindet, wenn der Alarm endet, wenn jemand auf „Gesehen" tippt oder wenn die Warnung mit „5 min Ruhe" zurückgehalten wird.
- Dasselbe gilt für jedes Handy, das den Alarm bekommen hat, auch für das eines Babysitters nach dem Ende des Babysitter-Modus.
- Ein **Testalarm** schreibt einen zweiten Eintrag, den Zustellbericht. Er nennt, welche Benachrichtigungsdienste die Nachricht angenommen haben, welche nicht erreichbar waren, welche Geräte als lokaler Alarm eingetragen sind und welche davon nicht erreichbar sind, und er sagt, was du am Handy prüfen kannst, wenn dort nichts erschienen ist. Der Bericht bleibt stehen, auch nachdem der Test beantwortet ist. „Angenommen" heißt: Home Assistant hat die Nachricht übernommen und CheckBaby keinen Fehler gemeldet. Ging sie auf dem Weg zu Apple oder Google verloren, steht das nur im Protokoll von Home Assistant. Ob sie auf dem Handy erschienen ist, kannst nur du sehen.
- Die Ergebnisse der Tasten „Schnell-Check", „Nachtbericht senden" und „KI-Check jetzt" erscheinen ebenfalls dort, siehe [Entitäten und Aktionen](entities-and-actions.md#tasten).

Diese Einträge machen kein Geräusch. Sie sind ein Ort zum Nachsehen, kein Alarm.

### Der lokale Alarm

Das Feld „Lokaler Alarm (Sirene, Licht, Schalter)" ist für Geräte, die Home Assistant selbst schaltet. Das ist der Weg, der ganz ohne Internet funktioniert, solange das Gerät lokal gesteuert wird und nicht über die Cloud seines Herstellers. Wann er einschaltet, steht unter [Die drei Alarmstufen](#die-drei-alarmstufen).

Das Gerät muss in Home Assistant erreichbar sein. Eine smarte Lampe, die am Wandschalter aus ist, bleibt dunkel; die Ausfallüberwachung meldet das als `local_alarm`, siehe [Ausfallüberwachung](#die-ausfallüberwachung).

Wird der Eintrag eines Kindes deaktiviert, gelöscht oder neu geladen, schaltet CheckBaby jeden lokalen Alarm aus, den es eingeschaltet hat, sofern ihn kein anderes Kind noch braucht. Ein Gerät, das schon an war, bevor CheckBaby es geschaltet hat, bleibt unberührt. Nach dem Neuladen schaltet der Alarm wieder ein, wenn ein wiederhergestellter Alarm ihn noch braucht; dazwischen ist er einige Sekunden still.

### Wanddisplays und Tablets

Ein Wanddisplay oder ein Tablet, das ein Dashboard von Home Assistant zeigt, kann Alarme ebenfalls anzeigen:

- **Die CheckBaby-Seite:** Öffne **CheckBaby** in der Seitenleiste oder leg die CheckBaby-Karte auf dein Dashboard. Sie hat die Taste „Gesehen“ und sagt es, wenn sie die Verbindung verliert.
- **In einem Dashboard aus Standardkarten:** Eine bedingte Karte auf dem Binärsensor „Unbeantworteter Alarm" ist nur sichtbar, solange eine Warnung oder ein kritischer Alarm unbeantwortet ist. Das [Beispiel-Dashboard](../examples/dashboard.de.yaml) enthält eine solche Karte mit der Taste „Gesehen".
- **Als lokaler Alarm:** Hat das Display ein Relais, ein Licht oder eine Sirene, die Home Assistant schalten kann (eine Entität vom Typ Schalter, Licht oder Sirene), kannst du sie unter „Lokaler Alarm" wählen.
- **Ein Ton oder ein blinkendes Licht:** Nimm die Ereignis-Entität „Alarm" in einer eigenen Automation oder die Vorlage [`alert_light.yaml`](../../blueprints/automation/checkbaby/alert_light.yaml), die einem Licht bei einer Warnung eine Farbe gibt und bei einem kritischen Alarm eine andere.

Nichts davon wurde mit einem bestimmten Produkt ausprobiert. Ob ein Display seinen Bildschirm aufweckt oder einen Ton abspielen kann, hängt vom Display ab.

## Quittieren und Schlummern

**Auf dem Handy** quittiert „Gesehen“ nur den angezeigten Vorfall. „5 min Ruhe“ pausiert nur diese Warnung. Tasten einer älteren Benachrichtigung können keinen neuen Vorfall quittieren. **In Home Assistant** gelten die Tasten und Aktionen für alle entsprechenden Alarme des gewählten Kindes. Prüfe vorher alle offenen Alarme.

| Bedienelement | Benachrichtigung auf dem Handy | HA-Taste oder Aktion |
|---|---|---|
| Gesehen | Ein aktueller Vorfall | `checkbaby.acknowledge` quittiert alle aktiven Warnungen und kritischen Alarme des gewählten Kindes. |
| 5 min Ruhe | Eine aktuelle Warnung für fünf Minuten | Die Taste pausiert Warnungen fünf Minuten. `checkbaby.snooze` pausiert laufende und neue Warnungen für 1 bis 120 Minuten. Eine Warnung, die danach noch besteht, beginnt von vorn: zuerst das Handy, das Dienst hat, und alle Handys erst, wenn wieder niemand reagiert. |

Die Quittierung beendet Wiederholungen des betroffenen Alarms. Die Überwachung läuft weiter. Testalarm und Unterbrechungsmeldung enden mit der Quittierung. Steigt ein anderer quittierter Alarm auf eine höhere Stufe, kann er sich erneut melden. Nur **„Gesehen“ in der Testbenachrichtigung** bestätigt beim Funktionstest die Rückmeldung des Handys.

**Wenn es nach „Gesehen“ weitergeht:** Halten Weinen, fehlende Atembewegung, ein Haustier im Bett oder Rauch 10 Minuten nach dem Tippen auf **Gesehen** noch an, meldet sich der Alarm erneut und beginnt von vorn, mit lokalem Alarm und dem Schritt zu kritisch. Ein Tippen im Halbschlaf beendet die Nachtwache also nicht. Die Zeit änderst du mit der Zahl **Nach „Gesehen“ erneut erinnern** (0 schaltet das ab). Solange CheckBaby weiß, dass jemand beim Kind ist, passiert das nicht. Alarme, die mit dem Tippen wirklich erledigt sind, zum Beispiel wenn das Kind das Bett verlassen hat, wiederholen sich nicht.

**Überwachung gestört:** „Gesehen“ gilt für die Störungen, die in diesem Moment aufgeführt sind. Kommt eine weitere ernste Störung dazu, wirst du erneut benachrichtigt, zuerst als Warnung und nach 5 Minuten kritisch. Eine Störung, die nur innerhalb von zwei Minuten kommt und geht, bleibt ruhig, ebenso eine, die aus einer bekannten folgt (Frigate ausgefallen, deshalb kein Ton).

Eine pausierte Warnung bleibt unbeantwortet. Besteht sie weiter, kann sie sich nach der Pause erneut melden. Bei Weinen beginnt die Frist bis zur kritischen Eskalation nach der Pause von vorn. **Kritische Alarme lassen sich nicht schlummern.**

## Wer Dienst hat

Die Auswahl **Hat Dienst** enthält „Alle" und jedes eingerichtete Handy. Sie bestimmt, wer eine Warnung zuerst bekommt. Kritische Alarme, die Wiederholung nach 180 Sekunden und das Entfernen von Benachrichtigungen gehen immer an alle Handys. Kennt Home Assistant das Handy im Dienst nicht mehr, zum Beispiel weil es in der App umbenannt wurde, geht eine Warnung sofort an alle Handys. Die Ergebnisse von Schnell-Check, Nachtbericht und „KI-Check jetzt" gehen ebenfalls an die Person im Dienst.

## Modi und Empfindlichkeit

**Modus** hat drei Werte:

| Modus | Wirkung |
|---|---|
| Nacht | Der Normalfall. |
| Nickerchen | Verhält sich wie „Nacht". Der Modus wird mit jedem Schlaf im Schlafprotokoll gespeichert. |
| Babysitter | Jede Warnung geht sofort an alle Handys. Die Handys, die unter „Handys der Babysitter" angekreuzt sind (Optionsseite „Wer benachrichtigt wird"), werden zusätzlich zu den Handys der Eltern benachrichtigt; in den anderen Modi bekommen sie nichts. Die Wein-Dauer bis zur Warnung halbiert sich. |

Einen Modus „Aus" gibt es nicht; nimm dafür den Schalter **Überwachung**.

**Empfindlichkeit** skaliert die Wein-Dauer bis zur Warnung: „Niedrig" verdoppelt sie, „Mittel" lässt sie, „Hoch" halbiert sie. Mit dem Standardwert von 15 Sekunden sind das 30, 15 oder 7,5 Sekunden, im Babysitter-Modus jeweils die Hälfte.

## Die Ausfallüberwachung

Ein Babyphone, das still ausfällt, ist schlimmer als keins. Jede Quelle, die der aktive Schlafplatz nutzt, wird überwacht, und jede, die ausfällt, wird zu einer benannten Störung.

| Störung | Überwacht, wenn | Bedeutung |
|---|---|---|
| `mqtt` | Frigate-Kamera oder Vital-Engine | MQTT ist nicht eingerichtet oder nicht verbunden. |
| `frigate` | Frigate-Kamera | Frigate meldet nicht `online`. |
| `audio_level` | Frigate-Kamera, oder Geräuschpegel-Sensor ohne Frigate | Länger als 60 Sekunden kein Geräuschpegel, oder der Pegelsensor hat keinen Wert. |
| `microphone` | Frigate-Kamera | Der Pegel aus Frigate hat sich 10 Minuten lang überhaupt nicht verändert. Ein Geräuschpegel aus einer Sensor-Entität ist ausgenommen, weil ein solcher Wert zu Recht gleich bleiben kann. |
| `cry_sensor` | Wein-Sensor ohne Frigate | Der Wein-Sensor ist nicht verfügbar. |
| `camera` | Kamera-Entität gesetzt | Die Kamera-Entität fehlt oder ist nicht verfügbar. |
| `engine` | ID der Vital-Engine gesetzt | Die Vital-Engine ist offline oder seit mehr als 15 Sekunden stumm. |
| `vital_sensor` | Atemraten-Sensor oder Radarstatus gesetzt | Der Sensor hat keinen brauchbaren Wert, oder seit mehr als 15 Sekunden keinen neuen. |
| `breathing_unjudged` | Vitalquelle gesetzt und Schalter „Atembewegungs-Alarm" an | Seit 10 Minuten gilt das Kind als schlafend und die Vitalquellen melden sich, aber keine hätte ein Ausbleiben der Atembewegung bemerken können: Sie sehen nur große Bewegungen oder haben seither keine Atmung gesehen. |
| `breathing_patchy` | wie oben | In den letzten 30 Minuten Schlaf hätte eine Vitalquelle ein Ausbleiben der Atembewegung nur in weniger als einem Viertel der Zeit bemerken können. Das wird angezeigt, schickt aber keine Nachricht. Es verschwindet, sobald der Anteil über 40 Prozent liegt oder jemand beim Kind war. |
| `presence_sensor`, `distance_sensor` | Präsenzsensor oder Radar-Abstand gesetzt | Die Entität fehlt oder hat keinen brauchbaren Wert. Das Bett gilt als unbekannt. |
| `motion_sensor` | Bewegungssensor ohne Frigate | Die Entität fehlt oder hat keinen brauchbaren Wert. |
| `door_sensor` | Türkontakt gesetzt | Die Entität fehlt oder hat keinen brauchbaren Wert. |
| `temperature_sensor`, `humidity_sensor` | Raumtemperatur oder Luftfeuchte gesetzt | Die Entität fehlt oder hat keinen Zahlenwert. |
| `smoke_sensor` | Rauch- oder CO-Melder gesetzt | Mindestens ein Melder fehlt oder hat keinen brauchbaren Wert. |
| `internet_sensor` | Sensor für die Internetverbindung gesetzt | Die Entität fehlt oder hat keinen brauchbaren Wert. |
| `notify` | Immer | Ein eingerichteter Benachrichtigungsdienst existiert nicht, oder es könnte überhaupt niemand alarmiert werden: Es ist kein Handy eingerichtet, und kein Gerät für den lokalen Alarm ist eingetragen oder erreichbar. |
| `local_alarm` | Lokaler Alarm eingetragen | Eine Entität des lokalen Alarms fehlt oder ist in Home Assistant `unavailable` (nicht verfügbar), zum Beispiel eine smarte Lampe, die am Wandschalter aus ist. |
| `sleep_place` | Immer | Kein Schlafplatz ist aktiv. |

Jede Störung wird angezeigt: Der Binärsensor **Störung der Überwachung** geht an, und der Sensor **Störungen der Überwachung** nennt die Namen. Das geschieht auch bei ausgeschalteter Überwachung. Was sonst folgt, hängt vom Grad der Störung ab.

**Leichte Störungen** kosten eine Zugabe, nicht die Überwachung selbst:

- `camera`: Das Bild in Benachrichtigungen und die KI-Bewertung fehlen. Weinen wird weiter erkannt.
- `engine` und `vital_sensor`, solange der Schalter „Atembewegungs-Alarm" aus ist: Dann hängt kein Alarm an diesen Quellen.
- `presence_sensor`, `distance_sensor`, `motion_sensor`, `door_sensor`, `temperature_sensor`, `humidity_sensor`, `smoke_sensor` und `internet_sensor`: Der Beitrag dieses einen Sensors fehlt. Seine letzte Meldung wird nicht zurückgenommen: Ein Alarm, den er ausgelöst hat, bleibt bis zu einem neuen Wert.
- `local_alarm`: Ein Gerät des lokalen Alarms bliebe stumm. Die Handys werden weiter benachrichtigt. Ist kein Handy eingerichtet und keines der Geräte des lokalen Alarms erreichbar, könnte niemand alarmiert werden; das wird als `notify` gemeldet und ist ernst.

Eine leichte Störung sendet keine Benachrichtigung und ändert den Zustand des Kindes nicht. Bei eingeschalteter Überwachung zeigt die Alarmstufe „Hinweis" mit dem Alarmgrund „Überwachung gestört".

**Alle anderen Störungen sind ernst.** Auch `engine` und `vital_sensor` werden ernst, sobald der Schalter „Atembewegungs-Alarm" an ist, weil dann ein Alarm von ihnen abhängt.

- Bei eingeschalteter Überwachung: eine **Warnung** „Überwachung gestört" mit den Gründen im Text, und ein **kritischer Alarm**, wenn die Störung 5 Minuten anhält.
- Liegt die Störung in einer **Kernquelle** (`mqtt` mit Frigate-Kamera, `frigate`, `audio_level`, `cry_sensor`, `sleep_place`), wird außerdem der Zustand „Unbekannt".

Falls du einen Ausfall-Summer nutzt (siehe unten): Sein Lebenszeichen setzt nur aus, solange eine ernste Störung besteht. Eine leichte Störung, zum Beispiel ein ausgefallenes Kamerabild, lässt den Summer nicht ertönen.

Nach einem Start und nach dem Wechsel des Schlafplatzes gilt eine Schonfrist von zwei Minuten, in der eine Quelle, die sich noch nicht gemeldet hat oder noch „unbekannt" ist, keine Störung ist. Eine Quelle, die ausdrücklich „offline" oder „nicht verfügbar" meldet, zählt sofort.

Zwei weitere Dinge schützen vor einem stillen Ausfall:

- **Wenn Home Assistant herunterfährt**, während die Überwachung an ist, bekommt das Handy im Dienst „Home Assistant wird beendet. (Name) wird nicht überwacht, bis es wieder läuft." Eine Warnung vor einem Update ist geplant, aber nicht umgesetzt.
- **Ein Ausfall-Summer** (auch „Dead-Man-Summer" genannt) ist ein optionales kleines eigenes Gerät, das piept, sobald Home Assistant verstummt: nach einem Absturz oder wenn Strom oder WLAN ausfallen. Ein Beispiel mit einem ESP32 liegt in [`esphome-deadman-buzzer.yaml`](../examples/esphome-deadman-buzzer.yaml). Ein solches Gerät braucht ein regelmäßiges Lebenszeichen. Wähle seine Taste unter „Lebenszeichen für einen Ausfall-Summer (optional)" auf der Optionsseite „Wer benachrichtigt wird": CheckBaby drückt sie alle 30 Sekunden, solange die Überwachung an ist und keine ernste Störung besteht. Bleibt das Drücken aus, ertönt der Summer. Hast du kein solches Gerät, lass das Feld leer.

Wenn du einen Sensor für die Internetverbindung eingerichtet hast, löst sein „aus" den Hinweis „Kein Internet" aus und lässt den lokalen Alarm sofort statt nach einer Minute auslösen, weil die Push-Nachrichten normalerweise vom Internet abhängen. Beides gilt, bis der Sensor wieder „an" meldet, auch solange er nicht verfügbar ist.

## Der gelernte Grundpegel

Weißes Rauschen oder ein Luftbefeuchter heben den Geräuschpegel über Stunden an. Eine feste Schwelle würde dann die ganze Nacht als laut werten. CheckBaby lernt deshalb den Pegel des Raums und wertet nur als „Geräusch", was um mehr als den Abstand darüber liegt (Zahl **Lautstärke über dem Grundpegel**, Standard 15 dB).

- Der Grundpegel beginnt beim ersten empfangenen Pegel und folgt dem Pegel danach langsam, mit einer Zeitkonstante von zehn Minuten.
- Er lernt nur aus ruhigen Momenten und nie, während Weinen oder Schreien zu hören ist. Weinen hebt ihn also nicht an.
- Geräusch, das fünf Minuten lang einfach bleibt, ohne dass geweint wird, gilt als Eigengeräusch des Raums; von da an folgt ihm der Grundpegel nach oben.
- Der Grundpegel steht im Diagnose-Sensor **Gelernter Grundpegel** und übersteht Neustarts.

Grundpegel und Abstand entscheiden zwischen „Schläft", „Unruhig" und „Wach" und öffnen die Ton-Weiterleitung. Den Wein-Alarm lösen sie **nicht** aus: Der kommt nur aus der Wein- und Schrei-Erkennung von Frigate (oder deinem Wein-Sensor).

## Ton-Weiterleitung

Wenn du auf der Optionsseite „Weitere Geräte und Einstellungen" einen Lautsprecher und im Schlafplatz die Adresse eines Ton-Streams einträgst und den Schalter **Ton-Weiterleitung** einschaltest, spielt CheckBaby den Stream nach zwei Sekunden Geräusch oder Weinen auf dem Lautsprecher ab und beendet ihn nach 60 Sekunden Ruhe. Das funktioniert nur, solange die Überwachung an und der Privatmodus aus ist. Die Weiterleitung endet auch, wenn CheckBaby neu geladen, deaktiviert oder entfernt wird, und beginnt erneut, wenn es im Raum noch laut ist. Nach einem Absturz wird sie beendet, sobald der Lautsprecher erreichbar ist. Einen Lautsprecher, den CheckBaby nicht gestartet hat, lässt es in Ruhe, ebenso einen, auf dem jemand inzwischen etwas anderes abspielt. Das erkennt CheckBaby nur, wenn der Lautsprecher beim Abspielen die Adresse des Streams meldet; jeder andere wird gestoppt. Ob dein Lautsprecher den Stream abspielt und mit welcher Verzögerung, musst du ausprobieren; das ist ungetestet.

Über die Weiterleitung hörst du alle im Kinderzimmer live mit, nicht nur das Kind. Sag es Babysittern und Besuch; siehe [Aufnehmen oder Mithören anderer Personen](safety-and-privacy.md#aufnehmen-oder-mithören-anderer-personen).

## Privatmodus

Der Schalter **Privatmodus** ist für Momente wie das Stillen vor der Kamera gedacht.

Solange er an ist:

- Der Zustand zeigt „Unbekannt".
- Es entstehen keine Alarme, und von selbst wird nichts gesendet, mit einer Ausnahme: Rauch und CO. Eine Taste, die du selbst drückst („Testalarm", „Schnell-Check", „Nachtbericht senden"), zeigt ihr Ergebnis weiterhin.
- Es wird kein Bild an eine KI gesendet: weder automatisch noch mit der Taste „KI-Check jetzt" oder den Aktionen `checkbaby.assess_now` und `checkbaby.quick_check`. Die Taste meldet dann nur, dass der Privatmodus an ist.
- Die Ton-Weiterleitung hält an. „Ruhezeit" ist aus.
- Das kurze Video einer Warnung wird gelöscht, auch eines, das gerade noch aufgenommen wird.

Was der Privatmodus **nicht** tut:

- Er schaltet weder die Kamera noch Frigate noch Frigates Aufzeichnung ab. Darauf hat CheckBaby keinen Einfluss.
- Er hält das Lebenszeichen für einen Ausfall-Summer nicht an.

## Was einen Neustart übersteht

Wird in Home Assistant auf der Festplatte gespeichert und beim Start wiederhergestellt:

- jede Einstellung, die du über die Entitäten vornimmst (Überwachung, Privatmodus, Modus, Hat Dienst, Empfindlichkeit, Schwellen, der aktive Schlafplatz, ein laufendes Schlummern),
- die aktiven Alarme einschließlich der Quittierung und wie lange eine Störung der Überwachung schon dauert (Zeit, in der CheckBaby aus war, zählt nicht),
- das Schlafprotokoll (Schlafphasen, Aufwachen, Wein-Zeiten),
- der gelernte Grundpegel,
- ob der lokale Alarm an war, damit er sich noch ausschalten lässt.

Nicht gespeichert: der Zustand des Kindes und die letzten Signale. Nach einem Start ist der Zustand „Unbekannt", bis sich die Quellen gemeldet haben, und es gilt die Schonfrist von zwei Minuten.

War die Überwachung an und CheckBaby zwei Minuten oder länger weg, bekommst du die Warnung „Die Überwachung von (Name) war N min unterbrochen".

Die Daten werden etwa alle 15 Sekunden gespeichert und wenn Home Assistant stoppt. Beim Entfernen des Eintrags werden sie gelöscht.
