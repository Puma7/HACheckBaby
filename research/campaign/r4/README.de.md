# R4 · Wann kehren falsche Frequenzmeldungen zurück?

[English](README.md) · [Prüfplan](PLAN.de.md) · [Verläufe](streams.csv) · [Vorstudie R3](../r3/README.de.md)

**Der neue Schätzer trennt auf einer linearen Basislinie Phasenversatz und Frequenzwechsel besser als R3. Er scheitert an schwachen Sprüngen und meldet nach einem Stopp unter Rauschen erneut Werte.** Keine Variante wird für den Livebetrieb übernommen. Alle Daten sind synthetisch. Es gab keine Messung an einem Menschen oder Gerät. Die produktive Firmware und die Alarmregeln bleiben unverändert.

## 1. Gleiche Endphase, verschiedene Frequenzen

Der [Generator](streams.py) verändert nach 12 s eine Schwingung mit 36–60 Zyklen/min, zufälliger Phase, kleiner Harmonischer, linearer Drift, Zeitstempelschwankungen und korreliertem Rauschen. Der Sprung beträgt ±5–12/min. Bei den reinen Versätzen bleibt die Frequenz nach dem Übergang unverändert. Der abrupte Versatz und die 0,25-s-Rampe enden am Hauptzeitpunkt bei derselben Phase wie der echte Frequenzsprung. Im Mischfall kommt zum Sprung ein halb so großer, entgegengesetzter Versatz hinzu.

| Treffer 1,2 s nach dem Eingriff, je 64 | E | Adaptiv R2 | Sprungmodell R3 | R4 |
| --- | ---: | ---: | ---: | ---: |
| Konstante Frequenz | 64 | 64 | 62 | 63 |
| Frequenzsprung | 0 | 24 | 48 | 59 |
| Abrupter Phasenversatz | 49 | 22 | 22 | 57 |
| Gleitender Phasenversatz | 55 | 15 | 15 | 64 |
| Sprung mit Versatz | 0 | 0 | 16 | 45 |

Beim Frequenzsprung gewann R4 gegenüber R3 14 Treffer und verlor drei. Das ergibt +17,19 Prozentpunkte mit einem paarweisen 95-%-Bootstrap-Intervall von +3,13 bis +32,81. Die 4.000 Ziehungen halten beide Abtastraten eines Index zusammen. Das Intervall beschreibt diesen Generator. Es ist weder simultan für alle Vergleiche korrigiert noch ein Beleg für Gerätegenauigkeit. Bei 0,4 s waren erst 12/64 Sprünge richtig. Die drei reinen Veränderungen überschreiten bei 1,2 s die geforderten 80 %. **Das Gesamtziel scheitert** am Verlust von mehr als fünf Prozentpunkten beim schwachen Sprung.

Das [Modell](model.py) darf nur vorhandene R3-Werte ändern oder zurückhalten. Es schätzt vor den letzten zwei Sekunden eine Gerade, Grundschwingung und zweite Harmonische. Es vergleicht im Schlussabschnitt Frequenzknick, abrupten und gleitenden Phasenversatz. Bei schlechter Anpassung prüft es zusätzlich Kombinationen. Die Suche verwendet ausschließlich beobachtete Daten einschließlich der Vorgabe A aus dem gesamten freigegebenen Abschnitt. Sie wählt nach Anpassungsfehler. Das ist keine unabhängige Bestätigung der ermittelten Ursache.

### Neue Zeitpunkte und gekrümmte Basislinien

[Zusatzversuch](transfer.py) · [Einzelentscheidungen](transfer.csv) · [Korrektur](drift.py) · [Gegenprobe](drift.csv)

Auf den Indizes 23000–23031 liegt der Eingriff zufällig 0,65–1,55 s vor Ende. Eine Versatzkontrolle teilt die Endphase mit dem Sprung, die andere seine Endfrequenz bei veränderter Ausgangsfrequenz. Die Zahlen sind Treffer je 64 Fenster. Dies sind getrennte Endpunkte.

| Hintergrund | Sprung | Versatz mit gleicher Endphase | Versatz mit gleicher Endfrequenz | Konstant |
| --- | ---: | ---: | ---: | ---: |
| Linear | 57 | 55 | 55 | 63 |
| Zusätzlich 0,045 rad bei 0,18 Hz | 13 | 14 | 20 | 60 |

Für die Indizes 25000–25031 schätzt eine weitere Variante aus dem frühen Abschnitt eine langsame Störung zwischen 0,08 und 0,28 Hz und zieht sie bei ausreichender Fehlerreduktion ab. Bei einer Störung mit unbekannter konstanter Frequenz stiegen die Sprungtreffer von 15 auf 47/64. Bei zeitlich veränderlicher Störfrequenz stiegen sie von 17 auf 18/64, bei konstantem Ziel sanken die Treffer von 59 auf 55/64. **Korrektur verworfen.** Die 80-%-Grenze für Sprünge und die Grenze von fünf Prozentpunkten Verlust werden verfehlt.

## 2. Schwache Bewegung, Stopp und Wiederanlauf

| Amplitude nach dem Wechsel | R3 → R4 bei gleicher Frequenz | R3 → R4 mit Frequenzsprung |
| --- | ---: | ---: |
| 0,04 rad | 5 → 5 | 0 → 0 |
| 0,07 rad | 49 → 49 | 4 → 2 |
| 0,10 rad | 55 → 55 | 11 → 1 |

Je 64 Zielfälle bei 1,2 s. R4 prüft bei schwachem Signal die Übereinstimmung der letzten 0,8 s mit der früheren Schwingung nach Entfernen eines Extremwerts. Bei 0,10 rad mit Sprung blieben bei 10 Hz 0/6 und bei 25 Hz 1/5 R3-Treffer. Gefordert waren jeweils 90 %. Ohne Ausgangstreffer ist die Erhaltung nicht prüfbar.

| Zeit seit Stopp in Sekunden | 0,4 | 0,8 | 1,2 | 1,6 | 2,0 | 2,4 | 2,8 | 3,2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| R4-Ausgaben nach Stopp mit erhöhtem Rauschen, je 64 | 63 | 2 | 1 | 0 | 0 | 42 | 15 | 5 |

**Ein stiller Zeitpunkt reicht nicht.** Ab 1,2 s einschließlich meldete R4 in 26/32 Verläufen bei 10 Hz und 21/32 bei 25 Hz mindestens einmal eine Frequenz. R3 meldete in allen 64. Die [Nachprüfung](audit.py) zeigt bei 2,4 s für 41 der 42 Ausgaben einen Rückgriff auf R3 nach gescheiterter früher Anpassung. Mit zunehmendem Abstand zum Stopp enthält der frühe Abschnitt schon Teile der Ruhephase. Beim sauberen Stopp und beim Stopp mit Impuls gab R4 ab 1,2 s jeweils in 0/64 Verläufen Werte aus. Nach Wiederanlauf ab 2 s traf R4 bei 2,4, 2,8 und 3,2 s nur 51, 30 und 11 von 64. Am letzten Zeitpunkt gab der native Prozessor noch 23 Abschnitte frei.

**Lokale Gegenprobe verworfen.** Der [Zusatzfilter](local.py) prüft unabhängig von der frühen Anpassung die letzten 1,1 s bei der R3-Frequenz. Auf [neuen Indizes 24000–24031](local.csv) meldete er nach erhöhtem Rauschen ab 1,2 s bei 10 und 25 Hz in 9/32 und 0/32 Verläufen Werte. Bei langsam korreliertem Rauschen waren es 14/32 und 16/32. Erlaubt waren höchstens 5 % je Gruppe. Bei 0,10 rad mit Sprung hielt er alle sieben R3-Treffer, lieferte aber auch 54 falsche Werte bei 64 Versuchen.

## 3. Welcher Quelle gehört die Bewegung?

Bei weiterhin aktiver zweiter Quelle meldete R4 nach dem Zielstopp ab 1,2 s in 64/64 Verläufen bei gleicher Frequenz, 53/64 bei +3/min und 41/64 bei +12/min. Das sind 158/192 Verläufe. Bei zwei aktiven Quellen mit 3/min Abstand passten am Hauptzeitpunkt 13 der 40 numerischen Treffer zu beiden. Eine bytegleiche Ersatzquelle erzeugte bei allen 64 Verläufen dieselben Schätzungen wie das konstante Ziel. **Eine eindeutige Zuordnung ist damit widerlegt.** Eine Frequenzausgabe ist keine Bestätigung der Zielbewegung.

## 4. Reflexionen und Verdopplungen

[Programm](iq.py) · [Paarweise Zähler](iq.csv)

Die bedingte Zentrierung prüft Streuung, Kreisradien und Übereinstimmung der Mittelpunkte beider Hälften. Die Indizes 22000–22023 liefern mit zwei Abtastraten und zwei Rauschstärken 96 Fälle je Geometrie und Bogen. Bei weitem Bogen und 105° überführte sie alle 93 R2-Verdopplungen in Treffer. Bei 115° und 125° gab es jeweils 96 Treffer nach Korrektur, aber **keine Verdopplungen vor der Korrektur**. Das Kriterium bleibt dort offen. Keine direkten Treffer gingen verloren, bei Stillstand kamen keine Ausgaben hinzu. Bei kurzem, stärker verrauschtem direktem Signal kostete pauschale Zentrierung 43 von 45 vorhandenen Treffern. Bei einem von 105° nach 125° wandernden Reflektor und weitem Bogen lieferte pauschale Zentrierung 96/96 Treffer. Die bedingte Variante behielt die Rohphase und der Prozessor verwarf alle 96. Die Verfügbarkeit komplexer I/Q-Daten am realen Modul bleibt offen.

## 5. C++-Vergleich für die ESP32-C6-Diagnose

Der [C++-Port](../../../esphome/tests/c6_adaptive.h) enthält die gesamte adaptive R2-Auswahl ab dem freigegebenen Abschnitt mit A und E als Eingaben. Von 11.264 Entscheidungen wurden 915 vorher verworfen. Bei 10.349 Vergleichen lieferten beide Implementierungen 8.543 gemeinsame Werte innerhalb von 0,001/min und ließen 1.806 gemeinsam aus. Kein Unterschied bei der Ausgabeentscheidung. Der Arbeitsbereich enthält zwei Felder mit je 256 Werten doppelter Genauigkeit. Die [separate Bauprobe](../../../esphome/tests/c6-crossings.yaml) ist erweitert. Nur der Rechnervergleich und die portable Vorprüfung wurden lokal durchgeführt. ESPHome war nicht installiert. Kein C6-Build für diese Fassung, keine Laufzeit-, Speicher- oder Sensormessung. Die Übereinstimmung umfasst auch falsche Werte. R4 selbst bleibt Python-Code.

## Belege und Wiederholung

Der [Hauptlauf](run.py) nutzt die Indizes 21000–21031 mit 10 und 25 Hz und 22 Szenen. Jeder der 1.408 Verläufe hat seinen eigenen fortlaufenden C++-Prozessor. Acht Auswertungen von 12,4 bis 15,2 s verwenden jeweils nur die bis dahin vorhandenen Daten. Der Diagnosevergleich wird sofort berechnet. Es gibt keine simulierte Übertragungszeit zu Home Assistant. Die Auswertungen sind abhängig. Alle Zielfälle einschließlich Auslassungen zählen. Die Toleranz beträgt ±2 Zyklen/min plus 0,00001. Zusatzversuche haben eigene Nenner und vor dem jeweiligen Hauptlauf festgelegte Kriterien.

In der Verlaufstabelle stehen die acht Zeichen jeder Spalte in Zeitreihenfolge. H bedeutet Zieltreffer, A Treffer für beide Quellen, F nur Fremdquelle und W sonstiger Fehlwert. Bei fehlendem Ziel bedeutet R eine passende Ersatzfrequenz und C eine andere Ausgabe. Ein Bindestrich bedeutet keine Ausgabe. In der Spalte native steht Y für Freigabe. Unter parity bedeutet Y gemeinsame Ausgabe, N gemeinsame Auslassung und ein Bindestrich keine Freigabe. M und D wären abweichende Entscheidungen oder Werte außerhalb der Toleranz.

[Signaltests](../../test_r4.py) · [Unabhängige Belegprüfung](../../test_r4_evidence.py) · [Compilerumgebung](../README.de.md)

~~~sh
python -m unittest discover -s research
python -m unittest discover -s hardware
python research/campaign/r4/audit.py
python research/campaign/reproduce.py --exact --out replay-r4
python esphome/check_build.py --check-only
~~~

Für den Gesamtlauf mit inzwischen 25 Tabellen einschließlich [R5](../r5/README.de.md) einen neuen Ausgabepfad wählen. Der nächste Abgleich braucht einen [synchronisierten Prüfstand](../../../hardware/source-metrics.de.md) mit einzeln stoppbaren Quellen. Nach dem Stopp auch spätere Rückkehr, fehlende Diagnosen und alte Werte getrennt aufzeichnen. Die simulierten Abstände sind keine Alarmzeiten.
