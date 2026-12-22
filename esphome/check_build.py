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
PROBE = HERE / "tests/c6-crossings.yaml"
# Keep at least this share of each OTA slot free, so a later fix still fits.
OTA_SLOT_MARGIN = 0.10
# Options that burn eFuses. Each can end USB recovery for good. Never in a template.
IRREVERSIBLE = ("secure_boot", "flash_encryption", "signed_ota_verification")


def check_update_safety(config: dict) -> None:
    """A new image must prove itself before it replaces the previous one."""
    advanced = config["esp32"]["framework"]["advanced"]
    if advanced.get("enable_ota_rollback") != "true":
        raise ValueError("The controller must keep OTA rollback on")
    for key in IRREVERSIBLE:
        if key in str(config["esp32"]):
            raise ValueError(f"{key} burns eFuses and can block USB recovery for good")
    safe_mode = config.get("safe_mode") or {}
    if safe_mode.get("boot_is_good_on_shutdown") != "false":
        raise ValueError("A restart before the update check must not confirm a new image")
    guard = config["checkbaby_mr60bha2"].get("update_guard")
    if not guard:
        raise ValueError("The radar hub must confirm new images with update_guard")
    if "update_status" not in config["text_sensor"][0]:
        raise ValueError("Missing Firmware Update Status")
    restart = [b for b in config["button"] if b.get("platform") == "safe_mode"]
    if not restart:
        raise ValueError("Keep the Safe Mode button for repair uploads")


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
            if control["options"] != ["Off", "A", "B", "C", "D", "E", "All", "Custom"]:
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
    for key in ("quality", "source", "position_source", "research_record"):
        if key not in config["text_sensor"][0]:
            raise ValueError(f"Missing diagnostic {key}")
    check_update_safety(config)


def write_disposable_secrets(folder: Path) -> dict[str, str]:
    """Settings made up for one build, so that nobody's real ones end up in an image."""
    made_up = {
        "wifi_ssid": "checkbaby-build-only",
        "wifi_password": secrets.token_hex(12),
        "api_encryption_key": base64.b64encode(secrets.token_bytes(32)).decode("ascii"),
        "ota_password": secrets.token_hex(12),
        "fallback_ap_password": secrets.token_hex(12),
    }
    (folder / "secrets.yaml").write_text(yaml.safe_dump(made_up), encoding="utf-8")
    return made_up


def compile_c6(folder: Path) -> None:
    """Use disposable settings even if a developer keeps real secrets beside the YAML."""
    shutil.copytree(HERE / "components", folder / "components", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(CUSTOM, folder / CUSTOM.name)
    shutil.copyfile(STOCK, folder / STOCK.name)
    write_disposable_secrets(folder)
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
    # A guard that safe_mode or an orderly restart could overrule must not build.
    for bad, message in (
        ("  boot_is_good_on_shutdown: false", "boot_is_good_on_shutdown: false"),
        ("  boot_is_good_after: 15min", "boot_is_good_after must be longer"),
        ("      enable_ota_rollback: true", "enable_ota_rollback: true"),
    ):
        replacement = {
            "  boot_is_good_on_shutdown: false": "  boot_is_good_on_shutdown: true",
            "  boot_is_good_after: 15min": "  boot_is_good_after: 5min",
            "      enable_ota_rollback: true": "      enable_ota_rollback: false",
        }[bad]
        text = CUSTOM.read_text(encoding="utf-8")
        if bad not in text:
            raise ValueError(f"Template no longer contains {bad!r}")
        (folder / "weak.yaml").write_text(text.replace(bad, replacement), encoding="utf-8")
        result = subprocess.run([*command, "config", "weak.yaml"], cwd=folder, capture_output=True, text=True)
        if not result.returncode or message not in result.stdout + result.stderr:
            raise ValueError(f"Failed to reject a weakened update guard ({bad.strip()})")
    # One image, one judge: a second guard could undo what the first has confirmed.
    for guards in (1, 2):
        (folder / "two.yaml").write_text(two_hubs(CUSTOM.read_text(encoding="utf-8"), guards=guards), encoding="utf-8")
        result = subprocess.run([*command, "config", "two.yaml"], cwd=folder, capture_output=True, text=True)
        refused = bool(result.returncode) and "Only one radar hub" in result.stdout + result.stderr
        if refused != (guards == 2) or (guards == 1 and result.returncode):
            raise ValueError(f"Two radar hubs with {guards} update guard(s) were not handled as expected")
    subprocess.run([*command, "compile", CUSTOM.name], cwd=folder, check=True)
    check_image_fits(folder)
    # Separate synthetic link probe. Nothing is injected into the live image.
    shutil.copyfile(PROBE, folder / PROBE.name)
    shutil.copyfile(PROBE.with_name("c6_crossings.h"), folder / "c6_crossings.h")
    subprocess.run([*command, "compile", PROBE.name], cwd=folder, check=True)


def two_hubs(text: str, *, guards: int) -> str:
    """The template with a second radar; the update guard sits in one hub or in both."""
    lines = text.splitlines()
    start = lines.index("checkbaby_mr60bha2:")
    end = next(i for i in range(start + 1, len(lines)) if lines[i] and lines[i][0] not in " #")
    hub = [line for line in lines[start + 1 : end] if line.strip() and not line.lstrip().startswith("#")]
    first = ["  - " + hub[0].strip(), *("  " + line for line in hub[1:])]
    second = [line.replace("radar_hub", "second_hub").replace("mr60bha2_uart", "second_uart") for line in first]
    if guards == 1:
        second = second[: second.index("    update_guard:")]
    uart = lines.index("uart:")
    pins = ["uart:", "  - id: second_uart", "    tx_pin: GPIO18", "    rx_pin: GPIO20", "    baud_rate: 115200"]
    port = ["  - " + lines[uart + 1].strip(), *("  " + line for line in lines[uart + 2 : uart + 8])]
    return "\n".join([*lines[:uart], *pins, *port, *lines[uart + 8 : start + 1], *first, *second, *lines[end:]])


def check_image_fits(folder: Path) -> Path:
    """Both OTA slots must hold the image with room to spare, or OTA fails midway. Returns the image."""
    config = yaml.load(CUSTOM.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    build = folder / ".esphome" / "build" / config["substitutions"]["name"]
    table = build / "partitions.csv"  # Written by ESPHome's esp32 component.
    if not table.is_file():
        raise ValueError(f"No partition table at {table}")
    slots = []
    for line in table.read_text(encoding="utf-8").splitlines():
        fields = [f.strip() for f in line.split("#", 1)[0].split(",")]
        if len(fields) >= 5 and fields[1] == "app":
            slots.append((fields[0], int(fields[4], 0)))
    if len(slots) < 2 or any(name.startswith("factory") for name, _ in slots):
        raise ValueError(f"Expected two OTA app slots, found {slots}")
    images = sorted(build.rglob("firmware.ota.bin")) or sorted(build.rglob("firmware.bin"))
    if len(images) != 1:
        raise ValueError(f"Expected one firmware image under {build}, found {images}")
    size = images[0].stat().st_size
    smallest = min(capacity for _, capacity in slots)
    print(f"Controller image {size} bytes, OTA slots {slots}, {100 * size / smallest:.1f}% used", flush=True)
    if size > smallest * (1 - OTA_SLOT_MARGIN):
        raise ValueError(f"Image uses more than {100 * (1 - OTA_SLOT_MARGIN):.0f}% of an OTA slot")
    return images[0]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true", help="Run the portable YAML wiring checks only")
    args = parser.parse_args()
    check_templates()
    print("Radar adapter wiring checks passed", flush=True)
    if not args.check_only:
        with tempfile.TemporaryDirectory(prefix="radar-build-") as directory:
            compile_c6(Path(directory))
