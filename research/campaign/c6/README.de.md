# R3 · Liefert das kleine C++-Verfahren dieselben Nulldurchgänge wie Python?

[English](README.md) · [Plan](../r3/PLAN.de.md) · [Zähler](parity.csv) · [Diagnosecode](../../../esphome/tests/c6_crossings.h)

**Bei allen 1.155 freigegebenen künstlichen Fenstern stimmten die Ausgabeentscheidungen auf dem Rechner überein.** Von 1.536 Fenstern verwarf der native Prozessor bereits 381 vor dem Vergleich. Python und der [vorab festgelegte C++-Port](https://github.com/Puma7/HACheckBaby/commit/93d8f87a4a621a2c432e3288d398c33695d05989) ließen jeweils dieselben weiteren 213 Fenster aus und lieferten für 942 Fenster einen Wert. Unter Windows lag die größte absolute Differenz dieser Paare unter 0,000001 Zyklen/min. Der Vergleich prüft die Implementierungen. Er misst keinen Frequenzfehler gegenüber einem bewegten Ziel.

Beide meldeten bei 96 Stopps mit Störimpuls noch 12 Werte und bei 96 identischen Fremdsignalen alle 96 Werte. Nach einem sauberen Stopp lieferte das Nulldurchgangsverfahren keinen Wert. Alle 96 Fenster mit festem Reflektor scheiterten schon an der Vorprüfung. Dort gab es keinen Schätzwert zum Vergleich.

## Umfang und Gegenproben

Portiert wurde einzig das [R2-Verfahren mit linearem Abzug und Nulldurchgängen](../adaptive/run.py). Es passt über die letzten fünf Sekunden eine Gerade an, rekonstruiert das Signal auf einem gleichmäßigen Zeitraster, glättet es und bestimmt die Dauer zwischen dem ersten und letzten der drei jüngsten Nulldurchgänge. A liefert die erste Schätzung der Periodendauer. Der Test umfasst keine gemeinsame Anpassung mit Sinus und Kosinus, kein lokales Phasenverfahren und keine adaptive Auswahl.

- Das ursprüngliche [UART-Replay](../endpoint/replay.cpp) auf dem Rechner wählt den Abschnitt am Fensterende aus und berechnet A. Beide Verfahren erhalten dieselben ursprünglichen Zeitstempel in doppelter und Phasenwerte in einfacher Genauigkeit. Der C++-Port sieht weder Szenennamen noch Sollfrequenzen. Die gemeinsame Vorprüfung, die Vorgabe von A und der gleiche Generator schränken die Unabhängigkeit des Vergleichs ein.
- Die Indizes 17500–17515, 10 und 25 Hz, alle 16 R2-Szenen sowie die Basislinien none, neg_up und pos_down ergeben 48 Fenster je Tabellenzeile und 32 Zeilen. Der Kurztest verwendet nur den Index 17600. Jede unterschiedliche Ausgabeentscheidung oder jede Abweichung über 0,001 Zyklen/min lässt den Test scheitern. Gemeinsame Auslassungen belegen keine numerische Übereinstimmung. Gleiche Ausgaben bei identischer Fremdbewegung erlauben keine Quellenzuordnung.
- Die [Kontrollen auf dem Rechner](replay.cpp) prüfen kurze, fehlerhafte, konstante, lückenhafte und zu lange Eingaben. Die erste Prüfung gegen eine Sinusschwingung mit 48/min, Versatz 0,35 rad und Drift 0,035 rad/s verfehlte die angestrebte Fehlergrenze von 0,5/min. Schon die Python-Referenz liefert im Fünfsekundenfenster bei 8, 10, 25 und 51 Hz Werte zwischen 48,793 und 48,827/min. Eine korrekte Portierung übernimmt diesen Fehler. Der C++-Regressionstest prüft diese Referenzwerte mit der vorab festgelegten Toleranz von 0,001/min.
- Höchstens 256 Eingabepunkte in mindestens fünf Sekunden begrenzen das abgeleitete Raster auf 51 Hz und 256 Punkte. Zwei feste Felder mit jeweils 13 Werten doppelter Genauigkeit speichern interpolierte Werte und Gewichte der Gauß-Glättung. Nur drei Durchgangszeiten werden gehalten. Das Verfahren nutzt keinen dynamisch zugewiesenen Speicher. Die aufrufende Funktion stellt die Eingabedaten bereit. Dieser begrenzte Aufwand ist keine Laufzeit- oder Stackmessung am Gerät.

## Wiederholen

Im Projektverzeichnis mit Python, NumPy 2 und einem C++17-Compiler gemäß [R1](../README.de.md) ausführen. Für jeden Export einen neuen Dateinamen wählen.

~~~sh
python research/campaign/c6/run.py --quick
python research/campaign/c6/run.py --out crossings.csv
python esphome/check_build.py --check-only
~~~

Mit der in [CI](../../../.github/workflows/ci.yml) festgelegten ESPHome-Version baut `python esphome/check_build.py` zuerst die normale Firmware und danach die [eigenständige C6-Probe](../../../esphome/tests/c6-crossings.yaml) in einem eigenen Build-Verzeichnis. Die Probe nutzt zwölf Sekunden künstlicher Sinusschwingung und einen flüchtigen lokalen Ergebniswert. Es gibt keine Verbindung zu Radar, Netzwerk oder Home Assistant. Nichts wird hochgeladen. Die reguläre YAML-Datei bindet den Code nicht ein. Der Build belegt weder die Rechengenauigkeit auf dem Gerät noch die Einhaltung der Zeitvorgaben, die Stackreserve oder die Messgenauigkeit des Sensors.
