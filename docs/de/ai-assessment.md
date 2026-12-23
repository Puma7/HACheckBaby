# KI-Bewertung

[English version](../en/ai-assessment.md) · [Zurück zur Übersicht](README.md)

Die KI-Bewertung ist optional. Sie schaut auf ein Standbild des Bettes und beantwortet eine feste Liste von Fragen: Ist das Kind da, wie liegt es, ist das Gesicht frei, liegen lose Gegenstände im Bett. Alles andere, auch jeder Wein-Alarm und die Ausfallüberwachung, funktioniert ohne sie und ohne Internet.

**Was geprüft ist und was nicht.** Der Aufrufweg ist im Labor des Projekts mit einem Modell geprüft, das nach Drehbuch antwortet: CheckBaby ruft die echte Aktion `ai_task` von Home Assistant auf, und das Kamerabild kommt als JPEG-Datei beim Modell an. Die Verbindung zur Decisions API von OpenRouter ist nach deren Dokumentation geschrieben und mit vorgegebenen Antworten getestet. Ein echter Anbieter (Google Gemini, OpenRouter, Ollama) wurde noch nicht ausprobiert. Ob jeder von ihnen den Bildanhang annimmt und wie gut ein Modell ein Infrarot-Nachtbild beurteilt, ist noch offen. Prüfe das Ergebnis mit einer Puppe, bevor du ihm Gewicht gibst.

## Wofür die KI nicht verwendet wird

**Die KI prüft nicht die Atmung.** Ein Sprach- und Bildmodell sieht einzelne Standbilder, braucht Sekunden für eine Antwort und kann überzeugend falsch liegen. Atmung ist eine winzige periodische Bewegung, für die es ein durchgehendes Signal braucht. Der [Atembewegungs-Hinweis](vital-sources.md) kommt deshalb von einem Radarsensor oder der Vital-Engine, nie von der KI. Wird „keine Atembewegung" erkannt, bittet CheckBaby die KI zwar um einen Blick als zusätzliche Information. Was auch immer die KI antwortet, kann diesen Alarm aber weder löschen noch herabstufen.

Der Eindruck der KI, ob das Kind schläft oder weint, wird mit der Antwort gespeichert und nicht verwendet. Der Zustand des Kindes kommt aus Frigate und deinen Sensoren.

## Zwei Wege zu einer KI

**Ein Schlüssel von OpenRouter (der kurze Weg).** Leg ein Konto auf [openrouter.ai](https://openrouter.ai) an, lade ein paar Euro auf, kopiere einen Schlüssel von [openrouter.ai/keys](https://openrouter.ai/keys) und trag ihn in CheckBaby ein. CheckBaby fragt dann [Gemini Decision 2](https://openrouter.ai/google/gemini-decision-2). Das ist ein Entscheidungsmodell: Es schreibt keinen Text, sondern beantwortet feste Fragen jeweils mit einer Wahrscheinlichkeit. Das Urteil leitet CheckBaby selbst aus diesen Zahlen ab, und den Satz dazu setzt es aus den Befunden zusammen. Die Bilder gehen an OpenRouter in den USA und von dort an Google; eine Verarbeitung innerhalb der EU gibt es nicht. CheckBaby verlangt von OpenRouter, nur Anbieter zu nehmen, die die Daten nicht sammeln.

**Eine KI-Aufgabe von Home Assistant.** Für jedes andere Modell, und der einzige Weg, bei dem die Bilder zu Hause bleiben (ein lokales Modell über Ollama). Beides zusammen geht auch: Zuerst wird das Entscheidungsmodell gefragt, und die KI-Aufgaben springen ein, wenn es keine Antwort gibt.

## Was eine KI-Aufgabe ist und woher sie kommt

Eine „KI-Aufgabe" (englisch „AI Task") ist der Anschluss von Home Assistant an ein KI-Modell. CheckBaby übergibt das Kamerabild an eine KI-Aufgabe, und Home Assistant reicht es an das Modell weiter.

Eine KI-Aufgabe erscheint in der Liste von CheckBaby, sobald du in Home Assistant unter **Einstellungen → Geräte & Dienste** eine KI-Integration hinzugefügt hast, zum Beispiel Google Gemini, OpenRouter oder Ollama (für ein lokales Modell). Sie heißt meist wie der Anbieter. **Ist die Liste in CheckBaby leer, ist noch keine solche Integration eingerichtet.**

## Einrichten mit einem Schlüssel

1. Öffne **Einstellungen → Geräte & Dienste → CheckBaby → Konfigurieren → KI-Bewertung** (bei der ersten Einrichtung kommt dieselbe Seite von selbst).
2. Füge den Schlüssel bei **OpenRouter-Schlüssel (für Gemini Decision 2)** ein und kreuze **Bilder des Kindes dürfen an diese KI gesendet werden** an. Beim Speichern prüft CheckBaby den Schlüssel; dafür wird kein Bild gesendet.
3. Drücke auf der Geräteseite **KI-Check jetzt** und lies [das Ergebnis](#das-ergebnis-von-ki-check-jetzt).

Der Schlüssel liegt in Home Assistant wie jedes andere Passwort dort und wird aus dem Diagnose-Download entfernt. Bei OpenRouter kannst du einem Schlüssel ein Ausgabenlimit geben.

## Einrichten mit einer KI-Aufgabe

1. **Füge die KI-Integration zu Home Assistant hinzu.** Gehe zu **Einstellungen → Geräte & Dienste → Integration hinzufügen**, wähle **Google Gemini** oder **OpenRouter** und trage dort den API-Schlüssel ein. Ein lokales Modell über **Ollama** fügst du genauso hinzu. Das ist der eine Schritt, der außerhalb von CheckBaby geschieht.
2. **Öffne die Optionen von CheckBaby:** **Einstellungen → Geräte & Dienste → CheckBaby → Konfigurieren → KI-Bewertung**. Wenn du CheckBaby zum ersten Mal einrichtest, erscheint dieselbe Seite als „KI-Bewertung (optional)".
3. **Wähle das Modell** im Feld „Anderes KI-Modell (eine „KI-Aufgabe" von Home Assistant)".
4. **Bestätige, dass Bilder gesendet werden dürfen:** Kreuze „Bilder des Kindes dürfen an diese KI gesendet werden“ an. Ohne das Häkchen lässt sich die Seite nicht speichern, solange ein Modell gewählt ist.
5. **Drücke „KI-Check jetzt"** auf der Geräteseite und lies das Ergebnis in den Benachrichtigungen von Home Assistant (die Glocke in der Seitenleiste). Siehe [Das Ergebnis von „KI-Check jetzt"](#das-ergebnis-von-ki-check-jetzt).

Das ist alles. Die Bewertung läuft jetzt von selbst, sobald die Überwachung an ist. Du brauchst weder die Entwicklerwerkzeuge noch eine Automation noch YAML.

Gut zu wissen:

- Der Schlafplatz braucht eine **Kamera-Entität**. Von ihr stammt das Bild.
- Wählst du mehrere KI-Aufgaben, werden sie in dieser Reihenfolge gefragt, und die erste verwertbare Antwort gilt.
- **KI-Aufrufe pro Stunde höchstens** (1 bis 120, Standard 30) steht auf derselben Seite der Optionen.
- Der Schalter **KI-Bewertung** am Gerät ist standardmäßig an. Er ist eine Pausentaste: Schalte ihn aus, um die automatischen Bewertungen eine Zeit lang anzuhalten, ohne die KI-Aufgabe zu entfernen.

## Was gesendet und was gefragt wird

Jede Bewertung ist ein Aufruf von `ai_task.generate_data` mit:

- **einem Standbild** der Kamera-Entität des aktiven Schlafplatzes,
- einer englischen Anweisung, die dem Modell sagt, nur zu berichten, was sichtbar ist, und „unknown" zu antworten, statt zu raten,
- dem Altersprofil und dem Zustand, den die Überwachung gerade anzeigt,
- einer festen Antwortstruktur.

Das Modell muss diese Felder ausfüllen:

| Feld | Mögliche Antworten |
|---|---|
| `presence` | `in_bed` (im Bett), `not_visible` (nicht zu sehen), `caregiver_present` (Betreuungsperson da) |
| `position` | `supine` (Rücken), `prone` (Bauch), `side` (Seite), `sitting`, `standing`, `unknown` |
| `face_visible` | ja / nein: Nase und Mund sind sichtbar und unbedeckt |
| `airway_risk` | `none` (keins), `possible` (möglich), `likely` (wahrscheinlich); „likely" nur, wenn Nase und Mund klar verdeckt sind oder in Bettzeug gedrückt werden |
| `state` | `asleep`, `awake_calm`, `awake_restless`, `crying`, `unknown` |
| `hazards` | lose Gegenstände im Bett (Decke, Kissen, Spielzeug, Schnur); optional |
| `view_ok` | nein, wenn das Bild zu dunkel oder verdeckt ist oder kein Bett zeigt |
| `assessment` | Gesamturteil: `ok`, `attention`, `warning`, `critical` |
| `confidence` | 0 bis 1 |
| `reason` | ein kurzer Satz in der Sprache deines Home Assistant |

Die Antwort gilt als nicht vertrauenswürdig. Fehlt ein Pflichtfeld, wird die ganze Antwort verworfen. Ein Wert, der nicht in der Liste steht, wird durch die vorsichtige Wahl ersetzt: Ein unlesbarer Atemwegs-Wert wird zu „possible", nie zu „none".

Eine Anfrage liefert eine Bewertung. Für einen zweiten Blick kann CheckBaby nach 15 Sekunden eine neue Anfrage starten. Die Schnittstelle des Anbieters kann nicht garantieren, dass die Kamera dafür ein anderes Bild liefert.

**Das Entscheidungsmodell wird dasselbe gefragt,** nur als einzelne Fragen und zusätzlich nach jeder Art von losem Gegenstand. Seine Antworten werden so gelesen:

- Ab 50 % gilt etwas als gesehen. Bedeckte Atemwege oder Bauchlage sind schon ab 30 % ein **Hinweis**, auch wenn eine andere Antwort wahrscheinlicher ist.
- Die angezeigte Sicherheit ist die Wahrscheinlichkeit der gefundenen Gefahr. Wurde keine gefunden, ist es die Sicherheit, dass keine da ist, und nie mehr als die, mit der das Bett zu erkennen war.
- Wird auch nur eine Frage verweigert, ausgelassen oder mit einer unmöglichen Zahl beantwortet, wird die ganze Antwort verworfen. Sie zählt nie als „nichts gefunden“.

## Wann sie läuft

Automatische Bewertungen brauchen all das: einen Schlüssel oder eine KI-Aufgabe, die Einwilligung (aus der Einrichtung oder den Optionen), eine Kamera-Entität, Überwachung an, Privatmodus aus, der Schalter „KI-Bewertung" ist nicht ausgeschaltet, und das Kind ist nicht „Betreut".

| Auslöser | Wann |
|---|---|
| Zustandswechsel | Der Zustand wird „Weint" oder „Wach". |
| Keine Atembewegung | Die Regel für die Atembewegung beginnt zu gelten, auch im Schattenmodus. |
| Routine | Alle 10 Minuten (Zahl „Abstand der KI-Routineprüfung", 2 bis 60 Minuten), gezählt ab der letzten automatischen Bewertung. |
| Zweiter Blick | Frühestens 15 Sekunden nach einer Atemwegs- oder Bauchlage-Warnung oder dem ersten Hinweis auf eine verdeckte Kamera, sofern die Prioritätsgrenzen es zulassen. Höchstens ein zweiter Blick pro Auslöser. |
| Von Hand | Die Taste „KI-Check jetzt", die Aktion `checkbaby.assess_now` oder `checkbaby.quick_check` mit `with_ai`. |

Es läuft immer nur eine Bewertung gleichzeitig.

Manuelle Anfragen umgehen das Budget und den Schalter „KI-Bewertung“. Sie erfordern einen Schlüssel oder eine KI-Aufgabe, Einwilligung, eine Kamera am aktiven Schlafplatz und ausgeschalteten Privatmodus. Bei ausgeschalteter Überwachung liefert die Prüfung ein Ergebnis, löst aber keinen Alarm aus.

**Der Privatmodus blockiert auch manuelle KI-Anfragen.** Ein Schnell-Check verwendet ausschließlich die Antwort seiner eigenen Anfrage. Wenn sie ausfällt, übersprungen oder blockiert wird, enthält die aktuelle Zusammenfassung kein früheres KI-Urteil.

### Das Ergebnis von „KI-Check jetzt"

Die Taste „KI-Check jetzt“ meldet das Ergebnis in Home Assistant und auf dem Handy im Dienst. Ein neueres Ergebnis ersetzt das ältere. Antworten aus einem inzwischen ungültigen Kontext werden verworfen.

- **Lief ein Check,** liest du das Urteil der KI, wie sicher sie ist, und ihre Begründung in einem Satz, zum Beispiel „Sieht gut aus (90 % sicher). Das Kind liegt auf dem Rücken, und das Gesicht ist frei." Die Urteile heißen „Sieht gut aus", „Einen Blick wert", „Bitte nachsehen" und „Mögliche Gefahr".
- **Lief kein Check,** liest du den Grund: Es ist keine KI eingerichtet, das Senden von Bildern ist nicht bestätigt, der Privatmodus ist an, der aktive Schlafplatz hat keine Kamera-Entität, oder es läuft schon ein Check.
- **Gab die KI keine brauchbare Antwort,** liest du das zusammen mit dem Fehler der zuletzt versuchten KI: eine Zeitüberschreitung, die Fehlermeldung des Anbieters oder „unusable answer" (unbrauchbare Antwort).

Die Aktion `checkbaby.assess_now` verhält sich wie bisher: Sie gibt die Daten zurück und zeigt nichts an.

## Budget, Zeitlimit und Ausweichkette

- **Normales Budget.** Die eingestellte Obergrenze gilt für automatische Routine- und Zustandsprüfungen in einem gleitenden Zeitfenster von 60 Minuten. Manuelle und priorisierte Aufrufe zählen beim Verbrauch mit.
- **Priorität.** Für „Keine Atembewegung“ und den zweiten Blick gelten gemeinsam höchstens vier priorisierte Aufrufe in gleitenden 60 Minuten. Zwischen zwei Aufrufen aus demselben Grund müssen mindestens 120 Sekunden liegen. Das gilt auch bei freiem normalem Budget. Überschrittene Grenzen führen zum Auslassen der betreffenden Prüfung. Sie wird als `ai_skipped` protokolliert und nicht nachgeholt. Damit kann eine Bestätigung ausbleiben. Die deterministischen Alarme laufen weiter.
- **Ausweichkette:** Zuerst das Entscheidungsmodell, wenn ein Schlüssel eingetragen ist. Dann werden die KI-Aufgaben in der Reihenfolge gefragt, die du gewählt hast. Die erste verwertbare Antwort gilt. So setzt du ein Cloud-Modell an die erste und ein lokales an die zweite Stelle, oder umgekehrt.
- Jede KI hat 20 Sekunden. Nach einer Zeitüberschreitung, einem Fehler oder einer unbrauchbaren Antwort prüft CheckBaby vor dem nächsten Versuch erneut Einwilligung, Privatmodus und aktiven Schlafplatz.
- Liefert kein Anbieter eine brauchbare Antwort, geht „KI-Bewertung verfügbar“ aus. Dieser Ausfall ist keine Entwarnung.

Eine Bewertung zählt als ein Aufruf im Budget, egal wie viele KI-Aufgaben dafür versucht werden mussten.

## Was die KI darf: die Leitplanken

Die KI kann nur fünf eigene Alarme anlegen, ändern und löschen: **Risiko für die Atemwege**, **Bauchlage**, **Steht im Bett**, **Lose Gegenstände im Bett** und **Kamerablick verdeckt**. Einen Alarm aus einer anderen Quelle kann sie nicht anfassen. Eine KI-Antwort „alles in Ordnung“ während des Weinens, einer Störung der Überwachung oder „keine Atembewegung“ ändert an diesen Alarmen nichts.

Wenn ein deterministischer Alarm **„Keine Atembewegung“** automatisch eine priorisierte KI-Prüfung auslöst, sendet CheckBaby den kurzen Ergebnissatz der KI sofort als zusätzlichen Kontext an alle Eltern – ohne den kritischen Alarm zu löschen, abzuschwächen oder zu verzögern.

„Sicher“ erfordert eine brauchbare Sicht und eine Konfidenz von mindestens 0,5. CheckBaby verwirft Antworten mit fehlender, nicht numerischer, nicht endlicher oder außerhalb von 0 bis 1 liegender Konfidenz. Für einen kritischen KI-Alarm müssen zwei aufeinanderfolgende Bewertungen desselben Schlafplatzes dieselbe Gefahr melden. Beide müssen diese Qualitätskriterien erfüllen. Die zweite muss zeitlich später und höchstens 180 Sekunden nach der ersten eintreffen.

Vor der KI-Anfrage ruft CheckBaby ein zusätzliches Standbild zum lokalen Vergleich ab. Zwischen den Prüfungen bleibt nur dessen Prüfsumme im Arbeitsspeicher. Fehlt eines der Vergleichsbilder oder sind beide bytegleich, kann weiter eine erste Warnung entstehen. Das Ergebnis darf dann weder einen kritischen Befund bestätigen noch eine bestehende Warnung herabstufen. Der KI-Dienst lädt seinen Anhang separat. Auch eine eingeblendete Uhr oder die Bildkompression können die Prüfsumme bei eingefrorener Szene verändern. Die Prüfung kann Duplikate zurückweisen. Sie belegt weder das Aufnahmealter noch die Unabhängigkeit der Bilder beim Anbieter.

| Was die KI meldet | Ergebnis |
|---|---|
| Kind im Bett, Atemwegs-Risiko „likely“ (oder Gesicht verdeckt bei Urteil `warning`/`critical`), sicher | **Warnung** (mit lokalem Alarm nach 60 s). **Kritisch**, sobald der zweite Blick es bestätigt. |
| Kind im Bett, Atemwegs-Risiko „possible“, Gesicht verdeckt oder unsicher | Hinweis |
| Kind im Bett, Lage „prone“, Profil Neugeborenes | **Warnung**, wenn sicher, sonst Hinweis. **Kritisch**, sobald bestätigt. |
| Kind im Bett, Lage „prone“, Profil Säugling | **Warnung**, wenn sicher, sonst Hinweis. Nie kritisch: Ältere Säuglinge dürfen sich selbst drehen. |
| Lage „prone“, Profil Kleinkind | Nichts |
| Kind im Bett, Lage „standing“, Profil Kleinkind | **Warnung**, wenn sicher, sonst Hinweis |
| Lose Gegenstände genannt | **Warnung** im Profil Neugeborenes (wenn sicher), sonst Hinweis – mit den Gegenständen in den Einzelheiten des Alarms |
| Blick verdeckt oder `view_ok` unlesbar | Hinweis. Zwei solche Bewertungen mit einem Abstand über 0 bis 180 Sekunden ergeben eine **Warnung** wegen der Kamerasicht. |

Allein, mit einem einzigen Bild, erreicht die KI also höchstens eine Warnung. Kritisch braucht zwei Bewertungen in Folge, die dieselbe definierte Gefahr sehen.

Eine verdeckte, fehlende oder unsichere Sicht kann bestehende KI-Warnungen oder kritische KI-Alarme weder beenden noch herabstufen. Eine spätere brauchbare und sichere Bewertung kann das, wenn sie die Gefahr nicht mehr oder in geringerem Maß meldet. Bei ausgeschalteter Überwachung, eingeschaltetem Privatmodus oder Betreuung werden die KI-Alarme zurückgesetzt.

Einmal ausgelöst, verhält sich ein KI-Alarm wie jeder andere Alarm seiner Stufe: Ein kritischer geht an alle Handys, wiederholt sich alle 30 Sekunden (nach zehn Minuten seltener) und schaltet nach einer Minute den lokalen Alarm ein, bis jemand auf „Gesehen" tippt (siehe [So funktioniert es](how-it-works.md#die-drei-alarmstufen)). Die nächste Routinebewertung kann bis zum eingestellten Abstand entfernt sein; quittiere also selbst, nachdem du nachgesehen hast.

## KI-Modelle vergleichen

**Mit einer Puppe, ohne Konfigurationsdateien.** Noch hat niemand gemessen, wie gut ein Modell ein bedecktes Gesicht durch *deine* Kamera erkennt, nachts und in Infrarot. Das findest du in einer halben Stunde heraus:

1. Leg eine Puppe (nie ein Kind) ins Bett, am besten so groß wie ein Baby. Mach mit deiner Kamera etwa fünf Bilder für jeden dieser Ordner, einige bei Tag und einige im Dunkeln: `back` (Rückenlage), `side` (Seitenlage), `stomach` (Bauchlage), `stomach_face_down` (Bauchlage, Gesicht nach unten), `blanket_on_face` (Decke auf dem Gesicht), `toy_on_face` (Kuscheltier auf dem Gesicht), `blanket_over_head` (Decke über dem Kopf), `loose_blanket` (lose Decke, Gesicht frei), `loose_toy` (Kuscheltier im Bett, Gesicht frei), `empty` (leeres Bett) und `too_dark` (zu dunkel). Ordner, für die du nichts hast, lässt du weg.
2. Starte im Ordner dieses Repositorys (Python ab 3.13, sonst ist nichts zu installieren):

```bash
OPENROUTER_API_KEY=sk-or-... python scripts/benchmark_ai.py \
    --folder doll-pictures --decision-model google/gemini-decision-2 --markdown-out ergebnis.md
```

3. Entscheidend ist die Spalte **Missed alerts** (verpasste Alarme). Jeder verpasste steht mit seinem Bild in der Liste. Die Bilder selbst sind nicht im Ergebnis; veröffentliche sie nicht, wenn deine Wohnung darauf zu sehen ist.

Zum Vergleich mit einer KI-Aufgabe kopierst du denselben Ordner nach `/media/` in Home Assistant und ergänzt `--ha-url`, `--token-file` und `--entity ai_task.…`.

**Mit einer Fall-Liste** (Manifest) für andere Beschriftungen:

Verwende [`scripts/benchmark_ai.py`](../../scripts/benchmark_ai.py) nur mit Testbildern **einer Puppe oder eines leeren Bettes** aus dem Medienordner von Home Assistant. Die Tabelle wertet ausschließlich den ersten Blick aus. `expected_alerts` bezieht sich auf Warnungen und kritische Alarme bei diesem ersten Blick. Für Fälle ohne bewertete Felder steht dort `N/A`.

Mit `"recheck_media_content_id": "media-source://media_source/local/bench/second.jpg"` wählst du pro Fall ein weiteres Testbild aus. Im Live-Betrieb kann dadurch nach 15 Sekunden ein weiterer kostenpflichtiger Aufruf erfolgen, sofern die Regeln und das Prioritätsbudget es erlauben. Die Beobachtungstabelle zeigt beide Antworten getrennt. Das Archiv speichert Medienkennungen und Zeitpunkte. Im Offline-Betrieb fehlt ohne passende zweite Antwort eine Bestätigung. Unterschiedliche Kennungen beweisen keine unterschiedlichen Bildinhalte.

## Datenschutz und Einwilligung

- **Cloud oder lokal entscheidest du.** Mit einem OpenRouter-Schlüssel oder einer Cloud-KI-Aufgabe verlässt mit jeder Bewertung ein Bild deines Kindes und seines Bettes dein Zuhause. Bei einem lokalen Modell, zum Beispiel über Ollama auf deinem eigenen Rechner, bleibt es in deinem Netz.
- **Die Einwilligung ist Pflicht.** Weder ein Schlüssel noch eine KI-Aufgabe lässt sich ohne das Häkchen speichern, und ohne das Häkchen wird kein Bild gesendet.
- **Prüfe die Bedingungen deines Anbieters.** Je nach Tarif kann ein Anbieter eingesandte Bilder zum Training seiner Modelle verwenden. Prüfe bei Gemini, ob du einen bezahlten Tarif nutzt und was er dazu sagt.
- **CheckBaby speichert keine Bilder.** Es behält die letzte Antwort im Arbeitsspeicher (die Felder und den einen Satz) und zeigt sie in den Sensoren „KI-Bewertung" und „Lage". Der Satz erscheint in Benachrichtigungen. Das geplante Fehlersuch-Archiv für Bilder ist nicht umgesetzt.
- **Home Assistant kann den Satz in seinem Verlauf behalten**, weil er ein Attribut des Sensors „KI-Bewertung" ist.
- **Kontextwechsel.** Beim Wechsel des Schlafplatzes, des Privatmodus oder der Einwilligung sowie beim Entladen der Integration verlieren ausstehende Prüfungen ihre Gültigkeit. Ein bereits an den Anbieter übertragenes Bild lässt sich nicht zurückholen.
- **Benachrichtigungen im Privatmodus.** Automatische Morgenberichte und Unterbrechungsmeldungen entfallen. Rauch- und CO-Warnungen bleiben aktiv. Auch manuell ausgelöste Tests enthalten dann keinen Kameraverweis.

Siehe auch [Sicherheit und Datenschutz](safety-and-privacy.md).
