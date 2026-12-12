"""Link the locked Rust DSP for static RV32 inspection. Never run or flash it."""

import argparse
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
TARGET = "riscv32imac-unknown-none-elf"
EXPORTS = {
    "checkbaby_mr60bha2_" + name
    for name in (
        "processor_size", "processor_align", "config_size", "output_size",
        "default_config", "init", "set_config", "feed", "evaluate",
    )
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stack-sizes", action="store_true", help="Requires nightly Rust")
    args = parser.parse_args()
    flags = os.environ.get("RUSTFLAGS", "").split() + ["-Cpanic=abort"]
    if args.stack_sizes:
        flags.append("-Zemit-stack-sizes")
    subprocess.run(["rustc", "-Vv"], check=True)
    build = subprocess.check_output(
        [
            "cargo", "build", "--manifest-path", HERE.parent / "Cargo.toml",
            "--release", "--locked", "--target", TARGET, "-p", "mr60bha2-dsp",
            "--features", "ffi", "--message-format=json-render-diagnostics",
        ],
        env={**os.environ, "CARGO_ENCODED_RUSTFLAGS": "\x1f".join(flags)},
        text=True,
    )
    # Read actual paths from Cargo, including when a separate build directory is used.
    libs = {}
    for line in build.splitlines():
        event = json.loads(line)
        if event["reason"] == "compiler-artifact":
            for path in event["filenames"]:
                if path.endswith(".rlib"):
                    libs[event["target"]["name"]] = Path(path)
    dsp = libs["mr60bha2_dsp"]
    elf = dsp.parent / "ffi-inspection.elf"
    subprocess.run(
        [
            "rustc", "--edition=2024", "--target", TARGET, *flags,
            "-Copt-level=s", "-Clto=fat", "-Ccodegen-units=1",
            "--extern", f"mr60bha2_dsp={dsp}", "-L", f"dependency={libs['libm'].parent}",
            *(f"-Clink-arg=--undefined={symbol}" for symbol in sorted(EXPORTS)),
            HERE / "probe.rs", "-o", elf,
        ],
        check=True,
    )
    symbols = subprocess.check_output(["llvm-nm", "--defined-only", elf], text=True)
    missing = EXPORTS - {line.split()[-1] for line in symbols.splitlines() if line.strip()}
    if missing:
        raise SystemExit(f"Missing FFI exports: {sorted(missing)}")
    subprocess.run(["llvm-size", "-A", elf], check=True)
    if args.stack_sizes:
        subprocess.run(["llvm-readobj", "--stack-sizes", elf], check=True)


if __name__ == "__main__":
    main()
