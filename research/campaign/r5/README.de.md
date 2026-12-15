# R5 · Was passiert nach einem Stopp mit zweiter Quelle?

[English](README.md) · [Prüfplan](PLAN.de.md) · [Hauptlauf](streams.csv) · [Wiederanlauf](restart.csv) · [Prüfstand und CSV-Auswertung](../../../hardware/lab-capture.de.md)

**Bei dauerhaft gestopptem Ziel und einer weiterlaufenden Quelle mit +3 Zyklen/min meldete R5 nach 42 s in 64 von 64 Verläufen die Frequenz der anderen Quelle.** Aus der periodischen Bewegung im gemeinsamen Phasenkanal lässt sich keine eindeutige Herkunft ableiten. Die neue Filterregel scheitert auch am Erhalt vorhandener Treffer. Sie bleibt ein Offline-Experiment.

## Versuch und Grenzen

Der [Rechnerlauf](adapter.cpp) verwendet den C++-Adapter aus dem Projekt mit simuliertem UART, simulierten Sensorentitäten und einer künstlichen Uhr. Alle 5 ms läuft die Schleife. Alle 2 s startet die Auswertung. Der Test erfasst den Stand jeweils 500 ms später und prüft Kennung und Messzeit. Die Uhr läuft während der Berechnung nicht weiter. Rechenkosten, WLAN, ESP32-C6, Radar und reale HA-Zustellung wurden nicht gemessen. Keine Menschen, keine Änderung der produktiven Firmware oder Alarmregeln.

Der [Generator](run.py) speist ausschließlich die Gesamtphase bei fester Entfernung von 70 cm ein. Zwei Quellen sind die Summe zweier künstlicher Schwingungen in diesem Kanal. Es gibt weder räumliche Trennung noch einen zweiten unabhängigen Radarkanal. Die Bewegungen sind mathematisch vorgegeben. A und E stammen aus dem abgeschlossenen v1-Datensatz, auf drei Dezimalstellen gerundet. R2, R4 und R5 verwenden offline genau die zugehörigen Eingangsabschnitte. Der Controller berechnet sie nicht.

[R4](../r4/README.de.md) prüfte alle 0,4 s und stoppte häufig durch Absenken auf null. R5 hält das Ziel an der letzten Position, verschiebt den Eingriff zwischen 14,2 und 15,8 s und prüft im 2-s-Takt. Die Trefferzahlen zwischen beiden Kampagnen sind daher nicht direkt vergleichbar.

## 1. Was der zusätzliche Filter erhält

Die [R5-Regel](model.py) passt in den ersten 1,4 s der jüngsten 2 s eine Sinusschwingung mit konstantem Versatz bei der R4-Frequenz an. Sie prüft Amplitude, Anpassungsfehler und den Fehler auf den letzten 0,6 s. Nur bestehende R4-Werte können entfallen. Die Frequenz selbst hat bereits den ganzen Abschnitt gesehen. Das begrenzt die Aussagekraft der Vorhersageprüfung.

Der Hauptlauf umfasst 15 Szenen mit 32 Indizes 26000–26031 bei 10 und 25 Hz. Von 6.720 Prüfzeitpunkten in 960 Verläufen lieferten 4.413 einen abgeschlossenen Labordatensatz. Jede Zeile der folgenden Tabelle hat 64 Eingaben. Bei 18 s liegt der Eingriff 2,2–3,8 s zurück. Auslassungen zählen als verfehlt.

| Numerische Treffer bei 18 s | R4 | R5 |
| --- | ---: | ---: |
| Konstant | 64 | 64 |
| Sprung um ±8/min | 63 | 63 |
| Abfall auf 0,07 rad | 51 | 47 |
| Abfall auf 0,07 rad mit Sprung | 4 | 4 |
| Zweite Quelle +3/min | 59 | 59 |
| Zweite Quelle +12/min | 8 | 5 |

Beim schwachen Sprung blieben außerdem 23 Fehlwerte und 37 Auslassungen. Bei +3/min passten 23 der 59 R5-Treffer zu beiden Quellen. Bei +12/min hielt R5 bei 10 Hz 2/3 und bei 25 Hz 3/5 R4-Treffer. Damit verfehlt es die geforderten 90 % je Gruppe.

## 2. Stopp und fehlende Daten

Gezählt wird jeder Verlauf mit mindestens einer Ausgabe zwischen 2 und 10 s nach Zielstopp. Die vier zugehörigen Termine liegen bei 18, 20, 22 und 24 s. Der letzte Wert der Tabelle zählt Verläufe mit einer abgeschlossenen Diagnose an allen vier Terminen.

| Je 64 Verläufe | R4 mit Ausgabe | R5 mit Ausgabe | Vollständig beobachtet |
| --- | ---: | ---: | ---: |
| Stillstand an letzter Position | 1 | 0 | 0 |
| Erhöhtes Rauschen | 16 | 0 | 0 |
| Zeitlich korreliertes Rauschen | 14 | 0 | 0 |
| Zweite Quelle gleich schnell | 50 | 50 | 11 |
| Zweite Quelle +3/min | 55 | 55 | 12 |
| Zweite Quelle +12/min | 24 | 23 | 0 |
| Bytegleiche Ersatzquelle | 64 | 64 | 64 |

**Null Ausgaben ohne zweite Quelle belegen keinen zuverlässigen Stoppfilter.** Ab 20 s fehlten in allen drei Stoppkontrollen sämtliche abgeschlossenen Diagnosen. Bereits bei 16 s, vor dem festgelegten Stoppfenster, meldete R5 noch 16, 14 und 13 Werte. Mit weiterlaufendem zweitem Ton blieben im Prüfzeitraum 128 von 192 Verläufen mit Ausgaben. Die Ersatzquelle ist eine getrennte Gegenprobe. Unveränderte Daten mit veränderter Herkunft ergaben dieselben Werte und Auslassungen.

## 3. Wie lange dauert der Wiederanlauf?

Nach einer Pause von sechs Sekunden gab es im Hauptlauf bei 24 s keine abgeschlossene Diagnose in 64 Versuchen. Der [Zusatzversuch](restart.py) verwendet neue Indizes 27000–27031 und läuft bis 42 s. Die vorab festgelegte Prüfung fordert bei 28 und 30 s jeweils einen Treffer, der nur zur Zielfrequenz passt, in mindestens 90 % der Verläufe.

| Je 64 Verläufe | Beide Treffer bei 28 und 30 s | Irgendwann zwei aufeinanderfolgende Treffer ab 22 s bis 42 s |
| --- | ---: | ---: |
| Durchgehend bewegt | 62 | 64 |
| An letzter Phase fortgesetzt | 9 | 64 |
| An fortgeschriebener Phase fortgesetzt | 9 | 64 |
| An letzter Phase fortgesetzt, zweite Quelle +3/min | 16 | 58 |
| Durchgehend bewegt, zweite Quelle +3/min | 23 | 57 |

Bei Fortsetzung an der letzten Phase ohne Konkurrenz meldete der Prozessor bei 24 s in allen 64 Fällen `unusable`. Bei 28, 30 und 32 s waren 10, 53 und 64 Fälle wieder periodisch. Der Median bis zum zweiten aufeinanderfolgenden R5-Treffer ab Wiederanlauf betrug 11,007 s, bei einer Spanne von 7,754 bis 13,390 s. R2 und R4 erreichten denselben Median. Das misst diskrete simulierte Prüfzeitpunkte, keine Alarmverzögerung. **Die frühe Wiederanlaufprüfung scheitert.** Bei permanentem Stopp ohne Konkurrenz kam ab 18 s kein R5-Wert, bei weiterlaufender Quelle +3/min erhielten alle 64 Verläufe spätestens am Ende einen passenden Fremdwert.

## Daten prüfen

[Unabhängige Zähler und Gegenproben](../../test_r5.py) · [Künstliche Erfassungsfehler](../../../hardware/test_lab_capture.py) · [Compilerumgebung](../README.de.md)

Jedes Zeichen steht für einen Zeitpunkt ab 14 s in 2-s-Schritten. Unter `completed` steht Y für einen frischen v1-Datensatz. Unter `status` steht P für periodisch und U für nicht auswertbar. Bei den Verfahren bedeutet H nur Ziel, A beide, F nur Fremdquelle bei aktivem Ziel und W sonstiger Fehler. Ohne Ziel steht R für eine zur zweiten Quelle passende Ausgabe und C für eine andere Ausgabe. Ein Bindestrich bedeutet keine Ausgabe. Nur zusammen mit `completed` ist er interpretierbar. Die Toleranz beträgt ±2 Zyklen/min. Verwandte Szenen und Zeitpunkte sind abhängig.

~~~sh
python -m unittest discover -s hardware
python -m unittest discover -s research
python research/campaign/r5/run.py --out main-r5.csv
python research/campaign/r5/restart.py --out restart-r5.csv
python research/campaign/r5/example.py --out synthetic-capture
python research/campaign/reproduce.py --out replay-r5
~~~

Neue Ausgabepfade wählen. Die gemeinsame Wiederholung umfasst 25 Tabellen. Die [Anleitung zur Synchronisation](../../../hardware/lab-capture.de.md) verarbeitet die vier Dateien des Beispiels und beschreibt die noch ausstehende unabhängige Messung am mechanischen Prüfstand.
