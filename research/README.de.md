# Offlinevergleich von Bewegungsfrequenzen

[English](README.md)

[R2 und R4 unter Zeitdruck vergleichen](campaign/deadlines/README.de.md)

[Abschluss der Modellprüfung und Freigabegrenzen für den Prüfstand](../docs/development/radar-lab.de.md)

[R5 untersucht Stopp, Wiederanlauf und die Zuordnung bei zwei Bewegungsquellen](campaign/r5/README.de.md).

[R4 verfolgt erneute Meldungen nach einem Stopp und prüft das adaptive Verfahren auf Gegenbeispiele](campaign/r4/README.de.md).

[R3 prüft schnelle Frequenzwechsel, schwache Signale, konkurrierende Quellen, Reflexionen und eine separate ESP32-C6-Diagnose](campaign/r3/README.de.md).

[R2 untersucht die adaptive Auswahl und schwache Signale](campaign/adaptive/README.de.md). [R1](campaign/README.de.md) umfasst die Wiedergabe durch den tatsächlichen DSP, Störungen, Parameter, Stopps, Controller-Zeitverhalten und Alternativen zur Frequenzanalyse. Sämtliche Daten sind künstlich erzeugt.

Wie gut schätzt jedes Verfahren die **aktuelle Frequenz einer künstlichen Schwingung**, wenn Daten unregelmäßig eintreffen, sich die Quelle ändert oder ein zweiter Ton hinzukommt? Dieser Versuch liefert keine Werte an Home Assistant, Geräte oder Alarmregeln. Das Modell hat einen Phasenkanal, keine Entfernung und keine Referenz für eine Herzfrequenz. Es kann weder die Ursache einer Bewegung bestimmen noch einen Atembewegungshinweis validieren.

## Reproduktion ab dem Projektverzeichnis

Eine eigene Python-Umgebung verwenden. Der Referenzlauf nutzte Python 3.12.6 und NumPy 2.2.0 unter Windows. Für den Kurztest in der CI genügt eine zur Python-Version passende NumPy-2.x-Version. Der Versuch läuft ohne SciPy, Geräte, Netzwerkeingaben und Aufnahmen.

~~~sh
python -m pip install "numpy==2.2.0"
python -m unittest discover -s research -p "test_*.py"
python research/benchmark.py --quick
python research/benchmark.py --out synthetic-run
~~~

Der Kurztest verwendet Startwert 0 für 363 Fenster. Der Volltest nutzt 0–7 für 2.904 Fenster. Für jeden Export ein **neues** Verzeichnis angeben oder `--out` für die reine Konsolenausgabe weglassen. [benchmark.py](benchmark.py) schreibt `windows.csv` mit 40.656 Einzelergebnissen einschließlich ausbleibender Ausgaben und `summary.csv` mit 168 Zusammenfassungen nach Methode und Szenario einschließlich Gesamtwerten. In den Rohdaten steht `nan` je nach Spalte für ein fehlendes Ziel oder eine verworfene Schätzung. Undefinierte Kennzahlen bleiben leer. Unterschiedliche Rechenbibliotheken können letzte Stellen und Grenzentscheidungen beeinflussen.

## Exportierte Lab Records offline vergleichen

`python research/records.py history.csv` liest den UTF-8-Verlaufsexport von **einer** Lab-Record-Entität aus Home Assistant mit der CSV-Spalte `state`. Alternativ genügt eine Textdatei mit einem Rohzustand pro Zeile. Dieses separate Werkzeug braucht nur Python. Für einen lokalen Versuch die folgende künstliche Zeile als `sample.txt` speichern und `python research/records.py sample.txt` ausführen.

~~~text
v1,123,12.000,I,7,12.00,0.0200,0.500,121,12.000,30.000,29.900,30.250,nan,nan,0.9000,nan,nan,195
~~~

Die Maske 7 aktiviert A, B und C. B weicht um −0,100 und C um +0,250 Zyklen/min von A ab. Die Auswertung trennt Profil, Maske, Fenster, Suchradius und Güteschwelle. Sie zählt fehlende Ausgaben je aktivem Verfahren und mittelt vorzeichenbehaftete und absolute Differenzen ausschließlich für Paare derselben Zeile. A dient als Vergleichswert, die wahre Rate ist unbekannt. Ohne A gibt es keine Paare. Die Zählung umfasst nur exportierte Zeilen einschließlich möglicher Wiederholungen und erlaubt keine Aussage zur zeitlichen Verfügbarkeit oder Genauigkeit. `off`, `waiting`, `unknown` und `unavailable` werden einzeln gezählt. Ungültige Datensätze bleiben ausgeschlossen und führen zu einem Fehlercode. Exporte privat und außerhalb der Versionsverwaltung aufbewahren.

## Volltest

Von 1.632 Fenstern mit Ziel am Fensterende zählt die **Abdeckung** diejenigen, für die das Verfahren eine Rate ausgab. MAE und P95 bezeichnen den Mittelwert und das 95. Perzentil nach Nearest Rank des absoluten Fehlers in Zyklen/min bei diesen Ausgaben. Der gemeinsame MAE umfasst die 684 Zielfenster, für die alle 14 Verfahren Werte lieferten. FP zählt jede Ausgabe in den 1.272 Fenstern ohne Ziel am Fensterende. Dazu gehört eine nachlaufende Rate nach einem Stopp, selbst wenn ältere Messpunkte noch den Ton enthalten. Die Fenster überlappen sich und sind statistisch abhängig. Diese Kennzahlen beschreiben keine Alarme.

| Verfahren am Rechner | Ausgaben (Abdeckung) | MAE | P95 | Gemeinsamer MAE | FP |
| --- | ---: | ---: | ---: | ---: | ---: |
| `hann_grid` | 1399 (85,72 %) | 1,96 | 8,93 | 0,63 | 448 |
| `hann_peak` | 1401 (85,85 %) | 1,81 | 9,41 | 0,44 | 448 |
| `time_fit` | 1401 (85,85 %) | 1,63 | 8,85 | 0,34 | 448 |
| `hann_fit` | 1401 (85,85 %) | 1,81 | 9,40 | 0,44 | 448 |
| `two_halves` | 921 (56,43 %) | 0,86 | 7,06 | 0,56 | 405 |
| `kaiser` | 1401 (85,85 %) | 1,79 | 9,36 | 0,43 | 448 |
| `blackman_harris` | 1397 (85,60 %) | 1,89 | 9,49 | 0,48 | 448 |
| `multitaper` | 1158 (70,96 %) | 1,51 | 8,07 | 0,37 | 371 |
| `autocorrelation` | 1396 (85,54 %) | 1,70 | 8,25 | 0,43 | 448 |
| `kalman` | 1392 (85,29 %) | 1,88 | 9,43 | 0,44 | 448 |
| `morlet` | 1043 (63,91 %) | 0,97 | 7,02 | 0,50 | 399 |
| `music` | 1397 (85,60 %) | 1,81 | 8,61 | 0,56 | 448 |
| `esprit` | 1397 (85,60 %) | 1,71 | 8,82 | 0,40 | 448 |
| `vmd` | 1218 (74,63 %) | 2,19 | 8,62 | 1,34 | 340 |

- `time_fit` verringerte den absoluten Fehler gegenüber `hann_peak` in 997 von 1.401 gemeinsam angenommenen Zielfenstern und erhöhte ihn in 404. Bei nahem Zweitton lagen die MAE bei 0,23 und 0,78 für jeweils 264 Ausgaben. Bei modulierter Rate hinkten beide mit Fehlern von 5,30 und 5,69 deutlich hinterher. Die genauere Frequenzschätzung änderte nichts an den jeweils 448 Ausgaben ohne Ziel.
- `two_halves` erscheint auf der eigenen Teilmenge genauer. Das Verfahren lieferte jedoch nur in 24 von 264 Fenstern mit modulierter Rate einen Wert. Nur eines davon nahmen alle Verfahren an. Beide MAE benötigen daher die Abdeckung und die Aufschlüsselung nach Szenario als Kontext.
- Bei `hann_peak` entfielen 264 Ausgaben auf eine ununterscheidbare Fremdquelle, 88 auf Aliasing und 96 auf die Vorgeschichte nach einem Stopp. Eine einzelne Signalspur lässt bei identischen Verläufen keinen Rückschluss auf die Quelle zu. Bei 10 Hz Abtastrate erscheint ein 9,5-Hz-Ton schon vor der Auswertung als 0,5-Hz-Schwingung. Das Modell nimmt an, dass dieser Anteil den Abtaster erreicht. Die Filterung im realen Modul ist unbekannt.

## Paarweiser Versuchsaufbau

Eine Spur dauert 32 s bei 10, 20 oder 25 Hz. Jedes Verfahren erhält von Sekunde 12 bis 32 alle 2 s dieselben zurückliegenden 12 s ohne spätere Messpunkte oder Zielwerte. Die momentane Zielfrequenz am Fensterende dient als Referenz. Damit wird die Verzögerung bei Änderungen sichtbar. Der Generator integriert die Frequenz über die Zeit, sodass die Phase stetig bleibt. Er tastet regelmäßig ab. Die Empfangszeitstempel schwanken gleichverteilt um bis zu ±8 % eines Abtastintervalls. An geraden Sekunden sind sie für gleiche Fenstergrenzen exakt. Die Szenarien verwenden bei gleicher Abtastrate dieselben Startwerte.

| Szenario | Eingriff |
| --- | --- |
| `steady` | Gleichverteilte Startrate 0,52–1,02 Hz, Zufallsphase, Amplitude 0,32 rad im Modell, Gaußrauschen σ = 0,022 und Drift 0,004/s |
| `irregular`, `step` | Sinusförmige Modulationen der Rate um 0,085 und 0,037 Hz mit Perioden 17 und 7 s oder Sprung um +0,16 Hz ab Sekunde 16 |
| `neighbor` | Zweiter Ton mit 0,101 Hz Abstand nach oben und Amplitude 0,14 |
| `weak`, `gap` | Amplitude ab Sekunde 16 auf 0,04 senken oder alle Werte von Sekunde 15 bis einschließlich 16 entfernen. Das Ziel bleibt in beiden Fällen vorhanden |
| `stopped` | Ab Sekunde 16 das Signal durch Rauschen ersetzen und das Ziel entfernen |
| `colored_noise`, `fast_tone`, `alias` | Kein Ziel. Exponentiell gefiltertes Rauschen, ein Ton mit 2,15 Hz oder ein Ton mit 9,5 Hz |
| `impostor` | Identische Messpunkte wie bei `steady`, die vollständig einer Fremdquelle zugeschrieben werden |

## Verfahren

[estimators.py](estimators.py) erweitert den früheren Vergleich von fünf Verfahren. Die unabhängigen Modelle verwenden float64, behalten alle Messpunkte und haben eigene Annahmekriterien. Sie führen **keinen Firmwarecode** aus und bilden dessen Puffer, Genauigkeit, Statuslogik und UART-Protokoll nicht nach. Der separate [C++-Vergleich](embedded/README.de.md) führt die eingebettete Implementierung aus.

Fenster brauchen endliche Werte, streng steigende Zeitstempel und eine Spanne von 12 ± 0,15 s. Der letzte Wert darf höchstens 0,15 s alt sein. Zulässig sind Abstände von 0,01–0,15 s und im Mittel mindestens 8 Hz. Verfahren mit gleichmäßigem Raster interpolieren linear und ziehen danach eine Gerade ab. Das Suchband umfasst 0,34–1,40 Hz. Jede Schätzung muss bei einer gemeinsamen ungewichteten Anpassung von Gerade und Sinus auf den Empfangszeiten mindestens 40 % der nach Abzug der Geraden verbleibenden Energie erklären und mindestens 0,08 Amplitude aufweisen. Diese frei gewählten Simulationsschwellen begünstigen sinusförmige Modelle. Verworfene Werte bleiben fehlend.

| Verfahren | Rechnung |
| --- | --- |
| `hann_grid`, `hann_peak` | Direkte Fourier-Beträge im 0,02-Hz-Raster mit symmetrischem Hann-Fenster. Das zweite Verfahren interpoliert eine Parabel um das lokale Maximum |
| `time_fit`, `hann_fit` | Gemeinsame Anpassung von Konstante, Trend, Sinus und Kosinus auf Empfangszeiten. Verfeinerung um ±0,02 Hz um das grobe Maximum an 21 Punkten mit Interpolation. Das zweite Verfahren gewichtet die Fehlerquadrate mit Hann |
| `two_halves` | Zwei Hann-gewichtete Anpassungen innerhalb ±0,085 Hz, von den Mittelpunkten beider Hälften zum letzten Messpunkt extrapoliert |
| `kaiser`, `blackman_harris`, `multitaper` | Interpoliertes Maximum mit Kaiser β = 6, viergliedrigem Blackman-Harris-Fenster oder gemittelter Leistung der ersten drei orthonormalen [DPSS-Fenster](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.windows.dpss.html) mit NW = 2 |
| `autocorrelation` | Normierung jeder Verzögerung über die Normen der überlappenden Vektoren. Bestes lokales Maximum mindestens 0,55. Interpolation des ersten höchstens 0,08 darunterliegenden Maximums |
| `kalman` | Angenommene Hann-Maxima mit konstanter Änderungsrate der Frequenz verfolgen, Messung σ = 0,01 Hz, Beschleunigung σ = 0,003 Hz/s². Erneute Güteprüfung. Fehlende Werte oder Abstände über 2,5 s setzen den Zustand zurück |
| `morlet` | Ein Morlet-ähnlicher Ausschnitt aus der verfügbaren Historie. Gaußhülle mit Zentrum 2,5 s vor Ende und σ = 0,8/f, auf die Fenstersumme normiert |
| `music`, `esprit` | Zweidimensionaler Signalunterraum aus einer Verzögerungseinbettung über 2,5 s. Einen Sinus per Spektralsuche oder Verschiebungsinvarianz schätzen |
| `vmd` | [Variational Mode Decomposition](https://ww3.math.ucla.edu/camreport/cam13-22.pdf), Gleichungen 29–30 auf Hz umgerechnet, drei Moden auf gespiegeltem Signal, duale Schrittweite null, höchstens 40 Durchläufe. Energiereichstes Zentrum im Suchband wählen |

Vor einer Firmwareentscheidung die Schwellen festlegen und mit zurückgehaltenen Startwerten sowie mechanischen Zielen mit unabhängiger Zeitreferenz wiederholen. Zwei bewegte Reflektoren, leere Szenen, Mehrwegeausbreitung und gemessene Abtastlücken einbeziehen. Wiederanlaufzeit, veraltete Ausgaben, Speicher und Laufzeit auf dem echten Board erfassen. Fehlende Werte dürfen dabei nie durch Vorhersagen ersetzt werden. Die Versuche belegen keine Eignung zur sicherheitskritischen oder medizinischen Überwachung.
