# CheckBaby – Technischer Projekt-Audit, Falsifizierungs-Ergebnisse & Roadmap

> **Einordnung & Sicherheitshinweis:** CheckBaby ist ein **Aufmerksamkeits-, Komfort- und Safe-Sleep-Unterstützungssystem**, **kein Medizinprodukt**. Es liefert einen **Atembewegungs-Hinweis**, keine medizinische Atemüberwachung und keinen Schutz vor plötzlichem Kindstod (SIDS). Es kann ohne Vorwarnung ausfallen und ersetzt niemals die Regeln für sicheren Babyschlaf sowie ein einfaches Audio-Babyphone als unabhängige Rückfallebene.

---

## 0. Umsetzungs- & Verifikationsstatus

| Arbeitspaket | Status | Verifikation |
|---|---|---|
| **Paket 1 – Code-Härtung (`custom_components/checkbaby/` & Blueprint)** | **Umgesetzt** | `pytest` (Python 3.13 / HA 2026.2 & Python 3.14 / HA 2026.10, **580 Tests, 100 % Coverage**), `mypy` strict & `pyright` strict (**0 Fehler**) |
| **Paket 2 – Custom ESPHome-Firmware (`esphome/components/checkbaby_mr60bha2/`)** | **Umgesetzt** | C++17-Unit-Tests (`g++ -Wall -Wextra -Werror`, in CI integriert) + **echter ESP32-C6 ESP-IDF 5.5.6 Firmware-Build mit ESPHome 2026.11.2 (0 Fehler, 0 Warnungen)** |
| **Paket 3 – Benachrichtigungen, Frigate 0.17, KI-Benchmark, Beispiele & CI/Labor** | **Umgesetzt** | `push_image`-Toggle, Android-TTS-Fallback (`alarm_stream_max`), Cross-Modal-`no_breathing_ai`-Kontext, Frigate `status/audio` + `audio/state`, `scripts/benchmark_ai.py`, Dashboards/Beispiele, Labor-Fix (`ubuntu-24.04` + Mosquitto-Stderr), lokal gegen reales HA 2026.12.1 + Mosquitto verifiziert |
| **Phase C – Echte Hardware- & 14-Tage-Dauerlauf-Validierung** | Offen | Schreibtisch-Test an Erwachsenem (`Adult (Desk Test)`), echte Handy-Pushs (iOS/Android DND & TTS), Puppen-Nachtbilder (`scripts/benchmark_ai.py`), Dead-Man-Summer |
| **Phase D – Schattenbetrieb am Neugeborenen (≥ 14 Nächte)** | Offen | Auswertung von `usable_percent`, Aussetzern und `breathing_hints_shadow` vor Freigabe des Live-Alarms |
| **Phase E – v1.0 & Community-Standard** | Offen | ESP-Web-Tools Browser-Flasher, Lovelace-Babyphone-Karte, 2×2-KI-Kontaktbogen, HACS-Standardliste, rechtliche MDR-Prüfung |

---

## 1. Bestandsaufnahme & Architektur-Überblick

CheckBaby trennt den Home-Assistant-freien Core ([`custom_components/checkbaby/monitor.py`](../../custom_components/checkbaby/monitor.py)) strikt von der HA-Anbindung ([`custom_components/checkbaby/coordinator.py`](../../custom_components/checkbaby/coordinator.py)):

- **Core:** rein deterministisch, ohne eigene Uhr (`now` als Parameter), mit 100 %-Coverage-Ratsche (`.coveragerc`) und Replay-Tests ganzer Nächte (`tests/core/`).
- **Sicherheits-Invarianten:** KI kann deterministische Warnungen/kritische Alarme nie unterdrücken; Privatmodus blockiert alle KI-Bilder; kritische Alarme ignorieren Sperrzeiten; fehlende/unbrauchbare Quellen werden nie als „alles gut“ gemeldet; lokale Sirene folgt strikt `AlertManager.local_wanted()`.
- **Echt-Hardware-Lücke (Grund für diesen Audit):** Automatisierte Tests decken den Core und Mock-Entitäten ab, nicht jedoch das reale Verhalten von Frigate, dem Seeed MR60BHA2 oder ESPHome 2026 auf echtem ESP32-C6-Silizium. Genau diese Lücken wurden durch Quellcode-Prüfung gegen Frigate, `esphome/components/seeed_mr60bha2`, reale ESP-IDF-Kompilierung und das reale HA-2026.12-Labor aufgedeckt und behoben.

---

## 2. MR60BHA2-Hardware- & Firmware-Analyse (Root-Cause)

Reale Beobachtungen am Seeed Studio MR60BHA2 Kit (*Herzrate bleibt stundenlang auf letztem Wert wie 78 bpm hängen*, *Atemrate fällt beim Luftanhalten auf 1,0 statt 0*, *`Target Number` / `Person Information` schaltet kaum auf 0*) stammen direkt aus der vorinstallierten ESPHome-Komponente (`seeed_mr60bha2.cpp`):

1. **Stille Deduplizierung in Seeeds Fork (`if (state == new_val) break;`):** Bei ruhigem, gleichmäßigem Schlaf sendet der Sensor keine Updates mehr → `last_reported` in HA veraltet nach 120 s → CheckBaby meldet den gesunden Sensor als ausgefallen (`vital_sensor`).
2. **Verwerfen von `0.0` in Seeed & Upstream ESPHome:**
   ```cpp
   if (current_heart_rate_int != 0) { this->heart_rate_sensor_->publish_state(...); }
   ```
   Solange `0x0F09` (`PEOPLE_EXIST`, Reichweite 4–6 m!) durch Raumreflexionen auf `1` bleibt, wird `0.0` nie publiziert und die letzte Herzrate friert ein.
3. **`NO_BREATHING` über Standard-Firmware faktisch unerreichbar:** `1.0` wird als ungültig (`valid=False`) gefiltert; unterdrückte `0.0` veraltet erst nach 120 s → statt nach 20 s `NO_BREATHING` gibt es nur eine verspätete Sensorstörung.
4. **Verborgene Rohdaten über UART (`115200 8N1`, GPIO16/17):**
   - `0x0A13`: `total_phase`, `breath_phase`, `heart_phase` (3× `float32` LE; ~144° Phasenänderung pro mm Brustkorbhub bei 60 GHz) — von der Standard-Komponente komplett verworfen!
   - `0x0A04`: bis zu 3 getrackte 2D-Ziele (`x`, `y` in Metern, `dop_index`, `cluster_index`) — bisher wurden nur die ersten 4 Bytes (`num_targets`) gelesen!
   - `0x0A16`: `range_flag` + `distance` (cm).
   - `0x0F09`: 2-Byte-LE Präsenz-Flag.
   - `0xFFFF`: Radar-Firmware-Version.

### Lösung in Paket 2 (`esphome/components/checkbaby_mr60bha2/`)

Ohne gefährliches Patchen des proprietären Radar-Chips (ADT6101P) läuft auf dem frei programmierbaren **XIAO ESP32-C6** eine eigene ESPHome-Komponente:
- **Säuglings- & Erwachsenen-Spektralbänder** (live umschaltbar in HA):
  - `Infant (20-90/min)`: Atmung 20–90/min (0,33–1,50 Hz), Herz 90–200 bpm (1,50–3,33 Hz).
  - `Adult (Desk Test)`: Atmung 9–36/min (0,15–0,60 Hz), Herz 48–120 bpm (0,80–2,00 Hz).
- **2D-Bettzone (`0x0A04`) + `< 1,5 m`-Vitalmodus-Fallback (`0x0A16`):** Ignoriert Eltern neben dem Gitterbett, fällt aber auf das 1D-Abstandsfenster zurück, wenn das Radar im `< 1,5 m`-Vitalmodus die 2D-Tracking-Empfindlichkeit senkt (`target_count == 0`).
- **Doppler- & Phasengeschwindigkeits-Grobbewegung (`gross_motion`):** Verhindert Fehlalarme beim Umdrehen/Herausheben und ermöglicht echten **Nur-Radar-Betrieb ohne Kamera**.
- **Expliziter Vitalstatus-Vertrag (`sensor.<name>_vital_status`):** `periodic`, `gross_motion`, `no_motion`, `bed_empty`, `unusable` — alle 2 s ohne Deduplizierung publiziert, mit `NAN`-Bereinigung von Atem-/Herzrate bei leerem Bett oder Störung.

---

## 3. Vollständige Befundliste (P0 / P1 / P2) & Umsetzungsstatus

### P0 – Kritische Fehler (alle in Paket 1 behoben)

| # | Befund | Umsetzung |
|---|---|---|
| **P0-1** | Frigate publiziert Schrei-Audio unter `audio/yell`, nicht `audio/scream`. | `coordinator.py` abonniert `audio/yell` **und** `audio/scream`; `docs/examples/frigate-camera.yaml`, `lab/frigate_sim.py` + Doku (DE/EN) korrigiert. |
| **P0-2** | „Klebriger“ Türkontakt / Bewegungssensor bei `unavailable` schaltete Alarme dauerhaft stumm; offen gelassene Tür hielt `ATTENDED` ewig. | Watchdog für `door_entity` & `smoke_entities`, Fail-Safe-Reset bei `unavailable`, `DOOR_ATTENDED_MAX_S = 1800 s` in `signals.py`. |
| **P0-3** | Tick-0-Restart-Bug löschte wiederhergestellte Regel-Alarme beim ersten `tick()` vor dem ersten MQTT-Paket. | `RESTORE_HOLD_S = 15 s` + `_restored_rules` in `monitor.py` schützt aktive Alarme über den Neustart bis zur Quellen-Rückmeldung oder Quittierung. |
| **P0-4** | MR60BHA2-Atemstillstand (`1.0` / unterdrückte `0.0`) konnte `NO_BREATHING` nie auslösen. | Neues `vital_status_entity` (`periodic`/`gross_motion`/`no_motion`/`bed_empty`/`unusable`) in Integration + eigene ESPHome-Firmware (`checkbaby_mr60bha2`). |
| **P0-5** | Fail-Unsafe bei Präsenz: `EMPTY` schlug `CRYING`; bei Sensor-Widerspruch gewann `False` („leer“). | `state_machine.py`: `CRYING` hat stets Vorrang vor `EMPTY`. `coordinator.py`: Widerspruch zweier Präsenzsensoren liefert `None` (`unknown`) statt `False`. |

### P1 – Hohe Priorität (alle in Paket 1 behoben)

| # | Befund | Umsetzung |
|---|---|---|
| **P1-1** | Nur-Radar-Betrieb im Config Flow gesperrt; Radar nie `core=True`. | `validate_place()` akzeptiert `breath_rate_entity`, `vital_status_entity` und `engine_id` ohne Kamera/Ton; ohne Audioquelle wird Radar/Engine automatisch `core=True` + Radar-Only-Funktionstest unterstützt. |
| **P1-2** | KI-Stundenbudget schluckte `recheck` & `no_breathing`. | `peek_ai_request()` + `_PRIORITY_AI_REASONS = {"recheck", "no_breathing"}` umgehen das Routine-Budget. |
| **P1-3** | KI-Lücken (`face_visible=False`, `standing`, `hazards` bei Neugeborenen, `view_ok=None → True`, fehlende lokale Sirene für `PET_IN_BED`/`AIRWAY_RISK`). | `ai_schema.py`, `ai_policy.py`, `alerts.py`, `types.py`, `texts.py` vollständig gehärtet (`AlertKind.STANDING`, `view_ok` fail-closed, `LOCAL_WARNING_KINDS` erweitert). |
| **P1-4** | Frigate sendet `0.0 dBFS` bei digitaler Stille (`rms == 0`), was als Vollausschlag galt. | `signals.py` wertet exaktes `0.0 dBFS` bei aktivierter `flat_detection` als Stille (`loud=False`), während `microphone_flat` aktiv bleibt. |
| **P1-5** | Präsenz-Flackern `True → None → False` umging `LEFT_BED` / `BED_EMPTY_UNSEEN`. | `_last_known_presence` in `monitor.py` übersteht kurze `None`-Aussetzer. |
| **P1-6** | SD-Karten-Verschleiß durch unbedingtes Speichern alle 15 s. | `_saved_key` in `coordinator.py` drosselt auf Zustandsänderungen + 60 s Heartbeat nur bei scharfer Überwachung (`_SAVE_ALIVE_SECONDS`). |
| **P1-7** | Blueprint `radar_no_breathing.yaml` akzeptierte MR60BHA2-Artefakt `1.0` als gültige Atmung. | Schwelle auf `>= 5` korrigiert + Doku-Hinweis auf `checkbaby_mr60bha2` ergänzt. |

### P2 – Mittlere Priorität (vollständig umgesetzt außer echter Kamera-Messung)

- **Umgesetzt in Paket 1 & 3:** `_handle_stop` speichert vor dem 5-s-timeout-begrenzten Push (`P2-1`); `heart_rate`-Plausibilitätsfilter `30–220 bpm` + Leer-Bett-Löschung (`P2-2`); `climate_level()` Range-/Finite-Guard (`P2-3`); `breathing_movement` bleibt bei `gross_motion` auf `unknown` statt `OFF` + `sources`-Attribut an `sensor.breathing_rate` (`P2-4`); Sperrbildschirm-Bild-Toggle `push_image` & opt-in Android-TTS-Eskalation über `alarm_stream_max` (`P2-5`); KI-Kontext mit Auslösegrund, Temperatur, vollem Sprachnamen sowie Cross-Modal-`no_breathing_ai`-Kontext-Push an alle Eltern (`P2-6`); Frigate-0.17+-Topics `status/audio` & `audio/state` mit strenger `dBFS`-Wiederherstellung (`P2-8`); Safe-Sleep-KI-Benchmark-CLI (`scripts/benchmark_ai.py`) + aktualisierte Dashboards, ESPHome-Beispiele und CI/Lab-Workflows.
- **Bewusst vertagt bis echte Kamera-/Baby-Hardware vorliegt:** Vital-Engine-Kamera-/GOP-Referenz-ROI-Kalibrierung (`P2-7`), Hardware-Dauerlauf (Phase C), 14-Nächte-Schattenbetrieb (Phase D) sowie v1.0-Community-Themen (Phase E).

---

## 4. Falsifizierungs-Audit (Was die echte Verifikation zusätzlich aufgedeckt & behoben hat)

Vor dem Push wurden alle Änderungen systematisch gegen **echtes ESPHome 2026.11.2 / ESP-IDF 5.5.6 (RISC-V32)**, den offiziellen `seeed_mr60bha2`-Treiber, den echten Home-Assistant-2026.12-Quellcode (`ai_task`, `slugify`, Config-Flow-API) und das reale Labor (`lab/check_lab.py`) falsifiziert. Dabei wurden **11 echte Fehler** gefunden und direkt behoben:

1. **C++-Namensraum-Kollision (`checkbaby_mr60bha2`):** `mr60bha2_dsp.h` und `checkbaby_mr60bha2.h` nutzten denselben Namespace-Namen, was in ESPHomes `main.cpp` (`using namespace esphome;`) zu `error: reference to 'checkbaby_mr60bha2' is ambiguous` führte → gelöst über eigenen DSP-Namespace `checkbaby_mr60bha2_dsp`.
2. **ESPHome 2026 `StringRef::rfind` Compile-Fehler:** `select` `on_value` übergibt in ESPHome 2026 `esphome::StringRef` (kein `.rfind()`) → ersetzt durch versionsübergreifendes `i == 0`.
3. **ESP32-C6-Laufzeit ohne Hardware-FPU (RV32IMAC):** Der ursprüngliche naive DFT-Scan führte ~134.000 software-emulierte `sinf`/`cosf`-Aufrufe pro 2-s-Tick aus (~200 ms Blockade in `loop()`, Gefahr von Watchdog & UART-FIFO-Überlauf) → umgestellt auf lineare Gleichabstands-Resampling (`≤ 128` Punkte) + **Single-Pass-Goertzel-Algorithmus** + 2-Trig-Komplexrotation (~160 Trig-Aufrufe, > 800× schneller, < 4 ms) sowie zweikanalige Auswertung von `total_phase` **und** `breath_phase`.
4. **`0x0A08` (Point Cloud) überschrieb `0x0A04` (Tracked Targets):** Laut Seeed-Doku ist `0x0A08` häufig leer und hätte sonst `target_count_` auf 0 zurückgesetzt → `0x0A08` wird ignoriert, nur `0x0A04` steuert 2D-Ziele.
5. **Seeed `< 1,5 m`-Vitalmodus-Quirk:** Laut Seeed-Wiki sinkt die `0x0A04`-Empfindlichkeit im `< 1,5 m`-Vitalmodus → bei `0x0A04` mit `0` Zielen prüft die Firmware nun das frische `0x0A16`-Abstandsfenster, bevor das Bett als leer gilt (während `0x0A04` mit Zielen außerhalb der 2D-Zone Eltern weiterhin sauber ausblendet).
6. **Protokoll-Robustheit gegen echte `seeed_mr60bha2.cpp`:** `0x0F09` als 2-Byte-LE `uint16_t` ausgewertet; kurzes `0x0A16` (`range_flag == 0` mit < 8 Bytes) sauber unterstützt; `FINAL_VALIDATE_SCHEMA` für UART `115200 8N1` ergänzt.
7. **49,7-Tage-`millis()`-Überlauf:** `uint32_t millis()` läuft nach 49,7 Tagen Dauerbetrieb über → ersetzt durch überlaufsichere 64-Bit-Uhr `MonotonicMillis`.
8. **ESPHome-2026-Warnungen bereinigt:** `captive_portal:` ergänzt (Fallback-AP tatsächlich nutzbar), `channel_colors: GRB` (mit Hinweis für ESPHome < 2026.9), `flash_size: 4MB`, `i2c: frequency: 50kHz`, `Restart`/`Safe Mode`-Buttons, `on_boot` Priority `250`.
9. **Zwei Integration-Grenzfälle in CheckBaby:**
   - Ein ausgefallenes/`unusable` `vital_status_entity` wurde bei `signals.presence is False` fälschlich als gesund verborgen → gefixt (`valid or raw_status == "bed_empty"`).
   - Der geführte Funktionstest (`function_test.py`) verlangte im **Nur-Radar-Modus** weiterhin den Schritt `crying` und konnte nie bestehen → `crying_expected` ergänzt, sodass Nur-Radar-Plätze den Funktionstest sauber bestehen.
10. **Frigate-0.17-`status/audio`-Wiederherstellung:** Ein einfaches `watchdog.set_healthy(SOURCE_AUDIO, False, now)` hätte `SOURCE_AUDIO` nach einem kurzen Audio-Ausfall dauerhaft ungesund gehalten, weil `watchdog.seen()` das `healthy`-Flag nicht zurücksetzt; gleichzeitig darf `status/audio = online` ohne echte `dBFS`-Werte keinen gesunden Zustand vortäuschen → gelöst über `audio_faults` je Topic + `set_healthy(SOURCE_AUDIO, True, now)` nur bei echtem `dBFS` ohne aktive Störung.
11. **GitHub-Actions-`Lab`-Ausfall auf `ubuntu-latest` (Ubuntu 26.04 / Mosquitto 2.0.22):** `lab/labkit.py` leitete Mosquittos `stderr` nach `DEVNULL` um und verdeckte den Startfehler von Mosquitto 2.0.22 auf Ubuntu 26.04 → `lab.yml` auf `ubuntu-24.04` gepinnt und `mosquitto.log` mit Fail-Fast-Fehlerausgabe in `lab/labkit.py` ergänzt.

---

## 5. Roadmap (Phasen C – E)

### Phase C – Echte Hardware- & 14-Tage-Vorab-Prüfung (vor der Geburt)
1. **MR60BHA2 Schreibtisch- & Bett-Test (`esphome/mr60bha2-checkbaby.yaml`):**
   - Flashen via USB-C auf das XIAO-ESP32-C6-Kit, Profil `Adult (Desk Test)` wählen.
   - Verifizieren: ruhige Atmung (`periodic`), 25 s Luft anhalten (`no_motion` + `0.0`), schnelle Bewegung (`gross_motion`), Aufstehen (`bed_empty` + `unknown` für Atem-/Herzrate), 2D-Bettzone (Person neben dem Bett ignoriert).
2. **Alarmkette & Kamera-Prüfung (`docs/development/phase-0-checkliste.md`):**
   - Echte Babywein-Aufnahme über Frigate (`crying` + `yell`).
   - Kritische Pushs auf beiden Eltern-Handys im Stumm-/DND-Modus testen (iOS Critical Alert & Android `alarm_stream`).
   - Lokale Sirene + ESPHome Dead-Man-Summer bei gezieltem HA-Ausfall testen.
   - Puppen-Nachtbilder (Rücken, Bauch, verdecktes Gesicht, Kuscheltier, leeres Bett) gegen das gewählte KI-Modell prüfen.
3. **14 Tage Dauerlauf** (leeres Bett / Puppe): Aussetzer, Neustart-Verhalten, WLAN- und UART-Stabilität prüfen.

### Phase D – Schattenbetrieb am echten Neugeborenen (≥ 14 Nächte)
- **Atembewegungs-Alarm** die ersten 14 Nächte im Schattenmodus (**aus**) neben einem klassischen Audio-Babyphone laufen lassen.
- Morgendlichen Nachtbericht (`usable_percent`, Aussetzer, `breathing_hints_shadow`, `sensor.breathing_rate`-Attribute) auswerten.
- Freigabe erst bei reproduzierbar stabiler Erfassung (> 95 % Schlafabdeckung, nahe 0 Fehlalarme). Sollte der interne Range-Bin-Lock des ADT6101P bei 0,5–2 mm Neugeborenen-Hub physikalisch an Grenzen stoßen, bleibt der Roh-I/Q-Pfad (`0x0A32`/`0x0A34`) oder ein zweiter unabhängiger Matratzen-Präsenzsensor (FSR/Piezo) als nächste Stufe offen.

### Phase E – v1.0 & Offener Standard für Eltern weltweit
- **ESP Web Tools One-Click-Flasher** (GitHub Pages): MR60BHA2 per USB-C anschließen, im Browser in 2 Minuten flashen.
- **Eigene Lovelace-Babyphone-Karte:** Live-Video + Zustand + Vital-Status/SNR + Ein-Tap-Quittierung/Privatmodus.
- **Safe-Sleep-KI 2.0:** Optionaler 2×2-Kontaktbogen (4 Frames im 2-s-Abstand in einem API-Call) + Community-Puppen-Benchmark.
- **Verifizierte Hardware-Liste & HACS-Standardliste.**
