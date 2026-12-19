# CheckBaby 0.1.0-alpha.6 · USB-Prüffassung

Für das Seeed MR60BHA2-Kit mit **XIAO ESP32-C6, 4 MB**. Nur für einen isolierten mechanischen Prüfstand. Prüfe beide Platinenaufdrucke. Das Update betrifft ausschließlich den XIAO. Trenne das Testgerät von Alarmen. Kein Medizinprodukt. Kein Einsatz am Kind.

## Vorhandenes Gerät in Home Assistant

Im vollständigen Checkout erstellt `python esphome/ha_package.py` das separate Paket `esphome/dist/CheckBaby-ESPHome-HA-Alpha6.zip`. Vollständig entpacken und **Start.html** öffnen. Das Paket enthält die Anleitung, einen lokalen YAML-Export, die neun Komponentendateien, ein Werkzeug zum zweimaligen Lesen des eigenen 4-MB-Flashs und das leere Prüfprotokoll. Weder reale Zugangsdaten noch eine installierbare Binärdatei sind enthalten.

Bei einem Seeed-Werksgerät kann die Konfiguration im Device Builder fehlen. Den vorhandenen Hostnamen einschließlich eines eventuellen MAC-Suffixes einmal angeben. Vorhandene API-Schlüssel beibehalten. Nur bei bestätigter bisher unverschlüsselter API privat einen neuen Schlüssel erzeugen. Bei USB-Wechsel vom Werksstand die verschlüsselte OTA-Variante wählen. Den Eintrag MR60FDA2 V2.0 im von Seeed verlinkten Archiv nicht als MR60BHA2 behandeln. Zuerst Sicherung, Rückweg und Trennung von Alarmen prüfen. Das folgende alternative Kommandozeilenverfahren verwendet einen festen Knotennamen und OTA-Passwort.

## Vor dem Flashen

1. Sichere die funktionierende Konfiguration, Schlüssel und ein bekannt funktionierendes USB-Abbild für den Rückweg. Nutze ein Datenkabel. Schalte alte Geräte mit identischem Netzwerknamen aus.
2. Entpacke das vollständige Quellpaket in einen eigenen lokalen Ordner. Lass YAML und Komponenten zusammen. Öffne dort ein Terminal. Mit installiertem uv und Internetzugang kannst du den Build in einer isolierten Python-3.13-Umgebung ausführen. Alternativ verwende Python 3.13 mit ESPHome 2026.11.3 und ersetze jeweils den Teil vor `bench.py` durch `python`.
3. Prüfe die Quellen. Bei der Erstinstallation erzeugt der zweite Befehl eine **private** `secrets.yaml` und fragt die WLAN-Daten lokal ab. Bei einem vorhandenen Gerät überspringe `--init` und verwende die bisherigen fünf Werte für `wifi_ssid`, `wifi_password`, `api_encryption_key`, `ota_password` und `fallback_ap_password`. Bestehende Dateien werden nicht überschrieben.

~~~sh
uv run --no-project --python 3.13 bench.py --check
uv run --no-project --python 3.13 bench.py --init
uv run --no-project --python 3.13 --with esphome==2026.11.3 bench.py --build
~~~

4. **Bei jedem Fehler anhalten.** Der letzte Befehl validiert die YAML und kompiliert in einem neuen Verzeichnis. Nur nach Erfolg nennt er die neu erzeugte `private-build/<SHA256>/firmware.factory.bin`. Das Abbild enthält Zugangsdaten. Bewahre es privat auf. Ein Prüf-Build mit Testschlüsseln ist ungeeignet.
5. Installiere ausschließlich dieses vollständige Factory-Abbild über USB am überprüften XIAO, beispielsweise über [ESPHome Web](https://web.esphome.io/). Das Skript lädt nichts aufs Gerät. Kein Factory-Abbild per OTA installieren. Alternativ in ESPHome Device Builder YAML und `components/checkbaby_mr60bha2` gemeinsam einrichten, die fünf Secrets lokal hinterlegen, validieren, kompilieren und per USB installieren. Keine öffentlichen Testschlüssel verwenden.

## Erster Durchlauf

**Zuerst R2 mit den Referenzen A und E prüfen.** R4 erst ergänzen, sobald der Grundtest stabil ist. Bei 25 Hz und 10 ms Schleifenabstand hielt R4 in der Simulation alle 2.469 Fristen ein. Mit nur sieben statt acht Schritten pro Durchlauf verpasste R4 eine. Vergleiche bei Sprung und Stopp die Referenz sowohl zum Messzeitpunkt als auch bei der Ausgabe. Eine alte Rate kann nach dem Stopp noch erscheinen. Die Simulation bildet keine Rechenzeit auf dem C6 ab. Bei jedem Anstieg von **Lab Missed Deadlines** den Lauf beenden und die Parameter sowie die letzte Snapshot-ID sichern.

1. In Home Assistant das ESPHome-Gerät mit dem lokalen API-Schlüssel verbinden. **Controller Firmware** muss `0.1.0-alpha.6` zeigen. **Radar Firmware** separat notieren. **Lab Algorithms** startet auf **Off**. Prüfe Heartbeat im 2-s-Takt, neue UART-Daten, Quelle, Qualität, Fehlerzähler und Stackreserve. Trenne und verbinde das Gerät wieder. Alte Werte dürfen keine frischen Messungen ersetzen.
2. Bewege ein mechanisches Ziel mit unabhängig gemessenen 42 Zyklen/min. Benutze das Frequenzband **Infant (20-90/min)**. Nur freigegebene Gesamtphase kann die adaptiven Verfahren starten. Bei anderem Kanal, fehlender Belegung, Bewegungssperre oder ungeeigneter Signalqualität kann `waiting` bleiben. Keine Schwelle absenken, um Werte zu erzwingen.
3. Wiederhole denselben Ablauf mit **Off**, **All** (A–E), **R2** (A, E, R2) und **R4** (A, E, R2, R4). Beginne mit 12 s Fenster, 0,02 Hz Suchradius, 0,50 Mindestanpassung. Warte vor der Wertung mindestens ein vollständiges stabiles Fenster ab. Ein A–E-Schalter mit tatsächlicher Änderung beendet das adaptive Preset. Keine Lab-Entität als CheckBaby-Eingang nutzen.
4. Protokolliere **Lab Tick**, **Lab Record**, Heartbeat und HA-Empfang mit unabhängiger Zeitreferenz. Erfasse konstante Bewegung, Sprung auf 50/min, schwache Bewegung, Stopp in letzter Stellung, Wiederanlauf und leeren Aufbau. Wiederhole den Stopp mit einer zweiten Bewegung bei 45/min. Ein Wert kann allein von der zweiten Quelle stammen. Fehlende Ergebnisse separat zählen. Für jede Sitzung Firmwarestand, Zeitbasis und Einstellungen festhalten.
5. **Abbruch** bei Neustart, wachsenden UART-Verwerfungen oder verpassten Fristen, verzögertem Heartbeat, weniger als 4.096 Byte Stackreserve oder Bedienabständen ab dem kürzesten gemessenen Phasenintervall. Auf **Off** zurückstellen und Ursache prüfen. Erst nach stabilem Kurztest folgt der 24-h-Test mit WLAN-Last. Der Prüfstand liefert keinen Nachweis für eine medizinische Anwendung.

Das Repository enthält den Auswerter `hardware/lab_capture.py`, den deutschen Leitfaden `hardware/lab-capture.de.md` und die Referenzprüfung `research/campaign/bench_parity.py`.
