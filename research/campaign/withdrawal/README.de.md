# Alte Rate früher zurückhalten

[English](README.md) · [Ergebnisse](results.csv)

Dieser Offlineversuch prüft, wie früh eine kurze Messung nach simuliertem Stillstand eine periodische Schätzung zurückhalten kann und wie viele passende Frequenzwerte dabei verloren gehen. Die drei Filter sehen dieselben Entscheidungen des C++-Prozessors. Sie können ausschließlich Werte zurückhalten. Sie ändern weder Prozessor noch Gerät oder Alarm und leiten keinen Stillstand ab. Der Versuch enthält keine Messungen an Menschen und erlaubt keine klinischen Schlussfolgerungen.

## Nachvollziehen

Im Stammverzeichnis mit Python ab 3.10 und g++ starten oder CXX auf clang++ setzen. Das Skript löscht temporäre Programme und gibt ohne --out CSV auf dem Bildschirm aus. Referenzlauf unter Windows mit Python 3.12.6 und Clang 21.1.6. Gleitkommabibliotheken können Grenzergebnisse verschieben.

~~~sh
python research/campaign/withdrawal/run.py --quick
python research/campaign/withdrawal/run.py --out /tmp/withdrawal-results
~~~

## Versuch

Synthetische UART-Pakete enthalten Gesamtphase und konstant 70 cm Abstand. Das Standardprofil Infant wertet alle 2 s aus. Der Übergang liegt kurz vor Sekunde 20. Bis zur ersten Auswertung vergehen 0,25, 0,75, 1,25 oder 1,75 s, auf ganze Abtastungen aufgerundet. Das Raster kombiniert 9, 13 und 22 Abtastungen/s mit 0,43, 0,73 und 1,03 Hz sowie 0,23, 1,31 und 2,44 rad Anfangsphase am stetigen Übergang. Der Kurzlauf nutzt 13 Abtastungen/s und 0,73 Hz. Jeder vollständige Fall umfasst 108 Verläufe mit je acht Entscheidungen, davon zwei vor 4 s. Überlappende Fenster sind voneinander abhängig.

Der Ton mit 0,60 rad verharrt am aktuellen Wert oder läuft weiter. Rauschen addiert deterministische, gleichverteilte Pseudozufallswerte bis ±0,030 rad. Weitere dauerhafte Störungen sind 0,12 rad bei 0,61 Hz und 0,08 rad bei 2,3 Hz. Die schwachen Kontrollen nutzen durchgehend 0,09 rad. Die Schritte drop und faint enden bei 0,095 und 0,04 rad. Die Frequenz wechselt von 0,43 auf 1,07 Hz oder von den höheren Tönen auf 0,47 Hz.

Für einen Sinus mit Amplitude A und Frequenz f ist die kleinste stetige Spannweite in T Sekunden A × (1 − cos(π min(1,fT))). Ein kurzes, um ein Extremum zentriertes Intervall erreicht diese Grenze. Abtastwerte können Extrempunkte verfehlen. Jede Regel vergleicht die Differenz zwischen Maximum und Minimum der jüngsten Originalwerte mit einem Anteil dieser Grenze. Sie verwendet die tatsächliche Zeitspanne und die verfeinerte Kandidatenfrequenz.

| Regel | Rückblick | Amplitude | Anteil |
|---|---:|---|---:|
| live | unverändert | — | — |
| floor | 1 s | 0,08 rad | 0,50 |
| short | 0,75 s | Spektralschätzung | 0,25 |
| long | 1,25 s | Spektralschätzung | 0,50 |

## Abwägung

Die CSV trennt fehlende periodische Ausgangswerte, zusätzliche Ablehnungen und verbliebene P. Bei Bewegung zählt sie getrennt erhaltene Schätzungen innerhalb von ±3 Zyklen/min, verlorene Treffer und verbliebene Abweichungen. Ein Zuschlag von 0,0001 Zyklen/min gleicht Rundung aus. Ein Treffer kann aus einem älteren Fenster stammen. Die Toleranz gilt ausschließlich für diesen Versuch.

- Nach klarem Stopp blieben bei short 27/864 periodische Entscheidungen gegenüber 149/864 bei live. Die letzte verschob sich von 3,33 auf 0,33 s. Begrenztes Rauschen ergab dieselben Anzahlen.
- Bei den vier konstanten Kontrollen erhielt short alle vorhandenen Treffer. Nach drop gingen 97/489 und nach faint 129/158 Treffer verloren. Floor verlor 0/489 beziehungsweise 47/158.
- Bei Störungen im Frequenzband blieben mit short 350/407 irreführende periodische Werte erhalten. Alle Filter ließen die 93 falschen Frequenzwerte nach dem Frequenzwechsel passieren.

Amplitudenänderungen verdienen weitere Offlineversuche. Die Ergebnisse reichen für einen Einsatz im Gerät nicht aus. Die Spannweite allein zeigt weder die Zielidentität noch die neue Frequenz.
