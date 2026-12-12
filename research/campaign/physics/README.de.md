# Wenn eine Reflexion die scheinbare Frequenz verdoppelt

[English](README.md) · [Versuchsprogramm](run.py) · [Alle Ergebnisse](results.csv)

Im künstlichen Fall `clutter_2_120` erzeugt eine **unbewegte** Reflexion aus einer einfachen sinusförmigen Auslenkung einen Phasenverlauf, in dem die doppelte Frequenz überwiegt. Beide Verfahren mit Phasendifferenzen meldeten in **32 von 32 Fenstern** die doppelte Rate. Selbst der kleinste Betrag des komplexen Signals blieb durchgehend über 0,10. Ein starker Empfang und zwei übereinstimmende Schätzer können also gemeinsam täuschen.

Das Rechenbeispiel fasst alle Reflexionen in einer einzigen Entfernungszelle zusammen und setzt idealen Zugriff auf komplexe I/Q-Werte voraus. UART-Kanal, Verstärkung, Antialiasfilter, Zielverfolgung, Takt und Phasenberechnung des MR60BHA2 liegen außerhalb des Modells. Ob das Gerät diese I/Q-Daten liefert oder der Effekt die interne Verarbeitung übersteht, ist damit ungeklärt. Der Versuch verwendet weder Menschen noch Aufnahmen, Firmware oder medizinische Zielgrößen.

## Reproduktion

Ab dem Projektverzeichnis mit Python und NumPy 2.x ausführen. Der Referenzlauf verwendete Python 3.12.6 und NumPy 2.2.0 unter Windows.

~~~sh
python research/campaign/physics/run.py --quick
python research/campaign/physics/run.py
python research/campaign/physics/run.py --out physics-new.csv
~~~

Beide Läufe prüfen Wellenlänge, Phasenrekonstruktion, Kreisgeometrie, Aliasing, Übereinstimmung mit den [Schätzern für den Rechner](../../estimators.py) an Kontrollsignalen und ausgewählte Fehlerfälle. Der Kurztest verwendet Startwerte 0–1. Der Volltest nutzt 0–31 und umfasst 47 Fälle × 32 Fenster × 4 Verfahren = 6.016 Schätzungen. Nur `--out` erzeugt eine Ergebnisdatei und braucht dafür einen neuen Pfad. Rechenbibliotheken können Grenzentscheidungen beeinflussen.

## Physikalische Annahmen

Mit der [Lichtgeschwindigkeit im Vakuum](https://physics.nist.gov/cuu/Constants/Value/c.html) und einer angenommenen Trägerfrequenz von 60 GHz ergibt sich eine Wellenlänge von 4,99654 mm. Der Hin- und Rückweg bewirkt bei 1 mm radialer Verschiebung eine Phasenänderung von rund 2,515 rad. Wie im idealisierten [Modell mit komplexem Signal und statischem Versatz](https://pmc.ncbi.nlm.nih.gov/articles/PMC9781610/) werden die Zeiger **vor** der Winkelberechnung addiert.

$$
x(t)=a\sin(2\pi f t+\varphi),\qquad p(t)=4\pi x(t)/\lambda
$$

$$
z(t)=e^{i\beta}\!\left[e^{i p(t)\cos\theta}
 + C e^{i\chi}
 + M e^{-i(2\pi D + p(t-\tau)/2)}\right]+\eta(t).
$$

- Der direkte Zeiger hat Betrag eins. θ ist der Winkel zwischen Bewegungsrichtung und Sichtlinie. Standardwerte sind 0,30 mm Spitzenauslenkung a, θ = 0°, 12 s bei 20 Hz einschließlich beider Endpunkte. Jeder Startwert liefert eine gleichverteilte Frequenz zwischen 0,54 und 0,625 Hz (`tone_hz=0` in der CSV-Datei) und gleichverteilte Phasen φ und β für Bewegung und Rücksignal. Alle Verfahren erhalten dieselben Werte. Die Fälle verwenden dieselben Startwerte. Die Anordnung ist eine gezielte Parameterstudie.
- Die statische Reflexion hat den relativen Betrag C und Phasenversatz χ. Das optionale Echo hat Betrag M, einen zusätzlichen Weg von D Wellenlängen, die Verzögerung τ = Dλ/c und eine angenommene Projektion von −½. D = 32,25 ergibt gegenüber 32 einen zusätzlichen Viertelzyklus. Das Modell leitet keine Pfaddämpfung oder Antennencharakteristik ab. C und M variieren unabhängig von der Geometrie.
- Zu I und Q kommt unabhängiges Gaußrauschen (standardmäßig σ = 0,01). Beide werden auf Vielfache von 1/1024 gerundet, ohne Begrenzung. Einzelne Fälle ändern Winkel, Auslenkung, Abtastrate, Rauschen, Quantisierung, statischen Versatz oder Echo. Die Parameter stehen in der CSV-Datei.

Bei einem statischen Reflektor ohne Echo und θ = 0° ergibt sich am Ruhepunkt folgende Ableitung der gemessenen Phase.

$$
\left.\frac{d}{dp}\arg(e^{ip}+Ce^{i\chi})\right|_{p=0}
=\frac{1+C\cos\chi}{1+2C\cos\chi+C^2}.
$$

Bei C = 2 und χ = 120° verschwindet der Zähler, während der Nenner drei beträgt. Die erste verbleibende Änderung ist quadratisch. Aus einem Sinus entstehen ein Gleichanteil und die zweite Harmonische. Bei C = 1 und χ = 180° verschwindet hingegen der Nenner. Die beiden Fehlerfälle erfordern unterschiedliche Prüfungen.

## Paarweiser Vergleich

Die Tabelle zeigt **Fenster mit Ausgabe / Fenster mit absolutem Fehler über 3 Zyklen/min** bei jeweils 32 Fenstern. Der Grenzwert dient ausschließlich der Darstellung.

| Fall | Hann direkt | Hann mit Differenzen | Fit mit Differenzen | Kreisfit |
| --- | ---: | ---: | ---: | ---: |
| 0,30 mm, direkt | 29 / 0 | 32 / 0 | 32 / 0 | 32 / 0 |
| 0,30 mm, 85° | 0 / 0 | 0 / 0 | 0 / 0 | 7 / 0 |
| 1,80 mm, direkt | 0 / 0 | 32 / 0 | 32 / 0 | 32 / 0 |
| 2,25 mm, 1,15 Hz, Abtastrate 10 Hz | 6 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Gleiches Signal, Abtastrate 15 Hz | 6 / 0 | 32 / 0 | 32 / 0 | 32 / 0 |
| Statisch C = 2, χ = 120° | 31 / 31 | 32 / 32 | 32 / 32 | 32 / 0 |
| Echo M = 1, D = 32,5 | 31 / 0 | 0 / 0 | 0 / 0 | 32 / 0 |
| Rauschen σ = 0,20 | 25 / 0 | 32 / 0 | 32 / 0 | 8 / 0 |

1. `wrapped_hann` verwendet zur Kontrolle direkt den Winkelhauptwert für die interpolierte Hann-Maximumsuche. `increment_hann` summiert zuvor die Hauptwinkel aufeinanderfolgender Produkte `z[k] * conj(z[k−1])`. Beim idealen Einzelziel werden Phasensprünge dadurch aufgelöst, sofern die wahren Schritte betragsmäßig unter π bleiben. Eine radiale Verschiebung um λ/4 pro Abtastschritt erreicht diese Grenze. Rauschen und Auslöschung können das Modell früher scheitern lassen.
2. `increment_fit` verfeinert das grobe Hann-Maximum durch Anpassung von Trend, Sinus und Kosinus auf derselben aufsummierten Phase. Alle Verfahren verwenden das Suchband 0,34–1,40 Hz, mindestens 0,08 rad Amplitude und mindestens 0,40 erklärten Anteil aus dem Rechnervergleich. Die Schwellen sind Modellannahmen.
3. `circle_fit` schätzt zuerst per kleinster Quadrate einen Mittelpunkt mit I² + Q² = 2uI + 2vQ + b und zieht u + iv vor der gleichen Differenzrechnung ab. Bei unzureichendem Rang oder undefinierter Phase bleibt die Ausgabe aus. Das korrigiert im idealen I/Q-Signal eine konstante Verschiebung. Kurze verrauschte Kreisbögen verzerren die Schätzung. Im 120°-Fall sinkt der MAE von 35,19 auf 0,003 Zyklen/min, im stark verrauschten Fall die Abdeckung von 32/32 auf 8/32. In einer reinen Phasenspur fehlt der für diese Korrektur nötige Betrag.

## Was lässt sich beobachten?

Die Fremdquelle `impostor` wiederholt exakt die direkte Bewegung mit anderer Herkunft. Ein gleich großer, entgegengesetzter bewegter Zeiger in `cancel` liefert exakt dieselben Messpunkte wie `noise_only`. Der Fit mit Phasendifferenzen meldet 32/32 im ersten und 1/32 im zweiten Paar unabhängig von der Herkunft. Ein Störton von 9,5 Hz führt bei 10 Hz Abtastrate zu 32/32 Falschausgaben bei diesem Verfahren, gegenüber 0/32 bei 20 oder 25 Hz. Der Versuch setzt fehlende Vorfilterung voraus. Für physikalisch ununterscheidbare Quellen braucht es eine unabhängige Messung.

Die CSV-Spalte `reported` zählt alle endlichen Raten, `fp` die Ausgaben ohne vorgegebenes Ziel. MAE und P95 nach Nearest Rank gelten nur für Zielfenster mit Ausgabe in Zyklen/min. Leere Felder bedeuten undefinierte Werte. `shared` zählt gemeinsam angenommene Zielfenster für die jeweilige Methode und `increment_fit`. Die beiden folgenden MAE stehen in dieser Reihenfolge. `near_double` zählt Schätzungen innerhalb von 0,02 Hz um die doppelte Zielfrequenz. Die Fensterdiagnosen zählen Sprünge des Winkelhauptwerts über π, wahre direkte Phasenschritte ab π oder Beträge unter 0,10 (`wrap_windows`, `step_ge_pi`, `fade_windows`). Der wahre Schritt ist nur in der Simulation bekannt. Keine dieser Diagnosen beeinflusst die Entscheidung.

Als Nächstes einen mechanischen Oszillator mit unabhängiger Wegmessung prüfen und einen festen Reflektor zwischen den Versuchen um verschiedene Phasenversätze verschieben. Vor einer Änderung des Verfahrens messen, was am realen UART ankommt. Aus dieser Studie folgt keine Montage- oder Sicherheitsempfehlung.
