"""Package public sources or build a private USB factory image. Never upload."""

import argparse
import base64
import getpass
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
CONFIG = "mr60bha2-checkbaby.yaml"
RELEASE = "0.1.0-alpha.6"
ESP = "2026.11.3"
COMPONENT = "components/checkbaby_mr60bha2/"
FILES = (
    CONFIG,
    *(
        COMPONENT + n
        for n in (
            "__init__.py",
            "binary_sensor.py",
            "sensor.py",
            "text_sensor.py",
            "adaptive_lab.h",
            "checkbaby_mr60bha2.h",
            "checkbaby_mr60bha2.cpp",
            "mr60bha2_dsp.h",
            "research.h",
        )
    ),
)
EXTRA = ("bench.py", "BENCH.de.md", "BENCH.md")
KEYS = (
    "wifi_ssid",
    "wifi_password",
    "api_encryption_key",
    "ota_password",
    "fallback_ap_password",
)


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    files = {
        name: (HERE / name).read_bytes().replace(b"\r\n", b"\n")
        for name in (*FILES, *EXTRA)
    }
    config = files[CONFIG].decode()
    for part in (
        f'lab_version: "{RELEASE}"',
        "variant: esp32c6",
        "flash_size: 4MB",
        "path: components",
        *(f"!secret {key}" for key in KEYS),
    ):
        if part not in config:
            raise ValueError(f"Unexpected template, missing {part}")
    return files


def manifest(files):
    return "".join(
        f"{checksum(data)}  {name}\n" for name, data in sorted(files.items())
    ).encode()


def package():
    # From the checkout only. Never copy a local tree, secrets or prior binaries.
    files = sources()
    for name in files:
        tracked = subprocess.check_output(
            ["git", "show", f"HEAD:esphome/{name}"], cwd=HERE
        )
        if tracked.replace(b"\r\n", b"\n") != files[name]:
            raise ValueError(f"Refusing uncommitted content in {name}")
    files["LICENSE"] = (HERE.parent / "LICENSE").read_bytes()
    files["REVISION.txt"] = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=HERE
    )
    files["SHA256SUMS"] = manifest(files)
    out = HERE / "dist" / f"CheckBaby-C6-{RELEASE}.zip"
    out.parent.mkdir(exist_ok=True)
    with ZipFile(out, "w") as archive:
        for name, data in sorted(files.items()):
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    with ZipFile(out) as archive:
        if set(archive.namelist()) != set(files) or any(
            archive.read(k) != v for k, v in files.items()
        ):
            raise ValueError("Bundle verification failed")
    print(out, checksum(out.read_bytes()))


def init():
    ssid = input("WLAN SSID: ")
    password = getpass.getpass("WLAN password: ")
    if not ssid or not password or ssid == "checkbaby-build-only":
        raise ValueError("Supply private network settings")
    config = dict(
        wifi_ssid=ssid,
        wifi_password=password,
        api_encryption_key=base64.b64encode(secrets.token_bytes(32)).decode(),
        ota_password=secrets.token_hex(16),
        fallback_ap_password=secrets.token_hex(16),
    )
    path = HERE / "secrets.yaml"
    with path.open("x", encoding="utf-8") as file:
        path.chmod(0o600)
        for key, value in config.items():
            file.write(f"{key}: {json.dumps(value, ensure_ascii=False)}\n")
    print("Private secrets.yaml created. Keep it local.")


def build(files):
    if sys.version_info[:2] != (3, 13) or version("esphome") != ESP:
        raise ValueError(f"Use Python 3.13 with ESPHome {ESP}")
    import yaml

    config = yaml.safe_load((HERE / "secrets.yaml").read_text(encoding="utf-8-sig"))
    if not isinstance(config, dict) or any(
        not isinstance(config.get(k), str) or not config[k].strip() for k in KEYS
    ):
        raise ValueError("Missing or empty private settings")
    if (
        config["wifi_ssid"] == "checkbaby-build-only"
        or len(base64.b64decode(config["api_encryption_key"], validate=True)) != 32
    ):
        raise ValueError("Invalid local credentials or build-only template")
    # Use a fresh project so no stale image can satisfy the check.
    with tempfile.TemporaryDirectory(prefix="cb-c6-") as tmp:
        folder = Path(tmp)
        for name in FILES:
            dest = folder / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(files[name])
        (folder / "secrets.yaml").write_text(
            yaml.safe_dump({k: config[k] for k in KEYS}), encoding="utf-8"
        )
        for action in ("config", "compile"):
            subprocess.run(
                [sys.executable, "-m", "esphome", action, CONFIG],
                check=True,
                cwd=folder,
            )
        images = list(folder.rglob("firmware.factory.bin"))
        if len(images) != 1:
            raise ValueError("Expected one new USB factory image")
        image = images[0].read_bytes()
        if not (65536 < len(image) <= 4 * 1024 * 1024 and image[0] == 0xE9):
            raise ValueError("Unexpected factory image header or size")
        root = HERE / "private-build" / checksum(image)
        root.mkdir(parents=True, exist_ok=True)
        (root / "firmware.factory.bin").write_bytes(image)
        (root / "SHA256SUMS").write_bytes(manifest({"firmware.factory.bin": image}))
        print(
            "USB factory image for the isolated C6 bench only. Private file. No upload."
        )
        print(root / "firmware.factory.bin")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    for name in ("package", "check", "init", "build"):
        actions.add_argument("--" + name, action="store_true")
    args = parser.parse_args()
    if args.package:
        return package()
    files = sources()
    if (HERE / "SHA256SUMS").exists():
        for name in ("LICENSE", "REVISION.txt"):
            files[name] = (HERE / name).read_bytes()
        if manifest(files) != (HERE / "SHA256SUMS").read_bytes():
            raise ValueError("Bundle content changed")
    elif not (HERE.parent / ".git").exists():
        raise ValueError("Missing package checksums")
    if args.init:
        init()
    elif args.build:
        build(files)
    else:
        print("Sources checked. This does not compile or flash firmware.")


if __name__ == "__main__":
    main()
