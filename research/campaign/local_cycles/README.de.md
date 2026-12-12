# Wie schnell folgt eine lokale Zyklusschätzung einer Änderung?

[English](README.md) · [Gepaarte Ergebnisse](summary.csv) · [Signalgenerator](../endpoint/run.py)

**Bei simulierten Schwingungen zählt die Zeit seit einem Sprung.** Drei Sekunden nach einer Änderung um ±8 Schwingungen/min trafen interpolierte Nulldurchgänge die Endwerttoleranz in 64/64 Fällen. Nur 0,4 Sekunden nach demselben Sprung verfehlten sie alle 64 Fälle und gaben trotzdem Werte aus. Die Offline-Versuche ändern weder Firmware noch Alarme oder Home Assistant.

## Reproduktion

Im Hauptverzeichnis mit Python ab 3.10, NumPy 2 und einem C++17-Compiler. Der [Endwertvergleich](../endpoint/replay.cpp) verwendet `CXX` oder standardmäßig g++ unter Linux und Clang mit LLD in einer Windows-Entwicklerkonsole. Der Referenzlauf verwendete Python 3.12.6, NumPy 2.2.0 und Clang 21.1.6.

~~~sh
python research/campaign/local_cycles/run.py --quick
python research/campaign/local_cycles/run.py --dev-only
python research/campaign/local_cycles/run.py --out local.csv
~~~

Der vollständige Lauf verwendet die Startwerte 5000–5007 für die Entwicklung und getrennte Startwerte 6000–6031 für die Auswertung bei jeweils 10 und 25 Hz. Die CI nutzt 7000–7001. Nur der optionale Export benötigt einen neuen Dateinamen. Verfahren, Datenteilung, Vergleich mit E und Toleranz ±2 Schwingungen/min standen vor der Auswertung fest.

## Messung

Jede Reihe endet bei 12 s. Zu den zwölf Endwertszenarien kommt ein konstantes Signal mit einer Lücke von 10 bis 10,4 s. Der native Parser und die Signalverarbeitung prüfen die Eingaben für A–E und die drei Offline-Methoden. Letztere nutzen die Periode von A und dieselben akzeptierten Gesamtphasenwerte. Sie interpolieren die letzten 5 s auf ein gleichmäßiges Raster, glätten mit einem bei etwa ±120 ms begrenzten Gaußkern von 55 ms und verwerfen unvollständige Ränder. Liegt die geglättete Spannweite in der letzten Sekunde unter 0,10 rad, entfällt die Ausgabe.

- **zeros** bestimmt einen Zyklus aus den letzten drei linear interpolierten Nulldurchgängen. Das setzt ein zentriertes Signal voraus.
- **peaks** verwendet drei abwechselnde quadratisch interpolierte Extremstellen. Beide Ereignisverfahren prüfen Alter und Halbperioden anhand von A.
- **phase** skaliert die Ableitung mit der Kreisfrequenz von A, korrigiert Winkelsprünge dieses Wertepaares und schätzt die Steigung über die letzten 1,65 s. Bei schwacher Amplitude oder großen Restfehlern entfällt die Ausgabe.

## Getrennte Auswertung

Treffer beziehen alle 640 Zielfenster einschließlich ausgelassener Ausgaben ein. Gewinne und Verluste vergleichen Treffer mit E bei identischen Eingangsdaten. MAE und P95 nach Nearest Rank nutzen absolute Endwertfehler ausgegebener Werte in Schwingungen/min. Die CSV umfasst A–D und die einzelnen Szenarien.

| Methode | Ausgaben | Treffer | Trefferquote | Gewinn / Verlust | MAE | P95 |
|---|---:|---:|---:|---:|---:|---:|
| E | 471 | 298 | 46,56 % | 0 / 0 | 2,131 | 8,063 |
| zeros | 530 | 394 | 61,56 % | 132 / 36 | 1,861 | 7,862 |
| peaks | 501 | 354 | 55,31 % | 124 / 68 | 2,139 | 7,783 |
| phase | 506 | 378 | 59,06 % | 140 / 60 | 1,916 | 7,285 |

Bei Richtungswechseln stieg die Trefferzahl von 25 bei E auf 63 bei zeros je 64 Fälle, bei Impulsen sank sie von 63 auf 48. Bei kreuzenden Tönen trafen diese vier Verfahren höchstens 15/64 Fälle. Alle unterdrückten Ausgaben bei Lücken. Unter 192 Kontrollfenstern lieferten die lokalen Verfahren bei Rauschen und bei allen 64 klaren Pausen keinen Wert. E gab bei den Pausen 64 Werte aus. Die lokale Amplitudenprüfung trägt zum Unterschied bei. Alle Verfahren lieferten Werte bei 64/64 fremden, zum Zielsignal identischen Oszillatoren. Diese gepaarten synthetischen Fenster belegen weder Quellenzuordnung noch Gerätelaufzeiten.

## Wie wichtig ist der angenommene Nullpunkt?

[Getrennter Versuch](offset.py) · [Ergebnisse mit Versatz](offset.csv)

~~~sh
python research/campaign/local_cycles/offset.py --quick
python research/campaign/local_cycles/offset.py --out offsets.csv
~~~

Neue Startwerte 8000–8031 (Kurztest 8100–8101) wiederholen alle 13 Szenarien unverändert, mit +0,35 rad Versatz oder einer bei null beginnenden Drift von +0,035 rad/s. Die Änderung erfolgt vor der nativen Signalverarbeitung und kann die Freigabe beeinflussen. Der Versuch übernimmt das freigegebene Zeitfenster einschließlich einer Verkürzung nach einem Impuls. Vor der gleichen Nulldurchgangsberechnung wird wahlweise nichts abgezogen, der Mittelwert der letzten 5 s, eine Ausgleichsgerade über 5 s oder die Mitte zwischen Minimum und Maximum der letzten 3 s. E dient als native Referenz. Jede Zelle enthält Treffer / Ausgaben auf **640 Zielfenstern**.

| Methode | Unverändert | Konstanter Versatz | Lineare Drift |
|---|---:|---:|---:|
| E | 292 / 468 | 292 / 468 | 283 / 454 |
| Rohe Nulldurchgänge | 385 / 523 | 0 / 0 | 0 / 0 |
| Mittelwert | 384 / 520 | 384 / 520 | 329 / 468 |
| Gerade | 378 / 518 | 378 / 518 | 367 / 504 |
| Mitte der Spannweite | 355 / 497 | 355 / 497 | 310 / 464 |

Der Nullpunkt war entscheidend. Gegenüber dem Mittelwert gewann die Gerade bei Drift 38 Treffer, bei konstantem Versatz verlor sie sechs. Eine kurze Anpassung kann Teile der Schwingung aufnehmen. Alle neu zentrierten Varianten gaben je Bedingung auf allen 64 Kontrollen mit fremder Quelle einen Wert aus. Das Schweigen der Rohmethode bei Versatz zeigt einen Verlust an Verfügbarkeit. Die künstlichen Verschiebungen sind Belastungstests ohne Kalibrierung an einem echten Sensor.
