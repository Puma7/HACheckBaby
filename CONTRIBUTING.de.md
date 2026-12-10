# Zu CheckBaby beitragen

[English version](CONTRIBUTING.md)

Vielen Dank, dass du hilfst, CheckBaby für Eltern weltweit sicherer, einfacher und zuverlässiger zu machen!

## Sprachregel im Repository (Englisch zuerst, Deutsch direkt mitgeliefert)

- **Hauptsprache:** Englisch ist die primäre Sprache des Repositorys (Issues, Pull Requests, Commits, Code, Kommentare, `README.md` und `docs/en/`).
- **Deutsche Übersetzungen:** Benutzer-Dokumentation und UI-Texte werden parallel auf Deutsch gepflegt (`README.de.md`, `docs/de/` sowie die `DE`-Tabellen in `scripts/gen_strings.py`). Bitte ändere beide Sprachen immer gemeinsam.

## Sicherheitsregeln, die immer gelten müssen

Lies vor Änderungen an Alarm-, Sensor-, KI- oder Radarlogik bitte [`AGENTS.md`](AGENTS.md) und [`docs/development/audit-and-roadmap.de.md`](docs/development/audit-and-roadmap.de.md):

1. **KI unterdrückt niemals deterministische Alarme:** Eine KI-Bewertung darf Hinweise ergänzen oder hochstufen, aber niemals eine deterministische Warnung oder einen kritischen Alarm löschen oder herabstufen.
2. **Fail-Closed bei fehlenden Quellen:** Eine fehlende, veraltete oder unbrauchbare Quelle wird niemals als „alles gut“ oder „schläft“ gemeldet.
3. **Kritische Alarme ignorieren Sperrzeiten.**
4. **Strikter Privatmodus:** Im Privatmodus wird kein Kamerabild an eine KI-Aufgabe gesendet – auch nicht manuell.
5. **Keine Medizinprodukt-Begriffe:** CheckBaby ist **kein Medizinprodukt**. Verwende stets **„Atembewegungs-Hinweis“** (engl. *breathing-movement hint*), niemals „Atemüberwachung“ oder „SIDS-Schutz“.
6. **Niemals Fotos, Videos oder Tonaufnahmen echter Kinder** (und keine proprietären Hersteller-`.bin`-Firmwaredateien) committen.

## Lokale Prüfungen

Alle Befehle zum Prüfen der Python-Integration (`pytest`, `mypy`, `pyright`), der Übersetzungen (`scripts/gen_strings.py`), der C++/Rust-MR60BHA2-DSP-Tests, der 3D-Druck-Modelle (`hardware/3d-prints/build_stls.sh --check`) und des Echtzeit-Labors (`lab/check_lab.py`) stehen in [`CONTRIBUTING.md`](CONTRIBUTING.md#running-checks-locally).
