# CheckBaby 3D-Druck-Eck- & Wandhalterungs-Bausatz (`hardware/3d-prints/`)

[English version](README.md)

> **Kein Medizinprodukt & wichtiger Kindersicherheitshinweis:** Dieser Halterungs-Bausatz befestigt einen Atembewegungs-Hinweis-Sensor (Seeed Studio MR60BHA2) sowie optional eine Kinderzimmer-Kamera. Halte dich stets an die Regeln für sicheren Babyschlaf (EN 716 / Safe Sleep): **Niemals lose Kabel, verschluckbare Kleinteile oder Lithium-Ionen-Powerbanks im oder über dem Babybett platzieren**, und von einer Bettrahmen-Klemme rechtzeitig auf eine starre Wandhalterung wechseln, bevor das Baby greifen oder sich hochziehen kann (ab ca. 5 Monaten).

![CheckBaby 3D-Druck-Eck- & Wandhalterungs-Bausatz](../../docs/assets/hardware/3d-mount-kit-showcase.png)

Dieser Ordner enthält ein **vollständig quelloffenes, parametrisches OpenSCAD-Halterungssystem**, damit Eltern weltweit auf jedem kleinen 3D-Drucker (≥ 180 × 180 mm Druckbett, **ohne Stützstrukturen / 0 Supports**) eine vibrationsfreie, 60-GHz-taugliche Eck- oder Wandhalterung für jedes Gitterbett oder Beistellbett drucken können.

---

## Warum genau dieser modulare Aufbau?

1. **Null Wackeln bei 60 GHz:** Bei 60 GHz erzeugt bereits **1 mm Bewegung der Halterung rund 144° falsche Atemphase**! Ein 60 cm hoher, komplett 3D-gedruckter Plastikarm schwingt und bricht leicht entlang der Druckschichten. Unsere Eckklemme nimmt deshalb einen günstigen, weltweit im Baumarkt erhältlichen **starren Rundstab** auf (**20 mm** Buchenrundholz/Alurohr, **16 mm** Rohr oder **19,05 mm = 3/4"** US-Rundstab – ca. 2 €), während unsere **Wand-Eckhalterung** direkt starr an der Wand über der Bettecke verschraubt wird.
2. **Passt 1:1 zu CheckBabys drehbarer 2D-Bettzone (`bed_yaw_deg`):** Beide Halterungen positionieren den MR60BHA2 **50–80 cm über der Matratze**, **35–45° nach unten** geneigt und **30–35° diagonal ins Bett** gedreht — exakt passend zum Live-Regler **`Bed Zone Yaw`** in Home Assistant, damit Eltern neben einem Beistellbett sauber ausgeblendet bleiben.
3. **HF-saubere 60-GHz-Öffnung:** Das MR60BHA2-Gehäuse lässt die Vorderseite der 2T2R-60-GHz-Antenne **zu 100 % offen** (keine Dämpfung, keine Strahlverzerrung durch Infill-Muster), klemmt das Modul aber in einer 2-teiligen M3-Verschraubung unverlierbar fest – es kann niemals nach unten ins Bett fallen.
4. **Universeller Kamera-Adapter:** Über genau dasselbe M5-Klemmsystem lässt sich oberhalb des Radars (64–76 mm vertikaler Abstand – niemals im 60-GHz-Strahl!) ein Kamera-Kopf montieren, der **Ubiquiti UniFi G3 / G4 / G6 Instant**, **TP-Link Tapo C110 / C120**, **Reolink E1 / E1 Pro** sowie jede **1/4"-20-Stativkamera** aufnimmt.

---

## Wahl der Befestigung (Sicherheit zuerst!)

| Variante | Benötigte Druckteile | Alter & Sicherheit |
|---|---|---|
| **Option A: Wand-Eckhalterung *(Sicherste Lösung — empfohlen)*** | `02_wall_corner_bracket.scad` + `04_mr60bha2_radar_cradle.scad` (+ optional `05_universal_camera_mount.scad`) | **Alle Altersstufen (0–24+ Monate).** 60–80 cm über der Bettecke fest an der Wand verschraubt — selbst für stehende Kleinkinder unerreichbar. |
| **Option B: Bohrfreie Bettpfosten-Eckklemme + Rundstab** | `01_crib_corner_clamp.scad` + `03_rod_top_head.scad` + `04_mr60bha2_radar_cradle.scad` + 4–6× `06_cable_clip.scad` (+ optional `05_universal_camera_mount.scad`) | **Nur für Neugeborene (~0–5 Monate, vor dem Greifen/Hochziehen).** Umfasst den Holz-Eckpfosten mit außenliegenden selbstsichernden M5-Muttern; rechtzeitig vor dem Greifalter auf Option A wechseln! |

---

## Druckteile & Einstellungen

Alle `.scad`-Dateien nutzen gemeinsame Maße und M5-GoPro-kompatible Gelenke aus [`lib_joints.scad`](lib_joints.scad) und liegen flach auf `Z = 0` für **komplett stützfreien Druck**:

| Datei | Aufgabe | Wichtige Customizer-Parameter | Bauraum (Standard) |
|---|---|---|---|
| [`01_crib_corner_clamp.scad`](01_crib_corner_clamp.scad) | 2-teilige Eckpfosten-Klemme + senkrechte Rundstab-Aufnahme + Außen-Kabelnut | `post_x_mm` (`32`), `post_y_mm` (`32`), `pad_mm` (`1.5`), `rod_diameter_mm` (`20.0` / `16.0` / `19.05`) | `154 × 82 × 52 mm` |
| [`02_wall_corner_bracket.scad`](02_wall_corner_bracket.scad) | Starre Wandplatte mit festem Eck-Drehwinkel + Radar- & optionalem oberen Kamera-M5-Gelenk (76 mm Abstand) | `corner_yaw_deg` (`35`), `mirror_right` (`false`/`true`), `enable_camera_arm` (`true`/`false`) | `63 × 134 × 54 mm` |
| [`03_rod_top_head.scad`](03_rod_top_head.scad) | M5-Klemmschelle für den Rundstab (stufenlose 360°-Drehung!) + Radar- & optionales oberes Kamera-Gelenk (64 mm Abstand) | `rod_diameter_mm` (`20.0`), `enable_camera_arm` (`true`/`false`) | `30 × 73 × 94 mm` |
| [`04_mr60bha2_radar_cradle.scad`](04_mr60bha2_radar_cradle.scad) | 2-teiliges M3-verschraubtes HF-offenes Gehäuse + hinteres 2-Steg-M5-Gelenk + USB-C-Ausschnitt + Zugentlastung | `fit_mode`: `"bare_pcb"` (`30 × 48 mm` Kit) oder `"seeed_case"` (`35 × 54 × 22 mm` Printables #1326287 / MakerWorld #913668) | `118 × 55 × 26 mm` |
| [`05_universal_camera_mount.scad`](05_universal_camera_mount.scad) | Universelle `58 × 58 mm` Platte mit zentralem `1/4"-20`-Loch + M3-Langlöchern (16–44 mm) + hinterer USB-Kerbe | `plate_w` (`58`), `plate_h` (`58`) | `58 × 58 × 28 mm` |
| [`06_cable_clip.scad`](06_cable_clip.scad) | Aufclipsbare externe USB-Kabelklemme für den Rundstab (4–6× drucken) | `rod_diameter_mm` (`20.0`), `cable_channel_d` (`6.2`) | `26 × 36 × 14 mm` |

### Druckeinstellungen & 60-GHz-Filament-Regeln

- **Material:** Einfaches, ungefärbtes/mattweißes **PETG** (empfohlen wegen Klemm-Elastizität und Wärmebeständigkeit) oder **PLA**.
- **VERBOTEN für `04_mr60bha2_radar_cradle.scad`:** Carbonfaser- (CF), Metall-, Seiden-/Glitzer-, Nachleucht- (Metalloxid-) oder leitfähige schwarze Filamente — diese reflektieren oder dämpfen 60-GHz-Radarwellen!
- **Radom-Hinweis:** Unser Gehäuse lässt die Antennenseite 100 % frei. Falls später eine Staubabdeckung ergänzt wird, nur schlichtes nicht-metallisches PLA/PETG mit **1,5 mm Wandstärke** ($\approx \lambda_d / 2$ bei 60 GHz für $\varepsilon_r \approx 2{,}8$) und **100 % Vollmaterial-Infill** verwenden (niemals Waben-/Gyroid-Infill vor der Antenne).
- **Slicer-Werte:** `0,2 mm` Schichthöhe, `4` Außenwände (Perimeter), `5` Boden-/Deckschichten, `25–30 %` Gyroid-Infill, **Stützstrukturen AUS**.

---

## Weltweite Stückliste (Baumarkt / Normteile)

Alle Schrauben sind weltweite Standard-Normteile:

- **Für Option A (Wandmontage):**
  - 2–3× `4,0–4,5 mm` Senkkopf-Wandschrauben + passende Dübel
  - 1× `M5 × 25 mm` Schraube + **selbstsichernde** `M5`-Mutter (Nyloc) pro Kopf (nur Radar = 1, Radar + Kamera = 2)
  - 4× `M3 × 25 mm` Schrauben + 4× `M3`-Nyloc-Muttern (für `bare_pcb`; für `seeed_case` `M3 × 30 mm`)
- **Zusätzlich für Option B (Eckklemme + Rundstab):**
  - 1× starrer Rundstab (`20 mm` Buchenrundholz/Alurohr/Installationsrohr, `16 mm` Rohr oder `3/4"` = `19,05 mm` US-Rundstab), ca. 65–85 cm lang
  - 4× `M5 × 30 mm` Schrauben + 4× `M5`-Nyloc-Muttern (Klemme) + 1× `M5 × 20 mm` Schraube + `M5`-Mutter (Stab-Arretierung)
  - 1× `M5 × 25 mm` Schraube + `M5`-Nyloc-Mutter (Kopf-Klemmschelle)
  - Selbstklebendes Moosgummi-/Silikon-Antirutschband (`1,5 mm` stark) zum Schutz des Holz-Bettrahmens
- **Für den Kamera-Adapter (`05_universal_camera_mount.scad`):**
  - 2× `M3 × 10 mm` Schrauben + 2× `M3`-Nyloc-Muttern (für Original-Wandplatte der Kamera) **oder** 1× `1/4"-20 × 1/2"` Stativschraube
- **Kabelführung:** Kleine Kabelbinder (für die hinteren Zugentlastungsschlitze) + selbstklebender Wand-Kabelkanal, damit niemals Kabel innerhalb von 1 m Reichweite hängen.

---

## Stromversorgung: USB-Steckernetzteil vs. Powerbank

Das Seeed Studio MR60BHA2 Kit (XIAO ESP32-C6 + 60-GHz-Radar) benötigt im Dauerbetrieb ca. **0,8 W** (~160 mA bei 5 V, kurze WLAN-/Radar-Spitzen bis ~300–500 mA).

| Versorgung | Vorteile | Worauf unbedingt achten? |
|---|---|---|
| **Zertifiziertes 5-V- / ≥ 1-A-Marken-USB-C-Netzteil *(Empfehlung fürs Kinderzimmer)*** | Wartungsfreier 24/7-Betrieb; kein leeres Akku-Risiko um 3 Uhr nachts; geringe Restwelligkeit (`≤ 50 mV` laut ADT6101P-Spezifikation) hält das 60-GHz-Phasen-SNR sauber | Keine billigen No-Name-Netzteile mit starkem Schaltnetzteil-Rauschen verwenden. Das 2–3 m lange USB-C-Kabel strikt hinter Möbeln und ≥ 1 m außer Griffweite führen. |
| **USB-Powerbank *(mobil / Reise / keine Steckdose in Bettnähe)*** | Sehr saubere Gleichspannung (kaum Rauschen); kein Wandkabel | **Laufzeit (nur Radar):** `10.000 mAh` (~37 Wh) ≈ **35–38 h (~3 Nächte)**; `20.000 mAh` (~74 Wh) ≈ **70–75 h (~6 Nächte)**. Mit zusätzlicher 3–5-W-WLAN-Kamera sinkt die Laufzeit stark auf ~6–14 h. **Auto-Abschaltung testen:** ~160 mA halten die meisten Powerbanks wach, aber unbedingt vorher 24 h testen (manche brauchen den „Low-Current-Modus“). **Watchdog:** Läuft der Akku nachts auf 0 %, meldet CheckBaby korrekt eine `vital_sensor`-Störung – feste Lade-Routine einplanen! **Sicherheit:** Lithium-Ionen-Powerbanks **immer außerhalb** des Bettes auf Regal/Boden lagern, niemals über der Matratze! |

---

## Kameras & Montage (Ubiquiti UniFi Instant & günstige lokale Alternativen)

Unsere Universal-Platte ([`05_universal_camera_mount.scad`](05_universal_camera_mount.scad)) passt auf fast jede kompakte Kamera, die einen lokalen RTSP-Stream für Frigate liefert:

| Kamera | Ca.-Preis | Auflösung / Nachtsicht / Ton | Befestigung an `05_universal_camera_mount` | Lokaler RTSP- / Frigate-Hinweis |
|---|---|---|---|---|
| **Ubiquiti UniFi G3 Instant** *(eingestellter Klassiker)* | früher ~29 € | 1080p, IR, 2-Wege-Audio, 78 g | Zentrales `1/4"-20`-Gewinde **oder** Original-Wandplatte an M3-Langlöchern | Benötigt zwingend eine **UniFi-Protect-Konsole** (UDM / Cloud Gateway Max / UNVR / Cloud Key) für RTSP(S). |
| **Ubiquiti UniFi G4 Instant** (`UVC-G4-INS`) | ~99–115 € | 2K, 6 m IR, 2-Wege-Audio, 125 g (`81,6×50×47,2 mm`), USB-C | Beiliegende 2-Loch-Original-Wandplatte mit 2× M3×10 + Nyloc-Muttern an die M3-Langlöcher schrauben, Kamera einklicken | Benötigt **UniFi-Protect-Konsole** für RTSP(S). Sehr kompakt & hochwertig, falls UniFi schon vorhanden ist! |
| **Ubiquiti UniFi G6 Instant** (`UVC-G6-INS`) | ~179 €+ | 4K, IR, 2-Wege-Audio, USB-C | Gleiche 2-Loch-Original-Wandplatte an M3-Langlöchern | Benötigt **UniFi-Protect-Konsole** für RTSP(S). |
| **TP-Link Tapo C110 / C120** *(günstigster Standalone-Tipp)* | ~25–35 € | 2K, lokales RTSP + ONVIF, 2-Wege-Audio; **C120 hat unsichtbares 940-nm-IR** (kein rotes Glimmen!) | Beiliegende Montageplatte an M3-Langlöchern verschrauben | **Keine Konsole & kein Abo nötig** – lokalen Kamera-Account in der Tapo-App aktivieren, danach Internetzugang im Router sperren. |
| **Reolink E1 / E1 Pro (E330)** *(WLAN + LAN ohne Abo)* | ~35–55 € | 3K 5MP (E1 Pro), 850-nm-IR, 2-Wege-Audio, WLAN + **RJ45-LAN** | Beiliegende Bajonett-Platte an M3-Langlöchern verschrauben | **Keine Konsole & kein Abo nötig** – RTSP (Port 554) & ONVIF (8000) im kostenlosen Reolink-Desktop-Client aktivieren. |

---

## Eigene STLs erzeugen (OpenSCAD)

1. **Per Oberfläche (am einfachsten für eigene Bettmaße):** Beliebige `.scad`-Datei in [OpenSCAD](https://openscad.org/) öffnen → **Customizer** einblenden (`Fenster → Customizer`) → `post_x_mm`, `post_y_mm`, `rod_diameter_mm`, `corner_yaw_deg` oder `fit_mode` anpassen → **F6 (Rendern)** → **Als STL exportieren**.
2. **Per Kommandozeile (alle 8 Standard-STLs auf einmal bauen & prüfen):**

```bash
# Alle 8 Standard-STLs nach hardware/3d-prints/dist/ exportieren
./hardware/3d-prints/build_stls.sh

# 0 Warnungen, wasserdichte 2-Manifold-Geometrie & Druckbett-Größe prüfen (ohne dist/ anzulegen)
./hardware/3d-prints/build_stls.sh --check
```
