# Welche Referenz passt zur gemeldeten Frequenz?

[Labordatensätze und HA-Empfang synchronisieren](lab-capture.de.md)

[English](source-metrics.md) · [Prüfstand](README.de.md) · [Lab Record](../docs/development/radar-lab.de.md)

Verwende zwei unabhängig angetriebene mechanische Reflektoren an einem isolierten Prüfstand. Ein Messwert von 72 Zyklen/min passt zu einem Ziel mit 72 Zyklen/min. Er passt auch zur zweiten Harmonischen eines zweiten Reflektors mit 36 Zyklen/min. Aus der Übereinstimmung allein lässt sich die Quelle nicht bestimmen ([#25](https://github.com/Puma7/HACheckBaby/issues/25), [#82](https://github.com/Puma7/HACheckBaby/issues/82)).

## Künstliches Beispiel wiederholen

Führe die folgenden Befehle im Projektverzeichnis mit Python 3 aus. Die Standardbibliothek genügt.

```sh
python hardware/source_metrics.py hardware/fixtures/source_reference.csv hardware/fixtures/source_observed.csv --tick-ms 2000 --rival-harmonics
python -m unittest discover -s hardware
```

[Referenz](fixtures/source_reference.csv) und [Beobachtungen](fixtures/source_observed.csv) sind künstlich. Die JSON-Ausgabe enthält Summen und einzelne Zeitabschnitte. Jeder geplante Messzeitpunkt fällt in genau eine Kategorie. Das Beispiel umfasst neun Zeitpunkte. Die technische Toleranz beträgt ±2 Zyklen/min einschließlich der Grenzen.

| Kategorie | Anzahl | Bedeutung |
| --- | ---: | --- |
| `matched` | 1 | Passt unter den geprüften Frequenzen nur zum Ziel |
| `rival` | 2 | Passt zur Grundfrequenz des zweiten Reflektors und verfehlt das Ziel |
| `rival_harmonic` | 1 | Passt zu einer Harmonischen des zweiten Reflektors und verfehlt beide Grundfrequenzen |
| `ambiguous` | 2 | Passt zum Ziel und zu einer Frequenz des zweiten Reflektors |
| `neither` | 1 | Keine Übereinstimmung, auch bei jeder Frequenzmeldung im beidseitigen Stillstand |
| `withheld` | 1 | Messwert ausdrücklich verworfen |
| `missing` | 1 | Kein Datensatz zum geplanten Messzeitpunkt |

Ohne `--rival-harmonics` prüft das Programm nur die Grundfrequenzen. Die beiden mehrdeutigen Werte nach 6 und 8 Sekunden zählen dann als Treffer. Nach 10 Sekunden steht das Ziel still und 72 fällt unter `neither`. Die Option berücksichtigt zusätzlich die zweite, dritte und vierte Harmonische des zweiten Reflektors. Lege die Auswahl vor der Auswertung fest. Für einen sekundären Kanal gilt sein unabhängiger Oszillator als Ziel und der primäre Oszillator als konkurrierende Quelle.

## Synchronisierte Messung vorbereiten

1. Miss beide Reflektoren unabhängig. Prüfe Zeitversatz und Drift vor und nach jedem Lauf. Verwirf Läufe mit fehlenden Referenzen oder unsicherer zeitlicher Zuordnung. Markiere Abschnitte konstanter Frequenz vor der Sichtung der Schätzwerte. Prüfe Stopps, gleiche und leicht verschiedene Frequenzen. Protokolliere beide Antriebe, Geometrie, Firmwareversionen und Erfassungsverzögerungen.
2. Setze den ersten geplanten Messzeitpunkt auf null. Nutze ganzzahlige Millisekunden. Die Referenzspalten heißen `start_ms,end_ms,target_cpm,rival_cpm`. Die Intervalle schließen lückenlos aneinander an und umfassen ihren Anfang, aber nicht ihr Ende. Nutze positive Dezimalzahlen mit Punkt in Zyklen/min oder `none` bei nachgewiesen fehlender periodischer Bewegung. Unbekannte Bewegung macht die Referenz ungültig.
3. Nutze pro Verfahren und Konfiguration eine Datei mit den Spalten `at_ms,rate_cpm`. Ordne jede Auswertung über unabhängig synchronisierte Zeitstempel und Datensatznummern ihrem geplanten Zeitpunkt zu. Bewahre die tatsächlichen Zeitstempel separat auf. Prüfe die Messzeit an den Intervallgrenzen und verwerfe fehlerhaft zugeordnete Aufzeichnungen. Verwende streng aufsteigende Vielfache von `--tick-ms`. Trage eine positive Frequenz oder bei ausdrücklicher Ablehnung `withheld` ein. Lasse fehlende Zeilen aus. Schreibe alte Werte niemals fort. Zustandsänderungen in Home Assistant allein reichen weder zur Bestimmung des Messtakts noch zur Unterscheidung fehlender und verworfener Werte.

Prüfe die einzelnen Abschnitte besonders nach dem Stopp eines Antriebs. Mehrere Meldungen können auf denselben Signalabschnitten beruhen. Die Zähler beschreiben die Aufzeichnung und liefern keinen klinischen Nachweis oder Beleg für die Zuverlässigkeit der Hardware.
