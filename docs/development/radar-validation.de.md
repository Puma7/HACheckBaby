# Prüfstand für den MR60BHA2

[English](radar-validation.md) · [Hinweise zur Hardware](../../hardware/3d-prints/README.de.md)

Das XIAO-Programm verarbeitet Meldungen des separaten Radarmoduls. Ein erfolgreicher Build und übereinstimmende C++- und Rust-Schätzwerte belegen keine Genauigkeit bei Säuglingen. Verwende einen Prüfstand mit eigener Zeitreferenz, fern von Kindern. Triff keine Sicherheitsentscheidungen anhand dieses experimentellen Atembewegungs-Hinweises.

## Build wiederholen

Führe im Hauptverzeichnis des Projekts in einer separaten Python-3.13-Umgebung folgende Befehle aus.

```sh
python -m pip install esphome==2026.11.3
python esphome/check_build.py
```

Das Skript kopiert die Komponente und beide YAML-Dateien in ein temporäres Verzeichnis. Es erzeugt Testeinstellungen, prüft beide Konfigurationen und ungültige Zonen und baut das C6-Programm. Es lädt keine Firmware auf ein Gerät. Mit PyYAML allein prüft `--check-only` die Zuordnung der Vorlagen und Sensoren ohne Kompilierung.

## Abnahme auf dem Prüfstand

1. Halte Board, Modul-Firmware, ESPHome-Version, Commit, Konfiguration und Referenzgerät fest. Sichere ein unabhängiges Messprotokoll. Verwirf Durchläufe ohne Zeitreferenz.
2. Wähle im **Hub** der YAML-Datei eine erkennbare Testkonfiguration, etwa +35° Drehwinkel, X 0–75, Y 20–135 cm, radial 30–110 cm, Erwachsenenprofil und 30 s Verzögerung beim Verlassen. Das sind Testeingaben und keine Montageempfehlung. Prüfe die wirksamen Werte nach Erstinstallation, Neustart und OTA. Die Bedienelemente lesen alle 2 s die aktive Konfiguration. Änderungen in Home Assistant gelten bis zum Neustart. Dann gelten die Werte aus der YAML-Datei. Früher gespeicherte Bedieneinstellungen werden ignoriert. Übernimm dauerhafte Änderungen im Hub.
3. Vertausche zwei Grenzen. Die letzte gültige Einstellung muss sichtbar bleiben und **Calibration Rejected** muss einschalten. Eine gültige Eingabe hebt die Warnung auf. Nach Änderungen muss das Gerät die Bewegung neu erfassen. Änderungen an Y dürfen den radialen Bereich nicht verändern. Prüfe **Vital Source**, **Position Source**, **Vital Quality** und **Invalid Frames** gemeinsam mit **Vital Status**. Der Heartbeat zeigt nur, dass der Adapter Daten veröffentlicht.
4. Prüfe bekannte periodische Bewegung, ein flaches Signal, Bewegung außerhalb der Zone, mehrere Ziele, Signalausfall und Wiederanlauf. Spiele dieselben Daten bei regelmäßiger Abtastung, mit Zeitabweichungen und in 300/500-ms-Paketen ab. Gebündelte Daten oder mehrdeutige Ziele dürfen keine gültige Rate ergeben. Der Adapter verwirft beim Start vorhandene Daten. Ab 250 ms Pause, bei fast vollem Puffer oder einem Lesefehler setzt er die Erfassung zurück. Auch bei unverändertem Verwerfungszähler kann ein Treiber Daten verloren haben.
5. Betreibe den Prüfstand mindestens 24 h mit WLAN-Neuverbindungen, Protokollierung, weiteren Sensoren und der höchsten beobachteten Datenrate. Erfasse Neustarts, fehlende Meldungen, **UART Discard Events**, Prüfsummenfehler und die minimale Stackreserve. Vergleiche unabhängige Zeitstempel mit **Maximum UART Service Gap** und **Maximum DSP Evaluation**. Sichere die Zähler extern, da sie beim Neustart zurückgesetzt werden. Der Loop-Stack umfasst 16.384 Byte. Vorläufige technische Prüfziele sind mindestens 4.096 Byte Reserve, Auswertungsdauer und Bedienabstände jeweils unter dem kürzesten beobachteten Phasenintervall sowie keine ungeklärten Neustarts, Ausfälle oder weiteren Verwerfungen im Normalbetrieb. Prüfe Überlast getrennt und kontrolliere die erneute Signalerfassung. Der Nachweis am Board steht aus.
6. Beobachte beim Standardbeispiel in Home Assistant für mehr als 120 s die Zeitstempel `last_reported` bei gleichbleibenden Messwerten. Stoppe den UART separat. Nach dem Timeout muss der Messwert unbekannt sein. Fehlende Pakete kann `force_update` nicht wiederherstellen.

## Zeitstempel beim Abspielen

Schreibe pro Zeile zuerst die monotone Erfassungszeit in Sekunden, dann die Hex-Bytes. Erhalte Pausen und gleichzeitige Ankünfte. Erfasse die Zeit möglichst an der Quelle, bevor USB Daten bündelt. Führe folgenden Befehl aus.

```sh
cargo run --manifest-path firmware-rs/Cargo.toml -p mr60bha2-cli -- replay capture.hex --format timestamped-hex
```

Die Automatik erkennt Zeitstempel mit Dezimalpunkt. Gib bei ganzen Sekunden ausdrücklich `timestamped-hex` an. Gemischte Daten mit und ohne Zeitstempel werden abgewiesen. Rohbinärdaten und reiner Hex-Text liefern unter **UNTIMED** nur Zählwerte, Prüfsummenfehler und Firmware. Die frühere Option `--step-ms` entfällt. Das Abspielen am Rechner misst weder CPU-Last noch Treiberüberläufe des Boards.

Gib X/Y mit `--bed-zone 0,75,20,135` und die getrennten radialen Grenzen in cm mit `--bed-distance 30,110` an. Verwende jeweils die Werte aus der Aufzeichnung.
