# MR60BHA2-Kit aktualisieren und Algorithmen vergleichen

[English](ota-and-runtime.md) · [ESPHome einrichten](../../esphome/README.de.md) · [Prüfstand](radar-validation.de.md)

Verwende einen mechanischen Prüfstand mit unabhängiger Referenzmessung fern von Kindern. Trenne das Testgerät von aktiven Alarmen. Updates unterbrechen die Datenübertragung. CheckBaby ist experimentell und kann die Sicherheit eines Babys nicht feststellen.

## Was ändert sich am schwarzen Gerät?

Prüfe vor der Auswahl der Firmware die Aufschrift auf beiden Platinen. Das Gehäuse allein reicht zur Identifikation nicht aus.

| Ebene | Was lässt sich ändern? | Was gehört ins Messprotokoll? |
| --- | --- | --- |
| Seeed MR60BHA2 | Das Radar hat eine eigene, geschlossene Firmware. Seeed beschreibt ein Update per USB mit einem eigenen Werkzeug. | Hardware-Revision und tatsächlich ausgelesene Modulversion, andernfalls „unbekannt“ |
| XIAO ESP32-C6 | ESPHome liest die Radardaten über UART und führt die CheckBaby-Berechnungen aus. Die Installation per USB und spätere WLAN-Updates betreffen diesen Controller. | Projekt `checkbaby.mr60bha2`, Version `0.1.0-alpha.4`, Commit und verwendete ESPHome-Version |
| Home Assistant | Die ESPHome-Integration stellt Bedienelemente und Diagnosewerte bereit. ESPHome Device Builder oder die ESPHome-Kommandozeile erstellen und übertragen die Firmware. | Versionen der Integrationen und wirksame Einstellungen je Durchlauf |

Lass die Radarfirmware für alle Vergleichsmessungen unverändert. Seeed beschreibt die beiden Updatewege in der [Home-Assistant-Anleitung](https://wiki.seeedstudio.com/ha_with_mr60bha2/) und den [FAQ zum Kit](https://wiki.seeedstudio.com/getting_started_with_mr60bha2_mmwave_kit/). Nach einem separaten Radarupdate kann eine Neuinstallation der XIAO-Anwendung nötig sein.

## Sicher aktualisieren

Updates des XIAO-Controllers sind so gebaut, dass ein fehlgeschlagenes oder fehlerhaftes Update die bisherige Firmware weiterlaufen lässt. Jede Ebene deckt ab, was die vorherige nicht kann.

| Ebene | Schützt vor | Wie |
| --- | --- | --- |
| Zwei App-Speicherplätze | Abgebrochener Übertragung, Stromausfall während des Uploads, falscher oder beschädigter Datei | Das Update landet im gerade unbenutzten Speicherplatz. ESP-IDF prüft das Abbild (Chiptyp, Prüfsumme), bevor es umschaltet. Bis dahin bleibt die laufende Firmware unberührt. |
| Rollback im Bootloader | Absturz, Watchdog-Neustart oder Boot-Schleife der neuen Firmware | Eine neue Firmware startet als „vorläufig“. Jeder Neustart vor der Bestätigung führt zur vorherigen Firmware zurück. |
| CheckBaby-Update-Wächter | Neue Firmware läuft, ist aber nutzlos: falsches WLAN oder falscher API-Schlüssel, keine Verbindung zu Home Assistant, Radar wird nicht gelesen | Der Hub bestätigt eine neue Firmware erst nach 60 s Laufzeit, 20 gültigen Radar-Frames und 30 s ununterbrochener Verbindung zu Home Assistant. Sonst kehrt er nach 10 Minuten zur vorherigen Firmware zurück. Normale Neustarts sind nicht betroffen. |
| Abgesicherter Modus | Auch die vorherige Firmware startet nicht sauber | Nach 5 erfolglosen Starts startet der Controller nur WLAN und OTA für ein Reparaturupdate. |
| Vollständige Flash-Sicherung per USB | Alles oben hat versagt | Der serielle Bootloader des ESP32-C6 liegt im ROM. Keine Firmware kann ihn überschreiben, daher funktioniert die Wiederherstellung per USB immer, solange keine eFuse-Sicherheitsoption gebrannt ist. Die Vorlage aktiviert nie Secure Boot, Flash-Verschlüsselung oder signierte OTA-Updates, und `esphome/check_build.py` lehnt sie ab. |

Nichts davon erkennt eine Firmware, die läuft, Home Assistant erreicht und das Radar liest, aber falsch rechnet. Wiederhole nach jedem Update die [Prüfstandstests](radar-validation.de.md). Die Firmware des Radarmoduls selbst ist ein eigenes Thema, siehe [unten](#firmware-des-radarmoduls).

### Einmalig per USB am Prüfstand

1. **Den ganzen Flash sichern.** Verbinde das Kit mit einem USB-C-Datenkabel. Verwende das mit ESPHome installierte `esptool` und ersetze `PORT` (zum Beispiel `/dev/ttyACM0` oder `COM5`):

   ```sh
   esptool --chip esp32c6 --port PORT read-flash 0 ALL checkbaby-backup.bin
   esptool --chip esp32c6 --port PORT verify-flash 0 checkbaby-backup.bin
   ```

   Die Datei muss 4 MB (4194304 Byte) groß sein und `verify-flash` muss Übereinstimmung melden. Sie enthält Firmware und alle Einstellungen samt WLAN-Passwort und Schlüsseln. Bewahre sie geschützt und in zwei Kopien auf. Erscheint der Anschluss nicht, halte beim Einstecken die BOOT-Taste des XIAO gedrückt.
2. **Diese Version einmal per USB installieren.** Verwende `esphome/mr60bha2-checkbaby.yaml` und `esphome/components/` aus demselben Commit, mit deinem bisherigen Gerätenamen, API-Schlüssel und OTA-Passwort in `secrets.yaml`. Starte im Verzeichnis `esphome/` den Befehl `esphome run mr60bha2-checkbaby.yaml` und wähle den seriellen Anschluss. Nur eine USB-Installation schreibt den Bootloader. OTA ersetzt ihn nie, und ein Bootloader aus einem älteren Build kann eventuell nicht zurückrollen. Die [Build-Prüfung](radar-validation.de.md) nutzt Wegwerf-Zugangsdaten. Installiere ihr Testabbild niemals auf dem Gerät.
3. **Die Rollback-Probe** unten einmal durchführen, damit du den Schutz auf deinem eigenen Gerät gesehen hast.

### Bei jedem Update

1. Prüfe, dass **Firmware Update Status** `Ready` oder `Update confirmed` zeigt, Home Assistant läuft und die Stromversorgung stabil ist. Halte USB erreichbar.
2. Baue aus einem einzigen Commit. Die CI baut die Vorlage mit ESPHome 2026.11.3 und schlägt fehl, wenn die Firmware mehr als 90 % eines OTA-Speicherplatzes belegt. Mit einer anderen ESPHome-Version lies die Größenangabe deines eigenen Builds.
3. Installiere per WLAN aus dem Device Builder oder mit der [Kommandozeile](https://esphome.io/guides/cli/) und der geprüften Adresse statt `DEVICE_IP`. Im mitlaufenden Protokoll siehst du die Entscheidung des Wächters:

   ```sh
   esphome run mr60bha2-checkbaby.yaml --device DEVICE_IP
   ```

4. **Firmware Update Status** zeigt `Checking new firmware` und nach ein bis zwei Minuten `Update confirmed`. Starte das Gerät in dieser Zeit nicht neu: Ein Neustart vor der Bestätigung zählt als Fehlschlag und führt zur vorherigen Firmware zurück.
5. Prüfe **Controller Firmware**, die API-Verbindung, die wirksame Kalibrierung und frische UART-Daten.

| Firmware Update Status | Bedeutung | Was tun |
| --- | --- | --- |
| `Ready` | Normaler Start, nichts zu prüfen | Nichts |
| `Checking new firmware` | Neue Firmware auf Probe, höchstens 10 Minuten | Warten, nicht neu starten |
| `Update confirmed` | Neue Firmware hat bestanden und bleibt | Prüfstandstests |
| `Rolling back` / `Last update rolled back` | Neue Firmware ist durchgefallen, die vorherige läuft wieder | Protokollzeile `New firmware failed its check (...)` lesen, Ursache beheben, erneut versuchen |
| `Updated without rollback protection` | Der Bootloader ist zu alt für einen Rollback | Einmal per USB installieren (Schritt 2 oben) |

### Rollback-Probe

Kopiere deine YAML, setze `lab_version: "rollback-drill"` und unter `update_guard:` den Wert `min_radar_frames: 100000`. So viele Frames liefert das Radar nicht in 10 Minuten, also fällt diese Firmware immer durch, ohne dass du etwas an der Verdrahtung änderst. Installiere sie per WLAN. Der Status zeigt `Checking new firmware`, nach etwa 10 Minuten startet das Gerät neu und zeigt dann `Last update rolled back`, und **Controller Firmware** steht wieder auf der vorherigen Version. Lösche die Kopie danach.

### Wiederherstellung

1. **Automatisch.** Ein fehlgeschlagenes Update kehrt von selbst zur vorherigen Firmware zurück.
2. **Abgesicherter Modus.** Drücke in Home Assistant **Safe Mode** oder warte 5 erfolglose Starts ab. Messungen pausieren. Spiele innerhalb von 5 Minuten einen funktionierenden Build ein, sonst startet das Gerät normal neu.
3. **USB.** Spiele die Sicherung zurück. Sie stellt Firmware und Einstellungen exakt wieder her:

   ```sh
   esptool --chip esp32c6 --port PORT write-flash 0 checkbaby-backup.bin
   ```

   Alternativ installierst du einen funktionierenden Build mit `esphome run` per USB. Wiederhole danach die Prüfstandstests.

### Firmware des Radarmoduls

Der Rollback oben betrifft nur den XIAO. Das MR60BHA2-Modul hat eine eigene, geschlossene Firmware. Seeeds [Anleitung zum Kit](https://wiki.seeedstudio.com/getting_started_with_mr60bha2_mmwave_kit/) aktualisiert sie über einen Durchreich-Sketch auf dem XIAO, nennt das riskant, warnt, dass das Modul unbrauchbar werden kann, bietet nur eine Wiederherstellung per J-Link und dafür keinen Support. Der Vorgang ersetzt auch die XIAO-Firmware, spiele danach also deine Sicherung zurück. Lass die Radarfirmware unverändert, solange kein Seeed-Update ein Problem behebt, das du tatsächlich hast, und notiere den Wert von **Radar Firmware** vorher und nachher.

### Optional auf verschlüsselte OTA-Updates umstellen

Die Vorlage behält aus Kompatibilitätsgründen `password: !secret ota_password` bei. Die Anmeldung per Passwort allein erlaubt unverschlüsselte Übertragungen. Verwende ein vertrauenswürdiges Netzwerk. Die verschlüsselte Home-Assistant-API und OTA sind getrennte Verbindungen.

Folge bei einem gekoppelten Gerät der [ESPHome-Anleitung](https://esphome.io/components/ota/esphome/#encryption). Beide Wege brauchen ESPHome ab 2026.9.0 und behalten den bisherigen Schlüssel unter `api.encryption.key`.

- **Zwei Installationen** (bis ESPHome 2027.3.0). Installiere einmal mit Passwort. Warte im Geräteprotokoll auf `Encryption: offered, plaintext accepted`. Ersetze dann im OTA-Block die Zeile mit `password:` durch `encryption:` auf gleicher Einrückungsebene, installiere erneut und prüfe auf `Encryption: required`. **ESPHome 2027.3.0 entfernt den unverschlüsselten Rückweg, auf den die erste Installation angewiesen ist.**
- **Eine Installation** (auch nach 2027.3.0). Ergänze `encryption:` mit `allow_plaintext_upload: true` darunter und behalte `password:` für diese eine Installation. Installiere, prüfe auf `Encryption: required` und entferne danach `allow_plaintext_upload` und `password:` aus der YAML.

Behalte `encryption:` bei weiteren Builds bei. Nutze im Zweifel USB. Update-Wächter und Rollback funktionieren mit beiden Einstellungen gleich.

## Vergleichen ohne erneutes Flashen

Wechsle über die Bedienelemente zwischen den eingebauten Versuchsvarianten. Verwende die Vergleichswerte ausschließlich zur Diagnose und halte sie von Alarmen getrennt. Protokolliere wirksame Einstellungen, Referenzbewegung und Zeit. Warte nach jedem Wechsel auf ein frisches Messfenster. Ein Heartbeat bestätigt nur die Veröffentlichung von Daten. Prüfe Quelle, Qualität, verworfene UART-Daten und das Verhalten nach Signalverlust anhand des [Prüfprotokolls](radar-validation.de.md). Kontrolliere nach jedem Neustart die Einstellungen. Dauerhafte Kalibrierwerte gehören in die Hub-YAML. Ein neuer Algorithmus erfordert einen neuen Build.

Der [XIAO ESP32-C6](https://wiki.seeedstudio.com/xiao_esp32c6_getting_started/) bietet einen RISC-V-Anwendungskern mit bis zu 160 MHz, 512 KB SRAM und 4 MB Flash. [Rust unterstützt den Chip](https://docs.espressif.com/projects/rust/book/getting-started/toolchain.html). Die vorhandene [Rust-DSP-Bibliothek](../../firmware-rs/crates/mr60bha2-dsp/) lässt sich für `riscv32imac-unknown-none-elf` bauen. Zum Betrieb auf dem Kit muss sie noch in eine Anwendung eingebunden werden. ESPHome kann Netzwerk, OTA und Home Assistant übernehmen. Vergleiche vor einem Wechsel zu Rust bei gleichen Eingangsdaten die Größe der gesamten Firmware mit dem OTA-Speicherplatz, freien Heap und Stack, längste Rechenzeit und UART-Pausen bei aktivem WLAN. Ein Sprachwechsel allein garantiert weder kleinere Firmware noch genauere Messwerte.
