# Schafft R4 die nächste Veröffentlichung?

[English](README.md) · [Prüfstand](../../../esphome/BENCH.de.md) · [Datensätze](../../../docs/development/radar-lab.de.md)

**Am mechanischen Prüfstand zuerst R2 starten.** R4 ist der Kandidat für schnelle Frequenzwechsel. Im unabhängigen Test mit 25 Hz und einem Schleifendurchlauf alle 10 ms verpasste R4 noch drei Veröffentlichungen. Selbst bei 5 ms waren nur 326 von 546 begonnenen Auswertungen innerhalb von 500 ms fertig. Die tatsächliche Laufzeit auf dem XIAO ist offen.

## Auswertung

Die Tabelle zeigt verpasste Fristen unter allen gestarteten Auswertungen. Eine fertige Auswertung darf eine Rate zurückhalten. Die letzte Spalte zählt tatsächlich ausgegebene R4-Werte. Bei 10 Hz blieben 215 von 768 Terminen ohne zugelassenen Eingang, bei 25 Hz waren es 222. Es gab keine Abbrüche während der Verarbeitung.

| Phasenrate | Abstand | R4 Alpha 3 | R4 Alpha 4 | R2 Alpha 4 | R4-Werte Alpha 4 |
|---|---|---|---|---|---|
| 10 Hz | 1 ms | 0/553 | 0/553 | 0/553 | 515 |
| 10 Hz | 5 ms | 3/553 | 0/553 | 0/553 | 515 |
| 10 Hz | 10 ms | 24/553 | 0/553 | 0/553 | 515 |
| 25 Hz | 1 ms | 0/546 | 0/546 | 0/546 | 511 |
| 25 Hz | 5 ms | 49/546 | 0/546 | 0/546 | 511 |
| 25 Hz | 10 ms | 521/546 | 3/546 | 0/546 | 508 |

In den 5.997 zuvor fertigen Datensätzen blieben alle veröffentlichten Frequenzen und Enthaltungen identisch. 594 zusätzliche Datensätze wurden rechtzeitig fertig. Diese Zählung umfasst beide Modi und wiederholte Auswertungen derselben Signale. Mehr Meldungen können auch Fremdbewegungen zeigen. Das Experiment beweist keine höhere Messgenauigkeit.

## Was geändert wurde

Alpha 4 berechnet R3 erst, wenn R4 darauf zurückgreift. Eine Teilmenge der Messpunkte liefert eine untere Schranke für die minimale Summe quadratischer Fehler. Der Vergleich benutzt die Größe des gesamten Fensters. Bei unsicherer Lösung wird die vollständige Anpassung gerechnet. Bei der Suche nach einem Wechsel zählt der unveränderte Anfang von Anfang an zum Fehler. Kann eine Verschiebung das Ergebnis nicht mehr ändern, endet die Suche früher. Gleitkommarundung kann in anderen Signalen Grenzentscheidungen verändern. Die Tests sind kein allgemeiner Gleichheitsbeweis.

## Durchführung und Grenzen

Der [C++-Test](runner.cpp) speist identische synthetische UART-Nachrichten in den Adapter mit ausgeschaltetem Labor, R2 und R4. Pro Verlauf zählen sechs Termine von 14 bis 24 s. Der nächste Heartbeat nach zwei Sekunden entscheidet über die Frist. Die simulierte Uhr läuft zwischen den Aufrufen. Innerhalb eines Aufrufs steht sie still. Bis zu acht Rechenschritte sind immer möglich. Auf dem Gerät können das Zeitbudget von 1,5 ms und UART-Empfang die Zahl verringern. Weder WLAN noch die Prozessorlast werden abgebildet. Der Test vergleicht auch die regulären Frequenzen, den Status, die Heartbeats und UART-Verwerfungen.

Die Entwicklung nutzte [Alpha 3](alpha3.csv) und [Alpha 4](alpha4.csv) mit Startwerten 42000–42007. Der anschließende Vergleich [vorher](holdout-alpha3.csv) und [nachher](holdout-alpha4.csv) nutzte 43000–43015, 256 Verläufe und acht Szenarien je Abtastrate. Darunter sind konstante Bewegung, Sprung, schwacher Sprung, Stopp, weiterlaufende zweite Quelle, Stopp mit Rauschen, Phasensprung und kombinierter Wechsel. Die Startwerte sind neu, die Signalmodelle bekannt.

Zum Wiederholen im vollständigen Git-Checkout mit Python, NumPy 2 und C++17 ausführen. Für die Dateien neue Namen verwenden. Ohne `--holdout` läuft der Entwicklungssatz. `--quick` prüft einen Startwert.

~~~sh
python research/campaign/deadlines/run.py --holdout --baseline --detail before.csv
python research/campaign/deadlines/run.py --holdout --compare before.csv
python research/campaign/bench_parity.py
~~~
