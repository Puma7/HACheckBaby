# CheckBaby Rust-DSP & Diagnose-Workspace (`firmware-rs/`)

> **Kein Medizinprodukt.** Dieser Code liefert einen **Atembewegungs-Hinweis**, keine medizinische Atemüberwachung und keinen Schutz vor plötzlichem Kindstod (SIDS). Er ist nicht klinisch an Säuglingen validiert und kann ohne Vorwarnung ausfallen. Halte dich stets an die Regeln für sicheren Babyschlaf und betreibe zusätzlich ein einfaches Babyphone als Rückfallebene.

Dieser Workspace ist die **parallele Rust-Implementierung** des Seeed-Studio-MR60BHA2-UART-Parsers, des 2D-Bettzonen-Filters und der phasenbasierten Goertzel-DSP, die als C++-ESPHome-Komponente unter [`esphome/components/checkbaby_mr60bha2/`](../esphome/components/checkbaby_mr60bha2/) läuft.

## Warum C++ und Rust parallel pflegen?

- **ESPHome ist heute C++ / ESP-IDF:** [`esphome/components/checkbaby_mr60bha2/`](../esphome/components/checkbaby_mr60bha2/) bleibt die produktive Firmware, die Eltern ohne Rust-Toolchain direkt über den ESPHome Builder flashen können.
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

## Gemessener ESP32-C6-Footprint (`riscv32imac-unknown-none-elf`, `--release`)

Gemessen per `rustc`-Release-Build (`--target riscv32imac-unknown-none-elf`) und `readelf -S`:

- **Code + Konstanten (`.text` + `.rodata`, ohne `libm`):** `11.972 B` + `551 B` = **`12,2 KiB`** (`.data = 0 B`, `.bss = 0 B`).
- **Zustands-RAM (`size_of::<Mr60bha2Processor>()`):** **`6.960 B`** (Alignment 8) gegenüber **`7.032 B`** (Alignment 8) im C++-Gegenstück (`Mr60bha2Processor`) — ohne dynamische Heap-Allokation.

## Tests, Cross-Compile & Konformitäts-Diff ausführen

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

Rohe Binärdaten, reines Hex (auch mit Leerzeichen pro Byte) oder zeitgestempelte Hex-Zeilen (`<Sekunden> <Hex>`) vom MR60BHA2-UART (`115200 8N1`) lassen sich direkt am Rechner auf Radar-Firmware (`0xFFFF`), `0x0A13`-Phasenrate (`phase_hz`), Frame-Verteilung, Prüfsummenfehler und Vitalstatus-Übergänge untersuchen:

```bash
cargo run --manifest-path firmware-rs/Cargo.toml -p mr60bha2-cli -- \
  replay capture.hex --profile adult --format auto --eval-s 2.0
```

