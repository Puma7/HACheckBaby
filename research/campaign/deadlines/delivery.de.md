# Wie alt ist der R4-Wert bei Empfang?

[English](delivery.md) · [Ergebnisse](delivery.csv) · [Fristen](README.de.md) · [Prüfprotokoll](../../../hardware/lab-capture.de.md)

**Synthetische Vergleichsdaten aus Alpha 5.** Wir bewerten dieselben Schätzungen bei Veröffentlichung auf dem Controller und erneut nach angenommenen 500 ms Übertragung. Der erneute Hostlauf mit Alpha 6 lieferte für beide Sätze bytegleiche Detaildaten (82.944 Zeilen einschließlich der 10-Hz-Vergleiche des ersten Satzes). Die neuen Abbruchfälle bei UART-Stau und während der Veröffentlichung werden separat im Adaptertest geprüft. Laufzeit auf dem C6 und HA-Verzögerung bleiben offen.

| 25 Hz, 10 ms Schleifenabstand | R2 | R4 |
|---|---:|---:|
| Fertige Auswertungen je Modus | 7.394 | 7.394 |
| Gemeldete Raten | 7.094 | 7.002 |
| Ziel bei Messung aktiv, bei Veröffentlichung aus, Rate gemeldet | 0 | 237 |
| Ziel bei Messung aktiv, bei simuliertem Empfang aus, Rate gemeldet | 178 | 493 |
| Rate nach einfachem Stopp zum Messtermin bei 16 s | 207/267 | 177/267 |
| Zieltreffer nach einem Sprung zum Messtermin bei 16 s | 20/288 | 138/288 |

Je Modus gab es 10.368 Termine, davon 2.974 ohne zugelassenen Eingang. Die beiden Verzögerungsszenarien überschneiden sich. Die Zahl der Wechsel von aktiv zu aus mit gemeldeter Rate (`active_to_off_report`) ist eine Teilmenge aller Raten bei fehlendem Ziel (`report_while_off`). Die Teilgruppen bei 16 s umfassen Stopps mit und ohne Rauschen sowie normale, schwache und kombinierte Sprünge. Als Treffer zählen nur Werte innerhalb von ±2 Zyklen/min um das Ziel ohne passenden Rivalen. Auch eine Fremdquelle kann eine Rate erzeugen. Mehrere Fenster und Zeitpläne nutzen dieselben Signale.

## Wiederholung

Python mit NumPy 2 und einen neuen Ausgabepfad verwenden. Einen Befehl auswählen. Der erste prüft die beiden archivierten Detaildateien per SHA-256. Der zweite benötigt die vollständige Git-Historie und C++17. Er entpackt Commit `f3fe007` in ein temporäres Verzeichnis, startet `run.py --replication` für 44000–44031 und spielt 45000–45063 bei 25 Hz durch. Die Tabelle enthält ausschließlich 25-Hz-Zeilen. Beide Sätze verwenden 18 Szenarien und sechs Termine pro Verlauf. Rundungsunterschiede können das Ergebnis beim Neubau beeinflussen.

~~~sh
python research/campaign/deadlines/delivery.py --archive esphome/dist/CheckBaby-Alpha5-Pruefdaten.zip --out archived.csv
python research/campaign/deadlines/delivery.py --replay --out replay.csv
~~~

Am Prüfstand die Zeiten der letzten Probe, der Veröffentlichung und des ersten HA-Empfangs getrennt erfassen. Mit unabhängigen Bewegungsreferenzen abgleichen. Auch ein rechtzeitiger Wert kann eine bereits gestoppte Quelle beschreiben.
