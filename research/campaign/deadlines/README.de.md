# Schafft R4 die nächste Veröffentlichung?

[English](README.md) · [Prüfstand](../../../esphome/BENCH.de.md) · [Datensätze](../../../docs/development/radar-lab.de.md)

**Alpha 5 hielt in der Simulation alle Fristen bei 10 ms Schleifenabstand ein.** Die Frist endet beim nächsten Heartbeat nach zwei Sekunden. Der Adapter konnte pro Aufruf acht Rechenschritte ausführen. Die tatsächliche Laufzeit auf dem C6 ist offen. Am isolierten mechanischen Prüfstand mit R2 beginnen und R4 danach mit derselben Bewegung vergleichen.

## Fristen bei 25 Hz und 10 ms Schleifenabstand

| Satz | R4 Alpha 4 | R4 Alpha 5 | Längste Auswertung Alpha 5 | R4-Werte Alpha 5 |
|---|---:|---:|---:|---:|
| [Entwicklung](alpha5.csv) | 2/275 | 0/275 | 1.620 ms | 257 |
| [Bekannter Prüfsatz](holdout-alpha5.csv) | 3/546 | 0/546 | 1.610 ms | 511 |
| [Wiederholung](replication-alpha5.csv) mit [Vergleich](replication-alpha4.csv) | 20/2.469 | 0/2.469 | 1.780 ms | 2.344 |

Die Wiederholung umfasst 32 weitere Startwerte (44000–44031), 18 bekannte Szenarien und zwei Abtastraten. Von 3.456 Terminen bei 25 Hz blieben 987 ohne zugelassenen Eingang. R4 hielt bei 125 fertigen Auswertungen die Rate zurück. Nur 102 waren binnen 500 ms fertig. R2 brauchte höchstens 160 ms. Bei 10 Hz blieben beide Verfahren ohne Fristverletzung. Über beide Modi, Abtastraten und alle drei Schleifenabstände blieben 29.662 zuvor fertige Datensätze in Frequenzen und Enthaltungen identisch. Neun davon wurden langsamer. Diese Wiederholungen sind keine unabhängigen Versuche.

**Gegenprobe.** Die nominelle Reserve von 220 ms ist knapp. Mit maximal [sieben](replication-steps7.csv) bzw. [sechs](replication-steps6.csv) Rechenschritten pro Durchlauf verpasste R4 1 bzw. 5 von 2.469 Fristen. Nur eine temporäre Kopie des Adapters erhält diese Begrenzung. Das Zeitbudget von 1,5 ms und UART-Empfang können auf dem C6 die verfügbare Arbeit begrenzen.

## Was bedeutet ein rechtzeitiger Wert?

Die Auswertung vergleicht nachträglich die simulierte Zielrate mit der Schätzung am Fensterende und bei Veröffentlichung durch den Controller. Die Referenz gelangt nie in die Firmware. Bei ±2/min bedeuten H ein Treffer ohne passenden Rivalen, A eine mehrdeutige Übereinstimmung, W ein falscher Wert bei aktivem Ziel und F ein Treffer nur auf die Fremdquelle bei aktivem Ziel. Bei gestopptem Ziel bezeichnet R die Rate eines Rivalen und C einen sonstigen Wert. Ein Strich steht für Enthaltung. Selbst H beweist keine Quellenzuordnung.

| 2.469 gestartete Fenster | H | A | W oder F | R oder C / ohne Ziel | Enthaltung |
|---|---:|---:|---:|---:|---:|
| R2 bei Ausgabe | 1.267 | 287 | 345 | 468/545 | 102 |
| R4 am Fensterende | 1.360 | 283 | 246 | 455/545 | 125 |
| R4 bei Ausgabe | 1.293 | 270 | 262 | 519/609 | 125 |

Das Ziel kann sich bis zur Ausgabe ändern. Im ersten Fenster nach einem Sprung (16 s, normaler, schwacher oder kombinierter Wechsel) traf R4 bei Ausgabe 46/96, R2 nur 5/96. Im selben Takt bei Stopp, Ersatzquelle oder pausiertem Ziel lieferten R4 noch 170/219 und R2 noch 181/219 Werte. Die Auswahl der Szenen ist künstlich. Diese Zahlen sind keine Fehlerraten für den Alltag.

Die [drei früheren Ausfälle](holdout-recoveries.csv) waren nach 1.570, 1.610 und 1.600 ms fertig. Keiner traf das neue Ziel. Nach einem Stopp blieb eine Rate stehen und zweimal blieb die alte Rate nach schwachem Sprung sichtbar. Von den [20 zusätzlichen Werten](recoveries.csv) der Wiederholung waren bei Ausgabe fünf H, drei A, drei W und neun R oder C.

## Was Alpha 5 ändert

R4 prüft zuerst Frequenzen nahe dem Ausgangswert. Bei Gleichstand gewinnt die niedrigere Frequenz. Die Suche nutzt gleiche Fehleranteile bei Phasenversatz und Rampe mehrfach und überspringt ausgeschlossene Zeitpunkte und doppelte Hypothesen. Im [Direktvergleich](kernel.cpp) von 12.000 synthetischen Fenstern mit Zeitjitter sank die Zahl der Rechenschritte von 7.565.627 auf 5.572.348 (−26,3 %). R2 und R4 lieferten auf diesem Host identische Entscheidungen zur Vorversion. Die Schrittzahl misst keine Prozessorzeit. Die Prüfung deckt weder alle Rundungsfälle noch reale Signale ab.

## Wiederholen mit vollständiger Git-Historie

Python, NumPy 2 und C++17 verwenden. Für den älteren Prüfsatz `--replication` durch `--holdout` ersetzen und neue Dateinamen wählen. Die letzten beiden Befehle mit `--steps` testen die Belastungsgrenze.

~~~sh
python research/campaign/deadlines/run.py --replication --alpha4 --detail a4.csv
python research/campaign/deadlines/run.py --replication --compare a4.csv --detail a5.csv
python research/campaign/deadlines/audit.py a4.csv a5.csv --out extra.csv
python research/campaign/deadlines/kernel.py
python research/campaign/deadlines/run.py --replication --steps 7
python research/campaign/deadlines/run.py --replication --steps 6
~~~

## Historischer Vergleich von Alpha 3 und Alpha 4

### Auswertung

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

### Was geändert wurde

Alpha 4 berechnet R3 erst, wenn R4 darauf zurückgreift. Eine Teilmenge der Messpunkte liefert eine untere Schranke für die minimale Summe quadratischer Fehler. Der Vergleich benutzt die Größe des gesamten Fensters. Bei unsicherer Lösung wird die vollständige Anpassung gerechnet. Bei der Suche nach einem Wechsel zählt der unveränderte Anfang von Anfang an zum Fehler. Kann eine Verschiebung das Ergebnis nicht mehr ändern, endet die Suche früher. Gleitkommarundung kann in anderen Signalen Grenzentscheidungen verändern. Die Tests sind kein allgemeiner Gleichheitsbeweis.

### Durchführung und Grenzen

Der [C++-Test](runner.cpp) speist identische synthetische UART-Nachrichten in den Adapter mit ausgeschaltetem Labor, R2 und R4. Pro Verlauf zählen sechs Termine von 14 bis 24 s. Der nächste Heartbeat nach zwei Sekunden entscheidet über die Frist. Die simulierte Uhr läuft zwischen den Aufrufen. Innerhalb eines Aufrufs steht sie still. Bis zu acht Rechenschritte sind immer möglich. Auf dem Gerät können das Zeitbudget von 1,5 ms und UART-Empfang die Zahl verringern. Weder WLAN noch die Prozessorlast werden abgebildet. Der Test vergleicht auch die regulären Frequenzen, den Status, die Heartbeats und UART-Verwerfungen.

Die Entwicklung nutzte [Alpha 3](alpha3.csv) und [Alpha 4](alpha4.csv) mit Startwerten 42000–42007. Der anschließende Vergleich [vorher](holdout-alpha3.csv) und [nachher](holdout-alpha4.csv) nutzte 43000–43015, 256 Verläufe und acht Szenarien je Abtastrate. Darunter sind konstante Bewegung, Sprung, schwacher Sprung, Stopp, weiterlaufende zweite Quelle, Stopp mit Rauschen, Phasensprung und kombinierter Wechsel. Die Startwerte sind neu, die Signalmodelle bekannt.

Zum Wiederholen im vollständigen Git-Checkout mit Python, NumPy 2 und C++17 ausführen. Für die Dateien neue Namen verwenden. Ohne `--holdout` läuft der Entwicklungssatz. `--quick` prüft einen Startwert.

~~~sh
python research/campaign/deadlines/run.py --holdout --baseline --detail before.csv
python research/campaign/deadlines/run.py --holdout --compare before.csv
python research/campaign/bench_parity.py
~~~
