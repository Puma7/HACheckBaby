# R3 · Wie belastbar sind die adaptiven Schätzungen?

[English](README.md) · [Vorab festgelegte Kriterien](PLAN.de.md) · [Hauptergebnisse](summary.csv) · [Zusatzversuch](slip.csv) · [R2](../adaptive/README.de.md)

**Das neue Modell erkennt schnelle Frequenzwechsel im simulierten Signal häufiger. Ein Phasensprung kann ihm aber eine Frequenzänderung vortäuschen.** Wir behalten es als Offline-Versuch. Für einen allgemeinen Vorteil der bisherigen adaptiven Auswahl reicht die Wiederholung ebenfalls nicht aus.

Alle Zahlen beruhen auf synthetischen Eingaben. Die sieben Tabellen beschreiben 14.336 ausgewertete Fenster einschließlich gepaarter Varianten und absichtlicher Kopien. Viele Zeilen fassen dieselben Fenster auf unterschiedliche Weise zusammen. Weder Fenster noch Ausgaben sind unabhängige Messungen an Personen. Die produktive Firmware und die Alarmregeln von Home Assistant bleiben unverändert.

## 1. Was bleibt vom R2-Vorteil?

In R2 stammten 412 der 415 zusätzlichen Treffer gegenüber E aus zwei Szenen. Ohne den Sprung mit 3 s Vorlauf und den Richtungswechsel blieben 1.571 gegenüber 1.568 Treffern. Diese nachträgliche Rechnung lässt sich mit dem [unabhängigen Test](../../test_evidence.py) prüfen. Vor der Wiederholung haben wir beide Auswertungen im [Versuchsplan](https://github.com/Puma7/HACheckBaby/commit/6777cf48af921fd21d6570cfd478c22cd817e009) festgelegt.

| Neue Prüfdaten | E | Adaptiv R2 | Neues Sprungmodell | Vorteil R2 gegenüber E in Prozentpunkten, 95-%-Intervall |
| --- | ---: | ---: | ---: | ---: |
| Alle 3.840 Zielfenster | 1.840 | 2.298 | 2.383 | +11,93 [8,93 bis 14,79] |
| Ohne beide Szenen, 3.200 Zielfenster | 1.640 | 1.701 | 1.781 | +1,91 [−0,91 bis 4,56] |

**Das Kriterium für einen breiten Vorteil von R2 ist verfehlt.** Im zweiten Intervall liegt null. Dort gab R2 zusätzlich zu den 61 gewonnenen Nettotreffern auch mehr falsche Werte aus als E (591 gegenüber 531). Das neue Sprungmodell gewann gegen R2 über alle Zielfenster 95 Treffer und verlor 10. Darunter waren fünf Verluste bei konstanter Frequenz. Die Auswertung des neuen Modells in dieser Tabelle ist ergänzend.

Der [Lauf](run.py) nutzt die 16 R2-Szenen mit fünf Basislinien, 10 und 25 Hz und 32 neuen Zufallsindizes 13200–13231. Von 5.120 Fenstern sind 1.280 Kontrollen. Alle drei Verfahren meldeten bei allen 320 identischen Fremdsignalen eine Frequenz. Die 320 Datenlücken und die 320 Reflexionsfälle ohne Freigabe bleiben im Zielnenner. Ein Treffer liegt höchstens 2 Zyklen/min neben der eingespeisten Endfrequenz, mit 0,00001 Rundungsspielraum. Alle Auslassungen zählen als verfehlt.

Die Intervalle sind die empirischen 2,5-%- und 97,5-%-Quantile von 4.000 paarweisen Bootstrap-Stichproben. Jeder Zufallsindex bleibt mit allen zugehörigen Bedingungen zusammen. Sie beschreiben die Streuung innerhalb dieses Generators. Sie belegen keine Übertragbarkeit auf reale Messungen.

## 2. Wie schnell folgt die Schätzung einem Frequenzsprung?

[Festgelegtes Modell](https://github.com/Puma7/HACheckBaby/commit/d559c69ce78a97e98200d3a4c7fe795b3efe0fea) · [Quellcode](model.py)

| Zeit zwischen Sprung und Messende | E | Adaptiv R2 | Sprungmodell |
| --- | ---: | ---: | ---: |
| 0,2 s | 0 | 0 | 12 |
| 0,4 s | 0 | 0 | 42 |
| 0,6 s | 0 | 0 | 83 |
| 0,8 s | 0 | 0 | 106 |
| 1,2 s | 0 | 36 | 127 |
| 1,6 s | 0 | 100 | 127 |
| 2,4 s | 5 | 122 | 125 |

Je Zeile zählen 128 Fenster mit beiden Sprungrichtungen, 10 und 25 Hz und 32 Indizes 13000–13031. Die Ausgangsfrequenz liegt zwischen 36 und 64/min. Die Sprunghöhe liegt zwischen 5 und 12/min. Phase, Drift, konstante Verschiebung, Zeitstempelschwankungen und Rauschen variieren. Die ersten fünf Zeilen bilden die Hauptprüfung. Bei gleicher Ausgabezahl stieg die Trefferzahl von 36 auf 370 von 640 (+52,19 Prozentpunkte, 95-%-Intervall +47,19 bis +57,50). **270 Schätzungen blieben falsch.** Das sind einzeln ausgewertete 12-s-Fenster. Daraus lässt sich keine Reaktionszeit einer Firmware oder eines Alarms ableiten.

Das Modell nutzt den vom C++-Prozessor freigegebenen Abschnitt. Für die Zeit von 7 bis 2,6 s vor dem Ende schätzt es ausgehend von A eine Sinusschwingung mit Versatz und Drift. Über die letzten 2,6 s prüft es 25 mögliche Sprungzeitpunkte und 29 Frequenzänderungen einschließlich null. Die Phase bleibt stetig. Ein Sprung muss den mittleren quadratischen Fehler gegenüber der konstanten Fortschreibung um mindestens 25 % senken und die weiteren Grenzen in [model.py](model.py) einhalten. Sonst bleibt der R2-Wert. A sieht bereits das ganze Fenster. Der beste Fehler aus 725 Anpassungen ist keine unabhängige Bestätigung.

**Das enge Sprungkriterium ist erfüllt, aber die Gegenprobe zeigt ein Problem.** Bei Amplitudenwechsel trafen R2 und das neue Verfahren je 64/64, beim allmählichen Übergang 0/64 und 31/64. Bei einer einmaligen Phasenverschiebung um 0,45 rad ohne Frequenzwechsel traf E 64/64, R2 nur 2/64 und das Sprungmodell 0/64. Der Verlust von zwei R2-Treffern liegt innerhalb der vorab erlaubten fünf Prozentpunkte. Der absolute Fehler verbietet eine positive Gesamtbewertung. Beim Stopp 1,2 s vor dem Ende gab es 0/64 weitere Meldungen. Das Sprungmodell übernimmt die Entscheidung, ob es einen Wert ausgibt, vollständig von R2.

### Ergänzende Gegenprobe zur Phasenverschiebung

[Separat festgelegter Vergleich](https://github.com/Puma7/HACheckBaby/commit/535abfa9a57c5fe9bce2af6131b43fa4783307d2) · [Programm](slip.py) · [Zähler](slip.csv)

Eine erste Variante verwechselte schon im Entwicklungstest einen echten Sprung von 48 auf 56/min mit einer Phasenverschiebung. Die zweite lässt beide Erklärungen direkt gegeneinander antreten. Sie verwendet die frühere Frequenz nur, wenn der Phasenversatz den Verlauf wesentlich besser erklärt. Auf neuen Indizes 18000–18023 mit variablen Übergangszeiten, einer kleinen Harmonischen und zeitlich korreliertem Rauschen erzielte sie folgende Treffer.

| Szene, je 144 Fenster | E | Adaptiv R2 | Sprungmodell | Mit Prüfung des Versatzes |
| --- | ---: | ---: | ---: | ---: |
| Reiner Phasensprung | 142 | 44 | 21 | 83 |
| Reiner Frequenzsprung | 0 | 29 | 78 | 77 |
| Beides gleichzeitig | 0 | 30 | 43 | 43 |
| Gleitender Phasenversatz | 144 | 51 | 21 | 53 |

Bei konstanter Frequenz trafen alle 48/48. Nach einem Stopp mit variablem Vorlauf meldete E 144/144, die anderen Verfahren jeweils 75/144 Werte. Dieser Versuch unterscheidet sich auch bei Rauschen und Signalform von der ersten Stoppkontrolle. Die Zusatzprüfung erreichte bei reinen Phasensprüngen nur 57,6 % statt der geforderten 80 %. **Sie wird verworfen.**

### Was vom Stoppzeitpunkt abhängt

[Vorab festgelegter Zusatzversuch](https://github.com/Puma7/HACheckBaby/commit/0038847283d5146ebde1c67ca8ca9b2ebae3b538) · [Programm](stops.py) · [Zähler](stops.csv)

Bei den Indizes 19000–19031 bleiben Signal, Störfolge, Drift und Zeitstempel innerhalb eines Blocks gleich. Wir ändern gezielt den Zeitpunkt und die Art des Eingriffs. Der zusätzliche Filter `floor` verwendet dieselbe frühe Anpassung wie das Sprungmodell. Von den letzten 0,4 s zieht er die geschätzte lineare Basislinie ab, entfernt die größte absolute Abweichung und unterdrückt die Ausgabe, wenn der quadratische Mittelwert der übrigen Abweichungen höchstens 0,032 rad beträgt. Bei 10 Hz bleiben dafür nur drei bis vier Werte. Der Filter darf nur vorhandene Werte zurückhalten.

| Zeit seit Eingriff | Stopp | Stopp mit Impuls | Stopp mit mehr Rauschen | Treffer bei 0,07 rad |
| --- | ---: | ---: | ---: | ---: |
| 0,4 s | 64 → 3 | 64 → 34 | 64 → 53 | 61 → 54 |
| 0,6 s | 64 → 1 | 64 → 3 | 64 → 50 | 57 → 49 |
| 0,8 s | 59 → 1 | 63 → 3 | 64 → 50 | 53 → 46 |
| 1,0 s | 0 → 0 | 8 → 0 | 54 → 45 | 49 → 45 |
| 1,2 s | 0 → 0 | 0 → 0 | 51 → 44 | 54 → 51 |

Jede Zelle zeigt das Sprungmodell vor und nach dem Filter in 64 Fenstern. Die ersten drei Spalten zählen jede Frequenzausgabe nach einem Stopp. Der Impuls beträgt 0,35 rad und liegt 0,2 s vor dem Ende. Im Rauschversuch steigt die Standardabweichung beim Stopp von 0,016 auf 0,06 rad. Die letzte Spalte zählt korrekte Frequenzen bei fortgesetzter Bewegung. Die Kontrolle ohne Eingriff ist für alle Zeitpunkte identisch und zählt nur einmal.

**Filter verworfen.** Die Kriterien gelten je Zeitpunkt und Abtastrate. Ab 0,6 s waren je Stoppbedingung höchstens 5 % Ausgaben erlaubt. Bei 10 Hz und 0,6 s blieben mit Impuls 3/32. In jeder aktiven Bedingung waren mindestens 90 % der Treffer zu halten. Bei 10 Hz und 0,6 s blieben im schwachen Signal nur 22 von 28. Bei Frequenzsprüngen und konstanter voller Amplitude ging kein Treffer verloren. Auch diese Fenster sind getrennte Versuche. Eine durchgängige Zeitmessung steht noch aus.

## 3. Weitere Entscheidungen

| Prüfung | Beobachtung | Schlussfolgerung |
| --- | --- | --- |
| [Schwache Signale](../faint/README.de.md) | Bei gleichzeitigem Sprung und Amplitudenabfall sanken die Fehlwerte von 126 auf 9, aber alle 6 Treffer gingen verloren. Bei 0,10 rad blieben 93 von 134 Treffern. | Sperre verworfen. Sie verfehlt die 90-%-Grenze. |
| [Konkurrierende Quellen](../interference/README.de.md) | Nach dem Zielstopp blieben 129/288 Meldungen mit strenger Übereinstimmung. 121 davon nutzten E auf beiden Seiten. | Eine solche Übereinstimmung identifiziert die Quelle nicht. |
| [Reflexionen und Harmonische](../interference/CENTER.de.md) | Bei 110° wurden alle 40 verdoppelten adaptiven Werte im selben Fenster zu Treffern. Ohne statischen Reflektor kostete dieselbe Korrektur bei kurzem verrauschtem Kreisbogen alle 44 vorhandenen Treffer. Der Prozessor wies alle 48 Fenster ab. | Keine pauschale Zentrierung. Die synthetische Korrektur setzt komplexe I/Q-Daten voraus. Ihre Verfügbarkeit am Modul ist offen. |
| [ESP32-C6](../c6/README.de.md) | Von 1.536 Fenstern erreichten 1.155 den Vergleich. In 942 Fällen lieferten Python und C++ auf dem Rechner denselben Wert innerhalb der Toleranz. 213-mal ließen beide aus. | Der Port der linearen Nulldurchgänge besteht den Vergleich. Die gesamte adaptive Auswahl und das Sprungmodell liefen nicht auf dem Gerät. |

Der [C6-Build](https://github.com/Puma7/HACheckBaby/actions/runs/49039192694/job/150841260609) erzeugte die bisherige Firmware und ein getrenntes synthetisches Diagnoseprogramm. Kein Gerät wurde geflasht. Die Diagnose verwirft den berechneten Wert. Die 942 gemeinsamen Ausgaben auf dem Rechner enthalten 12 Meldungen nach Stopp mit Impuls. In der 48/min-Kontrolle liegen **beide** Implementierungen um etwa 0,8/min daneben. Vor einem Einsatz fehlen reale Zeit-, Speicher- und Sensormessungen.

## Prüfen und fortsetzen

Mit Python, NumPy 2 und C++17 aus dem Projektverzeichnis ausführen. Die [R1-Anleitung](../README.de.md) beschreibt die Compilerumgebung. Die Ausgabe verlangt einen neuen Pfad.

~~~sh
python -m unittest discover -s research
python -m unittest discover -s hardware
python research/campaign/reproduce.py --out replay-r3
~~~

[R4](../r4/README.de.md) erweitert den gemeinsamen Prüflauf von 18 auf 23 Tabellen. [R5](../r5/README.de.md) ergänzt zwei weitere. Mit `--exact` müssen auch die normalisierten Prüfsummen übereinstimmen. [R2-Belegprüfung](../../test_evidence.py) und [R3-Belegprüfung](../../test_r3_evidence.py) berechnen zentrale Aussagen aus einzelnen Gruppen nach. Die Versuchsprogramme akzeptieren auch `--quick` für eigene Kurztestindizes.

Der nächste aussagekräftige Test braucht einen [synchronisierten Prüfstand mit zwei Quellen](../../../hardware/source-metrics.de.md). Bei gleicher Endfrequenz gezielt Phasenversatz und echten Frequenzwechsel gegeneinander prüfen, dann eine Quelle stoppen und die andere weiterlaufen lassen. Rohzeitstempel, neue und fehlende Diagnosesätze sowie Home-Assistant-Empfang getrennt aufzeichnen. Nur so lassen sich Auslassung, veralteter Messwert und falsche Zuordnung in aufeinanderfolgenden Entscheidungen unterscheiden.
