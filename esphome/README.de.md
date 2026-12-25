# CheckBaby ESPHome-Firmware für das Seeed Studio MR60BHA2

[English version](README.md)

> **Kein Medizinprodukt.** Diese Firmware liefert einen **Atembewegungs-Hinweis**, keine medizinische Atemüberwachung und keinen Schutz vor plötzlichem Kindstod (SIDS). Sie ist nicht klinisch an Säuglingen validiert und kann ohne Vorwarnung ausfallen. Halte dich stets an die Regeln für sicheren Babyschlaf und betreibe zusätzlich ein einfaches Babyphone als Rückfallebene.

## Was die Firmware verändert

ESPHome auf dem XIAO ESP32-C6 wertet den UART-Datenstrom des MR60BHA2 aus. Das Flashen des XIAO ändert die geschlossene Radar-Firmware nicht. Die Profile wählen Frequenzbänder für den Algorithmus. Sie belegen keine Eignung für eine Altersgruppe.

Die Auswertung prüft unter anderem die zeitliche Verteilung der Phasendaten, spektrale Eindeutigkeit und Positionskonflikte. Bei unklarer Zuordnung oder ungeeigneter Signalqualität kann der Status `unusable` sein. `periodic` bezeichnet periodische Bewegung. `no_motion` ist kein medizinischer Befund. Das Verhalten bei Rohwerten und Ausfällen beschreibt der [Leitfaden](../docs/de/vital-sources.md).

## Controller 0.1.0-alpha.5

In dieser Version wird aus einem alten Atemnachweis kein `no_motion` mehr. Ein leeres Bett heißt auch dann leer, wenn zwei Personen daneben stehen. Der Bewegungssensor ist unbekannt statt aus, solange das Radar nichts beurteilen kann. Alle Änderungen stehen im [Änderungsprotokoll](../CHANGELOG.md).

Updates per WLAN schlagen sicher fehl. Eine neue Controller-Firmware bleibt nur, wenn sie das Radar gelesen und eine Verbindung zu Home Assistant gehalten hat. Andernfalls kehrt nach höchstens 10 Minuten die vorherige Firmware zurück. **Firmware Update Status** zeigt das Ergebnis. Installiere 0.1.0-alpha.3 oder neuer nach einer vollständigen Flash-Sicherung einmal per USB, damit der Bootloader zurückrollen kann. Siehe [Sicher aktualisieren](../docs/development/ota-and-runtime.de.md#sicher-aktualisieren).


Bei widersprüchlichen Positionen oder einer auch im zweiten Kanal stark vertretenen Primärschwingung kann der Controller Werte zurückhalten. Nach einem Zielwechsel verwirft er alte Bewegungsnachweise. Die zusätzliche Prüfung gilt auch bei ausgeschaltetem Labor. Sie kann echte, überlagerte Signale verwerfen. Ein gleichzeitiges Vielfaches der Grundfrequenz im zweiten Kanal bleibt mehrdeutig.

Die [OTA-Anleitung](../docs/development/ota-and-runtime.de.md) erklärt Sicherung, Installation, Rollback-Probe und USB-Wiederherstellung. Wähle auf der ESPHome-Geräteseite in HA **Lab Algorithms → All** für einen paarweisen Vergleich am Prüfstand. Der [Versuchsleitfaden](../docs/development/radar-lab.de.md) beschreibt die fünf Verfahren, Schalter, Parameter und Messprotokolle. Nach jedem Neustart steht die Auswahl auf **Off**. Verwende keine Lab-Entität als CheckBaby-Eingang.

## Suchbereiche und beobachtete Grenzen

Endet die Atembewegung, meldet der Controller nach etwa 9 s (Profil Infant) oder 13 s (Profil Adult) `no_motion`, auch bei Sensorrauschen oder verbleibendem Herzschlag. Voraussetzung ist eine kurz zuvor erkannte Atembewegung. Bewegung im Atemband ab etwa 0,03 rad hält den Status dagegen auf `unusable`. Diese Grenzen stammen aus künstlichen Signalen. Sie sind weder am Modul noch an Säuglingen oder am Prüfstand bestätigt.

Die Profilnamen bezeichnen Einstellungen der Signalverarbeitung für den Prüfstand. Auch Frequenzen innerhalb des Suchbereichs können verworfen werden. In einer Softwaresimulation wurde ein reines Bewegungssignal mit 0,6 rad Amplitude mit einem zweiten Signal von 0,08 rad bei 120/min überlagert. Die Tabelle beschreibt nur die geschätzte Bewegungsrate.

| Profil | Suchbereich für Bewegung | Synthetisches Signal bei 10 Hz | Synthetisches Signal bei 25 Hz |
|---|---|---|---|
| `Infant` | 20–90/min | 20–84 erkannt, 85–90 wegen Mehrdeutigkeit verworfen | 20–84 erkannt, 85–90 wegen Mehrdeutigkeit verworfen |
| `Adult (Desk Test)` | 9–36/min | 9–12 wegen zu weniger Perioden verworfen | 9–15 wegen zu weniger Perioden verworfen |

Die Ergebnisse hängen von Abtastrate, Fensterlänge und Eingangssignal ab. Das zweite Signal belegt keine zuverlässige Schätzung der Herzrate. Die Simulation belegt weder die Genauigkeit des realen Sensors noch seine Eignung für Babys. Lass den Atembewegungs-Alarm ausgeschaltet.

## Aus dem Browser, ganz ohne Konfiguration

**[Öffne die Installationsseite](https://puma7.github.io/HACheckBaby/)** in Chrome oder Edge auf einem Computer, schließ das Kit per USB an und folge den fünf Schritten. Nach der Installation fragt die Seite nach dem WLAN. Home Assistant findet das Kit und erzeugt den Schlüssel für die verschlüsselte Verbindung, wenn du es hinzufügst.

Die Seite installiert [`mr60bha2-checkbaby.factory.yaml`](mr60bha2-checkbaby.factory.yaml). Das ist dieselbe Firmware wie unten mit drei Unterschieden, denn sie ist öffentlich und enthält kein Passwort:

- Kein Zugangspunkt und kein Upload über das Netzwerk. Ein neues WLAN und Reparaturen gehen über USB.
- Neue Versionen erscheinen in Home Assistant als Update (**Firmware**) und werden nach deinem Klick installiert, mit derselben [Prüfung und demselben Weg zurück](../docs/development/ota-and-runtime.de.md#sicher-aktualisieren).
- Der Gerätename endet mit einem Teil der Geräteadresse, damit zwei Kits in einer Wohnung stehen können.

Noch hat niemand eine gelungene Installation auf einem echten Kit gemeldet. Läuft bei dir eine eigene Firmware, [sichere vorher den Speicher](../docs/development/ota-and-runtime.de.md#einmalig-per-usb-am-prüfstand).

Der Workflow [`installer.yml`](../.github/workflows/installer.yml) baut Seite und Firmware mit [`build_installer.py`](build_installer.py). In einem Fork wählst du einmal **Settings → Pages → Source: GitHub Actions** und änderst die Adresse in der Factory-Datei.

## Eigenen Build auf das MR60BHA2-Kit (XIAO ESP32-C6) flashen

1. Im **ESPHome Builder** in Home Assistant (oder per lokaler ESPHome-CLI):
   - Kopiere den Ordner `esphome/components/checkbaby_mr60bha2/` in dein ESPHome-Konfigurationsverzeichnis unter `components/checkbaby_mr60bha2/` (oder aktiviere alternativ den auskommentierten GitHub-`external_components:`-Block in der YAML).
   - Kopiere `esphome/mr60bha2-checkbaby.yaml` in dein ESPHome-Konfigurationsverzeichnis und stelle sicher, dass `secrets.yaml` `wifi_ssid`, `wifi_password`, `api_encryption_key` (z. B. per `openssl rand -base64 32`), `ota_password` und `fallback_ap_password` enthält. Auf ESPHome `< 2026.9` ersetze `channel_colors: GRB` durch `rgb_order: GRB`.
2. Verbinde das MR60BHA2-Kit per USB-C, [sichere den ganzen Flash](../docs/development/ota-and-runtime.de.md#einmalig-per-usb-am-prüfstand) und installiere die Controller-Firmware per USB. Spätere WLAN-Updates benötigen einen erreichbaren Controller und passende Zugangsdaten und werden automatisch zurückgerollt, wenn die neue Firmware ihre Prüfung nicht besteht.
3. Füge das Gerät in Home Assistant unter **Einstellungen → Geräte & Dienste → ESPHome** hinzu.

## Verbindung am Prüfstand prüfen

Stelle das Gerät an einem gesicherten Prüfstand auf. Kontrolliere nach dem Start die ESPHome-Verbindung, den steigenden Heartbeat und neue UART-Daten. Trenne und verbinde das Gerät wieder. Prüfe, dass HA den Ausfall erkennt, alte Messwerte verwirft und erst wieder frische Daten übernimmt. Der Heartbeat zeigt nur die Aktivität des Controllers.

[Seeed](https://wiki.seeedstudio.com/getting_started_with_mr60bha2_mmwave_kit/#installation-method-and-sensing-range) warnt vor ungenauen Werten am Schreibtisch. [MR60BHA2 §7](https://files.seeedstudio.com/wiki/mmwave-for-xiao/mr60/datasheet/MR60BHA2_Breathing_and_Heartbeat_Module.pdf#page=10) fordert eine einzelne Person im Erfassungsbereich. Prüfe die Messkette mit einem unabhängig gesteuerten Bewegungsprüfstand. Verwende weder Kinder noch Atemversuche zur Abnahme. Eine ruhige Nacht oder hohe Abdeckung zeigt keine verpassten Ereignisse. **Lass den Atembewegungs-Alarm aus.**

## Grenzen der Positionserkennung

**Halte Geräte, Netzteile, Akkus und den gesamten Kabelweg mindestens 1 m von jedem Teil des Bettes entfernt und außer Reichweite.** Befestige nichts am Bett. Verwende nur unabhängige Halterungen, die nicht ins Bett fallen können. Wenn die Messgeometrie das nicht zulässt, lass den Sensor weg. [CPSC / JPMA](https://www.cpsc.gov/s3fs-public/5066.pdf) warnt vor Strangulation durch Babyphone-Kabel.

Die Winkelkorrektur `bed_yaw_deg` dreht nur die gemeldeten 2D-Koordinaten. Neigung, Höhe, Reflexionen und verdeckte Ziele können die Zuordnung verfälschen. Bei einem reinen Abstandswert fehlt die Seiteninformation. Die Zone kann Signale benachbarter Personen nicht zuverlässig ausschließen. Prüfe leere Szene, Randpositionen, Störer und mehrere Ziele am Prüfstand.

Mehrere erkannte Ziele machen die Schätzung unbrauchbar. Auch bei nur einem gemeldeten Ziel kann eine zweite Person anwesend sein. Die Entität `In Bed` desselben Geräts kann nicht unabhängig bestätigen, wessen Bewegung das Radar erfasst hat.

Lege Profil, Zone und Verzögerung im YAML-Block `checkbaby_mr60bha2` fest. Die Regler in HA ändern nur den laufenden Betrieb. Nach Neustart oder OTA gelten wieder die YAML-Werte. Die Y-Grenzen sind unabhängig vom radialen Abstandsfenster. Dessen Maximum muss bis in die hinteren Ecken der Zone reichen, bei der Standardzone 128 cm. Sonst geht ein Ziel dort verloren, solange nur sein Abstand bekannt ist. Jedes Minimum muss kleiner als das zugehörige Maximum sein. Prüfe **Calibration Rejected** und lies die wirksamen Werte ab. Bei abgewiesenen Änderungen bleibt die bisherige Zone aktiv.

## Mit CheckBaby koppeln

In den **Schlafplatz**-Einstellungen von CheckBaby (funktioniert sowohl mit Frigate-Kamera/Ton **als auch komplett im Radar-Only-Modus** ohne Kamera und Mikrofon):

| Feld im CheckBaby-Schlafplatz | ESPHome-Entität |
|---|---|
| **Vitalstatus-Sensor (Radar)** | `sensor.checkbaby_radar_crib_vital_status` |
| **Vital-Heartbeat-Sensor (Radar)** | `sensor.checkbaby_radar_crib_heartbeat` |
| **Atemraten-Sensor (Radar)** | `sensor.checkbaby_radar_crib_breathing_rate` |
| **Herzraten-Sensor (Radar)** | `sensor.checkbaby_radar_crib_heart_rate` |
| **Präsenzsensor für das Bett** | `binary_sensor.checkbaby_radar_crib_in_bed` |
| **Bewegungssensor** *(optional, für Radar-Only)* | `binary_sensor.checkbaby_radar_crib_motion` |

### Diagnose in Home Assistant

Nutze die tatsächlichen IDs der Geräteansicht. Die Versionsangabe heißt zum Beispiel `sensor.checkbaby_radar_crib_radar_firmware` und bleibt bis zum Empfang von `0xFFFF` unbekannt. Prüfe die Phasenrate, Prüfsummenfehler, verworfene Daten, Signalquelle, Positionsquelle und Qualität gemeinsam. 0 Hz allein beweist keinen Wechsel auf Rohwerte.

[Prüfungen auf dem Gerät](../docs/development/radar-validation.de.md) · [Prüfstand und Messdaten](../hardware/README.de.md)

Bei funktionierendem Ton und ausgeschaltetem Atembewegungs-Alarm (Standard) kann ein optionales Radar ausfallen und nur einen INFO-Eintrag (`vital_sensor`) auslösen, ohne Push oder lokalen Alarm. Im reinen Radar-Betrieb oder bei eingeschaltetem Atembewegungs-Alarm zählt ein erkannter Ausfall bei aktiver Überwachung als Überwachungsstörung. Die Zustellung hängt von HA, den eingerichteten Kanälen und der Stromversorgung ab. Prüfe Trennung und Wiederverbindung am Prüfstand. Behalte ein unabhängiges Audio-Babyphone.

## C++-DSP-Unit-Tests & parallele Rust-Konformitätssuite ausführen

```bash
g++ -std=c++17 -Wall -Wextra -Werror -O2 \
  -I esphome/components/checkbaby_mr60bha2 \
  esphome/tests/test_mr60bha2_dsp.cpp -o /tmp/test_mr60bha2_dsp
/tmp/test_mr60bha2_dsp
```

Das [Rust-Projekt](../firmware-rs/README.de.md) implementiert UART-Parser und reguläre Signalverarbeitung mit C-Schnittstelle, Wiedergabeprogramm und gemeinsamen Vergleichstests. Die optionalen Versuchsverfahren laufen in der ESPHome-Komponente in C++. Die Rust-Bibliothek allein kann weder starten noch OTA-Updates installieren.
