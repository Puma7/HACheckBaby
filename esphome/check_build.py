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

import ha_package

HERE = Path(__file__).resolve().parent
CUSTOM = HERE / "mr60bha2-checkbaby.yaml"
STOCK = HERE.parent / "docs/examples/esphome-mr60bha2.yaml"
PROBE = HERE / "tests/c6-crossings.yaml"


def check_templates() -> None:
    """Portable wiring checks. The real ESPHome schema and compiler run separately."""
    config = yaml.load(CUSTOM.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    stock = yaml.load(STOCK.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    probe = yaml.load(PROBE.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    if set(probe) != {"esp32", "esphome"} or probe["esp32"] != config["esp32"]:
        raise ValueError("The isolated crossing probe must use the same C6 target")
    if probe["esphome"]["name"] == config["substitutions"]["name"]:
        raise ValueError("The crossing probe requires a separate build directory")
    for data in (config, stock):
        for key in ("breath_rate", "heart_rate", "distance"):
            if data["sensor"][0][key].get("force_update") != "true":
                raise ValueError(f"{key} must preserve equal reports")
    for control in config["select"] + config["number"]:
        if {"initial_value", "initial_option", "restore_value", "on_value", "optimistic"} & control.keys():
            raise ValueError(f"{control['name']} must use the active calibration")
        action = control["set_action"][0]["lambda"]
        if control.get("id") == "research_mode":
            if "research_mode()" not in control["lambda"] or "set_research_mode" not in action:
                raise ValueError("Lab mode must read and write the effective mode")
            if control["options"] != ["Off", "A", "B", "C", "D", "E", "All", "Custom", "R2", "R4"]:
                raise ValueError("Mismatched lab choices")
            continue
        if control.get("id", "").startswith("research_"):
            field = control["id"].removeprefix("research_")
            if f"research().{field};" not in control["lambda"] or (
                f"update_research(&checkbaby_mr60bha2_dsp::ResearchConfig::{field}, x)" not in action
            ):
                raise ValueError(f"{control['name']} bypasses lab validation")
            continue
        if "lambda" not in control or "update_setting" not in action:
            raise ValueError(f"{control['name']} bypasses calibration validation")
    for control in config["number"]:
        if control.get("id", "").startswith("research_"):
            continue
        field = control["lambda"].split("calibration().")[1].removesuffix(";")
        action = control["set_action"][0]["lambda"]
        if f"::Config::{field}, x)" not in action or "bed_distance" in action:
            raise ValueError(f"{control['name']} writes the wrong setting")
    lab_ids = {c.get("id") for c in config["select"] + config["number"]}
    if not {"research_mode", "research_window_s", "research_radius_hz", "research_min_fit"} <= lab_ids:
        raise ValueError("Missing lab controls")
    switches = {c["id"]: c for c in config["switch"]}
    for i, method in enumerate("abcde"):
        bit = 1 << i
        toggle = switches[f"research_toggle_{method}"]
        if toggle.get("restore_mode") != "DISABLED" or f"research().mask & {bit})" not in toggle["lambda"]:
            raise ValueError(f"Bad lab readback for {method}")
        for state, flag in (("on", "true"), ("off", "false")):
            if f"set_research_bit({bit}, {flag})" not in toggle[f"turn_{state}_action"][0]["lambda"]:
                raise ValueError(f"Bad lab toggle for {method}")
        if config["sensor"][0][f"research_{method}"].get("force_update") != "true":
            raise ValueError(f"Missing paired reports for {method}")
    for method in ("r2", "r4"):
        if config["sensor"][0][f"research_{method}"].get("force_update") != "true":
            raise ValueError(f"Missing adaptive diagnostic {method}")
    for key in ("quality", "source", "position_source", "research_record", "research_tick"):
        if key not in config["text_sensor"][0]:
            raise ValueError(f"Missing diagnostic {key}")


def check_ha_exports(folder: Path, dummy: dict[str, str], command: list[str]) -> None:
    # Build exactly the same two templates emitted by the offline HA kit.
    # A fictitious 31-character node tests the factory MAC suffix boundary.
    for mode in ha_package.MODES:
        target = folder / ("ha-" + mode)
        for key, data in ha_package.component_files().items():
            file = target / key
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        name = "seeedstudio-mr60bha2-kit-abcdef"
        config = ha_package.configuration(mode, name)
        (target / ha_package.OUTPUT).write_text(config, encoding="utf-8")
        values = {
            "cb6_" + k: v
            for k, v in dummy.items()
            if mode == "password" or k != "ota_password"
        }
        (target / "secrets.yaml").write_text(yaml.safe_dump(values), encoding="utf-8")
        print(f"HA export {mode} with disposable credentials", flush=True)
        for action in ("config", "compile"):
            subprocess.run(
                [*command, action, ha_package.OUTPUT], cwd=target, check=True
            )
        images = list(target.rglob("firmware.factory.bin"))
        if len(images) != 1 or not 65536 < images[0].stat().st_size <= 4194304:
            raise ValueError(f"Missing or unexpected {mode} HA image")
        with images[0].open("rb") as stream:
            header = stream.read(24)
        if header[0] != 0xE9 or int.from_bytes(header[12:14], "little") != 13:
            raise ValueError("Expected a C6 factory image")
        print(f"HA export {mode} factory image checked", flush=True)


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
    check_ha_exports(folder, dummy, command)
    # Separate synthetic link probe. Nothing is injected into the live image.
    shutil.copyfile(PROBE, folder / PROBE.name)
    for header in ("c6_crossings.h", "c6_adaptive.h"):
        shutil.copyfile(PROBE.with_name(header), folder / header)
    subprocess.run([*command, "compile", PROBE.name], cwd=folder, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true", help="Run the portable YAML wiring checks only")
    args = parser.parse_args()
    check_templates()
    for test in ("test_bench.py", "test_ha_package.py"):
        subprocess.run([sys.executable, HERE / "tests" / test],check=True)
    print("Radar adapter wiring checks passed", flush=True)
    if not args.check_only:
        with tempfile.TemporaryDirectory(prefix="radar-build-") as directory:
            compile_c6(Path(directory))
