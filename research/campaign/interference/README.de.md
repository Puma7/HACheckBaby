# Kann Übereinstimmung die Bewegungsquelle bestimmen?

[English](README.md) · [Zähler](summary.csv) · [Programm](run.py) · [Prüfstand mit zwei Quellen](../../../hardware/source-metrics.de.md)

**Die strenge Übereinstimmung scheitert als Test der Quellenzuordnung.** Sie verfehlte beide [vorab festgelegten Kriterien](../r3/PLAN.de.md). Nach dem Stopp des Ziels lieferte sie bei laufender zweiter Quelle in 129 von 288 Fenstern einen Wert. In 121 dieser 129 Fälle hatte die adaptive Auswahl E übernommen. Nur acht enthielten eine lokale Schätzung. Bei zwei aktiven Quellen ging außerdem ein eindeutiger Zieltreffer verloren.

| Sechs Kombinationen mit zweiter Quelle, je 288 Fenster pro Zustand | E | Adaptiv | Streng |
| --- | ---: | ---: | ---: |
| Beide aktiv, nur Ziel passend | 86 | 86 | 85 |
| Beide aktiv, nur zweite Quelle passend | 16 | 6 | 5 |
| Beide aktiv, mehrdeutig | 64 | 57 | 57 |
| Beide aktiv, keine Frequenz passend | 66 | 89 | 36 |
| Beide aktiv, keine Ausgabe | 56 | 50 | 105 |
| Nach Zielstopp, alle Ausgaben | 193 | 205 | 129 |
| Davon zur zweiten Quelle passend | 91 | 60 | 55 |

Der native Prozessor verwarf 48 Fenster bei zwei aktiven Quellen und 82 nach dem Stopp. In getrennten Kontrollen meldete die adaptive Auswahl bei 0/48 sauberen Stopps und 48/48 identischen Fremdsignalen eine Frequenz. Die starke zweite Quelle mit 72/min und ihre als Harmonische interpretierte Kopie wurden beide in 48/48 Fenstern vorgelagert abgelehnt. Die gleiche Ablehnung belegt keine Quellenerkennung.

**Der Reflexionswinkel war entscheidend.** Bei 1,4 rad Amplitude und 110° meldete E in 41/48 Fenstern die doppelte Frequenz, die adaptive Auswahl in 37/48. Sieben Fenster verwarf der native Prozessor. Alle 37 von der strengen Regel übernommenen Werte waren verdoppelt und stammten aus E. Bei 130° trafen alle drei Verfahren in 48/48 Fenstern. Bei 120° verwarf der native Prozessor für beide Amplituden zusammen alle 96 verzerrten Signale. Mit Zentrierung der synthetischen I/Q-Daten erreichte jedes Verfahren wie bei den direkten Kontrollen 96/96 Treffer. Das belegt eine Rückgewinnung von Schätzwerten bei 120°. Bei 110° sah der [festgelegte Versuch](https://github.com/Puma7/HACheckBaby/commit/6b33dfa5cbd11fddf096f00f2e959d12d783e18c) keine Zentrierung vor. Der [getrennte Folgeversuch bei 110°](CENTER.de.md) prüft die Korrektur an neuen Daten.

## Messung und Gegenproben

Das [R2-Replay](../adaptive/run.py) sendet Gesamtphase und konstant 70 cm Abstand durch den tatsächlichen C++-Parser. Jeder synthetische Datensatz dauert 12 s und beginnt mit einem neuen Prozessor. Alle Verfahren nutzen den zugelassenen Abschnitt am Fensterende. E ist die Firmware-Schätzung. Die adaptive Auswahl folgt dem festgelegten R2-Verfahren. Die strenge Regel übernimmt den adaptiven Wert nur, wenn E vorliegt und höchstens 2 Zyklen/min abweicht. Die adaptive Auswahl kann selbst auf E zurückgreifen. Diese Fälle zählt `reused_E`. Auch die lokalen Schätzer verarbeiten dieselben Phasenwerte.

Jeder der 24 Zufallsindizes (15000–15023) liefert 10 und 25 Hz mit zeitlicher Schwankung bis zu 0,085 Abtastintervallen und festen Endpunkten. Je Index und Abtastrate verwenden alle Szenen dieselben Zeitstempel und dieselbe Zielphase. 26 Szenen × 48 Aufzeichnungen ergeben 1.248 gepaarte Fenster einschließlich absichtlicher Kopien. Die drei Verfahren teilen sich die Fenster. Die Zeilen sind voneinander abhängig.

- Die Phasengemische enthalten ein Ziel bei 36/min mit 0,32 rad und gaußsches Rauschen mit 0,016 rad Standardabweichung. Bei `stop_*` fällt der Zielanteil nach 10,8 s auf null. Die zweite Quelle läuft weiter. Bei `alone` fehlt sie. Bei `equal`, `near`, `apart` und `octave` beträgt ihre Frequenz 36, 39, 48 beziehungsweise 72/min. Ihre Amplitude beträgt 0,16 rad oder 0,48 rad bei `strong`. Das künstliche Gemisch bildet die tatsächliche Signalverarbeitung mehrerer Ziele im Modul nicht ab.
- `replacement` entspricht `on_alone`, ordnet die einzige Quelle aber einem Fremdsignal zu. `harmonic` entspricht `on_octave_strong`, beschreibt den Ton mit 72/min aber als Harmonische des Ziels. Das Replay bricht bei abweichenden Entscheidungen innerhalb eines Paars ab. Die beiden Beschreibungen sind aus diesen Daten absichtlich nicht unterscheidbar.
- Die separate komplexe Simulation addiert einen statischen Anteil der Länge 2 bei 110°, 120° oder 130° zu einem Rücksignal der Länge 1 mit 0,8 oder 1,4 rad Phasenamplitude bei 36/min. Direkte, verzerrte und korrigierte Signale verwenden dasselbe gaußsche Rauschen mit unabhängigen I/Q-Komponenten und je 0,006 Standardabweichung. Nur bei 120° prüfen wir zusätzlich die [Kreiszentrierung aus R1](../physics/run.py). Sie schätzt den Mittelpunkt aus dem gesamten synthetischen Datensatz vor der Phasenberechnung. Ob das Gerät die erforderlichen komplexen Messwerte bereitstellt, ist offen.

## Zähler lesen

`native_rejected`, `method_withheld` und `reported` teilen jede Zeile auf. Ausgaben passen nur zum aktiven Ziel, nur zur zweiten Quelle, zu beiden (`ambiguous`) oder zu keiner der beiden Frequenzen. Die Toleranz beträgt ±2 Zyklen/min plus 0,00001 für Rundung. Paarweise Gewinne und Verluste zählen auch mehrdeutige Zieltreffer. `double_target` zählt zusätzlich Werte nahe der doppelten aktiven Zielfrequenz. `absent_reports` zählt alle Ausgaben bei fehlender Zielbewegung einschließlich passender Fremdfrequenzen. Die Zähler belegen keine Ursache. Eine Auslassung belegt keine Ruhe.

Im Projektverzeichnis mit der [R2-Umgebung](../adaptive/README.de.md) ausführen. Die Ausgabedatei muss neu sein.

~~~sh
python -m unittest discover -s research -p test_interference.py
python research/campaign/interference/run.py --quick
python research/campaign/interference/run.py --out interference.csv
~~~

Die Kurztests nutzen gesonderte Indizes 15100–15101. Weder Menschen noch reale Radarsensoren, ein zweiter UART-Kanal oder der Alarmweg wurden geprüft.
