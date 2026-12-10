# CheckBaby Vital-Engine

[English version](README.md)

Ein kleiner eigenständiger Prozess, der einen niedrig aufgelösten RTSP-Sub-Stream (von go2rtc) beobachtet, in einer definierten Bildregion nach atemähnlichen Mikrobewegungen sucht und die Ergebnisse per MQTT veröffentlicht. Die CheckBaby-Integration in Home Assistant wertet diese Nachrichten aus.

**Dies ist ein Atembewegungs-Hinweis, kein medizinischer Monitor.** Er kann den plötzlichen Kindstod (SIDS) weder erkennen noch verhindern, kann Ereignisse übersehen und Fehlhinweise auslösen. Halte dich weiterhin an die Regeln für sicheren Babyschlaf und betreibe ein einfaches Audio-Babyphone als Rückfallebene. Die Schwellwerte in diesem Verzeichnis wurden ausschließlich an synthetischen Daten abgestimmt; eine Abstimmung an echten Aufnahmen steht noch aus. Jeder auf diesem Signal basierende Alarm ist in der Integration standardmäßig hinter dem „Schattenmodus" gesperrt (nur protokollieren, mindestens zwei Wochen auswerten, dann entscheiden).

## Was sie tut

- Liest den Stream mit PyAV, reduziert auf ca. 8 Bilder pro Sekunde, wandelt in Graustufen um, schneidet die Zielregion (ROI) aus und verkleinert sie auf ca. 64 Pixel Breite.
- Teilt das Bild in 8 × 8 Blöcke und verfolgt die Helligkeit jedes Blocks relativ zur mittleren Helligkeit der gesamten Region. Eine Brustbewegung im Subpixelbereich erzeugt eine kleine periodische Änderung in Blöcken mit Kanten oder Falten.
- Analysiert ca. einmal pro Sekunde die letzten 12 bis 25 Sekunden: Trendbereinigung, Hann-Fenster, FFT pro Block, gemitteltes Spektrum über die Blöcke, stärkste Komponente zwischen 0,3 und 1,5 Hz (18 bis 90 Atemzüge/min). Die Konfidenz gibt an, wie klar diese Komponente über dem Rauschboden liegt.
- Misst getrennt Grobbewegung: mittlere Blockänderung über eine halbe Sekunde.
- Meldet genau einen von vier Zuständen — strikt nach dem Grundsatz: fehlende oder unbrauchbare Daten sind immer `unusable`, niemals `no_motion`.

## Was sie nicht tut

- Keine medizinische Messung, kein Sauerstoff, keine Herzfrequenz, keine Apnoe-Diagnose.
- Keine Eulerian Video Magnification, keine Posen- oder Gesichtserkennung, keine automatische Platzierung der Zielregion. Die Engine weiß nicht, ob ein Kind im Bild liegt; die Präsenz muss aus anderen Quellen kommen (Frigate-Zonen oder Bettradar in der Integration).
- Keine Aufzeichnung. Einzelbilder werden im Arbeitsspeicher analysiert und sofort verworfen. Außer den MQTT-Nachrichten wird nichts versendet.
- Keine Alarmlogik. Ob und wann alarmiert wird, entscheidet ausschließlich die Integration.

## MQTT-Schnittstelle

Topic-Präfix `checkbaby/engine` (konfigurierbar), `<engine_id>` aus der Konfiguration.

| Topic | Nutzlast | Retained |
|---|---|---|
| `checkbaby/engine/<engine_id>/availability` | `online` / `offline` (`offline` auch als Last Will und beim sauberen Beenden) | ja |
| `checkbaby/engine/<engine_id>/state` | JSON (siehe unten), ca. alle 2 s sowie sofort bei Zustandswechsel | nein |

```json
{"status": "periodic", "rate": 41.3, "confidence": 0.87, "motion": 0.42, "ts": 1795280308.569}
```

| Status | Bedeutung |
|---|---|
| `periodic` | Atemähnliche periodische Bewegung mit ausreichender Konfidenz. |
| `gross_motion` | Größere Bewegung jetzt oder innerhalb der letzten 12 s (`min_window_s`). Atmung ist dabei nicht messbar – völlig normal. |
| `no_motion` | Mindestens 12 s gültige, regelmäßige Live-Frames ohne periodische Bewegung und ohne Grobbewegung. |
| `unusable` | Keine Aussage möglich: zu wenig Daten, Stream hängt/veraltet, Bild zu dunkel, überbelichtet, zu verrauscht, kontrastlos oder eingefroren, unregelmäßige Zeitstempel. |

## Konfiguration & Start mit Docker

Jede Einstellung kann per Umgebungsvariable (`CHECKBABY_` + Schlüssel in Großbuchstaben), per YAML/JSON-Datei (`--config DATEI` oder `CHECKBABY_CONFIG`) oder als Add-on-Option übergeben werden (vollständige Schlüssel-Tabelle in [`README.md`](README.md#configuration)). Zugangsdaten und RTSP-Passwörter werden niemals im Klartext geloggt.

```bash
cd engine
docker build -t checkbaby-engine .
docker run --rm \
  -e CHECKBABY_RTSP_URL=rtsp://go2rtc:8554/nursery_sub \
  -e CHECKBABY_ENGINE_ID=nursery \
  -e CHECKBABY_ROI_X=0.30 -e CHECKBABY_ROI_Y=0.35 -e CHECKBABY_ROI_W=0.40 -e CHECKBABY_ROI_H=0.30 \
  -e CHECKBABY_MQTT_HOST=mosquitto -e CHECKBABY_MQTT_USERNAME=checkbaby -e CHECKBABY_MQTT_PASSWORD=... \
  checkbaby-engine
```

Zum Testen ohne Kamera lässt sich `CHECKBABY_RTSP_URL=synthetic://40` nutzen (Testmuster mit 40 Atemzügen/min). Alternativ ohne Docker: `pip install -r requirements.txt && python -m checkbaby_engine --config engine.yaml` (Python 3.13).

## Bekannte Grenzen

- **Pucktücher, dicke Decken oder abgewandtes Kind** dämpfen oder verdecken die Brustbewegung.
- **Ventilator, Mobile, schwingende Wiege, Vorhang oder Haustier in der ROI** erscheinen als `periodic` oder `gross_motion`.
- **Flacher Kamerawinkel, IR-Nachtrauschen, kontrastlose einfarbige Schlafsäcke oder H.264-Keyframe-Pulsieren** können Fehl- oder `unusable`-Meldungen auslösen.
- **Latenz:** Zusammen mit der Wartezeit der Integration kann ein Hinweis 40 s oder mehr nach dem Ereignis erscheinen.

## Entwicklung & Tests

```bash
cd engine
python3.13 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/python -m mypy
```

Alle Tests laufen ohne Kamera, Broker oder Netzwerk gegen künstliche Testmuster (`SyntheticSource`). Niemals echtes Bild- oder Tonmaterial von Kindern committen. Details zu allen getesteten und noch ungetesteten Bereichen stehen in der [englischen Fassung](README.md#what-was-tested-and-what-was-not).
