# R3 · Wann ist eine schwache Fortsetzung glaubwürdig?

[English](README.md) · [Festgelegter Kandidat](https://github.com/Puma7/HACheckBaby/commit/6b33dfa5cbd11fddf096f00f2e959d12d783e18c) · [Paarweise Zähler](summary.csv) · [R2-Kontrollen](../adaptive/README.de.md)

**Wir verwerfen die Sperrregel. Sie entfernte alle 42 adaptiven Ausgaben bei stärkerem Rauschen. Zugleich gingen 56 Treffer bei schwachen Schwingungen gleicher Frequenz und alle sechs Treffer nach einem Frequenzsprung verloren.**

## Versuch

Für jeden der 24 neuen Zufallsindizes (14000–14023) laufen die zehn Szenen aus [R2](../adaptive/weak.py) bei 10 und 25 Hz mit drei Basislinien (unverändert, −0,35 rad mit +0,035 rad/s, +0,35 rad mit −0,035 rad/s). Jede Szene umfasst 144 Fenster. Die 1.440 Beobachtungen teilen sich je nach Bedingung Zufallsindizes und Rauschfolgen. In jedem 12-s-Fenster ändert sich das Signal nach 10,8 s. Die Ausgangsfrequenz liegt zwischen 34 und 68 Zyklen/min.

Der tatsächliche [C++-Prozessor](../endpoint/replay.cpp) erhält für alle Verfahren dieselben synthetischen UART-Daten. Er wählt einen gemeinsamen Abschnitt am Ende des Phasenverlaufs aus oder verwirft das Fenster. Wir vergleichen E, die adaptive R2-Auswahl, die zuvor verworfene R2-Kontinuitätsregel und eine neue Sperrregel. Diese kann einen adaptiven Wert nur verwerfen. Weder Szenennamen noch Sollfrequenzen gehen in die Schätzer ein.

Im Abschnitt von 5 s bis 1 s vor Messende werden Konstante, lineare Drift sowie Sinus und Kosinus bei der adaptiv geschätzten Frequenz angepasst. Für die letzte Sekunde ziehen wir die angepasste Basislinie ab, zentrieren gemessene und erwartete Schwingung jeweils um ihren Mittelwert und passen einen einzigen positiven Verstärkungsfaktor an. Übersteigt der Effektivwert des Restfehlers 0,022 rad oder 55 % des Effektivwerts der zentrierten Messung, entfällt die Ausgabe. Gleiches gilt bei einer unbestimmten Anpassung. E und die adaptive Frequenz verwenden selbst die letzte Sekunde. Dieser rückblickende Konsistenztest kann daher weder die Frequenz noch die Herkunft unabhängig bestätigen.

## Widerlegungskriterien

Bei jeder der drei Fortsetzungen mit unveränderter Frequenz müssen mindestens 90 % der adaptiven Treffer erhalten bleiben. Bei null adaptiven Treffern ist die Teilprüfung ergebnisoffen. Die Sperrregel muss beim gleichzeitigen Frequenzsprung die Zahl der falschen Schätzungen senken und bei stärkerem Rauschen sowie der konkurrierenden Quelle jeweils weniger Werte liefern. In keiner Kontrolle darf die Zahl der Ausgaben steigen. Die identische Ersatzquelle muss dieselben Entscheidungen liefern wie die Fortsetzung mit 0,07 rad. Das prüft, ob der Schätzer auf die Beschriftung der Daten reagiert. Die Zuordnung der Quelle bleibt dabei ungeklärt.

| Szene | E | Adaptiv | Kontinuität | Sperre | Zählung je 144 Fenster |
| --- | ---: | ---: | ---: | ---: | --- |
| 0,04 rad | 144 | 1 | 110 | 1 | Treffer bei gleicher Frequenz |
| 0,07 rad | 144 | 132 | 144 | 117 | Treffer bei gleicher Frequenz |
| 0,10 rad | 144 | 134 | 141 | 93 | Treffer bei gleicher Frequenz |
| 0,07 rad und +8/min | 0 | 6 | 0 | 0 | Treffer nach Sprung |
| 0,07 rad und +8/min | 144 | 126 | 138 | 9 | Falsche Werte beim selben Sprung |
| Stopp oder Stopp mit Impuls | 144 | 0 | 0 | 0 | Ausgaben je Szene |
| Stillstand an der letzten Position | 134 | 0 | 0 | 0 | Ausgaben |
| Stärkeres Rauschen | 144 | 42 | 45 | 0 | Ausgaben |
| Fremdquelle mit 0,73 Hz | 144 | 132 | 135 | 3 | Ausgaben |
| Identische Ersatzquelle | 144 | 141 | 144 | 117 | Ausgaben |

Bei 0,04 rad blieb 1 von 1 adaptiven Treffern erhalten, also nur ein Treffer in 144 Fenstern. Bei 0,07 und 0,10 rad blieben 117 von 132 (88,64 %) und 93 von 134 (69,40 %) erhalten. Beide Ergebnisse verfehlen die geforderten 90 %. Beim Frequenzsprung entfernte die Sperrregel 117 falsche Ausgaben und sämtliche richtigen Werte. Von 144 Kontrollen mit Stillstand an der letzten Position verwarf bereits der native Prozessor 10. Alle übrigen Fenster wurden freigegeben. Bei der identischen Ersatzquelle sank die Zahl der Ausgaben genauso wie beim Ziel. Die Quelle ließ sich nicht bestimmen.

Für Treffer gelten ±2 Zyklen/min einschließlich der Grenzen und 0,00001 Rundungsspielraum. Eine Auslassung im Zielfenster zählt als verfehlt. Bei einer Kontrolle zählt jede ausgegebene Frequenz. Die CSV zeigt die Freigaben durch den nativen Prozessor sowie paarweise Gewinne, Verluste und Änderungen der Ausgabezahl gegenüber der adaptiven Auswahl. Eine Sperre belegt weder Ruhe noch eine bestimmte Alarmverzögerung. Es gab keine physische Validierung und keinen Einsatz im Livebetrieb.

## Wiederholung im Projektverzeichnis

Verwende Python, NumPy 2 und einen C++17-Compiler wie in [R1](../README.de.md). Der Kurztest verwendet getrennte Zufallsindizes 14100–14101. Die Ausgabedatei muss neu sein.

~~~sh
python -m unittest discover -s research -p test_faint.py
python research/campaign/faint/run.py --quick
python research/campaign/faint/run.py --out faint.csv
~~~
