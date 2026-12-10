<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/brand/logo-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/brand/logo-light.png">
  <img alt="CheckBaby" src="docs/assets/brand/logo-light.png" width="420">
</picture>

### Lokales Babyphone für Home Assistant

Verbindet **Frigate**-Audio & -Video, optionale **60-GHz-mmWave-Radar**-Atembewegungs-Hinweise (`Seeed MR60BHA2`), optionale **datenschutzfreundliche KI-Prüfungen** und **3D-druckbare Halterungen** — installiert über HACS / den Home-Assistant-Marketplace.

[English](README.md) · **Deutsch** · [Dokumentation](docs/de/README.md) · [MR60BHA2-Firmware](esphome/README.de.md) · [3D-Druck-Halterungen](hardware/3d-prints/README.de.md) · [Labor](lab/README.de.md)

[![CI](https://github.com/Puma7/HACheckBaby/actions/workflows/ci.yml/badge.svg)](https://github.com/Puma7/HACheckBaby/actions/workflows/ci.yml)
[![Lab](https://github.com/Puma7/HACheckBaby/actions/workflows/lab.yml/badge.svg)](https://github.com/Puma7/HACheckBaby/actions/workflows/lab.yml)
[![Home Assistant 2026.2+](https://img.shields.io/badge/Home%20Assistant-2026.2%2B-41BDF5?logo=home-assistant&logoColor=white)](https://www.home-assistant.io/)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
[![License: MIT](https://img.shields.io/badge/License-MIT-1A6B7C.svg)](LICENSE)
[![Languages: EN | DE](https://img.shields.io/badge/Languages-EN%20%7C%20DE-0F2942.svg)](README.md)

</div>

---

> [!WARNING]
> **CheckBaby ist KEIN Medizinprodukt.** Es liefert einen **Atembewegungs-Hinweis**, keine medizinische Atemüberwachung und keinen Schutz vor plötzlichem Kindstod (SIDS). Es kann ohne Vorwarnung ausfallen. Es unterstützt deine Aufsicht und die Regeln für sicheren Babyschlaf, ersetzt aber beides nicht. Betreibe stets ein einfaches klassisches Audio-Babyphone als unabhängige Rückfallebene.

---

## Screenshots (Live aus dem CheckBaby-Labor)

Alle folgenden Aufnahmen stammen direkt aus einer echten Home-Assistant-`2026.12`-Instanz im [CheckBaby-Labor](lab/README.de.md) mit simulierten Geräten und einer schematischen Bett-Zeichnung (es werden niemals Aufnahmen echter Kinder in dieses Repository aufgenommen).

### Live-Kinderzimmer-Dashboard — Ruhiger Schlaf vs. aktiver kritischer Alarm

| Ruhiger Schlaf (`Asleep`, `-50 dBFS`, Radar `36 /min` & `128 bpm`) | Eskalierter Weinen-Alarm (`Critical`, `-19 dBFS`, Ein-Tippen-Quittierung) |
|---|---|
| ![CheckBaby Dashboard — Ruhiger Schlaf](docs/assets/screenshots/lab-dashboard-calm.png) | ![CheckBaby Dashboard — Aktiver Alarm](docs/assets/screenshots/lab-dashboard-alert.png) |

*Im rechten Screenshot direkt sichtbar: Selbst wenn die optionale KI-Bewertung `All fine` meldet, eskaliert CheckBabys deterministischer Weinen-Alarm dennoch auf `Critical` — die KI darf Kontext ergänzen oder hochstufen, aber niemals einen deterministischen Alarm unterdrücken.*

### Native Home-Assistant-Integration & Geräteansicht

| Integrationsübersicht (`custom_components/checkbaby/brand/`) | Gerätesteuerung, Diagnose & Aktivitätsprotokoll |
|---|---|
| ![CheckBaby Integrationsübersicht](docs/assets/screenshots/lab-integration-overview.png) | ![CheckBaby Gerätesteuerung](docs/assets/screenshots/lab-device-controls.png) |

---

## Architektur auf einen Blick

CheckBaby trennt seinen **deterministischen, lokalen Kern** (`custom_components/checkbaby/monitor.py`) strikt von optionalen Vitalquellen und optionaler KI-Prüfung. Alle Alarmstufen arbeiten vollständig lokal ohne Cloud-Zwang.

```mermaid
flowchart LR
    subgraph Sources["Lokale Signalquellen"]
        F["Frigate MQTT / Entitäten<br/>(Weinen, Schrei, dBFS, Bewegung, Zonen)"]
        S["Optionale Raumsensoren<br/>(Tür, Bettpräsenz, Klima, Rauch, Internet)"]
        R["Optionales 60-GHz-Radar / Vital-Engine<br/>(Seeed MR60BHA2 C++/Rust-DSP oder RTSP-Engine)"]
        A["Optionale KI-Aufgabe<br/>(Gemini, OpenRouter oder lokales Ollama)"]
    end

    subgraph Core["CheckBaby-Kern (Home Assistant)"]
        M["Deterministische Zustandsmaschine & Regeln<br/>Fail-Closed-Watchdog · Gelernter Grundpegel<br/>Privatmodus · 3 Alarmstufen"]
    end

    subgraph Outputs["Mehrkanal-Alarme & Sicherheitsnetz"]
        P["Companion-App-Push<br/>(iOS Critical · Android Alarm + TTS · Gesehen / Ruhe)"]
        L["Lokaler Schlafzimmer-Alarm<br/>(Sirene / Lampe — ohne Internet)"]
        D["Dead-Man-Ausfall-Summer<br/>(ESPHome-Lebenszeichen-Rückfallebene)"]
        U["HA-Dashboard, Benachrichtigungen<br/>Schlafprotokoll & Morgenbericht"]
    end

    F --> M
    S --> M
    R --> M
    A -. "Ergänzt oder stuft nur hoch<br/>(im Privatmodus blockiert)" .-> M
    M --> P
    M --> L
    M --> D
    M --> U
```

---

## Wichtige Funktionen

- **5-Schritte-Einrichtung in der Oberfläche (ohne YAML):** Kind-Profil (Neugeborenes / Säugling / Kleinkind), Schlafplätze (mehrere je Kind, mehrere Kinder), Handys bequem per Häkchen, optionale KI-Aufgabe und Zweckbestimmung direkt in Home Assistant einrichten.
- **Flexible Quellen — inklusive Nur-Radar-Betrieb:** Funktioniert mit Frigate über MQTT (`audio/crying`, `audio/yell`, `audio/scream`, `audio/cough`, `audio/dBFS`, `status/audio`, Bewegung, Person, Haustier in der Bettzone), einfachen Home-Assistant-Entitäten oder **allein mit einer Radar-/Vitalquelle** ganz ohne Kamera und Mikrofon.
- **Kind-Zustand & gelernter Grundpegel:** Erkennt `schläft`, `unruhig`, `wach`, `weint`, `betreut`, `nicht im Bett` und `unbekannt` über Zeitdauern statt Einzelereignisse und blendet konstantes weißes Rauschen automatisch aus.
- **Dreistufige Alarm-Eskalation:**
  - **Hinweis (`INFO`):** Leise Hinweise (Raumklima/Luftfeuchte, Wachfenster-Hinweise, unkritische Störungen), ohne jemanden zu wecken.
  - **Warnung:** Geht zuerst an das Elternteil im Dienst und eskaliert nach einstellbarer Zeit (Standard 3 min) an alle.
  - **Kritisch:** Durchbricht „Nicht stören“ (iOS Critical Alerts, Android `alarm_stream` + optionales `TTS` über `alarm_stream_max`), ignoriert Sperrzeiten, wiederholt alle 30 s und schaltet nach 60 s (bei Internetausfall sofort) einen **lokalen Alarm (Sirene / Licht)** im Schlafzimmer ein.
  - Interaktive Push-Tasten (**Gesehen**, **5 min Ruhe**, **Live**), optionaler Schalter zum Ausblenden des Kamerabilds auf Sperrbildschirmen (`push_image`), Babysitter-Modus sowie parallele Meldungen in Home Assistants eigener Benachrichtigungsglocke.
- **Fail-Closed-Ausfallüberwachung & Dead-Man-Summer:** Jede aktive Quelle wird dauerhaft überwacht — fällt eine Quelle aus oder hängt sie, meldet CheckBaby eine Störung (`unbekannt`), niemals „schläft“. Inklusive Herunterfahren-/Unterbrechungsmeldungen und Lebenszeichen für einen externen ESPHome-Ausfall-Summer (`docs/examples/esphome-deadman-buzzer.yaml`).
- **Optionale datenschutzfreundliche KI-Bewertung:** Bindet beliebige Home-Assistant-`ai_task`-Modelle (Google Gemini, OpenRouter oder lokales Ollama) mit festem Antwortschema, Stundenbudget, Zeitlimit und Ausweichkette an. Erreicht allein höchstens eine Warnung, kritisch erst nach bestätigendem zweiten Blick, liefert Zusatzkontext bei `no_breathing`-Alarmen (`no_breathing_ai`), **unterdrückt niemals deterministische Alarme** und sendet im **Privatmodus kein einziges Bild**.
- **Optionale 60-GHz-mmWave-Radar-Firmware (C++ & Rust):** Eigene ESPHome-Firmware ([`esphome/`](esphome/README.de.md)) samt parallelem `#![no_std]`-Rust-DSP-Crate ([`firmware-rs/`](firmware-rs/README.de.md)) für das **Seeed Studio MR60BHA2 Kit (XIAO ESP32-C6)** — wertet rohe `0x0A13`-Phasenframes mit live umschaltbaren Säuglings-/Erwachsenen-Spektralbändern, drehbarer 2D-Bettzone (`bed_yaw_deg`) für Eckmontage, Grobbewegungserkennung und explizitem `vital_status` (`periodic` / `gross_motion` / `no_motion` / `bed_empty` / `unusable`) aus. Atembewegungs-Alarme laufen **standardmäßig im Schattenmodus**, bis sie validiert sind.
- **Alltagshelfer:** Schlafprotokoll, Schlafsack-TOG-Empfehlung, Wachfenster-Sensor „Meistens müde ab“, Husten-Zähler, automatischer Morgenbericht mit 7-Nächte-Vital-Basiswerten, Ton-Weiterleitung (VOX) auf einen Lautsprecher, geführter Funktionstest und datensparsamer Diagnose-Download.

---

## 3D-Druck-Eck- & Wandhalterungs-Bausatz (`hardware/3d-prints/`)

![CheckBaby 3D-Druck-Eck- & Wandhalterungs-Bausatz](docs/assets/hardware/3d-mount-kit-showcase.png)

Damit Eltern weltweit das System mit Standard-Modulen und Baumarkt-Normteilen nachbauen können, enthält [`hardware/3d-prints/`](hardware/3d-prints/README.de.md) **6 parametrische, komplett stützfreie OpenSCAD-Modelle** (≥ 180 × 180 mm Druckbett, verifiziert wasserdicht 2-Manifold & 0–60° kollisionsfrei):

- **Option A — Wand-Eckhalterung *(Sicherste Lösung — empfohlen für 0–24+ Monate)*:** Starr an der Wand über der Bettecke verschraubt mit eingebautem 35°-Drehwinkel passend zu CheckBabys `Bed Zone Yaw`, völlig außerhalb der Reichweite des Kindes.
- **Option B — Bohrfreie Bettpfosten-Eckklemme + Baumarkt-Rundstab *(nur Neugeborene ~0–5 Monate)*:** Umfasst Holz-Eckpfosten (18–55 mm) von außen und nimmt einen starren **20-mm-** (EU), **16-mm-** oder **3/4"- / 19,05-mm-** (US) Rundstab auf, damit das 60-GHz-Radar nicht durch federnde Plastikarme verfälscht wird.
- **MR60BHA2 60-GHz-HF-offenes Gehäuse:** 2-teiliges M3-verschraubtes Gehäuse mit **100 % offener Antennen-Vorderseite** sowohl für die nackte `30 × 48 mm`-Platine als auch für Seeeds offizielles 3D-Gehäuse (nur normales nicht-metallisches PLA/PETG verwenden!).
- **Universeller Kamera-Adapter (`58 × 58 mm`):** Passend für **Ubiquiti UniFi G3 / G4 / G6 Instant** *(benötigt UniFi-Protect-Konsole für RTSP)*, **TP-Link Tapo C110 / C120** *(lokales RTSP ohne Konsole, C120 mit unsichtbarem 940-nm-IR)*, **Reolink E1 / E1 Pro** *(lokales RTSP + LAN)* sowie jede `1/4"-20`-Stativkamera.
- Ausführlicher **USB-Steckernetzteil-vs.-Powerbank-Leitfaden** (Laufzeitrechnung, Restwelligkeit, Auto-Abschaltung, Kabel- & Akku-Sicherheit) in [`hardware/3d-prints/README.de.md`](hardware/3d-prints/README.de.md).

---

## Ehrlicher Stand & Grenzen

Lies diesen Abschnitt vor der Installation. CheckBaby befindet sich in aktiver Entwicklung vor v1.0:

| Komponente | Automatisierte CI- & Labor-Prüfung | Status an echter Kinderzimmer-Hardware |
|---|---|---|
| **Home-Assistant-Integration** (`custom_components/checkbaby/`) | **615 pytest-Tests (100 % Coverage)** auf HA 2026.2 (Py 3.13) & HA 2026.10+ (Py 3.14); `mypy` strict & `pyright` strict (**0 Fehler**); **96-Punkte-Echtzeit-Labor (HA 2026.12)**; `hassfest` & `hacs` | Erste reale HA-Installation erfolgt; echte Handy-DND-Pushs, reale Frigate-MQTT-Topics und echte KI-Anbieter müssen noch am eigenen System geprüft werden ([Phase-0-Checkliste](docs/development/phase-0-checkliste.md)) |
| **MR60BHA2 ESPHome C++- & Rust-DSP** (`esphome/`, `firmware-rs/`) | C++17-ASan/UBSan-Unit-Tests; echter ESPHome-2026.11-/ESP-IDF-5.5.6-RISC-V32-Build (0 Warnungen); Rust-`no_std`-Cross-Compile + **0-Diff C++/Rust-Konformität (31 Prüfpunkte)** | Schreibtisch-Test an Erwachsenem (`Adult (Desk Test)`) und ≥ 14-Nächte-Schattenbetrieb stehen noch aus; **an Säuglingen unvalidiert, standardmäßig Schattenmodus** |
| **3D-Druck-Halterungs-Bausatz** (`hardware/3d-prints/`) | Alle 8 Standard-STLs + Grenzpresets geprüft: **0 OpenSCAD-Warnungen, wasserdicht 2-Manifold**, **22/22 3D-CSG-Kollisionstests (`0°–60°`) bestanden** | Bereit für erste Probedrucke & Feedback am echten Kinderbett |
| **Kamera-Vital-Engine** (`engine/`) | Vollständige `pytest`- & strikte `mypy`-Suite + Echtprozess-Laborlauf gegen synthetische Testmuster | Bisher nur mit künstlichen Mustern getestet; nie an echter Kamera oder echtem Kind gelaufen |

---

## Voraussetzungen

- **Home Assistant 2026.2 oder neuer** (mit HACS oder Home Assistant 2026.11+ Marketplace)
- Ein **MQTT-Broker** und die MQTT-Integration (für Frigate und/oder die Vital-Engine)
- **Frigate** mit Audio-Erkennung (`crying` und `yell` unter `audio.listen`) — *oder* einfache Home-Assistant-Entitäten / reiner Radar-Betrieb
- Die **Home-Assistant-Companion-App** auf den Handys der Eltern (sowie dringend empfohlen: eine lokale Sirene oder Lampe im Schlafzimmer, die ohne Internet funktioniert)

---

## Installation

[![In Home Assistant öffnen und dieses Repository direkt in HACS hinzufügen.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Puma7&repository=HACheckBaby&category=integration)

1. **Über HACS / Home-Assistant-Marketplace hinzufügen:**
   - **Ein-Klick-HACS:** Button oben anklicken → **Herunterladen** → Home Assistant neu starten.
   - **Manuell in HACS:** HACS → Integrationen → `⋮` → **Benutzerdefinierte Repositories** → `https://github.com/Puma7/HACheckBaby` (Typ: **Integration**) hinzufügen → **Herunterladen** → Home Assistant neu starten.
   - **HA 2026.11+ Marketplace:** **Einstellungen → Marketplace → Über Link hinzufügen** → `https://github.com/Puma7/HACheckBaby` einfügen.
2. **CheckBaby einrichten:** **Einstellungen → Geräte & Dienste → Integration hinzufügen → CheckBaby** und die 5 kurzen Seiten ausfüllen (Kind, Schlafplatz, Benachrichtigungsziele, optionale KI-Bewertung, Zweckbestimmung).
3. **Vor der ersten Nacht testen:** Handy stumm / auf „Nicht stören“ schalten, auf der Geräteseite **Testalarm** drücken, prüfen ob er ertönt und den Zustellbericht in den Benachrichtigungen von Home Assistant lesen. **Überwachung** einschalten, wenn das Kind schläft.

Alle Einzelschritte samt erstem Funktionstest stehen unter [**Installation**](docs/de/installation.md).

---

## Dokumentation & Repository-Übersicht

### Benutzer-Dokumentation ([Deutsch](docs/de/README.md) · [English](docs/en/README.md))

| Seite | Inhalt |
|---|---|
| [Installation](docs/de/installation.md) | Voraussetzungen, HACS/Marketplace-Installation, 5-Schritte-Einrichtung, Funktionstest |
| [Frigate](docs/de/frigate.md) | MQTT-Topics, Frigate-Audio-Konfiguration, Betrieb ohne Frigate |
| [So funktioniert es](docs/de/how-it-works.md) | Kind-Zustände, Alarmstufen, Eskalation, Watchdog, Grundpegel, Privatmodus |
| [Entitäten und Aktionen](docs/de/entities-and-actions.md) | Vollständige Übersicht aller Entitäten, Aktionen und Rückgabewerte |
| [KI-Bewertung](docs/de/ai-assessment.md) | Einrichten von `ai_task`, Schema, Sicherheits-Leitplanken, Einwilligung & Datenschutz |
| [Vitalquellen](docs/de/vital-sources.md) | Atembewegungs-Hinweis, Radar- & Vital-Engine-Regeln, Schattenmodus, Grenzen |
| [Hardware](docs/de/hardware.md) | Kameras, Stückliste, sichere Montage & Kabelsicherheit |
| [Sicherheit und Datenschutz](docs/de/safety-and-privacy.md) | Zweckbestimmung, Regeln für sicheren Schlaf, Netztrennung, Cloud-KI |
| [Fehlersuche](docs/de/troubleshooting.md) | Jede Störung, stumme Pushs beheben, Weinen-Erkennung prüfen |

### Hardware, Firmware, Beispiele & Labor

| Verzeichnis | Inhalt |
|---|---|
| [`esphome/`](esphome/README.de.md) | Eigene ESPHome-C++-DSP-Firmware & Flash-Konfiguration für das Seeed Studio MR60BHA2 Kit ([English](esphome/README.md)) |
| [`firmware-rs/`](firmware-rs/README.de.md) | Paralleler `#![no_std]`-Rust-DSP-Crate, C-FFI-Bibliothek & Offline-UART-Replay-CLI ([English](firmware-rs/README.md)) |
| [`hardware/3d-prints/`](hardware/3d-prints/README.de.md) | Parametrischer OpenSCAD-Eck- & Wandhalterungs-Bausatz + Strom- & Kamera-Leitfaden ([English](hardware/3d-prints/README.md)) |
| [`engine/`](engine/README.de.md) | Eigenständige Video-Mikrobewegungs-Vital-Engine (Docker / Python / MQTT) ([English](engine/README.md)) |
| [`docs/examples/`](docs/examples) | Deutsche & englische Dashboards, Frigate-Kamera-YAML, Dead-Man-Summer-YAML |
| [`blueprints/`](blueprints/automation/checkbaby) | Fertige Home-Assistant-Automations-Vorlagen (Ruhiges Haus, Alarmlicht, Sanfte Beruhigung, Standalone-Radar) |
| [`lab/`](lab/README.de.md) | Echtes Home Assistant + Mosquitto Abnahme- & interaktives UI-Labor ([English](lab/README.md)) |

---

## Entwicklung & Mitwirken

Beiträge sind herzlich willkommen! Die **primäre Repository-Sprache ist Englisch**, deutsche Übersetzungen werden direkt parallel gepflegt.

- Lies [`CONTRIBUTING.de.md`](CONTRIBUTING.de.md) ([English](CONTRIBUTING.md)) und [`AGENTS.md`](AGENTS.md) für Architekturregeln und lokale Testbefehle.
- Siehe [`docs/development/audit-and-roadmap.de.md`](docs/development/audit-and-roadmap.de.md) ([English](docs/development/audit-and-roadmap.md)) für den vollständigen Audit- & Roadmap-Stand.
- Siehe [`docs/development/phase-0-checkliste.md`](docs/development/phase-0-checkliste.md) ([English](docs/development/phase-0-checklist.md)) für die Prüfungen an echter Hardware.
- Änderungen stehen in [`CHANGELOG.md`](CHANGELOG.md).

## Lizenz

Veröffentlicht unter der [MIT-Lizenz](LICENSE).
