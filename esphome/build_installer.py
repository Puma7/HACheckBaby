"""Build the page that installs the radar controller from a browser. Never upload an image.

    python esphome/build_installer.py --out site          # firmware and page, needs ESPHome
    python esphome/build_installer.py --out site --page   # the page alone, to look at it

The firmware comes from mr60bha2-checkbaby.factory.yaml and is public, so this
script refuses to go on if a password or key is in the configuration or image.
"""

import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from urllib.request import urlopen

from check_build import CUSTOM, HERE, check_image_fits, write_disposable_secrets
import yaml

FACTORY = HERE / "mr60bha2-checkbaby.factory.yaml"
PAGE = HERE.parent / "installer"
NAME = "checkbaby-radar"
# The page serves this itself. A new version needs its checksum from the npm registry.
WEB_TOOLS = "https://registry.npmjs.org/esp-web-tools/-/esp-web-tools-10.5.2.tgz"
WEB_TOOLS_SHA512 = "i5qsHv1bnrb/9gmKEN7qIaDTMOMy6OctrgFVXStrU2s79erY2Z7IKydveNk0eDhQTarfwyR4eXspOUIF6kYawg=="


def manifest(version: str, image: bytes) -> dict:
    """One file for the browser installer and for the update entity in Home Assistant."""
    return {
        "name": "CheckBaby Radar",
        "version": version,
        "home_assistant_domain": "esphome",
        "new_install_improv_wait_time": 20,
        "builds": [
            {
                "chipFamily": "ESP32-C6",
                "parts": [{"path": f"{NAME}.factory.bin", "offset": 0}],
                "ota": {
                    "path": f"{NAME}.ota.bin",
                    "md5": hashlib.md5(image, usedforsecurity=False).hexdigest(),
                    "summary": "The previous version comes back by itself if the new one fails its check.",
                    "release_url": "https://github.com/Puma7/HACheckBaby/blob/main/CHANGELOG.md",
                },
            }
        ],
    }


def refuse_secrets(where: str, data: bytes, made_up: dict[str, str]) -> None:
    """The made-up settings stand for the real ones: none may leave this build."""
    for key, value in made_up.items():
        if value.encode() in data or (key == "api_encryption_key" and base64.b64decode(value) in data):
            raise ValueError(f"{key} is still in the {where}")


def build_firmware(folder: Path, out: Path) -> None:
    """Compile the factory configuration and lay out both images with their manifest."""
    shutil.copytree(HERE / "components", folder / "components", ignore=shutil.ignore_patterns("__pycache__"))
    for source in (CUSTOM, FACTORY):
        shutil.copyfile(source, folder / source.name)
    made_up = write_disposable_secrets(folder)
    command = [sys.executable, "-m", "esphome"]
    config = subprocess.run([*command, "config", "--show-secrets", FACTORY.name], cwd=folder, capture_output=True)
    if config.returncode:
        raise ValueError(f"Invalid configuration:\n{(config.stdout + config.stderr).decode(errors='replace')}")
    refuse_secrets("configuration", config.stdout + config.stderr, made_up)
    subprocess.run([*command, "compile", FACTORY.name], cwd=folder, check=True)
    update = check_image_fits(folder)
    out.mkdir(parents=True)
    for kind in ("factory", "ota"):
        image = update.with_name(f"firmware.{kind}.bin").read_bytes()
        refuse_secrets(f"{kind} image", image, made_up)
        (out / f"{NAME}.{kind}.bin").write_bytes(image)
    version = yaml.load(CUSTOM.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)["substitutions"]["lab_version"]
    text = json.dumps(manifest(version, (out / f"{NAME}.ota.bin").read_bytes()), indent=2)
    (out / "manifest.json").write_text(text + "\n", encoding="utf-8")


def check_page_knows_firmware() -> None:
    """The page recognises an installed kit by this name; otherwise an update would erase its Wi-Fi."""
    project = yaml.load(CUSTOM.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)["esphome"]["project"]["name"]
    if f'FIRMWARE = "{project}"' not in (PAGE / "page.js").read_text(encoding="utf-8"):
        raise ValueError(f"installer/page.js does not know the firmware {project}")


def add_web_tools(out: Path) -> None:
    """ESP Web Tools does the flashing. Only the exact release named above is accepted."""
    with urlopen(WEB_TOOLS, timeout=60) as response:
        archive = response.read()
    if base64.b64encode(hashlib.sha512(archive).digest()).decode() != WEB_TOOLS_SHA512:
        raise ValueError("ESP Web Tools does not match its checksum")
    out.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(archive)) as package:
        for member in package.getmembers():
            path = Path(member.name)
            if member.isfile() and (path.parent == Path("package/dist/web") or path.name == "LICENSE"):
                (out / path.name).write_bytes(package.extractfile(member).read())
    if not (out / "install-button.js").is_file():
        raise ValueError("ESP Web Tools has no install button")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True, help="New folder for the finished page")
    parser.add_argument("--page", action="store_true", help="Leave out the firmware")
    args = parser.parse_args()
    if args.out.exists():
        parser.error(f"{args.out} exists already")
    check_page_knows_firmware()
    shutil.copytree(PAGE, args.out)
    add_web_tools(args.out / "esp-web-tools")
    if not args.page:
        with tempfile.TemporaryDirectory(prefix="radar-installer-") as directory:
            build_firmware(Path(directory), args.out / "firmware")
    print(f"The page is in {args.out}", flush=True)


if __name__ == "__main__":
    main()
