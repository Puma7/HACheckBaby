<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/brand/logo-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/brand/logo-light.png">
  <img alt="CheckBaby" src="docs/assets/brand/logo-light.png" width="420">
</picture>

### Lokales Babyphone für Home Assistant

Verbindet **Frigate**-Audio & -Video, optionale **60-GHz-mmWave-Radar**-Atembewegungs-Hinweise (`Seeed MR60BHA2`), optionale **datenschutzfreundliche KI-Prüfungen** — installiert über HACS / den Home-Assistant-Marketplace.

[English](README.md) · **Deutsch** · [Dokumentation](docs/de/README.md) · [MR60BHA2-Firmware](esphome/README.de.md) · [Prüfstandsmuster](hardware/3d-prints/README.de.md) · [Labor](lab/README.de.md)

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

### Die CheckBaby-Seite — ein Satz, das Bild, ein großer Knopf

![Die CheckBaby-Seite: ruhig, Weinen und eine Störung mit Hilfe](docs/assets/screenshots/parents-view.de.png)

Sie kommt mit der Integration, in der Seitenleiste und als Karte. Fehlt ein Sensor oder die Verbindung, zeigt sie nie eine ruhige Nacht.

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

- **Geführte Einrichtung (ohne YAML):** Ankreuzen, was da ist (Kamera, Radar, Sensoren im Zimmer), und nur die Fragen dazu beantworten. Frigate-Kameras und Radargeräte werden von selbst gefunden, und noch vor dem Ende geht ein Testalarm an die Handys. Kind-Profil (Neugeborenes / Säugling / Kleinkind), Schlafplätze (mehrere je Kind, mehrere Kinder), Handys bequem per Häkchen, optionale KI-Aufgabe und Zweckbestimmung direkt in Home Assistant einrichten.
- **Flexible Quellen — inklusive Nur-Radar-Betrieb:** Funktioniert mit Frigate über MQTT (`audio/crying`, `audio/yell`, `audio/scream`, `audio/cough`, `audio/dBFS`, `status/audio`, Bewegung, Person, Haustier in der Bettzone), einfachen Home-Assistant-Entitäten oder **allein mit einer Radar-/Vitalquelle** ganz ohne Kamera und Mikrofon.
- **Kind-Zustand & gelernter Grundpegel:** Erkennt `schläft`, `unruhig`, `wach`, `weint`, `betreut`, `nicht im Bett` und `unbekannt` über Zeitdauern statt Einzelereignisse und blendet konstantes weißes Rauschen automatisch aus.
- **Dreistufige Alarm-Eskalation:**
  - **Hinweis (`INFO`):** Leise Hinweise (Raumklima/Luftfeuchte, Wachfenster-Hinweise, unkritische Störungen), ohne jemanden zu wecken.
  - **Warnung:** Geht zuerst an das Elternteil im Dienst und eskaliert nach einstellbarer Zeit (Standard 3 min) an alle.
  - **Kritisch:** Durchbricht „Nicht stören“ (iOS Critical Alerts, Android `alarm_stream` + optionales `TTS` über `alarm_stream_max`), ignoriert Sperrzeiten, wiederholt alle 30 s (nach zehn Minuten seltener) und schaltet nach 60 s (sofort, wenn ein Internet-Sensor einen Ausfall meldet) einen **lokalen Alarm (Sirene / Licht)** im Schlafzimmer ein.
  - Interaktive Push-Tasten (**Gesehen**, **5 min Ruhe**, **Live**), optionaler Schalter zum Ausblenden des Kamerabilds auf Sperrbildschirmen (`push_image`), Babysitter-Modus sowie parallele Meldungen in Home Assistants eigener Benachrichtigungsglocke.
- **Watchdog und Ausfallsummer.** Prüfe die eingerichteten Quellen und die optionale [Summer-Automation](blueprints/automation/checkbaby/outage_buzzer.yaml) separat. Eine Störung einer optionalen Quelle kann auf einen Hinweis beschränkt bleiben.
- **Optionale datenschutzfreundliche KI-Bewertung:** Fragt Gemini Decision 2 mit einem OpenRouter-Schlüssel oder beliebige Home-Assistant-`ai_task`-Modelle (Google Gemini, OpenRouter oder lokales Ollama), mit festem Antwortschema, Stundenbudget, Zeitlimit und Ausweichkette. Erreicht allein höchstens eine Warnung, kritisch erst nach bestätigendem zweiten Blick, liefert Zusatzkontext bei `no_breathing`-Alarmen (`no_breathing_ai`), **unterdrückt niemals deterministische Alarme** und sendet im **Privatmodus kein einziges Bild**.
- **Experimentelles Radar.** [Installation aus dem Browser](https://puma7.github.io/HACheckBaby/), ohne ESPHome-Kenntnisse. [ESPHome](esphome/README.de.md) verarbeitet die UART-Ausgabe des MR60BHA2 auf dem XIAO ESP32-C6. [Rust](firmware-rs/README.de.md) dient zum Vergleich. Die Bettzone kann Signale keiner bestimmten Person zuordnen. Lass den Atembewegungs-Alarm ausgeschaltet.
- **Alltagshelfer:** Schlafprotokoll, Schlafsack-TOG-Empfehlung, Wachfenster-Sensor „Meist müde ab“, Husten-Zähler, automatischer Morgenbericht mit 7-Nächte-Vital-Basiswerten, Ton-Weiterleitung (VOX) auf einen Lautsprecher, geführter Funktionstest und datensparsamer Diagnose-Download.

---

## Hardware und Kabelsicherheit

**Halte Geräte, Netzteile, Akkus und den gesamten Kabelweg mindestens 1 m von jedem Teil des Bettes entfernt und außer Reichweite.** Befestige nichts am Bett. Verwende nur unabhängige Halterungen, die nicht ins Bett fallen können. Wenn die Messgeometrie das nicht zulässt, lass den Sensor weg. [CPSC / JPMA](https://www.cpsc.gov/s3fs-public/5066.pdf) warnt vor Strangulation durch Babyphone-Kabel.

Die [3D-Modelle](hardware/3d-prints/README.de.md) sind ausschließlich Prüfstandsmuster. Verwende sie niemals am oder über dem Kinderbett.

| Modell | Lokales RTSP / ONVIF |
|---|---|
| Reolink E1 / E320 / E321 | Erfordert Reolink Home Hub oder NVR. |
| Reolink E1 Pro / E330 | Direkt möglich. Firmware prüfen und Stream aktivieren. |

Prüfe den Ethernet-Anschluss je Hardwareversion und teste lokales Bild und Ton in Frigate. Siehe [Reolink](https://support.reolink.com/articles/900000617826-Which-Reolink-Products-Support-CGI-RTSP-ONVIF/).

---

## Ehrlicher Stand & Grenzen

Lies diesen Abschnitt vor der Installation. CheckBaby befindet sich in aktiver Entwicklung vor v1.0:

| Komponente | Automatisierte CI- & Labor-Prüfung | Status an echter Kinderzimmer-Hardware |
|---|---|---|
| **Home Assistant** | Kerntests, Integrationstests und simulierte Laborabläufe | Push-Zustellung, Frigate-Topics und eingerichtete KI-Anbieter in der eigenen Umgebung prüfen. [Checkliste](docs/development/phase-0-checkliste.md) |
| **MR60BHA2** | Synthetische UART-Tests und C++/Rust-Vergleich | Keine Validierung an Säuglingen. Reale Messgenauigkeit, Zielzuordnung und Alarmverzögerung offen. |
| **3D-Druck** | Tests der Nennmaße und Skript zur Netzprüfung | Nur Prüfstand. Mechanik, Kabelhalt und Belastbarkeit ungeprüft. |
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
2. **CheckBaby einrichten:** **Einstellungen → Geräte & Dienste → Integration hinzufügen → CheckBaby** und die kurzen Seiten ausfüllen (Kind, vorhandene Geräte, Schlafplatz, wer benachrichtigt wird, ein Testalarm auf euren Handys, optionale KI-Bewertung, Zweckbestimmung).
3. **Alarmzustellung testen.** Schalte das Handy stumm und aktiviere „Nicht stören“. Drücke auf der Geräteseite **Testalarm**, prüfe den Ton und lies den Zustellbericht in Home Assistant. Das prüft nur die Benachrichtigung. Lass den Atembewegungs-Alarm ausgeschaltet.

Alle Einzelschritte samt erstem Funktionstest stehen unter [**Installation**](docs/de/installation.md).

---

## Dokumentation & Repository-Übersicht

### Benutzer-Dokumentation ([Deutsch](docs/de/README.md) · [English](docs/en/README.md))

| Seite | Inhalt |
|---|---|
| [Installation](docs/de/installation.md) | Voraussetzungen, HACS/Marketplace-Installation, geführte Einrichtung, Funktionstest |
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
| [`hardware/3d-prints/`](hardware/3d-prints/README.de.md) | Prüfstandsmuster |
| [`engine/`](engine/README.de.md) | Eigenständige Video-Mikrobewegungs-Vital-Engine (Docker / Python / MQTT) ([English](engine/README.md)) |
| [`docs/examples/`](docs/examples) | Deutsche & englische Dashboards, Frigate-Kamera-YAML, Dead-Man-Summer-YAML |
| [`blueprints/`](blueprints/automation/checkbaby) | Fertige Home-Assistant-Automations-Vorlagen (Ruhiges Haus, Alarmlicht, Sanfte Beruhigung, Standalone-Radar, Ausfallsummer) |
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
