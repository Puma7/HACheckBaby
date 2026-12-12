# Korrigiert die geschätzte Zentrierung verdoppelte Frequenzen bei 110°?

[English](CENTER.md) · [Ergebnisse](center.csv) · [Programm](center.py) · [Ausgangsversuch](README.de.md)

Im Ausgangsversuch traten Verdopplungen bei 110° auf. Die Zentrierung wurde damals nur bei 120° geprüft. Für diesen **ergänzenden Versuch** wählten wir deshalb nachträglich 110°. Der [Code stand fest](https://github.com/Puma7/HACheckBaby/commit/108be9b9986ede6b7acd282e256ed8d2a81b6373), bevor wir neue Zufallsindizes von 16000 bis 16023 prüften.

**Bei 110° und 1,4 rad wurde jede verdoppelte Schätzung nach der Zentrierung im selben Datensatz zu einem Treffer der Grundfrequenz.** Über beide Rauschstärken geschah dies 40-mal bei der adaptiven Auswahl und 44-mal bei E. Beide Verfahren verbesserten sich von 0/96 auf 96/96 Treffer einschließlich 52 zuvor abgelehnter Fenster.

| Phasenamplitude | Rauschen | Statischer Anteil | Treffer adaptiv, ursprünglich → zentriert | Treffer E, ursprünglich → zentriert |
| --- | ---: | --- | ---: | ---: |
| 1,4 rad | 0,006 | Ja | 0 → 48 | 0 → 48 |
| 1,4 rad | 0,06 | Ja | 0 → 48 | 0 → 48 |
| 0,25 rad | 0,006 | Ja | 0 → 48 | 0 → 48 |
| 0,25 rad | 0,06 | Ja | 0 → 0 | 0 → 0 |
| 0,25 rad | 0,06 | Nein | 44 → 0 | 47 → 0 |

Jede Zeile umfasst 48 gepaarte Datensätze. Bei den übrigen direkten Bewegungskontrollen blieben alle 48 Treffer je Bedingung erhalten. Bei einem kurzen Kreisbogen und stärkerem Rauschen verwarf der native Prozessor nach der Zentrierung alle 48 direkten Aufzeichnungen. Bei geringerem Rauschen lieferte der kurze Bogen nach der Zentrierung 48/48 Treffer, obwohl **alle 48 geschätzten Mittelpunkte um mehr als 0,1 Einheiten abwichen**. Die richtige Frequenz belegt keinen genauen Mittelpunkt. Alle Ruhekontrollen scheiterten an der vorgelagerten Freigabe, auch jene mit Überschreitungen der Winkelgrenze nach der Korrektur. Damit scheidet eine bedingungslose Zentrierung aus.

## Gepaarte Kontrollen

Jede Aufzeichnung von 12 s modelliert einen Zeiger der Länge 1 mit 36 Zyklen/min und 1,4 rad oder 0,25 rad Phasenamplitude oder mit konstantem Phasenwinkel null. Die unabhängigen gaußschen Rauschanteile von I und Q haben je 0,006 oder 0,06 Standardabweichung. Pro Index und Abtastrate verwenden alle Bedingungen dasselbe normierte Rauschen, dieselbe Startphase und dieselben zeitlichen Schwankungen (±0,085 Abtastintervalle). Im Reflexionsfall kommt ein konstanter komplexer Versatz der Länge 2 bei 110° hinzu. Für beide Geometrien vergleichen wir die ursprüngliche Phase mit der Phase nach einer [algebraischen Kreisanpassung](../physics/run.py) über die gesamte Aufzeichnung. Der wahre Versatz geht nicht in die Anpassung ein.

24 Indizes × 2 Abtastraten (10 und 25 Hz) × 3 Amplituden × 2 Rauschstärken × 2 Geometrien × 2 Vorverarbeitungen ergeben 1.152 gepaarte Datensätze. Die Anpassung entfernt konstruktionsbedingt eine konstante Verschiebung. Das Programm prüft, dass die korrigierten komplexen Messpunkte beider Geometrien bis auf 10⁻⁹ übereinstimmen. Diese Paare als unabhängige Erfolge zu zählen würde die Aussagekraft überschätzen. Beide Varianten entfernen Phasensprünge an der Winkelgrenze vor der gemeinsamen C++-Freigabe und dem [R2-Replay](../adaptive/run.py).

- Jede Zeile teilt 48 Datensätze in native Ablehnungen, zusätzliche Auslassungen des Verfahrens und Ausgaben auf. Ausgaben passen zu 36/min, zu 72/min oder fallen unter `other`. Die Toleranz beträgt ±2/min plus 0,00001 für Rundung. Bei den Ruhekontrollen zählt jede Ausgabe unter `other` und zusätzlich unter `control_reports`.
- Änderungen beziehen sich paarweise auf die unkorrigierten Daten desselben Verfahrens und derselben Geometrie. `double_to_hit` verlangt eine verdoppelte Frequenz vor und einen Treffer der Grundfrequenz nach der Korrektur im selben Datensatz. `double_to_withheld` zählt stattdessen Auslassungen.
- `phase_wraps` zählt Datensätze mit Überschreitung der Winkelgrenze vor der Entfaltung. `center_error_gt_0_1` zählt geschätzte Mittelpunkte mit mehr als 0,1 Einheiten Abstand zum wahren Versatz. Dieser Vergleich nutzt die bekannte Simulationsvorgabe erst nach der Anpassung.

~~~sh
python -m unittest discover -s research -p test_center.py
python research/campaign/interference/center.py --quick
python research/campaign/interference/center.py --out center.csv
~~~

Im Projektverzeichnis mit der [R2-Umgebung](../adaptive/README.de.md) und neuem Dateinamen ausführen. Der Kurztest nutzt Index 16100. Das Modell einer einzelnen Messzelle lässt konkurrierende bewegte Reflektoren und Geometrieänderungen aus. Der Versuch setzt künstliche I/Q-Daten voraus. Verfügbarkeit und Leistung auf dem Gerät sind ungeprüft.
