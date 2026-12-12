# R2-Versuchsplan zur Kombination von lokalen Zyklen und Firmware-Schätzungen

[English](PLAN.md) · [R1](../README.de.md) · [Ausgangsstand](https://github.com/Puma7/HACheckBaby/tree/48885b016b81b3af20ab34f685cdaff48b18999c)

Lässt sich die lokale Periodendauer bei wandernder Nulllinie zuverlässiger schätzen, wenn man Phasenversatz, Drift und Schwingung gemeinsam anpasst? Kann bei widersprüchlichen Ergebnissen aus Nulldurchgängen und lokaler Phase die Firmware-Methode E helfen? Alle Eingaben sind synthetisch. Geräte, Home Assistant und Alarme bleiben unverändert.

## Festlegungen vor der Auswertung

- Das UART-Replay aus R1, die Freigabe durch den nativen Prozessor und das ausgewählte Ende der Gesamtphase bleiben gleich. Die Versuche kombinieren 10 und 25 Hz mit den Entwicklungsindizes 9100–9107, den Prüfindizes 10000–10031 und den Kurztestindizes 9200–9201. Vor dem Prüflauf wird der Kandidat als Commit festgehalten. Die Entwicklung wird getrennt ausgewertet.
- Zu den dreizehn Szenen der lokalen Zyklen gehören der späte Frequenzsprung, sich kreuzende Quellen, ein identisches Fremdsignal, Pause, Rauschen und eine Datenlücke. Hinzu kommen eine anhaltende schwache Bewegung, ein fester Reflektor und ein Störimpuls nach dem Stopp. Jede Szene läuft ohne Zusatz sowie mit allen vier Kombinationen aus ±0,35 rad Versatz und ±0,035 rad/s Drift. Das sind technische Belastungsfälle.
- Verglichen werden E, E mit derselben Prüfung auf aktuelle Bewegung wie bei der adaptiven Auswahl, Nulldurchgänge nach linearem Abzug wie in R1, Nulldurchgänge nach gemeinsamer Anpassung, die lokale Übereinstimmung allein und die adaptive Auswahl mit Rückgriff auf E. Kein Schätzer erhält Szene, Zufallsindex oder Sollwert. Kurze Fenster und Auslassungen zählen im Nenner mit.
- Hauptmaß sind Treffer innerhalb ±2 Zyklen/min um die momentane Endfrequenz über **alle Zielfenster**. Ausgewiesen werden paarweise Gewinne und Verluste gegenüber E und der R1-Geraden, falsche Schätzungen, Auslassungen sowie mittlerer absoluter Fehler und 95. Perzentil nach Rang für ausgegebene Werte. Beim Bootstrap bleiben alle Bedingungen, Raten und Szenen eines Prüfindex zusammen. Kontrollausgaben werden je Szene getrennt. Eine Auslassung belegt keine Ruhe.
- Beim identischen Fremdsignal müssen alle Entscheidungen denen bei konstanter Zielbewegung entsprechen. Eine Zuordnung der Quelle ist daraus nicht möglich. Ausgaben bei Störungen und Rauschen und Verluste bei schwacher Bewegung werden dokumentiert. Die Prüfdaten bestimmen keine Schwellenwerte.

Ein einzelner Endpunkt belegt weder Wiederanlaufzeiten noch Messgenauigkeit, Quellenzuordnung oder physische Alarmzustellung. Für den Zwei-Quellen-Prüfstand sollen die Zeiten von Referenz und Messung erhalten bleiben und fehlende Ausgaben gesondert gezählt werden.
