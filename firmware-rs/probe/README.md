# Rust DSP resource probe

[Deutsch](README.de.md)

**Inspection only. Never flash this ELF.** The entry point and panic handler only spin. The probe links all nine C ABI exports of the experimental Rust DSP without ESPHome, an operating system, networking, UART drivers or board startup. It never contacts hardware.

## Reproduce from the repository root

Use Python 3.10+, a current stable Rust toolchain via rustup and LLVM command line tools on PATH. The script uses the workspace lockfile, checks the linked symbols with `llvm-nm` and prints section sizes and the ELF path with `llvm-size`.

```sh
rustup target add riscv32imac-unknown-none-elf
python firmware-rs/probe/probe.py
```

For static stack frame sizes, use nightly Rust in a separate shell. This also requires `llvm-readobj`.

```sh
rustup toolchain install nightly --profile minimal --target riscv32imac-unknown-none-elf
RUSTUP_TOOLCHAIN=nightly python firmware-rs/probe/probe.py --stack-sizes
```

In PowerShell set `$env:RUSTUP_TOOLCHAIN = "nightly"` before running the Python command. Inspect constant return values in the `*_size` and `*_align` functions with `llvm-objdump -d` on the reported ELF. Builds share an output path. Record toolchain versions and results before switching builds.

## Measurement with the new position and channel checks

The 0.1.2 source measured 34,226 bytes of code plus 768 bytes of read-only data (34,994 total). Processor storage grew to 7,048 bytes with alignment 8. The FFI initialization frame was 192 bytes. The three nested evaluation frames measured 192 + 4,256 + 1,664 = 6,112 bytes. These are isolated RV32IMAC build measurements under the conditions below. Always use the size and alignment exports of the linked library.

## Earlier measurement, DSP 0.1.1

The local target package was unavailable. The measurement used Rust 1.100.1 with `core` and `compiler_builtins` built separately from matching Rust sources, stack metadata enabled, `libm` 0.2.16, RV32IMAC, size optimization `s`, fat LTO, one codegen unit and abort on panic. Different toolchains and link configurations can change the numbers.

| Quantity | Bytes |
|---|---:|
| Code + read-only data | 33,610 + 768 = 34,378 |
| Caller-allocated processor, 8-byte alignment | 7,032 |
| Configuration / output | 80 / 60 |
| FFI initialization frame | 128 |
| Nested frames of FFI evaluate, evaluate_phase_dsp and scan_uniform_goertzel | 208 + 4,240 + 1,664 = 6,112 |

The three frames exclude further calls, interrupts and the surrounding task. **6,112 bytes is insufficient as a stack budget.** Measure the actual high-water mark, timing, memory headroom and linked image on the target before considering deployment. This probe cannot establish OTA fit, runtime behavior, a size advantage over C++ or accuracy on people.
