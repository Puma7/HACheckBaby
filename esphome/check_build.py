"""Check the supplied radar adapters in isolation. Never upload an image."""

import argparse
import base64
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile

import yaml

HERE = Path(__file__).resolve().parent
CUSTOM = HERE / "mr60bha2-checkbaby.yaml"
STOCK = HERE.parent / "docs/examples/esphome-mr60bha2.yaml"


def check_templates() -> None:
    """Portable wiring checks. The real ESPHome schema and compiler run separately."""
    config = yaml.load(CUSTOM.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    stock = yaml.load(STOCK.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    for data in (config, stock):
        for key in ("breath_rate", "heart_rate", "distance"):
            if data["sensor"][0][key].get("force_update") != "true":
                raise ValueError(f"{key} must preserve equal reports")
    for control in config["select"] + config["number"]:
        if {"initial_value", "initial_option", "restore_value", "on_value", "optimistic"} & control.keys():
            raise ValueError(f"{control['name']} must use the active calibration")
        if "lambda" not in control or "update_setting" not in control["set_action"][0]["lambda"]:
            raise ValueError(f"{control['name']} bypasses calibration validation")
    for control in config["number"]:
        field = control["lambda"].split("calibration().")[1].removesuffix(";")
        action = control["set_action"][0]["lambda"]
        if f"::Config::{field}, x)" not in action or "bed_distance" in action:
            raise ValueError(f"{control['name']} writes the wrong setting")
    for key in ("quality", "source", "position_source"):
        if key not in config["text_sensor"][0]:
            raise ValueError(f"Missing diagnostic {key}")


def compile_c6(folder: Path) -> None:
    """Use disposable settings even if a developer keeps real secrets beside the YAML."""
    shutil.copytree(HERE / "components", folder / "components", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(CUSTOM, folder / CUSTOM.name)
    shutil.copyfile(STOCK, folder / STOCK.name)
    dummy = {
        "wifi_ssid": "checkbaby-build-only",
        "wifi_password": secrets.token_hex(12),
        "api_encryption_key": base64.b64encode(secrets.token_bytes(32)).decode("ascii"),
        "ota_password": secrets.token_hex(12),
        "fallback_ap_password": secrets.token_hex(12),
    }
    (folder / "secrets.yaml").write_text(yaml.safe_dump(dummy), encoding="utf-8")
    command = [sys.executable, "-m", "esphome"]
    for name in (CUSTOM.name, STOCK.name):
        subprocess.run([*command, "config", name], cwd=folder, check=True)
    # Check crossed bounds in the same schema the production adapter uses.
    for axis in ("x", "y", "distance"):
        invalid = CUSTOM.read_text(encoding="utf-8")
        prefix = f"  bed_{axis}_min_cm:"
        invalid = "\n".join(f"{prefix} 200" if line.startswith(prefix) else line for line in invalid.splitlines())
        (folder / "invalid.yaml").write_text(invalid, encoding="utf-8")
        result = subprocess.run([*command, "config", "invalid.yaml"], cwd=folder, capture_output=True, text=True)
        if not result.returncode or "Expected finite bounds" not in result.stdout + result.stderr:
            raise ValueError(f"Failed to reject invalid {axis} bounds as expected")
    subprocess.run([*command, "compile", CUSTOM.name], cwd=folder, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true", help="Run the portable YAML wiring checks only")
    args = parser.parse_args()
    check_templates()
    print("Radar adapter wiring checks passed", flush=True)
    if not args.check_only:
        with tempfile.TemporaryDirectory(prefix="radar-build-") as directory:
            compile_c6(Path(directory))
