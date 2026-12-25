# Sicherheit und Datenschutz

[English version](../en/safety-and-privacy.md) · [Zurück zur Übersicht](README.md)

## Zweckbestimmung

CheckBaby ist ein Aufmerksamkeits- und Komfortsystem für Eltern. Es sagt dir, wenn dein Kind weint, wenn einem KI-Modell etwas im Bett falsch vorkommt, wenn der Raum zu warm oder zu kalt ist und wenn seine eigene Überwachung ausgefallen ist.

**CheckBaby ist kein Medizinprodukt.** Es stellt keine Diagnose und garantiert keine Erkennung.

- **Es kann den plötzlichen Kindstod nicht verhindern.** Für kein Überwachungsgerät ist das belegt. Die American Academy of Pediatrics rät in ihrer [Empfehlung von 2022](https://www.aap.org/en/news-room/news-releases/aap/2022/american-academy-of-pediatrics-updates-safe-sleep-recommendations-back-is-best) davon ab, Heimmonitore als Strategie zur Senkung dieses Risikos einzusetzen: Es gibt keinen Beleg, dass handelsübliche Geräte diese Todesfälle verringern, und sie können Eltern in falscher Sicherheit wiegen. CheckBaby ersetzt weder die Maßnahmen, die nachweislich helfen, noch den Blick auf dein Kind.
- **Es kann ohne Vorwarnung ausfallen.** Es hängt an einer Kamera, am WLAN, an Frigate, an einem MQTT-Broker, an Home Assistant, an deinem Handy und meist am Internet. Die Ausfallüberwachung meldet viele Ausfälle, aber nicht den Ausfall von Home Assistant selbst, solange du keinen Ausfall-Summer („Dead-Man-Summer") baust, und kein ausgeschaltetes Handy.
- **Es kann sich in beide Richtungen irren.** Weinen kann unerkannt bleiben, und Alarme können falsch sein. Die KI-Bewertung kann ein Bild überzeugend und falsch beschreiben.
- **Der Atembewegungs-Hinweis ist an Säuglingen nicht validiert** und standardmäßig ausgeschaltet. Siehe [Vitalquellen](vital-sources.md).
- **Es lief bisher kaum an echter Hardware.** Die Integration ist durch automatische Tests und durch ein Labor mit einem echten Home Assistant und simulierten Geräten abgedeckt. Eine erste Installation auf einem echten Home Assistant hat stattgefunden; noch nicht bestätigt ist, dass eine Push-Nachricht auf einem echten Handy ankommt, und die Prüfungen mit echter Kamera, echtem Frigate, echtem KI-Anbieter und echtem Sensor stehen noch aus.

Was daraus für dich folgt:

- Behalte ein unabhängiges Audio-Babyphone. Ein störungsfreier Probelauf belegt keine zuverlässige Erkennung.
- Lass ein stilles Handy nie das Nachsehen bei deinem Kind ersetzen.
- Wiederhole den Testalarm regelmäßig.
- Es ist keine Reiselösung. Unterwegs bleibt ein einfaches Gerät die vernünftige Wahl.

Das Projekt sagt bewusst „Atembewegungs-Hinweis". Software, die mit dem Zweck beworben wird, physiologische Vorgänge zu überwachen oder Krankheiten zu verhindern, kann unter die EU-Medizinprodukteverordnung fallen. Eine rechtliche Prüfung der Zweckbestimmung ist vor Version 1.0 geplant und hat noch nicht stattgefunden.

## Grundregeln für sicheren Schlaf

Das sind die Maßnahmen, hinter denen Belege stehen. Kein Gerät ersetzt sie.

- Lege dein Baby zum Schlafen **auf den Rücken**.
- Nimm eine **feste, flache** Unterlage.
- Lass das Baby im **eigenen Bett in deinem Zimmer** schlafen.
- **Keine losen Decken, Kissen oder Kuscheltiere** im Bett.
- Baby und Raum **nicht überwärmen**.
- Halte die Umgebung **rauchfrei**.

Diese Liste ist eine kurze Zusammenfassung und keine medizinische Beratung. Für Fragen zu deinem Kind sind Hebamme oder Kinderarztpraxis die richtige Adresse.

CheckBaby kann einige dieser Punkte unterstützen, wenn du die optionalen Teile nutzt: Die KI-Bewertung kann auf Bauchlage, ein verdecktes Gesicht und lose Gegenstände im Bett hinweisen, und die Raumtemperatur wird gegen den Bereich geprüft, den du einstellst. Das sind Hinweise eines Systems, das sich irren kann. Eine leere Hinweisliste heißt nicht, dass das Bett sicher ist.

Kabel und Geräte in der Nähe des Bettes sind eine Gefahr für sich; siehe [Hardware](hardware.md#montage-und-kabelsicherheit).

## Datenschutz

### Wo die Daten liegen

Alles wird bei dir zu Hause verarbeitet, mit einer Ausnahme, die du selbst einschalten musst: die KI-Bewertung bei einem Cloud-Anbieter.

| Daten | Wo sie liegen |
|---|---|
| Kamerabild und Ton | In der Kamera, in Frigate und in Home Assistant. Aufzeichnung und Aufbewahrung sind Einstellungen von Frigate; CheckBaby nimmt nur das kurze Video einer Warnung auf, falls du das einschaltest. |
| Video einer Warnung (standardmäßig aus) | In einem Zwischenspeicher-Ordner von Home Assistant, bis der letzte Alarm zu Ende ist, höchstens eines je Kind. Öffnen können es nur diejenigen, die das Kind in Home Assistant sehen dürfen. In Sicherungen ist es nicht enthalten. |
| Was du dem Kind sagst | Eine Minute im Arbeitsspeicher. |
| Name und Geburtsdatum des Kindes | In der Konfiguration von Home Assistant. |
| Einstellungen, aktive Alarme, Schlafprotokoll, gelernter Grundpegel | In einer Datei im Speicherordner von Home Assistant. Wird gelöscht, wenn du den Eintrag entfernst. |
| Ereignisprotokoll (die letzten 300 Entscheidungen mit ihrer Ursache) | Nur im Arbeitsspeicher; bei einem Neustart verloren. Im Diagnose-Download enthalten. |
| Bilder für die KI-Bewertung | Werden von CheckBaby nicht gespeichert. Werden an die KI gesendet, die du gewählt hast. |
| Alarme und Ergebnisse in den Benachrichtigungen von Home Assistant (die Glocke in der Seitenleiste) | In Home Assistant, sichtbar für alle, die dort angemeldet sind. Nur Text, kein Bild; das Ergebnis eines KI-Checks enthält den Satz der KI. Der Eintrag eines Alarms verschwindet, wenn der Alarm endet oder beantwortet wird; Ergebnisse und der Zustellbericht eines Testalarms bleiben, bis du sie wegklickst oder ein neuerer Eintrag sie ersetzt. |

Den Verlauf der Sensoren bewahrt der Recorder von Home Assistant auf wie bei jeder anderen Entität.

### Keine Telemetrie

CheckBaby sendet nichts an das Projekt oder an Dritte, und es spricht nur dann selbst mit einem Server im Internet, wenn du einen OpenRouter-Schlüssel einträgst. Die einzigen Daten, die dein Zuhause über CheckBaby verlassen können, sind die Benachrichtigungen an deine Handys und, wenn du es einschaltest, die Bilder für eine Cloud-KI.

### Die Kamera vom Internet fernhalten

- Gib der Kamera **keinen Internetzugang**: eine Firewall-Regel oder ein eigenes Netzsegment.
- Richte **keine Portfreigaben** zur Kamera oder zu Frigate ein.
- Bewahre die RTSP-Zugangsdaten **nur in Frigate** auf.
- Greife von außen **nur über deinen gesicherten Home-Assistant-Zugang** auf das Bild zu.

### Bilder in Benachrichtigungen

Hat der Schlafplatz eine Kamera-Entität, enthält jede Alarm-Benachrichtigung standardmäßig ein aktuelles Bild. Das Handy lädt es von deinem Home Assistant; von unterwegs braucht es dafür deine externe Adresse. Das Bild kann auf dem Sperrbildschirm erscheinen. Wenn du Bilder aus Push-Nachrichten weglassen willst, die Kamera-Entität aber für Live-Ansicht und KI-Bewertung behalten möchtest, schalte **Kamerabild in Push-Nachrichten anzeigen** unter **Konfigurieren → Wer benachrichtigt wird** aus.

**Ein kurzes Video** kann jeder Warnung folgen, wenn du auf derselben Seite **Warnungen um ein kurzes Video ergänzen** ankreuzt. Etwa 15 Sekunden nach der Warnung tritt eine stille zweite Nachricht an ihre Stelle und bringt 10 Sekunden Video. Das braucht eine Kamera, die in Home Assistant streamen kann. Kritische Alarme kommen ohne: Bei ihnen soll jemand hingehen. Das Video wird gelöscht, sobald keine Warnung mehr auf eine Antwort wartet. Im Privatmodus wird nichts aufgenommen.

Push-Nachrichten laufen normalerweise über die Server von Apple oder Google.

### Cloud-KI braucht deine Einwilligung

Bei einem Cloud-Anbieter verlässt mit jeder Bewertung ein Bild deines Kindes und seines Bettes dein Zuhause. CheckBaby sendet kein Bild, bevor du einen OpenRouter-Schlüssel eingetragen oder eine KI-Aufgabe gewählt und „Bilder des Kindes dürfen an diese KI gesendet werden“ angekreuzt hast, in der Einrichtung oder in den Optionen. Je nach Tarif kann ein Anbieter Bilder zum Training verwenden; lies seine Bedingungen. Mit einem OpenRouter-Schlüssel gehen die Bilder an OpenRouter in den USA und an Google; eine Verarbeitung innerhalb der EU gibt es nicht. Ein lokales Modell behält die Bilder im Haus. Einzelheiten stehen unter [KI-Bewertung](ai-assessment.md#datenschutz-und-einwilligung).

### Eine Kamera im eigenen Schlafzimmer

In den ersten Monaten schläft das Kind meist im Elternschlafzimmer, und damit hängt auch die Kamera dort.

- Nutze den **Privatmodus** für Momente vor der Kamera. Solange er an ist, pausieren die Erkennung und die Benachrichtigungen von CheckBaby, und es wird kein Bild an eine KI gesendet, auch nicht auf Anforderung. Kenne seine Grenze: Er schaltet weder die Kamera noch die Aufzeichnung von Frigate ab.
- Stelle Frigate für diese Kamera so ein, dass es **nichts oder nur kurz** aufzeichnet.

### Aufnehmen oder Mithören anderer Personen

Eine Kamera mit Mikrofon erfasst alle im Raum, nicht nur das Kind. In Deutschland kann es strafbar sein, das nichtöffentlich gesprochene Wort eines anderen unbefugt aufzunehmen oder mit einem Abhörgerät mitzuhören (§ 201 StGB). Das betrifft auch die [Ton-Weiterleitung](how-it-works.md#ton-weiterleitung), die den Ton aus dem Zimmer live auf einem Lautsprecher abspielt, auch wenn nichts aufgezeichnet wird. Babysitter, Großeltern und Besuch müssen wissen, dass Kamera und Mikrofon laufen. Sag es ihnen, bevor sie im Raum sind.

Der Babysitter-Modus ändert, wer benachrichtigt wird und wie schnell. Einen solchen Hinweis zeigt er nicht von selbst; das Bescheidsagen liegt bei dir.

Das ist ein Hinweis, keine Rechtsberatung. Andere Länder haben eigene Regeln.

### Der Diagnose-Download

Der Diagnose-Download entfernt den Namen des Kindes, das Geburtsdatum, die Adresse des Ton-Streams, die Namen der Schlafplätze und die Sätze der KI. Namen der Benachrichtigungsdienste, Entitäts-IDs, Frigate-Kamera, Bettzone und Engine-ID ersetzt er durch feste Platzhalter, den Dashboard-Pfad entfernt er. Freitext, den du an anderer Stelle eingetragen hast, etwa Zustandslisten des Präsenzsensors, bleibt enthalten. Lies ihn, bevor du ihn an einen öffentlichen Fehlerbericht hängst.
