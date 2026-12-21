# CheckBaby Rust DSP & Diagnostic Workspace (`firmware-rs/`)

[Deutsche Fassung](README.de.md)

For version 0.1.3 see the [RISC-V resource probe](probe/README.md). The [switchable lab](../docs/development/radar-lab.md) runs on the C++ controller. The probe produces a measurement executable with no board support. Never flash it.

> **Not a medical device.** This code provides a **breathing-movement hint**, not medical breathing monitoring or SIDS protection. It is not clinically validated on infants and can fail without warning. Always follow safe-sleep guidelines and keep a simple backup baby monitor.

This workspace is the **parallel Rust implementation** of the Seeed Studio MR60BHA2 UART protocol parser, 2D crib-zone filter, and phase-domain Goertzel DSP that ships in C++ under [`esphome/components/checkbaby_mr60bha2/`](../esphome/components/checkbaby_mr60bha2/).

## Why maintain C++ and Rust in parallel?

- The XIAO ESPHome component uses C++ and requires no Rust toolchain.
- **Rust brings three concrete advantages right now and future-proofs the stack:**
  1. **Memory-safe `no_std` core (`#![deny(unsafe_code)]`):** bounds-checked byte-stream parsing (with embedded-SOF resync, `0x0A16` meter/4-byte normalization, `0x0A17` fallback, and 256-byte `0x0A08` drain) with zero heap allocation and only a single external dependency (`libm`).
  2. **Cross-language verification:** a shared conformance suite ([`esphome/tests/conformance_scenarios.txt`](../esphome/tests/conformance_scenarios.txt)) runs both the C++ and Rust engines on identical frame sequences and diffs every `EVAL` checkpoint — catching silent drift or subtle parser bugs in either implementation.
  3. **Host UART capture replay & ready-to-link C ABI:** `mr60bha2-cli replay` replays raw binary or hex UART captures from real hardware directly on your laptop, and `--features ffi` exports a zero-allocation `extern "C"` ABI ([`include/checkbaby_mr60bha2_ffi.h`](crates/mr60bha2-dsp/include/checkbaby_mr60bha2_ffi.h)) ready if ESPHome or a standalone ESP-IDF / `esp-hal` firmware adopts Rust later.
- **Honest limitation:** neither C++ nor Rust can change the closed-source **Andar ADT6101P** radar DSP firmware running inside the MR60BHA2 shield itself. Both languages operate on the exact same UART frame stream coming out of the radar module.

## Crates

| Crate | Purpose | Target |
|---|---|---|
| [`crates/mr60bha2-dsp`](crates/mr60bha2-dsp) | Zero-allocation `no_std` TinyFrame parser, 2D crib-zone filter, dual-channel Goertzel phase DSP (`Infant` / `Adult`), optional `extern "C"` FFI (`--features ffi`) | Host + ESP32-C6 (`riscv32imac-unknown-none-elf`) |
| [`crates/mr60bha2-cli`](crates/mr60bha2-cli) | Host CLI for shared C++/Rust conformance tests (`conformance`) and real hardware UART capture inspection (`replay`) | Host (`std`) |

## Historical footprint before DSP changes

Measured with `rustc` release build (`--target riscv32imac-unknown-none-elf`, `lto=false` ELF object) and `readelf -SW`:

- **Code + read-only data (`.text` + `.rodata`, excluding `libm`):** `12,304 B` + `551 B` = **`12.6 KiB`** (`.data = 0 B`, `.bss = 0 B`).
- **State RAM (`size_of::<Mr60bha2Processor>()`):** **`7,096 B`** (align 8) vs. **`13,848 B`** (align 8) in the C++ counterpart (`Mr60bha2Processor`), which keeps its evaluation buffers in the object instead of on the stack — zero dynamic heap allocations.

## Historical synthetic benchmark on x86-64

To answer honestly whether Rust is faster than C++ for this workload, both engines processed an identical synthetic **24-hour infant night** (`23,155,200` UART bytes at ~10 Hz `0x0A13` + 2 Hz `0x0A04` and `43,200` full dual-channel Goertzel `evaluate()` ticks, 3 trials each, identical outputs `avg_breath=36.00/min`, `avg_heart=126.00 bpm` on x86-64 Linux):

| Build | 24h `feed()` (`23.16 MB`) | Per byte | 24h `evaluate()` (`43,200` ticks) | Per 2 s tick |
|---|---:|---:|---:|---:|
| C++ `g++ -O2` | `173.1 ms` | `7.48 ns/B` | `6,896 ms` | `159.6 µs` |
| C++ `g++ -O3` | `122.8 ms` | `5.30 ns/B` | `6,858 ms` | `158.8 µs` |
| C++ `clang++ -O3` | `170.2 ms` | `7.35 ns/B` | `6,265 ms` | `145.0 µs` |
| Rust `rustc --release` (LTO, `no_std` `libm`) | `163.8 ms` | `7.07 ns/B` | `7,855 ms` | `181.8 µs` |

These measurements apply to the earlier build. Measure current runtime, stack and CPU load on the ESP32-C6 separately. [Measurement plan](../docs/development/radar-validation.md).

## Running Tests, Cross-Compile & Conformance Diff

Step 4 also checks [R1 secondary-channel ambiguity](../research/campaign/harmonics/README.md) with identical synthetic UART frames in both processors. At 10 and 20 Hz it exercises harmonic orders 2–4. A separate oscillator at 2.34 Hz must be detected at 12 s and withheld at 25 s after it stops. Flat input or the secondary alone must yield no rates. A mixed harmonic or an isolated channel without a secondary must yield no second frequency.

The test counts two dedicated-channel cases separately. A genuine oscillator coinciding with the 2.16 Hz harmonic has ambiguous origin. A copy of 60% of the 0.10 rad harmonic without a second oscillator is a false output if reported. Both implementations may withhold these values. CI checks agreement within 0.001 cycles/min and frequency matches within 20 mHz plus 0.01 mHz for grid rounding. Passing establishes software agreement only. It cannot confirm physiological origin or accuracy on people.

The [#20 regression](https://github.com/Puma7/HACheckBaby/issues/20) adds 24 synthetic runs. Each uses the infant profile, a fixed 70 cm distance, 10 or 20 Hz sampling and evaluations every 2 s through 30 s. The three phase fields carry `(b+h, b, h)`. The primary oscillator `b` has 0.60 rad peak amplitude at 42 cycles/min and the secondary `h` has 0.15 rad peak amplitude. Both processors must recover the primary at 12 s. One oscillator stops at 14 s while UART frames continue.

- If `b` stops, `h` continues at 60, 76, 80, 82, 84, 85, 90, 92, 94, 96 or 144 cycles/min. From 18 through 30 s each evaluation must return `unusable` with both rates absent.
- If `h` stops, its 138 cycles/min must be present at 12 s and absent from 18 through 30 s. The primary must remain periodic near 42 cycles/min.

```bash
# 1. Unit tests & strict Clippy (default + FFI feature)
cargo test --manifest-path firmware-rs/Cargo.toml --workspace
cargo test --manifest-path firmware-rs/Cargo.toml -p mr60bha2-dsp --features ffi
cargo clippy --manifest-path firmware-rs/Cargo.toml --workspace --all-targets -- -D warnings
cargo clippy --manifest-path firmware-rs/Cargo.toml -p mr60bha2-dsp --features ffi -- -D warnings

# 2. Cross-compile no_std core for Seeed XIAO ESP32-C6 (RISC-V RV32IMAC)
rustup target add riscv32imac-unknown-none-elf
cargo build --manifest-path firmware-rs/Cargo.toml --release -p mr60bha2-dsp \
  --target riscv32imac-unknown-none-elf
cargo build --manifest-path firmware-rs/Cargo.toml --release -p mr60bha2-dsp \
  --features ffi --target riscv32imac-unknown-none-elf

# 3. Shared C++ vs. Rust conformance check (must produce 0 diff lines)
g++ -std=c++17 -Wall -Wextra -Werror -O2 \
  -I esphome/components/checkbaby_mr60bha2 \
  esphome/tests/conformance_runner.cpp -o /tmp/conformance_runner
/tmp/conformance_runner esphome/tests/conformance_scenarios.txt > /tmp/cpp_conformance.txt
cargo run --quiet --manifest-path firmware-rs/Cargo.toml -p mr60bha2-cli -- \
  conformance esphome/tests/conformance_scenarios.txt > /tmp/rs_conformance.txt
diff -u /tmp/cpp_conformance.txt /tmp/rs_conformance.txt

# 4. C++ staticlib FFI link smoke test
cargo rustc --manifest-path firmware-rs/Cargo.toml --release -p mr60bha2-dsp \
  --features std,ffi --crate-type staticlib
g++ -std=c++17 -Wall -Wextra -Werror -O2 \
  -I firmware-rs/crates/mr60bha2-dsp/include \
  firmware-rs/crates/mr60bha2-dsp/tests/ffi_smoke.cpp \
  firmware-rs/target/release/libmr60bha2_dsp.a -lpthread -ldl -lm \
  -o /tmp/ffi_smoke
/tmp/ffi_smoke
```

## Replaying a Real MR60BHA2 UART Capture

For timing and rates, record timestamps at acquisition and use one `<seconds> <hex>` line per sample or read. Preserve real gaps and bursts. Untimed binary and hex captures provide packet counts, checksums and version information only. Baud rate does not encode idle periods. Replay cannot establish target identity or accuracy.

```bash
cargo run --manifest-path firmware-rs/Cargo.toml -p mr60bha2-cli -- \
  replay capture.hex --profile adult --format timestamped-hex --eval-s 2.0
```
