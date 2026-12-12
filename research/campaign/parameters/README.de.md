# Wie Fenster, Suchradius und Mindestgüte zusammenwirken

[English](README.md) · [Aggregierte CSV](summary.csv) · [Schätzer der Firmware](../../../esphome/components/checkbaby_mr60bha2/research.h)

Ein kürzeres Fenster half, eine veränderliche synthetische Rate nach einem Richtungswechsel zu schätzen. Gleichzeitig erschwerte es den Umgang mit teilweiser Auslöschung. **Keine Einstellung erkannte zuverlässig, ob sich die gesuchte Quelle noch bewegte.** Der Vergleich ändert weder die Firmware-Standardwerte noch die Alarmregeln.

## Reproduktion

Im Hauptverzeichnis werden Python ab 3.10 und ein C++17-Compiler benötigt. `CXX` wählt das Programm. Unter Linux ist `g++` voreingestellt, unter Windows `clang++` mit LLD in einer Entwicklerkonsole mit MSVC und Windows SDK. Das Programm wird temporär gebaut. Nur `--out` schreibt eine CSV und benötigt dafür einen neuen Dateinamen.

~~~sh
python research/campaign/parameters/run.py --quick
python research/campaign/parameters/run.py --split dev
python research/campaign/parameters/run.py --split eval
python research/campaign/parameters/run.py --out parameters.csv
~~~

Der vollständige Lauf verwendet 16 Startwerte für die Entwicklung (1000–1015) und 32 separate Startwerte für die Auswertung (4000–4031). Die CI verwendet 100–103. Pro Startwert gibt es getrennte Reihen mit 10 und 25 Hz, jeweils gepaart über Szenarien und Einstellungen. Raster, Endwerttoleranz und der Vergleich „kurz/weit“ standen vor der Auswertung fest. Auf diesem Datensatz wurde keine Einstellung ausgewählt. Künftige Optimierungen brauchen neue Prüfdaten. Der Referenzlauf verwendete Python 3.12.6 und Clang 21.1.6 unter Windows. Rundungen können Grenzfälle beeinflussen.

## Aufbau

[replay.cpp](replay.cpp) speist künstliche UART-Distanz- und Phasenpakete mit gültiger Prüfsumme bei festen 70 cm in eine neue Instanz der Firmware-Signalverarbeitung pro Reihe ein. Die Auswertung erfolgt einmal nach 12 s. Bei 25 Hz enthält der Ringpuffer etwa 10,2 s. A verwendet das Hann/Goertzel-Raster und B das parabolisch verfeinerte Maximum. Beide behalten in allen 27 Einstellungen das volle Eingangsfenster. C und D passen Sinusschwingungen mit Offset und Trend an die ursprünglichen Empfangszeiten an. C gewichtet gleichmäßig, D mit Hann-Gewichten. E extrapoliert zwei Hann-Anpassungen bis zum letzten Messpunkt.

- C–E verwenden die letzten 6, 9 oder 12 s der akzeptierten Daten. Die Suchradien ±0,01, ±0,02 und ±0,04 Hz um A entsprechen in jeder Hälfte von E den Radien ±0,0425, ±0,085 und ±0,12 Hz. Der minimale erklärte Energieanteil beträgt 0,25, 0,50 oder 0,95. Standard sind 12 s, ±0,02 Hz und 0,50.
- Die sechs Zielszenarien umfassen einen reinen Ton zwischen den Rasterpunkten, schwankende Empfangszeiten, lineare Rampen, quadratische Raten mit Richtungswechsel bei 6 s, einen Nachbarton im Abstand von 0,065–0,14 Hz und einen zweiten Ton, der das Ziel bei 12 s fast auslöscht. Außer beim reinen Ton kommen Empfangsschwankungen von ±15 % des Abtastintervalls, Rauschen, Drift und ein 2,2-Hz-Anteil hinzu.
- Drei Kontrollszenarien haben am Ende kein gesuchtes Ziel. Sie verwenden schwaches Rauschen allein, ein nach 10,8 s gestopptes Ziel bei weiterlaufender Störung oder einen fremden Oszillator mit exakt dem Eingangssignal des Szenarios mit schwankenden Empfangszeiten.

Die Prüfungen umfassen das gesamte Raster, begrenzten Aufwand, abgewiesene Eingaben, unveränderte A/B-Werte und gleiche Ergebnisse bei identischen Eingangssignalen. Strengere Gütegrenzen dürfen keinen Wert hinzufügen oder verändern.

## Auswertung

Die Tabelle zählt Treffer innerhalb von ±2 Schwingungen/min um die vorgegebene momentane Endrate über **alle 384 Zielfenster**. Ausgelassene Fenster gelten als verfehlt. Diese technische Toleranz begünstigt bei Rampen die Endwertschätzung E. A–D beschreiben primär ein Fenster. MAE und P95 nach Nearest Rank beziehen sich auf absolute Endwertfehler ausgegebener Zielwerte in Schwingungen/min. Bei den 192 Negativkontrollen zählt jede Ausgabe.

| Methode | Ausgaben | Treffer | MAE | P95 | Kontrollen mit Ausgabe |
|---|---:|---:|---:|---:|---:|
| A Standard | 368 | 226 | 2,2573 | 6,3855 | 128 |
| B Standard | 368 | 235 | 2,1527 | 6,1808 | 128 |
| C Standard | 351 | 229 | 1,9844 | 6,0898 | 128 |
| D Standard | 368 | 234 | 2,1510 | 6,1537 | 128 |
| E Standard | 355 | 268 | 1,0785 | 4,5728 | 128 |
| C kurz/weit | 296 | 215 | 1,2596 | 4,3536 | 128 |
| D kurz/weit | 299 | 214 | 1,3475 | 4,4652 | 128 |
| E kurz/weit | 335 | 289 | 0,9322 | 4,3795 | 114 |

„Kurz/weit“ bedeutet 6 s, ±0,04 Hz und Mindestgüte 0,50. E gewann gegenüber dem Standard 70 Treffer und verlor 49. Bei Richtungswechseln stieg die Zahl von 1 auf 58 unter 64 Fällen, bei teilweiser Auslöschung fiel sie von 64 auf 38. Der geringere MAE von C ging mit 55 Ausgaben und 14 Treffern weniger einher. Auf den 284 von beiden C-Einstellungen ausgewerteten Zielfenstern änderte sich der MAE nur um −0,223.

**Wechselwirkung bei E** mit Mindestgüte 0,50, angegeben als Treffer / Ausgaben unter 384 Zielfenstern.

| Fenster | ±0,01 Hz | ±0,02 Hz | ±0,04 Hz |
|---|---:|---:|---:|
| 6 s | 205 / 226 | 277 / 315 | 289 / 335 |
| 9 s | 238 / 279 | 291 / 348 | 299 / 365 |
| 12 s | 206 / 278 | 268 / 355 | 269 / 361 |

Bei Mindestgüte 0,25 blieben diese Zahlen gleich. Bei 12 s und ±0,02 Hz verringerte eine Erhöhung auf 0,95 die Ergebnisse von E auf 193 Treffer und 256 Ausgaben. Bei C sank der MAE von 1,984 auf 0,656, zugleich gingen 101 Treffer verloren. Im Standard lieferten alle fünf Methoden in 64/64 Stoppfällen und 64/64 Fällen mit fremder Quelle einen Wert, bei reinem Rauschen in 0/64 Fällen. Dies sind Beobachtungen am Fensterende. Der Versuch enthält keine Alarmverarbeitung, Zeitmessungen auf Hardware, Daten von Menschen oder Nachweise der Quellenzuordnung.

Die CSV enthält unter `scene=all` alle Einstellungen und für beide Vergleiche zusätzlich die einzelnen Szenarien. `paired` zählt Zielfenster mit Schätzwerten aus aktueller und Standardeinstellung derselben Methode. `delta_mae` ist der MAE der aktuellen Einstellung abzüglich des Standard-MAE für diese Paare. `gained` und `lost` vergleichen Treffer einschließlich der ausgelassenen Fälle. Leere Fehlerfelder haben keine Beobachtungen. Die wiederverwendeten Signale machen die Rasterzellen statistisch abhängig.
