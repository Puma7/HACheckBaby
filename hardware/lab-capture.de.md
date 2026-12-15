# Zwei Antriebe, Controller und Home Assistant zeitlich abgleichen

[English](lab-capture.md) · [Prüfstand](README.de.md) · [Lab Record v1/v2](../docs/development/radar-lab.de.md) · [R5](../research/campaign/r5/README.de.md)

Das [Auswerteprogramm](lab_capture.py) verbindet vier lokale CSV-Dateien **einer Sitzung**. Es trennt fünf Fragen. Bewegte sich das Ziel? Gab es einen Heartbeat? Wurde eine neue Diagnose fertig? Enthielt sie eine Frequenz? Wann kam genau dieser Datensatz in Home Assistant an?

## Trockenlauf

Ab Projektverzeichnis mit Python ab 3.10, ohne zusätzliche Pakete.

~~~sh
python hardware/lab_capture.py hardware/fixtures/r5-synthetic --first-ms 2000 --tick-ms 2000 --uncertainty-ms 2 --max-drift-ppm 100 --deadline-ms 500
python -m unittest discover -s hardware
~~~

Die [Beispieldaten](fixtures/r5-synthetic/) stammen aus dem [simulierten Adapterlauf](../research/campaign/r5/example.py). Empfang, Lücken und Verzögerungen sind künstlich. Von 13 Terminen liefern acht eine neue Diagnose. Dreimal wartet der Controller, einmal fehlt der Heartbeat und einmal steht noch eine frühere Diagnose im Protokoll. Sechs neue Diagnosen kommen rechtzeitig an, eine verspätet und eine gar nicht. Eine Wiederholung und eine vertauschte Reihenfolge sind gesondert sichtbar. Bei Verfahren E sind vor dem Stopp alle drei Ausgaben mehrdeutig. Nach dem Stopp passen zwei Werte zur zweiten Quelle, einer zu keiner und zwei werden ausdrücklich ausgelassen.

## Messung vorbereiten

1. Zwei unabhängige mechanische Reflektoren am isolierten Prüfstand verwenden. Für beide die **tatsächliche Bewegung** mit getrennten Referenzsensoren messen. Sollwerte der Antriebe genügen nicht. Keine Versuche an Menschen. Gerät und Testempfänger von produktiven Alarmen trennen.
2. Firmwareversionen, Geometrie, Quellenabstand, Amplitude, Kanal, Einstellungen, UART-Empfangszeiten, verworfene Pakete und Zeitbasis festhalten. Je Durchlauf bei konstanter Konfiguration bleiben. Nach Neustart oder Profilwechsel eine neue Sitzung beginnen.
3. Jeweils zuerst nur das Ziel bewegen, dann beide Antriebe mit gleichem Takt sowie +3 und +12 Zyklen/min Abstand. Einzeln stoppen, die jeweils andere Quelle fortsetzen und Rollen tauschen. Einen Stillstand an der letzten Position, eine Pause von sechs Sekunden mit Wiederanlauf und eine vollständig ruhende Kontrolle vorsehen. Nach einem Stopp mindestens bis 42 s seit Laufbeginn wie in R5 beobachten. Eingriff bei 14,2–15,8 s verschieben. Auch späte Rückkehr und fehlende Diagnosen protokollieren.
4. Eine gemeinsame Zeitbasis für Referenzmessungen und HA-Empfang herstellen. Controller und Prüfstand über unabhängige gemeinsame Zeitmarken am Anfang, dazwischen und am Ende abgleichen. Messunsicherheit und zulässige Drift vorab festlegen. Die Beispielgrenzen sind technische Testwerte. Die Software kann die Güte der Zeitmarken nicht unabhängig belegen.

## Eingabedateien

UTF-8, Komma als Trennzeichen, Dezimalpunkt, ganzzahlige Millisekunden. Den vollständigen v1- oder v2-Text als ein CSV-Feld in doppelte Anführungszeichen setzen. Die [vier Beispieldateien](fixtures/r5-synthetic/) zeigen den Aufbau.

| Datei und Kopfzeile | Herkunft und Bedeutung |
| --- | --- |
| [reference.csv](fixtures/r5-synthetic/reference.csv) · `start_ms,end_ms,target_cpm,rival_cpm` | Lückenlose, vorab markierte Abschnitte ab null auf der Prüfstandsuhr, Anfang inklusive und Ende exklusiv. Positive Frequenz oder `none` für nachgewiesenen Stillstand. Unbekannte Referenz macht die Messung unbrauchbar. |
| [sync.csv](fixtures/r5-synthetic/sync.csv) · `controller_ms,bench_ms` | Mindestens drei steigende Paare. Anfang und Ende bestimmen die lineare Abbildung. Zwischenmarken kontrollieren die Abweichung. Keine Hochrechnung außerhalb des erfassten Zeitraums. |
| [ticks.csv](fixtures/r5-synthetic/ticks.csv) · `at_ms,id,controller_ms,published_ms,state` | Geplanter Termin auf der Prüfstandsuhr, tatsächliche Heartbeat-ID und Controllerzeit beim Heartbeat. Danach ursprüngliche Veröffentlichungszeit auf der Controlleruhr und Datensatz. Bei altem Datensatz ursprüngliche Zeit beibehalten. Bei `waiting`, `off` oder leerem Zustand die Veröffentlichungszeit leer lassen. Ohne Heartbeat die Zeile auslassen. |
| [arrivals.csv](fixtures/r5-synthetic/arrivals.csv) · `received_ms,state` | Empfangszeit auf der Prüfstandsuhr und unveränderter Text derselben HA-Entität in Empfangsreihenfolge. Ausbleibende Meldungen nicht ergänzen. |

Bei Alpha 3 die **Lab Tick**-Ereignisse mit `t1,id,controller_ms` separat aufzeichnen. Nur für R2 und R4 enthält der v2-Datensatz zusätzlich R2, R4, controller_ms und published_ms. Der Auswerter prüft diese Zeiten gegen die CSV und wertet die aktiven Methoden aus. published_ms bezeichnet die Erstellung des Datensatzes vor der Übertragung. Die unabhängige Uhr und Zeitmarken bleiben erforderlich.

Ein gewöhnlicher HA-Verlauf allein liefert die erforderlichen Controllerzeitpunkte nicht. Dafür braucht es ein unabhängiges Protokoll der Heartbeats und Veröffentlichungen am Prüfstand. Der Auswerter startet keine Aufzeichnung und schreibt nichts auf das Gerät. Der v1-Text enthält weder Rohphase noch eine sichere Kennzeichnung des ausgewählten Phasenkanals. Für R2, R4 und R5 zusätzlich die exakten Eingangsdaten mit Kanal und Zeitstempeln sichern. Aus dem v1-Text allein werden nur A bis E bewertet.

## Auswertung lesen

- `--first-ms` und `--tick-ms` definieren das Raster bis zum Ende der Referenz. `--uncertainty-ms` begrenzt die Abweichung der Zwischenmarken und schützt die Zuordnung an Intervallgrenzen. `--max-drift-ppm` gilt für die Steigung zwischen Anfang und Ende. Bei widersprüchlichen Kennungen, nicht zuordenbarem HA-Text oder unsicherer Referenzgrenze bricht die Auswertung ab.
- Die Zuordnung verwendet die Zeit der letzten Probe aus dem Datensatz. Die Frist `--deadline-ms` läuft von dieser Probe bis zum ersten Empfang. `transport_ms` beginnt erst bei Veröffentlichung. Innerhalb der Messunsicherheit bleibt die Fristeinhaltung offen. `arrived_after_segment` markiert späte Ankunft nach einem Referenzwechsel. Die Ausgabe zählt weiterhin zum ursprünglichen Abschnitt.
- `totals` und `segments` unterscheiden fehlenden Heartbeat, fehlenden Datensatz, Warten, ausgeschaltetes Labor, alten Datensatz, deaktiviertes Verfahren und ausdrückliche Auslassung. `reports_after_withholding` zählt die erste erneute Frequenz nach einer oder mehreren ausdrücklichen Auslassungen innerhalb desselben Abschnitts. Eine Lücke allein belegt keine Rücknahme. `last_report_offset_ms` ist der Abstand der letzten gemeldeten Probe zum Abschnittsanfang.
- Die [Zuordnung zu beiden Referenzen](source-metrics.de.md) verwendet ±2 Zyklen/min. Mit `--rival-harmonics` zählen zusätzlich die zweite bis vierte Harmonische der Konkurrenz. Vorab festlegen. Numerische Treffer und vollständige Protokolle belegen keine eindeutige Herkunft oder reale Alarmzeit.
