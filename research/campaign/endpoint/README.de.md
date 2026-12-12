# Frequenz am letzten Messpunkt

[English](README.md) · [Plan](../PLAN.de.md) · [Controller-Wiedergabe](replay.cpp) · [Offline-Varianten](models.py) · [Daten](results.csv)

Im Hauptvergleich lieferte E am häufigsten einen Wert innerhalb von ±2 Zyklen/min der letzten Frequenz. Es gab aber 99 Werte weniger aus als H oder I. Sechs beziehungsweise sieben zusätzliche Treffer reichen hier nicht, um einen Wechsel der Firmware zu empfehlen. **Alle neun Methoden lieferten bei jeder Pause und jeder vertauschten Quelle einen Wert.**

## Reproduktion

Im Stammverzeichnis mit Python ab 3.10, NumPy 2.x und C++17-Compiler `python research/campaign/endpoint/run.py --out endwert-neu.csv` ausführen. Die Datei darf noch nicht existieren. Ohne `--out` erscheint die Zusammenfassung im Terminal. Für Entwicklung `--dev-only`, zum Schnelltest mit Startwerten 400–401 `--quick` verwenden. Der [Stand vor der Auswertung](https://github.com/Puma7/HACheckBaby/tree/b9759482a77586ece77c5099197dcc01ee358c40/research/campaign/endpoint) wurde vor dem Lauf mit den Indizes 1000–1047 festgeschrieben. Eine anschließend ergänzte Prüfung verhindert, dass ein fehlerfreies Ausgangsmodell eine Verbesserung um 100 % meldet. Auf dem Referenzsystem blieb die CSV bytegleich.

## Signale und Vergleich

Jedes 12-s-Fenster enthält synthetische Abstandspakete mit 70 cm und eine Gesamtphase mit 10 oder 25 Hz. Der Ring des Controllers behält 12 oder rund 10,2 s. Die Grundfrequenz variiert zwischen 34 und 68 Zyklen/min. Auf einen Sinus mit 0,32 rad kommen Gaußrauschen mit 0,016 rad Standardabweichung und Empfangsschwankungen von bis zu 8,5 % des Abtastintervalls. Die Randzeiten bleiben fest. Alle Verfahren sehen pro Fenster dieselbe Eingabe. Die Entwicklung umfasste 16 Gruppen von Startwerten. Die 48 getrennten Prüfgruppen liefern jeweils zwei Abtastraten und dieselben sieben Positivfälle.

- Hauptvergleich mit fester Frequenz, steigender oder fallender Rampe, Umkehr, Sprung um 8 Zyklen/min drei Sekunden vor Schluss, benachbartem Störton, Amplitudenmodulation und vier Impulsen.
- Getrennte Belastungsprobe mit zwei einander kreuzenden Frequenzen oder Sprung erst 0,4 s vor Schluss. Jeder Fall umfasst 96 Fenster.
- Kontrollen mit Rauschen, Stopp vor 1,2 s sowie einer anderen Quelle mit exakt den gleichen Proben wie das gleichförmige Ziel. Diese letzte Unterscheidung existiert nur in der Beschriftung. Die Software hat dafür keine Information.

A–E nutzen die [Controller-Verfahren](../../../esphome/components/checkbaby_mr60bha2/research.h). F–I laufen offline und erfordern einen erfolgreichen Start des Controller-Vergleichs. Verworfene Fenster bleiben im Nenner. Die Offline-Varianten verwenden den letzten ausgewählten Abschnitt der Gesamtphase. Im Versuchsmodell treten keine Phasensprünge über die Winkelgrenze auf.

| Methode | Berechnung | Ausgaben / 672 | Treffer / 672 | MAE bei Ausgabe | Belastungsprobe Treffer / 192 |
| --- | --- | ---: | ---: | ---: | ---: |
| A | Hann und Goertzel-Raster | 632 | 348 | 2,889 | 3 |
| B | Interpoliertes Maximum | 632 | 349 | 2,771 | 1 |
| C | Gleich gewichtete Zeitanpassung | 561 | 340 | 2,177 | 1 |
| D | Zeitanpassung mit Hann-Gewichten | 632 | 349 | 2,769 | 1 |
| E | Zwei Hälften mit Fortschreibung bis zum Ende | 533 | 432 | 0,928 | 14 |
| F | Median der verfügbaren Schätzungen A–E | 632 | 350 | 2,725 | 1 |
| G | Median nur bei fünf Werten innerhalb einer Spanne von 1,5/min | 309 | 291 | 0,294 | 0 |
| H | Robuste Anpassung einer quadratischen Phase | 632 | 425 | 1,382 | 16 |
| I | Bedingte Fortschreibung | 632 | 426 | 2,075 | 6 |

H passt konstanten Versatz, Trend, Sinus und Kosinus mit der Phase `2π(f u + k u²/2)` für die zentrierte Zeit u an. Sechs begrenzte Gauß-Newton-Schritte gewichten die Abweichungen neu. Der Endwert ist `60(f + k u_end)`. I nutzt H nur, wenn sich die gewichtete Fehlerenergie gegenüber der festen Ausgangsfrequenz B (ersatzweise A) um mindestens 20 % verbessert, H und E höchstens 1,5/min und C und D höchstens 0,6/min auseinanderliegen. Sonst gilt der erste verfügbare Wert von C, B, A. Eine bessere Anpassung kann auch von einer genaueren konstanten Frequenz kommen und belegt für sich keine Steigung.

## Interpretation

Der mittlere absolute Fehler (MAE) und das 95. Perzentil nach Nearest Rank beziehen sich auf abgegebene Schätzungen. Die gemeinsame Spalte für A zeigt dessen Fehler auf den jeweils paarweise verfügbaren Fenstern. Die Trefferquote umfasst alle Fenster mit Ziel. 0,00001/min Spielraum gleichen Rundung aus. Für die Differenz der Trefferquoten gegenüber A werden mit Startwert 815 insgesamt 4.000 Stichproben ganzer Gruppen mit Zurücklegen gezogen. E liegt 12,50 Prozentpunkte vor A, das 95%-Perzentilintervall reicht von 9,23 bis 15,77. Das gilt für diesen Generator und diese Fallmischung. Zwei Abtastraten verdoppeln nicht die unabhängige Evidenz. Die Belastungsprobe zählt gesondert.

Bei linearen Rampen traf H 96/96 und E 71/96. Bei Umkehr traf H 24/96 und E 43/96. Nach spätem Sprung verfehlten alle Verfahren alle 96 Endwerte. Kleiner Fehler bei Ausgabe, Übereinstimmung und scheinbare Kontinuität können falsche oder alte Schätzungen verdecken. Versuchsverfahren von Alarmen getrennt halten.

