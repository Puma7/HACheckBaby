# Referenzmessung und Alarmweg am Prüfstand

[Labordatensätze und HA-Empfang synchronisieren](lab-capture.de.md)

[Zwei Bewegungsquellen getrennt auswerten](source-metrics.de.md)

[English](README.md) · [Grenzen der Druckteile](3d-prints/README.de.md) · [ESPHome](../esphome/README.de.md)

Lass den Atembewegungs-Alarm im Alltag ausgeschaltet. Verwende für Abnahmetests weder Kinder noch Atemversuche. Nutze eine isolierte Testkonfiguration mit künstlichen Profilen, einem mechanischen Ziel und eigenen Testempfängern. Verwende keine Prüfstandsmuster in Bettnähe. Behalte ein unabhängiges Audio-Babyphone.

1. Bewege einen mechanischen Reflektor und halte ihn gezielt an. Miss seine tatsächliche Bewegung unabhängig, etwa mit einem optischen Wegsensor. Erfasse Referenz, UART-Daten mit Zeitstempeln, HA-Status und reale Ausgaben am Telefon und vor Ort auf einer gemeinsamen Zeitachse. Miss Zeitversatz und Drift vor und nach jedem Lauf. Verwirf unsynchronisierte Läufe. Dokumentiere Firmwareversionen, Geometrie, Einstellungen, Laufzeit und Aufzeichnungslücken.
2. Markiere die Referenzabschnitte vor dem Blick auf die Ausgaben. Prüfe periodische Bewegung vor jeder längeren Stillstandsphase, leere Szenen, ein zweites bewegtes Ziel, Schwingungen, Verbindungsabbruch und Wiederanlauf. Variiere Zielposition, Amplitude und Frequenz. Behalte Negativkontrollen bei. Vergleiche geschätzte Raten mit den Referenzraten und erfasse verworfene Messungen separat.
3. Nutze pro Kanal eine Ereignisdatei. Protokolliere tatsächliche Ereignisbeginne ohne geplante Wiederholungen. Vergleiche HA-Regel, Push-Empfang und lokale Ausgabe getrennt mit den jeweils erwarteten Ereignissen. Verwende `outage` nur, wenn auf diesem Kanal eine Störungsmeldung erwartet wird. Bei Ton und abgeschaltetem Alarm kann der Ausfall eines optionalen Radars lediglich als INFO erscheinen. Prüfe fehlende, verspätete und unerwartete Ausgaben.

## Offline-Auswertung

[Referenz](fixtures/reference.csv) und [Beobachtungen](fixtures/observed.csv) sind künstliche Testdaten für die Auswertung. Sie enthalten keine Gerätemessungen. Nutze ganzzahlige Millisekunden ab demselben Nullpunkt. Die Referenzintervalle beginnen bei null, schließen lückenlos aneinander an und schließen ihren Endzeitpunkt aus. Wähle ausreichend lange Fenster für die erlaubte Verzögerung. Die Auswertung erwartet je einen `hint` pro qualifiziertem `still` und einen `fault` pro `outage`. Bei `motion` und `interference` erwartet sie keines der beiden Ereignisse. Eine verspätete Meldung außerhalb des Fensters gleicht einen Ausfall nicht aus. Prüfe benachbarte Vorfälle und Verspätungen manuell.

```sh
python hardware/bench_metrics.py hardware/fixtures/reference.csv hardware/fixtures/observed.csv
python -m unittest discover -s hardware
```

Im Beispiel fehlen absichtlich einer von zwei Hinweisen und eine von zwei Störungsmeldungen. Außerdem gibt es ein Duplikat und einen Fehlalarm bei Störeinfluss. Die Verzögerung beginnt am Referenzereignis. Das 95. Perzentil nach der Nearest-Rank-Methode erfasst nur erkannte Ereignisse. Nenne neben der Verzögerung immer die Zahl der verpassten, unerwarteten und doppelten Meldungen sowie die Gesamtdauer. Ein bestandener Softwaretest belegt weder Messgenauigkeit bei Säuglingen noch klinische Eignung oder zuverlässige Zustellung.
