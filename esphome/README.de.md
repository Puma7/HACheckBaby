# CheckBaby ESPHome-Firmware für das Seeed Studio MR60BHA2

[English version](README.md)

> **Kein Medizinprodukt.** Diese Firmware liefert einen **Atembewegungs-Hinweis**, keine medizinische Atemüberwachung und keinen Schutz vor plötzlichem Kindstod (SIDS). Sie ist nicht klinisch an Säuglingen validiert und kann ohne Vorwarnung ausfallen. Halte dich stets an die Regeln für sicheren Babyschlaf und betreibe zusätzlich ein einfaches Babyphone als Rückfallebene.

## Warum eine eigene ESPHome-Komponente?

Die Standard-Komponente von Seeed (`seeed_mr60bha2`) hat vier bekannte Schwächen, die im Kinderzimmer zu Problemen führen:

1. **Deduplizierung friert `last_reported` ein:** Identische Messwerte werden nicht erneut gesendet – ruhiger, gleichmäßiger Schlaf sieht nach 120 s wie ein ausgefallener Sensor aus.
2. **`0.0` wird verschluckt und `1.0` rutscht durch:** Verliert das Modul den Brustkorb (z. B. beim Luftanhalten), fällt die Atemrate auf `1.0` statt `0.0` oder verstummt, statt sauber `no_motion` zu melden.
3. **Herzfrequenz bleibt bei leerem Bett eingefroren:** Wenn niemand im Bett liegt, bleibt der letzte Wert (z. B. `78 bpm`) oft stundenlang stehen.
4. **Erwachsenen-Band und raumweite Präsenz:** `Person Information` erfasst 4–6 m (den ganzen Raum), und die interne Auswertung ist auf Erwachsene (12–25/min) abgestimmt – Neugeborene atmen aber 30–60/min bei 100–180 bpm Puls.

`checkbaby_mr60bha2` ersetzt die Standard-Komponente auf dem XIAO ESP32-C6 deines MR60BHA2-Kits:

- Wertet die rohen **`0x0A13`-Phasenframes** (`total_phase`, `breath_phase`, `heart_phase`, ~144° pro mm Brustkorbbewegung bei 60 GHz) mit einem für den ESP32-C6 (ohne FPU) optimierten Single-Pass-Goertzel-Spektrum (zweikanalig `total_phase` + `breath_phase`) direkt auf dem Gerät aus – mit zwei live umschaltbaren Profilen:
  - **`Infant (20-90/min)`**: Atmung 20–90/min, Puls 90–200 bpm.
  - **`Adult (Desk Test)`**: Atmung 9–36/min, Puls 48–120 bpm – damit du Luftanhalten, Aufstehen und Raten direkt am Schreibtisch an dir selbst testen kannst.
- Nutzt die **2D-Bettzone `(x, y)` aus `0x0A04`** inklusive optional **drehbarer Bettzone (`bed_yaw_deg`)** für die Eckmontage am Gitterbett oder Beistellbett (filtert leere `(0, 0)`-Zielslots, mit automatischem Fallback auf das 1D-Abstandsfenster `0x0A16` inkl. Meter-/cm-Normalisierung und 4-Byte-Legacy-Float sowie `0x0A17`-Fallback) und asymmetrischer Entprellung (**10 s** rein / **60 s** raus), sodass Eltern neben dem Bett sauber ausgeblendet werden.
- Erkennt **grobe Körperbewegung** über Phasengeschwindigkeit und Doppler (`dop_index`), damit Umdrehen oder Herausheben keinen Fehlalarm auslöst.
- Sendet alle **2 s** ohne Deduplizierung, nutzt eine überlaufsichere 64-Bit-Uhr, verarbeitet große `0x0A08`-Point-Cloud-Frames sauber (bis 256 Bytes Payload) und setzt Atem- und Herzfrequenz bei leerem Bett oder Störung sauber auf `unknown` (`NAN`).
- Schaltet die helle WS2812-RGB-LED beim Start automatisch **aus** und bringt `captive_portal:` sowie `Restart`-/`Safe Mode`-Buttons zur sicheren Wiederherstellung mit.

## Auf das MR60BHA2-Kit (XIAO ESP32-C6) flashen

1. Im **ESPHome Builder** in Home Assistant (oder per lokaler ESPHome-CLI):
   - Kopiere den Ordner `esphome/components/checkbaby_mr60bha2/` in dein ESPHome-Konfigurationsverzeichnis unter `components/checkbaby_mr60bha2/` (oder aktiviere alternativ den auskommentierten GitHub-`external_components:`-Block in der YAML).
   - Kopiere `esphome/mr60bha2-checkbaby.yaml` in dein ESPHome-Konfigurationsverzeichnis und stelle sicher, dass `secrets.yaml` `wifi_ssid`, `wifi_password`, `api_encryption_key` (z. B. per `openssl rand -base64 32`), `ota_password` und `fallback_ap_password` enthält. Auf ESPHome `< 2026.9` ersetze `channel_colors: GRB` durch `rgb_order: GRB`.
2. Verbinde das MR60BHA2-Kit per USB-C und installiere die Firmware (alle späteren Updates funktionieren drahtlos per OTA).
3. Füge das Gerät in Home Assistant unter **Einstellungen → Geräte & Dienste → ESPHome** hinzu.

## Schreibtisch-Test (sofort an dir selbst testbar)

1. Stelle das MR60BHA2 aufrecht auf deinen Schreibtisch, ca. 60–90 cm vor deinem Brustkorb.
2. Stelle auf der ESPHome-Geräteseite in Home Assistant **Detection Profile** auf **`Adult (Desk Test)`**.
3. Zum schnelleren Testen kannst du **Leave Bed Delay** kurzzeitig auf `15 s` setzen (für das Kinderzimmer unbedingt wieder auf **`60 s`** zurückstellen!).
4. Prüfe vier Situationen:
   - **Ruhiges Atmen:** `Vital Status` zeigt `periodic`, `In Bed` ist `An`, `Breathing Rate` folgt deiner Atemfrequenz und `Heartbeat` zählt alle 2 s hoch.
   - **Luft anhalten (20–25 s, still sitzen):** Nach ~5–12 s springt `Vital Status` auf `no_motion` und `Breathing Rate` fällt sauber auf `0.0`.
   - **Schnell bewegen / vorbeugen:** `Vital Status` meldet kurz `gross_motion` und `Motion` wird `An`.
   - **Vom Schreibtisch weggehen:** Nach Ablauf von `Leave Bed Delay` geht `In Bed` auf `Aus`, `Vital Status` auf `bed_empty`, und sowohl `Breathing Rate` als auch `Heart Rate` wechseln sofort auf `unknown` (kein eingefrorener Puls mehr!).

## Montage im Kinderzimmer (Mittig oder Eckmontage)

- **Höhe & Neigung sind entscheidend:** Montiere den Sensor **50–80 cm** über der Matratze und neige ihn ca. **35–45° nach unten** auf die Brustkorb-Mitte (3D-Schrägabstand ca. 0,7–1,1 m – genau im Optimalbereich von 0,4–1,5 m), ohne Metall oder dickes Holz in der Sichtlinie. **Nicht flach auf Matratzenhöhe auflegen:** Bei zu flachem Winkel schrumpft die gemessene vertikale Brustkorb-Bewegung (`sin(α)`), und Decken oder Gitterstäbe schatten ab.
- **Eckmontage funktioniert hervorragend:** Eine 90°-Bettecke liegt bei diagonaler Ausrichtung (~30–35° Drehwinkel) sauber im weiten Öffnungswinkel des Radars. Stelle dazu **`Bed Zone Yaw`** (live in Home Assistant oder `bed_yaw_deg:` in der YAML) ein, damit die 2D-Bettzone exakt parallel zu den Bettkanten liegt und nicht in ein angrenzendes Elternbett hineinragt (besonders wichtig beim **Beistellbett**).
- **Greif- & Kabelsicherheit (wichtig!):** Babys greifen ab ca. 5–6 Monaten gezielt nach Dingen am Bettrand. Klemme niemals ein USB-versorgtes Gehäuse direkt in Griffweite auf das niedrige Holzgeländer. Befestige die Halterung starr an der Wand oder hoch an einer Himmelstange über der Ecke und führe das USB-Kabel strikt hinter Möbeln entlang (mind. **1 m** außer Reichweite der Gitterstäbe).
- Stelle **Detection Profile** wieder auf **`Infant (20-90/min)`** und **Leave Bed Delay** wieder auf **`60 s`**.

### Startwerte für gängige Kinderbetten & Beistellbetten (ca. 60 cm über der Matratze)

Da das Radar entlang seiner geneigten Achse den 3D-Schrägabstand misst, enthalten `X Max` / `Y Max` ca. 10–15 cm Projektionsreserve, während die Kante `X = 0` exakt entlang des Bettgitters zum Elternbett trennt:

| Montageposition & Bettmaß | `Bed Zone Yaw` | `X Min .. X Max` (cm) | `Y Min .. Y Max` (cm) | Hinweis |
|---|---|---|---|---|
| Mittig am Kopf-/Fußende (`60×120` / `70×140 cm`) | `0°` | `-45 .. +45` | `25 .. 120` (`140`) | Klassische Mittelmontage |
| **Linke Ecke**, nach rechts gedreht (`60×120 cm`) | `+35°` | `0 .. +75` | `20 .. 135` | `X = 0` trennt linke Kante / Elternbett |
| **Rechte Ecke**, nach links gedreht (`60×120 cm`) | `-35°` | `-75 .. 0` | `20 .. 135` | Spiegelbild zur linken Ecke |
| **Linke Ecke**, nach rechts gedreht (`70×140 cm`) | `+35°` | `0 .. +85` | `20 .. 155` | Großes Kinder-/Gitterbett |
| **Beistellbett (`50×90 cm`)**, linke Ecke | `+30°` | `0 .. +65` | `15 .. 105` | Blendet Eltern neben der offenen Seite sauber aus |

**10-Sekunden-Check:** Stelle dich direkt neben das Bettgitter (oder lege dich ins Elternbett) und prüfe, dass `In Bed` auf `Aus` bleibt; halte die Hand über die Matratzenmitte und prüfe, dass `In Bed` auf `An` springt. Falls links/rechts durch die Halterung gespiegelt sind, kehre einfach das Vorzeichen von **`Bed Zone Yaw`** um und spiegle **`X Min` / `X Max`**.

> **Open-Source-3D-Druck-Halterungsbausatz:** Parametrische, stützfrei druckbare OpenSCAD-Vorlagen für **Wand-Eckhalterungen** (sicherste Lösung für jedes Alter), **Bettpfosten-Eckklemmen + Rundstab**, HF-offene **MR60BHA2-Gehäuse** (nackte Platine oder offizielles Seeed-Case), **Universal-Kamera-Adapter** (UniFi G3/G4/G6 Instant, Tapo C110/C120, Reolink E1 Pro, `1/4"-20`), Kabelclips sowie eine **Netzteil-vs.-Powerbank-Anleitung** findest du unter [`hardware/3d-prints/`](../hardware/3d-prints/README.de.md).

## Mit CheckBaby koppeln

In den **Schlafplatz**-Einstellungen von CheckBaby (funktioniert sowohl mit Frigate-Kamera/Ton **als auch komplett im Radar-Only-Modus** ohne Kamera und Mikrofon):

| Feld im CheckBaby-Schlafplatz | ESPHome-Entität |
|---|---|
| **Vitalstatus-Sensor (Radar)** | `sensor.checkbaby_radar_crib_vital_status` |
| **Vital-Heartbeat-Sensor (Radar)** *(empfohlen)* | `sensor.checkbaby_radar_crib_heartbeat` |
| **Atemraten-Sensor (Radar)** | `sensor.checkbaby_radar_crib_breathing_rate` |
| **Herzraten-Sensor (Radar)** | `sensor.checkbaby_radar_crib_heart_rate` |
| **Präsenzsensor für das Bett** | `binary_sensor.checkbaby_radar_crib_in_bed` |
| **Bewegungssensor** *(optional, für Radar-Only)* | `binary_sensor.checkbaby_radar_crib_motion` |

### Diagnose-Entitäten (Hardware-Prüfung)

Drei Diagnose-Entitäten helfen dir direkt in Home Assistant bei der Verifikation deiner echten MR60BHA2-Hardware:

- **`text_sensor.checkbaby_radar_crib_radar_firmware`**: passiv empfangene Radar-Firmware-Version aus `0xFFFF` (z. B. `1.6.10` oder `1.6.12`, `unknown` bis zum ersten Empfang).
- **`sensor.checkbaby_radar_crib_phase_frame_rate`**: gemessene Empfangsrate der rohen `0x0A13`-Phasenframes in Hz (typischerweise ~10 Hz ab v1.6.4 bzw. ~25 Hz bei v1.6.3; `0 Hz` zeigt an, dass keine `0x0A13`-Frames ankommen und der Fallback auf die internen Raten greift).
- **`sensor.checkbaby_radar_crib_uart_checksum_errors`**: kumulierte TinyFrame-Prüfsummenfehler (sollte nach dem Boot auf `0` bleiben).

Lass den Schalter **Atembewegungs-Alarm** die ersten 1–2 Wochen im Schattenmodus (**aus**) laufen und prüfe jeden Morgen im Nachtbericht die Vital-Abdeckung und eventuelle Aussetzer, bevor du den Live-Alarm einschaltest.

## C++-DSP-Unit-Tests & parallele Rust-Konformitätssuite ausführen

```bash
g++ -std=c++17 -Wall -Wextra -Werror -O2 \
  -I esphome/components/checkbaby_mr60bha2 \
  esphome/tests/test_mr60bha2_dsp.cpp -o /tmp/test_mr60bha2_dsp
/tmp/test_mr60bha2_dsp
```

Eine parallele `no_std`-Rust-Implementierung exakt desselben UART-Parsers und DSP-Kerns (mit `riscv32imac-unknown-none-elf`-Cross-Compile, C-FFI-Brücke, UART-Replay-CLI und gemeinsamem C++/Rust-Konformitäts-Diff) liegt unter [`firmware-rs/`](../firmware-rs/README.de.md).

