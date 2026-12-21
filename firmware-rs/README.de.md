# CheckBaby Rust-DSP & Diagnose-Workspace (`firmware-rs/`)

[English version](README.md)

Für Version 0.1.3 gibt es eine [RISC-V-Ressourcenmessung](probe/README.de.md). Das [umschaltbare Labor](../docs/development/radar-lab.de.md) läuft auf dem C++-Controller. Das Messprogramm enthält keine Unterstützung für den Boardstart. Niemals flashen.

> **Kein Medizinprodukt.** Dieser Code liefert einen **Atembewegungs-Hinweis**, keine medizinische Atemüberwachung und keinen Schutz vor plötzlichem Kindstod (SIDS). Er ist nicht klinisch an Säuglingen validiert und kann ohne Vorwarnung ausfallen. Halte dich stets an die Regeln für sicheren Babyschlaf und betreibe zusätzlich ein einfaches Babyphone als Rückfallebene.

Dieser Workspace ist die **parallele Rust-Implementierung** des Seeed-Studio-MR60BHA2-UART-Parsers, des 2D-Bettzonen-Filters und der phasenbasierten Goertzel-DSP, die als C++-ESPHome-Komponente unter [`esphome/components/checkbaby_mr60bha2/`](../esphome/components/checkbaby_mr60bha2/) läuft.

## Warum C++ und Rust parallel pflegen?

- Die ESPHome-Komponente für den XIAO verwendet C++ und benötigt kein Rust.
- **Rust bringt schon heute drei konkrete Vorteile und bereitet die Zukunft vor:**
  1. **Speichersicherer `no_std`-Kern (`#![deny(unsafe_code)]`):** bereichsgeprüfter Byte-Stream-Parser (mit Embedded-SOF-Resync, `0x0A16`-Meter-/4-Byte-Normalisierung, `0x0A17`-Fallback und 256-Byte-`0x0A08`-Drain) ohne Heap-Allokation und mit nur einer externen Abhängigkeit (`libm`).
  2. **Sprachübergreifende Verifikation:** Eine gemeinsame Konformitäts-Testsuite ([`esphome/tests/conformance_scenarios.txt`](../esphome/tests/conformance_scenarios.txt)) spielt identische Frame-Sequenzen durch C++ und Rust und prüft per `diff -u` auf **0 Abweichungen** an jedem `EVAL`-Prüfpunkt.
  3. **UART-Replay auf dem Laptop & C-ABI-Brücke:** `mr60bha2-cli replay` wertet echte binäre oder Hex-UART-Mitschnitte direkt am PC aus, und `--features ffi` exportiert ein allokationsfreies `extern "C"`-ABI ([`include/checkbaby_mr60bha2_ffi.h`](crates/mr60bha2-dsp/include/checkbaby_mr60bha2_ffi.h)) für künftige ESPHome-/ESP-IDF- oder `esp-hal`-Integrationen.
- **Ehrliche Einordnung:** Weder C++ noch Rust ändern die Closed-Source-Radar-Firmware auf dem **Andar ADT6101P** innerhalb des MR60BHA2-Moduls selbst. Beide Sprachen arbeiten auf exakt demselben UART-Datenstrom des Radarmoduls.

## Crates

| Crate | Aufgabe | Zielplattform |
|---|---|---|
| [`crates/mr60bha2-dsp`](crates/mr60bha2-dsp) | Allokationsfreier `no_std`-TinyFrame-Parser, 2D-Bettzonen-Filter, zweikanalige Goertzel-Phasen-DSP (`Infant` / `Adult`), optionales `extern "C"`-FFI (`--features ffi`) | Host + ESP32-C6 (`riscv32imac-unknown-none-elf`) |
| [`crates/mr60bha2-cli`](crates/mr60bha2-cli) | Host-CLI für gemeinsame C++/Rust-Konformitätstests (`conformance`) und Auswertung echter UART-Mitschnitte (`replay`) | Host (`std`) |

## Historische Größenmessung vor den Änderungen am DSP

Gemessen per `rustc`-Release-Build (`--target riscv32imac-unknown-none-elf`, `lto=false`-ELF-Objekt) und `readelf -SW`:

- **Code + Konstanten (`.text` + `.rodata`, ohne `libm`):** `12.304 B` + `551 B` = **`12,6 KiB`** (`.data = 0 B`, `.bss = 0 B`).
- **Zustands-RAM (`size_of::<Mr60bha2Processor>()`):** **`7.096 B`** (Alignment 8) gegenüber **`13.848 B`** (Alignment 8) im C++-Gegenstück (`Mr60bha2Processor`), das seine Auswertungspuffer im Objekt statt auf dem Stack hält — ohne dynamische Heap-Allokation.

## Historischer Vergleich mit synthetischen Daten auf x86-64

Um objektiv zu messen, ob Rust für diese Last schneller als C++ ist, liefen beide Engines über exakt denselben synthetischen **24-Stunden-Säuglings-UART-Strom** (`23.155.200` UART-Bytes mit ~10 Hz `0x0A13` + 2 Hz `0x0A04` sowie `43.200` komplette zweikanalige Goertzel-`evaluate()`-Ticks, je 3 Durchläufe, identische Ausgabe `avg_breath=36.00/min`, `avg_heart=126.00 bpm` auf x86-64 Linux):

| Build | 24 h `feed()` (`23,16 MB`) | Pro Byte | 24 h `evaluate()` (`43.200` Ticks) | Pro 2-s-Tick |
|---|---:|---:|---:|---:|
| C++ `g++ -O2` | `173,1 ms` | `7,48 ns/B` | `6.896 ms` | `159,6 µs` |
| C++ `g++ -O3` | `122,8 ms` | `5,30 ns/B` | `6.858 ms` | `158,8 µs` |
| C++ `clang++ -O3` | `170,2 ms` | `7,35 ns/B` | `6.265 ms` | `145,0 µs` |
| Rust `rustc --release` (LTO, `no_std` `libm`) | `163,8 ms` | `7,07 ns/B` | `7.855 ms` | `181,8 µs` |

Die Werte gelten für den früheren Build. Daraus folgen keine Aussage zur aktuellen Laufzeit, zum Stack oder zur CPU-Last des ESP32-C6. [Messplan](../docs/development/radar-validation.de.md).

## Tests, Cross-Compile & Konformitäts-Diff ausführen

Schritt 4 prüft auch die [Mehrdeutigkeit des Zweitkanals aus R1](../research/campaign/harmonics/README.de.md) mit identischen synthetischen UART-Paketen in beiden Prozessoren. Bei 10 und 20 Hz werden die Ordnungen 2–4 geprüft. Ein eigener Oszillator mit 2,34 Hz muss bei 12 s erkannt werden und nach seinem Stopp bei der Auswertung bei 25 s fehlen. Konstante Eingabe oder der Zweitton allein dürfen keine Frequenzen liefern. Bei einer Harmonischen im Mischsignal oder einem isolierten Kanal ohne Zweitton muss die zweite Frequenz fehlen.

Zwei Fälle im separaten Kanal werden getrennt gezählt. Bei einem echten Oszillator auf der Harmonischen von 2,16 Hz bleibt die Herkunft mehrdeutig. Wird eine Kopie von 60 % der 0,10-rad-Harmonischen ohne zweiten Oszillator gemeldet, zählt sie als Fehlausgabe. Beide Implementierungen dürfen diese Werte zurückhalten. CI prüft die Übereinstimmung auf 0,001 Zyklen/min und Frequenztreffer auf 20 mHz zuzüglich 0,01 mHz für die Rasterrundung. Das Bestehen belegt nur die Übereinstimmung der Software. Es bestätigt weder die physiologische Herkunft noch die Genauigkeit am Menschen.

Der [Regressionstest zu #20](https://github.com/Puma7/HACheckBaby/issues/20) ergänzt 24 synthetische Durchläufe. Er verwendet das Säuglingsprofil, einen festen Abstand von 70 cm und 10 oder 20 Hz Abtastrate. Die Auswertung erfolgt bis Sekunde 30 alle 2 s. Die drei Phasenfelder enthalten `(b+h, b, h)`. Der Grundton `b` hat 0,60 rad Spitzenamplitude bei 42 Zyklen/min, der Zweitton `h` hat 0,15 rad Spitzenamplitude. Beide Prozessoren müssen den Grundton bei Sekunde 12 erkennen. Bei Sekunde 14 stoppt einer der Oszillatoren, während die UART-Pakete weiter eintreffen.

- Stoppt `b`, läuft `h` mit 60, 76, 80, 82, 84, 85, 90, 92, 94, 96 oder 144 Zyklen/min weiter. Von Sekunde 18 bis 30 muss jede Auswertung `unusable` ohne beide Frequenzwerte ergeben.
- Stoppt `h`, müssen dessen 138 Zyklen/min bei Sekunde 12 vorhanden sein und von Sekunde 18 bis 30 fehlen. Der Grundton muss periodisch bei etwa 42 Zyklen/min bleiben.

```bash
# 1. Unit-Tests & striktes Clippy (Standard + FFI-Feature)
cargo test --manifest-path firmware-rs/Cargo.toml --workspace
cargo test --manifest-path firmware-rs/Cargo.toml -p mr60bha2-dsp --features ffi
cargo clippy --manifest-path firmware-rs/Cargo.toml --workspace --all-targets -- -D warnings
cargo clippy --manifest-path firmware-rs/Cargo.toml -p mr60bha2-dsp --features ffi -- -D warnings

# 2. no_std-Kern für Seeed XIAO ESP32-C6 (RISC-V RV32IMAC) cross-kompilieren
rustup target add riscv32imac-unknown-none-elf
cargo build --manifest-path firmware-rs/Cargo.toml --release -p mr60bha2-dsp \
  --target riscv32imac-unknown-none-elf
cargo build --manifest-path firmware-rs/Cargo.toml --release -p mr60bha2-dsp \
  --features ffi --target riscv32imac-unknown-none-elf

# 3. Gemeinsamer C++-vs.-Rust-Konformitätstest (muss 0 Diff-Zeilen liefern)
g++ -std=c++17 -Wall -Wextra -Werror -O2 \
  -I esphome/components/checkbaby_mr60bha2 \
  esphome/tests/conformance_runner.cpp -o /tmp/conformance_runner
/tmp/conformance_runner esphome/tests/conformance_scenarios.txt > /tmp/cpp_conformance.txt
cargo run --quiet --manifest-path firmware-rs/Cargo.toml -p mr60bha2-cli -- \
  conformance esphome/tests/conformance_scenarios.txt > /tmp/rs_conformance.txt
diff -u /tmp/cpp_conformance.txt /tmp/rs_conformance.txt

# 4. C++-staticlib-FFI-Link-Test
cargo rustc --manifest-path firmware-rs/Cargo.toml --release -p mr60bha2-dsp \
  --features std,ffi --crate-type staticlib
g++ -std=c++17 -Wall -Wextra -Werror -O2 \
  -I firmware-rs/crates/mr60bha2-dsp/include \
  firmware-rs/crates/mr60bha2-dsp/tests/ffi_smoke.cpp \
  firmware-rs/target/release/libmr60bha2_dsp.a -lpthread -ldl -lm \
  -o /tmp/ffi_smoke
/tmp/ffi_smoke
```

## Echten MR60BHA2-UART-Mitschnitt auswerten

Für zeitabhängige Auswertungen sind Zeitstempel bei der Aufnahme erforderlich. Gib pro Zeile `<Sekunden> <Hexdaten>` an. Bewahre echte Pausen und gleichzeitige Ankünfte. Binärdaten oder Hex ohne Zeit liefern nur Paketstatistik, Prüfsummen und Versionsdaten. Die Baudrate enthält keine Information über Pausen. Ein Replay belegt weder die Identität des Ziels noch die Messgenauigkeit.

```bash
cargo run --manifest-path firmware-rs/Cargo.toml -p mr60bha2-cli -- \
  replay capture.hex --profile adult --format timestamped-hex --eval-s 2.0
```
