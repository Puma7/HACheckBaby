# R2 · Welche Frequenzschätzung hilft bei wandernder Nulllinie?

[English](README.md) · [Versuchsplan](PLAN.de.md) · [Festgelegter Kandidat](https://github.com/Puma7/HACheckBaby/commit/f4c03664aa10c468169b102b127534ff9d0f08c7) · [Ergebnisse](summary.csv) · [Prüfstand mit zwei Quellen](../../../hardware/source-metrics.de.md)

[R3 wiederholt den Vergleich mit und ohne die zwei stärksten Szenen](../r3/README.de.md).

**Bei 3.840 synthetischen Zielfenstern erzielte die adaptive Methode 415 Treffer mehr als E.** Sie folgte vor allem Frequenzänderungen besser. Bei einem Sprung nur 0,4 s vor Messende versagten weiterhin alle Verfahren. Bei schwacher Bewegung war E allein besser. Auf dem Controller und in Home Assistant wurde kein Verfahren aktiviert.

## Getrennte Prüfdaten

Als Treffer gilt eine Abweichung von höchstens ±2 Zyklen/min von der eingespeisten Momentanfrequenz am letzten Abtastpunkt, zuzüglich 0,00001 für Rundung. Falsch ist ein ausgegebener Wert außerhalb dieser Toleranz. Jedes ausgelassene Zielfenster zählt als verfehlt, auch die 320 Fenster mit Datenlücken. Der mittlere absolute Fehler (MAE) und das 95. Perzentil (P95) in Zyklen/min beziehen sich nur auf Ausgaben. Jede Zeile umfasst dieselben 3.840 Zielfenster.

| Verfahren | Treffer | Falsch | Ausgelassen | MAE | P95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Firmware E | 1.708 | 908 | 1.224 | 1,959 | 8,001 |
| E mit Prüfung der aktuellen Schwankungsbreite | 1.658 | 908 | 1.274 | 1,991 | 8,003 |
| R1-Gerade und Nulldurchgänge | 1.996 | 840 | 1.004 | 2,063 | 7,934 |
| Gemeinsame Anpassung und Nulldurchgänge | 2.027 | 844 | 969 | 2,045 | 8,007 |
| Nur lokale Übereinstimmung | 1.752 | 705 | 1.383 | 1,964 | 7,652 |
| Adaptive Auswahl | 2.123 | 780 | 937 | 1,815 | 7,586 |

Im paarweisen Vergleich mit E gewann die adaptive Auswahl 570 Treffer und verlor 155. Der Unterschied betrug +10,81 Prozentpunkte (95-%-Bootstrap-Intervall +7,94 bis +13,67). Gegenüber den Nulldurchgängen nach linearem Abzug gewann sie 284 und verlor 157. Das Intervall gegenüber E beruht auf 4.000 Stichproben mit Zurücklegen aus 32 vollständigen Blöcken gleicher Zufallsindizes. Es beschreibt nur die Streuung dieser Simulationen. Abtastraten, verwandte Szenen und Änderungen derselben Wellenform sind voneinander abhängig.

| Szene | Treffer E / adaptiv von 320 | Wo lagen die Grenzen? |
| --- | ---: | --- |
| Sprung 3 s vor Ende | 35 / 302 | E ließ 210 Werte aus. |
| Richtungswechsel im Frequenzverlauf | 105 / 250 | Auch die adaptive Auswahl lieferte 70 falsche Frequenzen. |
| Linearer Frequenzanstieg oder -abfall | 240 / 240 | Adaptiv waren 76 Werte falsch und 4 fehlten. Bei E waren 0 falsch und 80 fehlten. |
| Schwache Fortsetzung | 320 / 255 | Die adaptive Methode ließ 45 Werte aus und lag 20-mal falsch. |
| Sich kreuzende Frequenzen | 10 / 18 | 210 adaptive Werte waren falsch. Übereinstimmung identifiziert die Quelle nicht. |
| Sprung 0,4 s vor Ende | 0 / 0 | Beide gaben 320 falsche Werte aus. |
| Datenlücke oder fester Reflektor | Jeweils 0 / 0 | Der native Prozessor gab in beiden Szenen kein Fenster frei. Eine Reflexionskorrektur ist damit nicht belegt. |

Unter den **1.280 Kontrollen** meldete die adaptive Auswahl bei 320 sauberen Stopps, 320 Stopps mit anschließendem Impuls und 320 Rauschfenstern keine Frequenz. E meldete bei beiden Stoppvarianten durchgehend Werte. Die Nulldurchgänge mit gemeinsamer Anpassung allein lieferten nach dem Impuls 52 Ausgaben. Alle Verfahren reagierten auf alle 320 identischen Fremdsignale. Eine Auslassung belegt keine Ruhe. Pro Versuch wird ein neuer Prozessor nur einmal ausgewertet. Daraus folgen keine Wiederanlaufzeiten oder Alarmverzögerungen.

## Messverfahren

Das [Programm](run.py) übergibt dem [UART-Replay](../endpoint/replay.cpp) zwölf Sekunden Gesamtphase bei simulierten 70 cm Abstand. Der tatsächliche C++-Prozessor entschied über die Freigabe und den verwendbaren Abschnitt am Fensterende. Er gab 2.961 von 3.840 Zielfenstern frei. Die Offline-Verfahren können diesen Abschnitt auch nutzen, wenn E keinen Wert liefert. Verglichen werden vollständige Entscheidungsregeln einschließlich ihrer unterschiedlichen Ablehnungen.

- Der [R1-Generator](../endpoint/run.py) liefert die Ausgangssignale. Bei schwacher Fortsetzung sinkt die Amplitude nach 10,8 s von 0,32 auf 0,07 rad bei gleichem Rauschen. Eine Stoppvariante erhält bei 11,5 s einen Impuls von 0,35 rad. Für den Reflektor addieren wir einen festen Zeiger der Länge 2 bei 120° zum Rücksignal der Länge 1 mit 0,8 rad Phasenamplitude bei 36/min. Das ist eine einzelne konstruierte Geometrie.
- Alle 16 Szenen laufen bei 10 und 25 Hz ohne zusätzlichen Versatz sowie mit vier Kombinationen aus Versatz und Drift gemäß [Plan](PLAN.de.md). Die Entwicklung umfasst 1.280, die Prüfung 5.120 Fenster. Die Gruppen nach Szene, Abtastrate und Versatz überschneiden sich. Bei 10 und 25 Hz erzielte die adaptive Auswahl 1.065 und 1.058 Treffer von je 1.920. Über die fünf Basislinien lagen die Werte zwischen 422 und 433 von 768.
- Über die letzten 5 s werden Konstante und Steigung gemeinsam mit Sinus und Kosinus bei der Frequenz von A angepasst. Nur Konstante und Steigung werden abgezogen. Dann folgen die [lokalen Schätzer für Nulldurchgänge und Phase](../local_cycles/README.de.md) mit ihren bisherigen Glättungs- und Amplitudenprüfungen. Für die R1-Gerade entfallen Sinus und Kosinus.
- Die Differenz zwischen 90. und 10. Perzentil des korrigierten Signals in der letzten Sekunde muss mindestens 0,10 rad erreichen. Dies gilt für die adaptive Auswahl und recent_E. Weichen die lokalen Ergebnisse um höchstens 3/min voneinander ab, zählen Nulldurchgänge doppelt und Phase einfach. Der akzeptierte Abschnitt muss mindestens 2,5 Zyklen umfassen und die Frequenz um mindestens den Kehrwert der Fensterlänge unter 1,5 Hz liegen. Andernfalls gilt E, sofern verfügbar. Die Vergleichszeilen line und joint zeigen die Nulldurchgänge allein.

## Gegenprobe bei schwachen Schwingungen

[Separat festgelegter Code](https://github.com/Puma7/HACheckBaby/commit/9b2392a1464f8752cd1635b159f6037285a70590) · [Paarweise Zähler](weak.csv)

Nach den Verlusten bei schwacher Bewegung prüften wir eine Regel zur Phasenkontinuität. Dieser ergänzende Versuch nutzt neue Indizes 11000–11031, zwei Abtastraten, drei Basislinien (none, neg_up und pos_down) und zehn Veränderungen nach 10,8 s. Das ergibt 1.920 Fenster. In den vier Sekunden vor der letzten Sekunde werden eine Gerade und eine Sinusschwingung bei der Frequenz von E angepasst. Die angepasste Amplitude muss mindestens 0,15 rad betragen. Liegen das 10. und 90. Perzentil der korrigierten letzten Sekunde höchstens 0,20 rad auseinander, vergleichen wir die Mediane der Messwerte im obersten und untersten Drittel der vorhergesagten Schwingung. Ab 0,055 rad Differenz verwenden wir E. Sonst bleibt es bei R2. Die Freigabe durch den nativen Prozessor bleibt erforderlich.

| Letzte 1,2 s | Adaptiv | Kontinuität | Bedeutung je 192 Fenster |
| --- | ---: | ---: | --- |
| 0,04 rad | 6 | 131 | Treffer bei gleicher Frequenz |
| 0,07 rad | 160 | 192 | Treffer bei gleicher Frequenz |
| 0,10 rad | 168 | 192 | Treffer bei gleicher Frequenz |
| 0,07 rad und +8/min | 21 | 0 | Treffer nach Sprung mit stetiger Phase |
| Stopp, Stopp mit Impuls oder Stillstand an der letzten Position | 0 | 0 | Ausgaben je Szene |
| Rauschen mit 2,5-facher Standardabweichung | 49 | 58 | Ausgaben nach Ende der Zielbewegung |
| Zweite Quelle bei 0,73 Hz | 177 | 186 | Ausgaben nach Quellenwechsel |
| Identische schwache Ersatzquelle | 166 | 192 | Ausgaben bei der Kopie des Falls mit 0,07 rad |

**Wir verwerfen die Zusatzregel für den Livebetrieb.** E allein erreichte bei unveränderter Frequenz jeweils 192 Treffer und meldete auch bei allen 192 sauberen Stopps eine Frequenz. Die Fortschreibung der bisherigen Phase kann eine alte Frequenz begünstigen, alle Sprungtreffer kosten und mehr Fremdbewegungen melden. Als Nächstes sollen Amplitude und Frequenz unabhängig verändert und die Übergänge mit beiden Referenzantrieben aufgezeichnet werden. Die [Prüfstandsauswertung](../../../hardware/source-metrics.de.md) vergleicht wiederholte Entscheidungen. Das Einkanal-Replay kann weder die Quelle zuordnen noch Übersprechen auf einem separaten zweiten Kanal prüfen.

## Wiederholen

Im Projektverzeichnis mit Python ab 3.10, NumPy 2 und einem C++17-Compiler ausführen. Die [R1-Anleitung](../README.de.md) beschreibt die Einrichtung. Jeder Ausgabepfad muss neu sein.

~~~sh
python -m unittest discover -s research
python -m unittest discover -s hardware
python research/campaign/adaptive/run.py --dev-only
python research/campaign/adaptive/run.py --out adaptive.csv
python research/campaign/adaptive/weak.py --out weak.csv
python research/campaign/reproduce.py --out replay
~~~

Beide Programme unterstützen `--quick`. Die gemeinsame Wiederholung prüft neun unveränderte R1-Tabellen und beide R2-Tabellen gegen die [Referenz](../reference.json). Mit `--exact` werden auf der Referenzplattform auch die normalisierten CSV-Prüfsummen verglichen. GitHub archiviert die Tabellen und das Vergleichsmanifest je Lauf. Es gab keine Messung an einem realen Gerät oder einem Kind.
