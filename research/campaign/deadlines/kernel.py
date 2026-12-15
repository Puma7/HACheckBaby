"""Check both versions in one process with identical synthetic windows."""

import os
import runpy
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SRC = Path("esphome/components/checkbaby_mr60bha2")


def main():
    revision = runpy.run_path(str(HERE / "run.py"))["ALPHA4"]
    header = subprocess.check_output(
        ["git", "show", f"{revision}:{SRC.as_posix()}/adaptive_lab.h"], cwd=ROOT
    )
    compiler = os.environ.get("CXX", "clang++" if os.name == "nt" else "g++")
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        (tmp / "old.h").write_bytes(
            header.replace(b"checkbaby_mr60bha2_dsp", b"alpha4")
        )
        exe = tmp / ("kernel.exe" if os.name == "nt" else "kernel")
        flags = ["-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2"]
        if os.name == "nt" and "clang" in Path(compiler).name:
            flags.append("-fuse-ld=lld")
        subprocess.run(
            [
                compiler,
                *flags,
                "-I",
                tmp,
                "-I",
                ROOT / SRC,
                HERE / "kernel.cpp",
                "-o",
                exe,
            ],
            check=True,
        )
        subprocess.run([exe], check=True)


if __name__ == "__main__":
    main()
