# MR60BHA2-Kit aktualisieren und Algorithmen vergleichen

[English](ota-and-runtime.md) · [ESPHome einrichten](../../esphome/README.de.md) · [Prüfstand](radar-validation.de.md)

**Für die erste USB-Umstellung** zuerst das [HA-Paket](../../esphome/BENCH.de.md) und die [Abnahmekriterien](../../hardware/first-run.de.md) verwenden. Der ältere Weg unten setzt eine bekannte Konfiguration voraus.

Verwende einen mechanischen Prüfstand mit unabhängiger Referenzmessung fern von Kindern. Trenne das Testgerät von aktiven Alarmen. Updates unterbrechen die Datenübertragung. CheckBaby ist experimentell und kann die Sicherheit eines Babys nicht feststellen.

## Was ändert sich am schwarzen Gerät?

Prüfe vor der Auswahl der Firmware die Aufschrift auf beiden Platinen. Das Gehäuse allein reicht zur Identifikation nicht aus.

| Ebene | Was lässt sich ändern? | Was gehört ins Messprotokoll? |
| --- | --- | --- |
| Seeed MR60BHA2 | Das Radar hat eine eigene, geschlossene Firmware. Seeed beschreibt ein Update per USB mit einem eigenen Werkzeug. | Hardware-Revision und tatsächlich ausgelesene Modulversion, andernfalls „unbekannt“ |
| XIAO ESP32-C6 | ESPHome liest die Radardaten über UART und führt die CheckBaby-Berechnungen aus. Die Installation per USB und spätere WLAN-Updates betreffen diesen Controller. | Projekt `checkbaby.mr60bha2`, Version `0.1.0-alpha.6`, Commit und verwendete ESPHome-Version |
| Home Assistant | Die ESPHome-Integration stellt Bedienelemente und Diagnosewerte bereit. ESPHome Device Builder oder die ESPHome-Kommandozeile erstellen und übertragen die Firmware. | Versionen der Integrationen und wirksame Einstellungen je Durchlauf |

Lass die Radarfirmware für alle Vergleichsmessungen unverändert. Seeed beschreibt die beiden Updatewege in der [Home-Assistant-Anleitung](https://wiki.seeedstudio.com/ha_with_mr60bha2/) und den [FAQ zum Kit](https://wiki.seeedstudio.com/getting_started_with_mr60bha2_mmwave_kit/). Nach einem separaten Radarupdate kann eine Neuinstallation der XIAO-Anwendung nötig sein.

## Installation und Wiederherstellung

1. Sichere vor dem Update ein funktionierendes USB-Installationsabbild samt YAML, lokalem Komponentenverzeichnis, Build-Version und privaten Einstellungen. Kläre, wie du den bisherigen Stand wiederherstellst. Bewahre Firmware und Zugangsdaten geschützt auf. Auch die Binärdatei kann Zugangsdaten enthalten.
2. Verwende `esphome/mr60bha2-checkbaby.yaml` und `esphome/components/` aus demselben Commit. Richte `secrets.yaml` nach Anleitung ein. Behalte bei gekoppelten Geräten den Gerätenamen, den [Schlüssel der nativen API](https://esphome.io/components/api/) und das separate OTA-Passwort bei. Die [Build-Prüfung](radar-validation.de.md) nutzt Wegwerf-Zugangsdaten. Installiere ihr Testabbild niemals auf dem Gerät.
3. Verwende bei der Erstinstallation oder unbekannter OTA-Konfiguration ein USB-C-Datenkabel. Starte im Verzeichnis `esphome/` den Befehl `esphome run mr60bha2-checkbaby.yaml` und wähle den seriellen Anschluss. Läuft bereits ein kompatibles ESPHome mit bekannten Zugangsdaten, ist ein Update per WLAN möglich.
4. Wähle für spätere Updates die drahtlose Installation im Device Builder oder ersetze im folgenden [Kommando](https://esphome.io/guides/cli/) `DEVICE_IP` durch die geprüfte Geräteadresse.

   ```sh
   esphome run mr60bha2-checkbaby.yaml --device DEVICE_IP
   ```

   Sorge für eine stabile Stromversorgung. Der Rechner für den Build kann an einem anderen Ort im Netzwerk stehen. Der XIAO braucht Strom und WLAN. Halte den USB-Anschluss für die Wiederherstellung zugänglich.
5. Prüfe nach dem Neustart Projektversion, API-Verbindung, wirksame Kalibrierung und frische UART-Daten. Nach wiederholten Fehlstarts erlaubt der [abgesicherte Modus](https://esphome.io/components/safe_mode/) eventuell ein Reparaturupdate. Messungen pausieren dabei. Eine automatische Rückkehr zum vorherigen Stand ist nicht garantiert. Bleibt das Gerät unerreichbar, stelle den funktionierenden Stand per USB wieder her und wiederhole die Prüfstandstests.

### Optional auf verschlüsselte OTA-Updates umstellen

Die Vorlage behält aus Kompatibilitätsgründen `password: !secret ota_password` bei. Die Anmeldung per Passwort allein erlaubt unverschlüsselte Übertragungen. Verwende ein vertrauenswürdiges Netzwerk. Die verschlüsselte Home-Assistant-API und OTA sind getrennte Verbindungen.

Folge bei einem gekoppelten Gerät der [ESPHome-Anleitung](https://esphome.io/components/ota/esphome/#encryption). Installiere zunächst mit ESPHome ab 2026.9.0 und behalte Passwort und bisherigen Schlüssel unter `api.encryption.key` bei. Warte im Geräteprotokoll auf `Encryption: offered, plaintext accepted`. Ersetze erst dann im OTA-Block die Zeile mit `password:` durch `encryption:` auf gleicher Einrückungsebene. Installiere erneut und prüfe auf `Encryption: required`. Behalte diese Einstellung bei weiteren Builds bei. Nutze bei unklarer Unterstützung USB.

## Vergleichen ohne erneutes Flashen

Wechsle über die Bedienelemente zwischen den eingebauten Versuchsvarianten. Verwende die Vergleichswerte ausschließlich zur Diagnose und halte sie von Alarmen getrennt. Protokolliere wirksame Einstellungen, Referenzbewegung und Zeit. Warte nach jedem Wechsel auf ein frisches Messfenster. Ein Heartbeat bestätigt nur die Veröffentlichung von Daten. Prüfe Quelle, Qualität, verworfene UART-Daten und das Verhalten nach Signalverlust anhand des [Prüfprotokolls](radar-validation.de.md). Kontrolliere nach jedem Neustart die Einstellungen. Dauerhafte Kalibrierwerte gehören in die Hub-YAML. Ein neuer Algorithmus erfordert einen neuen Build.

Der [XIAO ESP32-C6](https://wiki.seeedstudio.com/xiao_esp32c6_getting_started/) bietet einen RISC-V-Anwendungskern mit bis zu 160 MHz, 512 KB SRAM und 4 MB Flash. [Rust unterstützt den Chip](https://docs.espressif.com/projects/rust/book/getting-started/toolchain.html). Die vorhandene [Rust-DSP-Bibliothek](../../firmware-rs/crates/mr60bha2-dsp/) lässt sich für `riscv32imac-unknown-none-elf` bauen. Zum Betrieb auf dem Kit muss sie noch in eine Anwendung eingebunden werden. ESPHome kann Netzwerk, OTA und Home Assistant übernehmen. Vergleiche vor einem Wechsel zu Rust bei gleichen Eingangsdaten die Größe der gesamten Firmware mit dem OTA-Speicherplatz, freien Heap und Stack, längste Rechenzeit und UART-Pausen bei aktivem WLAN. Ein Sprachwechsel allein garantiert weder kleinere Firmware noch genauere Messwerte.
