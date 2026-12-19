# Erster MR60BHA2-Lauf auf dem XIAO ESP32-C6

[English](first-run.md) · [Leeres Protokoll](first-run.csv) · [USB und Wiederherstellung](../docs/development/ota-and-runtime.de.md)

**Nur am isolierten mechanischen Prüfstand.** Gerät fern von Kindern und getrennt von Alarmwegen betreiben. Keine Versuche an Menschen. Die hier beschriebenen Prüfungen stehen noch aus. Ein stabiler Lauf belegt weder Sicherheit noch Eignung zur Überwachung.

## Start bei ausgeschaltetem Labor prüfen

1. **Controller Firmware** muss nach der ersten Aktualisierung `0.1.0-alpha.6` anzeigen. **Radar Firmware** separat notieren. **Lab Algorithms** muss auf **Off** starten und **Calibration Rejected** aus sein. Wirksames Profil und Zone mit der Testkonfiguration vergleichen.
2. **Heartbeat** mehrere Minuten im erwarteten 2-s-Takt beobachten. Frische UART-Daten, **Vital Source**, **Vital Quality** und **Vital Status** separat prüfen. Der Heartbeat allein zeigt nur die Veröffentlichung durch den Controller. Zählerstände zu Beginn festhalten. Beim Start können bereits gepufferte UART-Daten verworfen werden. Weitere Anstiege untersuchen.
3. Nach stabilem Start einen geplanten Neustart protokollieren. Erneut **Off** und frische Daten prüfen. Nach jedem Neustart oder Einstellungswechsel eine neue Sitzung beginnen. Zähler und Extremwerte beginnen beim Neustart von vorn und können mehrere Modi umfassen.

## Über die Fortsetzung entscheiden

Die vorläufigen [Prüfkriterien](../docs/development/radar-validation.de.md) gelten während des gesamten Laufs. Bei einem der folgenden Befunde **anhalten**, Messwerte und letzte **Lab Snapshot ID** sichern, falls erreichbar auf **Off** stellen und vor der Fortsetzung die Ursache klären.

- Unerwarteter Neustart, fehlender oder verspäteter Heartbeat, veraltete Eingangsdaten, abgelehnte Kalibrierung oder Anstieg von **UART Discard Events**, **UART Checksum Errors**, **Invalid Frames** oder **Lab Missed Deadlines** unter Normallast. Eine Blockade kann zugleich eine Verwerfung und eine verpasste Frist auslösen. Beide Zähler festhalten.
- **Minimum Loop Stack Free** unter 4.096 Byte.
- **Maximum UART Service Gap** in ms oder **Maximum DSP Evaluation** in µs erreicht den kürzesten unabhängig beobachteten Abstand zwischen Phasenmeldungen. Einheiten vorher umrechnen. Beispielsweise entsprechen 40 ms genau 40.000 µs. Die mittlere **Phase Frame Rate** liefert dieses Minimum nicht.

Ohne unabhängige Zeitmessung und gemessene Zielbewegung gilt der Lauf **nur als Beobachtung**. Unbekannte Felder leer lassen. Zeitverhalten und Genauigkeit bleiben ungeprüft.

## Vergleich und Belastung

Denselben Ablauf in **Off**, **All**, **R2** und zuletzt **R4** wiederholen. Erst nach stabilem Lauf weitergehen. Mit dem Band **Infant (20-90/min)**, 12 s Fenster, 0,02 Hz Suchradius und 0,50 Mindestanpassung beginnen. Vor der Wertung ein vollständiges stabiles Fenster abwarten. Erst 42, dann 50 Zyklen/min, schwache Bewegung, Stopp, Wiederanlauf und leeren Aufbau prüfen. Stopp mit einer unabhängigen Quelle bei 45 Zyklen/min wiederholen. Nachlaufende Raten festhalten. Zwischen `waiting`, zurückgehaltener Rate, verpasster Frist und fehlendem HA-Empfang unterscheiden. Keine Schwellen absenken, um eine Rate zu erhalten.

Nach stabilem Kurztest mindestens 24 h bei der höchsten beobachteten Datenrate mit Protokollierung, weiteren Sensoren und geplanten WLAN-Neuverbindungen prüfen. Ausfälle markieren und erneute Erfassung kontrollieren. Gezielte Überlast separat erfassen. Controllerprotokolle auch bei Verbindungsabbrüchen sichern.

In der [CSV](first-run.csv) lokal eine Zeile beim Start, bei jedem Wechsel oder auffälligen Ereignis und am Ende erfassen. Absolute Zählerstände, UTC-Zeit und `observe` (beobachten), `stop` (anhalten) oder `continue` (fortsetzen) eintragen. Aufbau, Einstellungen und Grund notieren. Für den Vergleich von **Lab Tick**, **Lab Record**, Referenzbewegung und HA-Empfang sind zusätzlich die [vier synchronisierten Messdateien](lab-capture.de.md) erforderlich.
