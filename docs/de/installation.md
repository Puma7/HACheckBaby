# Installation

[English version](../en/installation.md) · [Zurück zur Übersicht](README.md)

CheckBaby ist kein Medizinprodukt. Behalte dauerhaft ein einfaches, unabhängiges Audio-Babyphone als Rückfallebene.

Die hier beschriebene Einrichtung wird in einem Labor durchgespielt: einem echten Home Assistant mit simulierter Kamera, simulierten Handys und Sensoren, eingerichtet über dieselbe Schnittstelle, die auch die Dialoge benutzen. Eine erste Installation auf einem echten Home Assistant hat stattgefunden; was sie gezeigt hat, hat zu Änderungen in dieser Version geführt (Handys werden mit Häkchen gewählt, und Ergebnisse sind in den Benachrichtigungen von Home Assistant zu sehen). Noch nicht bestätigt ist, dass eine Push-Nachricht auf einem echten Handy ankommt, und über ein echtes Frigate, einen echten KI-Anbieter oder einen Radarsensor ist noch nichts bekannt. Behandle den ersten Abend deshalb als Test.

## Der ganze Weg

1. CheckBaby über HACS installieren und Home Assistant neu starten.
2. Die Integration hinzufügen und ein paar kurze Fragen beantworten. Die Einrichtung schickt dabei einen Testalarm an eure Handys.
3. **Überwachung** einschalten und einmal **Testalarm** drücken.

Mehr braucht es nicht. Alles Weitere auf dieser Seite erklärt diese drei Schritte. KI-Bewertung, Radarsensor, weitere Schlafplätze und ein Dashboard lassen sich später ergänzen.

## Bevor du anfängst

| Du brauchst | Warum |
|---|---|
| Home Assistant 2026.2 oder neuer, mit HACS | Ältere Versionen sind nicht getestet, und HACS verweigert die Installation. |
| Einen MQTT-Broker und die MQTT-Integration in Home Assistant | Frigate veröffentlicht Weinen, Geräuschpegel und Bewegung per MQTT, und CheckBaby liest sie dort. |
| Frigate mit Audio-Erkennung für die Kamera am Bett | Es erkennt Weinen und meldet den Geräuschpegel. Auf eine Einstellung kommt es an: `crying` muss in Frigates Liste `listen` ergänzt werden. Siehe [Frigate](frigate.md). |
| Die Home-Assistant-App auf den Handys der Eltern, an deinem Home Assistant angemeldet | Alarme kommen als Benachrichtigungen der App. Ein Handy taucht in CheckBaby erst auf, nachdem sich die App darauf angemeldet hat. |

Halte zwei Namen bereit, denn die Einrichtung fragt danach:

- den **Namen der Kamera in Frigate**, zum Beispiel `kinderzimmer`,
- die **Kamera-Entität in Home Assistant**, zum Beispiel `camera.kinderzimmer`.

Kein Frigate? CheckBaby läuft auch mit einem Binärsensor, der an ist, solange das Kind weint. Siehe [Frigate](frigate.md#ohne-frigate-entitäten-oder-reiner-radar-betrieb).

## Schritt 1: über HACS installieren

1. Öffne HACS in Home Assistant.
2. Öffne oben rechts das Menü und wähle **Benutzerdefinierte Repositories**.
3. Trage `https://github.com/Puma7/HACheckBaby` ein, wähle den Typ **Integration** und füge es hinzu.
4. Suche in HACS nach **CheckBaby**, öffne es und wähle **Herunterladen**.
5. Starte Home Assistant neu.

## Schritt 2: CheckBaby hinzufügen

Gehe zu **Einstellungen → Geräte & Dienste → Integration hinzufügen** und wähle **CheckBaby**. Es folgen ein paar kurze Seiten, und nur die, die zu deiner Ausstattung passen. Angelegt wird erst etwas, wenn du die letzte bestätigst.

### Seite 1: das Kind

| Feld | Was du einträgst |
|---|---|
| Name des Kindes | Wird für das Gerät, die Namen der Entitäten und die Benachrichtigungstexte verwendet. Jedes Kind ist ein Eintrag; ein zweiter Eintrag mit demselben Namen wird abgelehnt. |
| Geburtsdatum oder errechneter Termin | Bestimmt das Altersprofil (Neugeborenes bis etwa drei Monate, Säugling bis ein Jahr, danach Kleinkind). Du kannst CheckBaby schon vor der Geburt mit dem errechneten Termin einrichten und ihn danach korrigieren: Einstellungen > Geräte & Dienste > CheckBaby, Menü des Eintrags, **Neu konfigurieren**. Auch der Name lässt sich dort ändern. |

Das Altersprofil bestimmt, welche Alarme gelten: wie eine von der KI-Bewertung gemeldete Bauchlage behandelt wird, und ob ein Kind, das das Bett allein verlässt, eine Warnung auslöst (nur beim Kleinkind). Schwellen ändert es nicht.

### Seite 2: Was hast du?

Hake an, was über das Kind wacht: eine Kamera in Frigate, eine andere Kamera mit Wein-Sensor, ein Radar, Sensoren im Zimmer. Was CheckBaby in Home Assistant findet, ist schon angehakt: die Kameras von Frigate (über dessen Integration oder MQTT) und Radargeräte wie das Seeed MR60BHA2.

Mindestens eine Kamera oder ein Radar ist nötig. Ein Radar allein hört kein Weinen: Behalte dann ein eigenes Babyfon.

### Seite 3: der Schlafplatz

Es erscheinen nur die Felder für deine Ausstattung, so weit wie möglich schon ausgefüllt:

| Angehakt | Wonach gefragt wird |
|---|---|
| Kamera in Frigate | Welche Kamera. Die Kamera-Entität für das Bild kommt aus der Frigate-Integration; gefragt wird nur, wenn sie nicht bekannt ist. |
| Andere Kamera | Die Kamera-Entität und ein Sensor, der an ist, solange das Kind weint. |
| Radar | Welches Radar. Seine Sensoren werden von selbst übernommen. Wurde keines gefunden, kannst du die Sensoren von Hand wählen. CheckBabys eigene Firmware kommt [aus dem Browser](https://puma7.github.io/HACheckBaby/) auf das MR60BHA2-Kit. |
| Sensoren im Zimmer | Auf einer eigenen Seite: Temperatur, Luftfeuchte, ein Türkontakt und ein Bettsensor. Alles optional. |

### Alle Felder

**Alle Felder zeigen** auf Seite 2, und später **Schlafplatz ändern** am Eintrag, öffnet eine Seite mit allem in vier Gruppen:

| Optionales Feld | Was es bewirkt |
|---|---|
| Frigate-Zone des Bettes | Eine Katze oder ein Hund, die Frigate in dieser Zone sieht, löst eine Warnung aus. |
| Türkontakt | Solange die Tür offen ist, gilt jemand als beim Kind, und die kindbezogenen Alarme pausieren. |
| Lautsprecher zum Sprechen mit dem Kind | Ein Lautsprecher im Kinderzimmer. Die CheckBaby-Seite hat dann einen Knopf, um [mit dem Kind zu sprechen](#mit-dem-kind-sprechen). |
| Eine von der Kamera erkannte Person zählt als Betreuung | Nur einschalten, wenn Frigate das Kind nicht selbst als Person erkennt. |
| Präsenzsensor für das Bett | Ein Binärsensor, der an ist, solange das Kind im Bett liegt, oder ein Sensor mit benannten Zuständen wie die [Zustandsklassifikation von Frigate](frigate.md#das-bett-mit-der-zustandsklassifikation-erkennen-ab-frigate-017). |
| Zustände für „im Bett“, Zustände für „Bett leer“ | Nur für einen solchen Sensor: welche Zustände was bedeuten, durch Kommas getrennt. Jeder andere Zustand gilt als unbekannt. |
| Zustände für „jemand ist beim Kind“ | Optional, nur für einen solchen Sensor: Zustände, die bedeuten, dass ein Erwachsener am Bett ist. Sie zählen wie eine offene Tür. |
| Raumtemperatur, Luftfeuchte | Werden am Gerät angezeigt; beide werden zusätzlich gegen die Bereiche geprüft, die du einstellst. Der Sensor darf Grad Celsius oder Fahrenheit melden; Fahrenheit wird vor dem Vergleich umgerechnet. |
| Atemraten-Sensor (Radar), Herzraten-Sensor (Radar), ID der Vital-Engine | Für den Atembewegungs-Hinweis, siehe [Vitalquellen](vital-sources.md). |
| Abstandssensor (Radar), Bett ab, Bett bis | Erkennt das Bett über den Abstand, den ein Radar wie der MR60BHA2 meldet, siehe [Das Bett über den Abstand erkennen](vital-sources.md#das-bett-über-den-abstand-erkennen). |
| Adresse des Ton-Streams | Wird von der Ton-Weiterleitung auf einem Lautsprecher abgespielt, zum Beispiel ein Ton-Stream aus go2rtc. |
| Wein-Sensor, Bewegungssensor, Geräuschpegel-Sensor | Die Alternative zu Frigate. Sie werden ignoriert, solange der Name einer Frigate-Kamera eingetragen ist. |

### Seite 4: wer benachrichtigt wird

| Feld | Was du einträgst |
|---|---|
| Handys | Jedes Handy mit der Home-Assistant-App steht mit seinem Gerätenamen in der Liste, mit einem Kästchen zum Ankreuzen. Kreuze die Handys der Eltern an; du musst nichts eintippen. Andere Benachrichtigungsdienste, zum Beispiel eine Benachrichtigungsgruppe, stehen als `notify.<name>` in der Liste. |
| Lokaler Alarm (Sirene, Licht, Schalter) | Optional, aber empfohlen: ein Gerät, das Home Assistant selbst schaltet. Es wird eingeschaltet, wenn ein Alarm eine Minute unbeantwortet bleibt, oder sofort, solange dein Internet-Sensor einen Ausfall meldet. Gehört ins Elternschlafzimmer, nie ins Kinderzimmer. Das Gerät muss in Home Assistant erreichbar sein: Eine Lampe, die am Wandschalter aus ist, bleibt dunkel. |

Du musst mindestens ein Handy ankreuzen oder einen lokalen Alarm wählen. Ohne eines von beiden könnte kein Alarm jemanden erreichen.

**Fehlt ein Handy in der Liste?** Öffne auf diesem Handy die Home-Assistant-App und melde dich an deinem Home Assistant an. Die Liste wird gelesen, wenn die Seite aufgeht; öffne die Seite danach also noch einmal.

**Das Handy ist der Hauptalarm.** Ein kritischer Alarm wird so gesendet, dass er trotz „Nicht stören" ertönt. Eine Push-Nachricht läuft normalerweise über die Server von Apple oder Google und braucht deshalb das Internet. Der lokale Alarm ist der Weg, der ganz ohne Internet funktioniert. Mehr zu beidem und zum Empfang von Benachrichtigungen über das Heimnetz steht unter [Wo ein Alarm ankommt](how-it-works.md#wo-ein-alarm-ankommt).

#### Wenn das Internet ausfällt

Ohne Internet erreicht eine Benachrichtigung dein Handy meist nicht, und CheckBaby merkt das oft nicht von selbst. Wir empfehlen dir deshalb dringend zwei Dinge:

1. **Einen lokalen Alarm.** Wähle eine Sirene, ein Licht oder einen Schalter in deinem Schlafzimmer, den Home Assistant ohne Internet schalten kann. Das geht auf dieser Seite oder später unter **Konfigurieren → Wer benachrichtigt wird**.
2. **Einen Internet-Sensor.** Das ist ein Binärsensor in Home Assistant, der an ist, solange das Internet funktioniert. Viele Router bringen einen mit. Auch die Integration **Ping** von Home Assistant liefert einen, wenn du ihr eine Adresse im Internet gibst, zum Beispiel `1.1.1.1`. Wähle ihn nach der Einrichtung unter **Konfigurieren → Weitere Geräte und Einstellungen → Sensor für die Internetverbindung**. Der lokale Alarm schaltet dann bei einem Ausfall sofort ein statt erst nach einer Minute.

### Seite 5: Ist der Testalarm angekommen?

CheckBaby schickt einen Test an jedes angehakte Handy, sobald du weitergehst. Er ist **so laut wie ein echter Alarm**, auch bei stummem Handy. Schau auf jedes Handy und wähle, was passt: weiter, noch einmal senden, andere Handys wählen oder Hilfe für ein Handy, das still geblieben ist. Die Seite nennt auch Handys, die Home Assistant gar nicht erreichen konnte.

### Seite 6: KI-Bewertung (optional)

Diese Seite erscheint nur mit einer Kamera.

**Zum Überspringen lässt du die Seite leer und gehst weiter.** Alles andere funktioniert auch ohne, und du kannst später darauf zurückkommen.

Ein KI-Modell kann ein Kamerabild ansehen und sagen, ob das Kind auf dem Rücken liegt, ob das Gesicht frei ist und ob lose Dinge im Bett liegen. Wenn du das möchtest:

1. Nimm einen von zwei Wegen. **Ein Schlüssel von OpenRouter:** Leg ein Konto auf [openrouter.ai](https://openrouter.ai) an, lade ein paar Euro auf, kopiere einen Schlüssel von [openrouter.ai/keys](https://openrouter.ai/keys) und füge ihn hier ein. **Oder eine „KI-Aufgabe“ von Home Assistant,** die du schon eingerichtet hast, zum Beispiel ein lokales Modell über **Ollama**, bei dem die Bilder zu Hause bleiben. Eine leere Liste bedeutet, dass es noch keine gibt.
2. Kreuze **Bilder des Kindes dürfen an diese KI gesendet werden** an. Bei einem Cloud-Modell verlassen Bilder deines Kindes dein Zuhause; lies vorher [KI-Bewertung](ai-assessment.md#datenschutz-und-einwilligung).

Wie zuverlässig die Antworten sind, hat noch niemand gemessen. [Probier es mit einer Puppe aus](ai-assessment.md#ki-modelle-vergleichen), bevor du dich danach richtest.

Mehr ist nicht nötig. Von da an läuft die Bewertung von selbst, solange die Überwachung an ist.

### Letzte Seite: der Hinweis zur Zweckbestimmung

Die letzte Seite sagt, was CheckBaby ist und was nicht. Kreuze „Ich habe das gelesen und verstanden" an, um abzuschließen.

## Schritt 3: einschalten und testen

Home Assistant bestätigt die Einrichtung mit einem kurzen Hinweis: „Fertig. Zwei Dinge vor der ersten Nacht: Schalte auf der Geräteseite „Überwachung“ ein, wenn das Kind schläft, und drücke einmal „Testalarm“, um zu prüfen, dass der Alarm auf jedem Handy ankommt, auch stumm geschaltet." Das sind die zwei Dinge:

1. **Öffne das Gerät** des Kindes (Einstellungen → Geräte & Dienste → CheckBaby). **Die Überwachung ist zunächst aus.**
2. **Stelle dein Handy stumm** und schalte „Nicht stören" ein. Das ist der Fall, auf den es nachts ankommt.
3. **Drücke „Testalarm"** auf der Geräteseite (die Taste steht unter „Diagnose"). Der Test funktioniert auch bei ausgeschalteter Überwachung.
4. **Prüfe, was ankommt.** Jedes angekreuzte Handy sollte eine Benachrichtigung mit dem Titel „ALARM · (Name)" und dem Text „Testalarm. Mit „Gesehen“ beenden." bekommen. Sie sollte ertönen, obwohl das Handy stumm ist. Wenn du eine Kamera-Entität eingetragen hast, enthält sie ein Bild.
5. **Sieh bei der Glocke in Home Assistant nach** (die Benachrichtigungen in der Seitenleiste). Dort stehen zwei Einträge: der Testalarm selbst und ein Zustellbericht. Der Bericht sagt, wohin der Alarm gegangen ist: welche Benachrichtigungsdienste die Nachricht angenommen haben, welche nicht erreichbar waren und welche Geräte als lokaler Alarm eingetragen oder nicht erreichbar sind. Ist auf einem Handy nichts angekommen, fang hier an.
6. **Warte eine Minute**, wenn du einen lokalen Alarm gewählt hast. Die Benachrichtigung wiederholt sich alle 30 Sekunden, und nach 60 Sekunden ohne Reaktion schaltet sich der lokale Alarm ein.
7. **Tippe in der Testbenachrichtigung auf „Gesehen“.** Damit quittierst du nur diesen Test. Andere Alarme bleiben offen und können eine gemeinsam genutzte Sirene weiter auslösen. Der Zustellbericht bleibt, bis du ihn wegklickst. Ohne Quittierung endet der Test nach zehn Minuten.
8. **Schalte „Überwachung" ein**, wenn das Kind schläft.

Wenn keine Benachrichtigung ankommt, lies [Fehlersuche](troubleshooting.md#auf-dem-handy-kommt-keine-benachrichtigung-an). Wenn der kritische Alarm ankommt, aber nicht ertönt, lies [Fehlersuche](troubleshooting.md#ein-kritischer-alarm-ertönt-nicht).

Sieh zwei Minuten nach der Einrichtung auf der Geräteseite nach dem Binärsensor **Störung der Überwachung**. Er muss aus sein. Ist er an, nennt der Sensor **Störungen der Überwachung** die Gründe, und die [Fehlersuche](troubleshooting.md) erklärt jeden.

## Schritt 4: mit echtem Weinen testen

1. Stelle sicher, dass die **Überwachung** an ist.
2. Spiele neben der Kamera eine Aufnahme eines weinenden Babys in realistischer Lautstärke ab.
3. Mit den Standardwerten wechselt der Zustand nach etwa 8 Sekunden erkanntem Weinen auf „Weint", und nach 15 Sekunden kommt eine Warnung. Die Verzögerung der Erkennung in Frigate kommt obendrauf.

Wiederhole den Test von Zeit zu Zeit und nach jedem Update von Home Assistant, Frigate oder der Home-Assistant-App, am besten als **Funktionstest** (Taste „Funktionstest starten“ unter „Diagnose“). Er prüft die ganze Kette in fünf Minuten:

1. Er sendet einen kritischen Testalarm. Beantworte ihn auf dem Handy mit **„Gesehen“**.
2. Spiel neben der Kamera eine Aufnahme eines weinenden Babys ab (Handy, Lautsprecher), bis sie erkannt wird.
3. Das Ergebnis steht danach in den Benachrichtigungen von Home Assistant und auf dem Handy im Dienst, mit ✓ oder ✗ je Schritt: Ton kommt an (ein neuer Pegel nach dem Start), Weinen wird erkannt (es muss nach dem Start beginnen), Testalarm auf dem Handy mit „Gesehen“ beantwortet (die Quittier-Taste in Home Assistant zählt nicht), keine Störung.

Der Test endet, sobald die ersten drei Schritte geklappt haben, sonst nach fünf Minuten. Liegt der letzte bestandene Test länger zurück als unter **Erinnerung an den Funktionstest** eingestellt (Standard 30 Tage, 0 schaltet ab), erscheint unter Einstellungen → Reparaturen ein Hinweis.

## Später, wenn du es brauchst

### Eine Einstellung ändern

Gehe zu **Einstellungen → Geräte & Dienste → CheckBaby** und wähle **Konfigurieren**. Es öffnet sich ein Menü mit drei kurzen Seiten. Speicherst du eine Seite, bleiben die Einstellungen der anderen beiden erhalten.

| Seite | Was darauf steht |
|---|---|
| Wer benachrichtigt wird | Handys, lokaler Alarm, Bild und kurzes Video in Benachrichtigungen, Handys der Babysitter, Lebenszeichen für einen Ausfall-Summer |
| KI-Bewertung | OpenRouter-Schlüssel, anderes KI-Modell (eine „KI-Aufgabe" von Home Assistant), die Einwilligung zum Senden von Bildern, KI-Aufrufe pro Stunde höchstens (Standard 30) |
| Weitere Geräte und Einstellungen | Rauch- und CO-Melder, Sensor für die Internetverbindung, Lautsprecher für die Ton-Weiterleitung, MQTT-Präfix von Frigate (Standard `frigate`), Dashboard, das eine Benachrichtigung öffnet (Standard: die CheckBaby-Seite) |

Die Seite „Wer benachrichtigt wird" hat zwei Felder, nach denen die Einrichtung nicht fragt:

- **Handys der Babysitter:** Kästchen zum Ankreuzen wie bei „Handys", zum Beispiel für Großeltern oder einen Babysitter. Diese Handys bekommen Alarme nur, solange der Modus auf „Babysitter" steht, zusätzlich zu den Handys, die unter „Handys" angekreuzt sind. Ist ein Handy nur hier angekreuzt und weder ein Handy unter „Handys" noch ein lokaler Alarm gewählt, wird die Seite mit einer eigenen Meldung abgelehnt, weil dieses Handy nur im Babysitter-Modus benachrichtigt würde.
- **Lebenszeichen für einen Ausfall-Summer (optional):** Lass das leer, wenn du keinen Ausfall-Summer (auch „Dead-Man-Summer" genannt) gebaut hast. Das ist ein kleines eigenes Gerät, das piept, sobald Home Assistant verstummt, zum Beispiel nach einem Absturz oder wenn Strom oder WLAN ausfallen. CheckBaby drückt die hier gewählte Taste alle 30 Sekunden als Lebenszeichen, solange die Überwachung an ist und funktioniert. Ein Baubeispiel für einen ESP32 liegt in [`esphome-deadman-buzzer.yaml`](../examples/esphome-deadman-buzzer.yaml).

Ein Handy oder Benachrichtigungsdienst, der früher angekreuzt wurde und in Home Assistant nicht mehr existiert, bleibt mit einem „?" hinter dem Namen in der Liste, damit du das Häkchen entfernen kannst.

Die Schwellen und Schalter (zum Beispiel, wie lange Weinen bis zur Warnung dauert) stehen nicht in diesem Menü. Sie sind Entitäten auf der Geräteseite, siehe [Entitäten und Aktionen](entities-and-actions.md).

### Die KI-Bewertung nachträglich einrichten

Füge die Integration des Modells hinzu, wie unter [Einrichten mit einer KI-Aufgabe](ai-assessment.md#einrichten-mit-einer-ki-aufgabe) beschrieben, öffne dann **Konfigurieren → KI-Bewertung**, wähle das Modell und setze das Häkchen für die Einwilligung. Drücke danach auf der Geräteseite „KI-Check jetzt": Das Ergebnis erscheint in den Benachrichtigungen von Home Assistant. Nutzt du stattdessen einen Schlüssel von OpenRouter, brauchst du keine Integration, siehe [Einrichten mit einem Schlüssel](ai-assessment.md#einrichten-mit-einem-schlüssel).

### Weitere Schlafplätze

Nimm **Schlafplatz hinzufügen** am CheckBaby-Eintrag und **Schlafplatz ändern**, um einen zu bearbeiten. Überwacht wird immer genau ein Schlafplatz; du wählst ihn mit der Auswahl **Aktiver Schlafplatz** auf der Geräteseite.

Wenn du eine Einstellung oder einen Schlafplatz änderst, wird der Eintrag neu geladen. Deine Einstellungen, aktive Alarme und das Schlafprotokoll bleiben dabei erhalten.

### Die CheckBaby-Seite

Nach der Einrichtung steht in der Seitenleiste die Seite **CheckBaby**. Sie zeigt das Bild der Kamera, einen Satz wie „Mia schläft seit 40 Minuten“ und bei einem unbeantworteten Alarm einen großen Knopf **Gesehen**. Tippst du auf eine Benachrichtigung, öffnet sich diese Seite.

**Die letzten Nächte** zeigt auf dieser Seite zwei Wochen: wie lange das Kind schlief, wie oft es aufwachte und wie lange es weinte. Tippe auf eine Nacht, um ihre Zahlen zu lesen. **Für die Arztpraxis drucken** öffnet eine Tabelle der letzten vier Wochen mit einer Spalte für deine Notizen, **Tabelle (CSV)** speichert alles Aufgezeichnete (bis zu 60 Nächte) für eine Tabellenkalkulation. Eine Nacht zählt von 18 Uhr bis zum Mittag und nur, solange die Überwachung an war; der Rest erscheint als Lücke. Atem- und Herzfrequenz fehlen mit Absicht: Der Sensor wurde nicht mit einem medizinischen Gerät verglichen. Die Zeiten sind Schätzungen.

![Die CheckBaby-Seite: ruhig, Weinen und eine Störung mit Hilfe](../assets/screenshots/parents-view.de.png)

- **„Alle Sensoren melden sich“** steht dort nur, wenn sich jedes eingerichtete Gerät seit dem Start gemeldet hat und keines gestört ist. Sonst nennt die Seite, was fehlt und was du tun kannst.
- **Ist die Seite selbst abgeschnitten**, sagt sie „Keine Verbindung zu Home Assistant“, statt den letzten Stand zu zeigen. Ein Bild, das älter als 15 Sekunden ist, wird abgedunkelt und zeigt sein Alter.
- Das Bild erneuert sich etwa jede Sekunde. **Live mit Ton** öffnet die Live-Ansicht deiner Kamera.
- Auch was nach der Einrichtung noch fehlt, steht dort: ein Handy, der Funktionstest oder das automatische Einschalten der Überwachung.
- Unter **Einstellungen** ganz unten steht, was eine Familie ab und zu ändert. Wer Administrator ist, kommt von dort zu allen Einstellungen und Messwerten.

Dieselbe Ansicht gibt es als Karte für eigene Dashboards: **Dashboard bearbeiten → Karte hinzufügen → CheckBaby**. In der Karte kannst du ein Kind auswählen, das Bild weglassen oder die Einstellungen einblenden.

![Sprechen mit dem Kind, die letzten Nächte und die Tabelle für die Arztpraxis](../assets/screenshots/nights-and-talk.de.png)

### Mit dem Kind sprechen

Hast du einen Lautsprecher im Zimmer gewählt, steht auf der CheckBaby-Seite der Knopf **Mit dem Kind sprechen**. Tippe darauf, sag etwas und tippe auf **Senden**. Nach 15 Sekunden wird von selbst gesendet. **Abbrechen** verwirft die Aufnahme.

- Es ist eine Nachricht, kein Telefonat: Das Kind hört sie einen Moment später. Das Zimmer hörst du über **Live mit Ton**.
- Das Mikrofon funktioniert in der Home-Assistant-App oder unter einer Adresse, die mit `https` beginnt. Der Browser fragt einmal um Erlaubnis.
- Stell zuerst am Lautsprecher die Lautstärke ein und probier es ohne das Kind aus. Unterstützt der Lautsprecher Durchsagen, läuft ein Schlaflied danach weiter, sonst endet es.
- „An den Lautsprecher im Zimmer geschickt“ heißt, dass der Lautsprecher es angenommen hat, nicht dass das Kind es gehört hat.
- Die Aufnahme bleibt eine Minute im Arbeitsspeicher von Home Assistant und wird nie auf die Festplatte geschrieben.

### Dashboard und Automationen

- Ein Beispiel-Dashboard liegt in [`docs/examples/dashboard.de.yaml`](../examples/dashboard.de.yaml). Die Datei erklärt am Anfang, wie du sie verwendest.
- Sieben Automations-Vorlagen (Blueprints) liegen in [`blueprints/automation/checkbaby/`](../../blueprints/automation/checkbaby/). Kopiere sie auf deinem Home Assistant nach `config/blueprints/automation/checkbaby/`, oder nutze **Einstellungen → Automationen & Szenen → Blueprints → Blueprint importieren** mit der Adresse der Datei auf GitHub. HACS installiert keine Blueprints.
- Bei `gentle_soothing.yaml` kann weißes Rauschen Weinen vor dem Mikrofon der Kamera verdecken. Stell den Lautsprecher weit weg von der Kamera und leise, und mach den Funktionstest einmal, während das Rauschen läuft. Nur Weinen, das CheckBaby erkennt, beendet die Beruhigung. Nimm einen Lautsprecher und ein Licht fürs Kinderzimmer (am Ende wird der Lautsprecher gestoppt und das Licht ausgeschaltet, frühere Einstellungen kommen nicht zurück) und einen Klang, der mindestens so lange dauert wie „Stop after“. Die Vorlage startet die Wiedergabe nur auf Lautsprechern, die eine Lautstärke höchstens in der eingestellten Höhe innerhalb von zwei Sekunden bestätigen. Eine Prozentangabe garantiert keinen bestimmten Schalldruck. Wähle in der Vorlage den Schalter „Beruhigungsgeräusch läuft“ des Kindes: Sonst hält CheckBaby das Rauschen für das Kind, zählt ein Aufwachen, schickt eventuell den Hinweis „wach, aber ruhig“ und hebt seinen Grundpegel eine Weile an. Mit dem Schalter endet das Geräusch auch nach einem Neuladen der Automationen wie gewohnt. Nach einem Neustart von Home Assistant stoppst du es von Hand.
- Aktualisiere für `alert_light.yaml` auch die Integration. Die Lampe folgt der höchsten unbeantworteten Alarmstufe im Attribut `level` des Sensors „Unbeantworteter Alarm“. Fehlt das Attribut bei einem offenen Alarm, zeigt sie vorsichtshalber die kritische Farbe. Sie geht auch aus, wenn der Alarm während eines Neuladens von CheckBaby endete, und nach einem Neustart von Home Assistant oder einem Neuladen der Automationen schaltet sie eine Lampe aus, die noch in einer der beiden Alarmfarben oder einer sehr ähnlichen leuchtet.
- Mit `quiet_house.yaml` laufen die Aktionen zum Ende auch, wenn „Ruhezeit“ nach einem Neustart oder Neuladen (auch der Automationen) aus ist, damit eine vorher stummgeschaltete Türklingel nicht stumm bleibt. Die Aktionen zum Start laufen, wenn sie wieder an ist. Wähle Aktionen, die sich gefahrlos wiederholen lassen.
- Verbinde für [`outage_buzzer.yaml`](../../blueprints/automation/checkbaby/outage_buzzer.yaml) den Überwachungsschalter eines Kindes mit „Armed“ und „Manual Hold“ aus dem [ESPHome-Beispiel](../examples/esphome-deadman-buzzer.yaml). Ordne „Heartbeat“ genau diesem Kind zu. Die Vorlage prüft den Zustand bei Neustart, Verbindungsrückkehr und alle 30 Sekunden. BOOT am Gerät sperrt das automatische Einschalten, bis du „Manual Hold“ bewusst ausschaltest. Prüfe Meldungen in Home Assistant sowie die tatsächliche Funktion bei Verbindungsverlust und Neustart. Bei Stromausfall braucht der Summer eine unabhängige Stromversorgung.

### Updates

HACS bietet ein Update an, sobald eine neue Version von CheckBaby auf GitHub veröffentlicht ist. Die Versionsnummern folgen den Release-Tags (0.0.1, 0.0.2, …). Wiederhole nach jedem Update den Testalarm.
