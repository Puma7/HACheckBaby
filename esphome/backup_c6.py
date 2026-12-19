"""Read the same isolated XIAO twice. No device write, erase or restoration."""

import argparse
import hashlib
import re
from pathlib import Path

SIZE = 4 * 1024 * 1024


def check_image(image):
    if (
        not isinstance(image, bytes)
        or len(image) != SIZE
        or image[0] != 0xE9
        or int.from_bytes(image[12:14], "little") != 13
    ):
        raise ValueError(
            "Expected a complete 4 MB ESP32-C6 flash with bootloader at zero"
        )


def backup(tool, port, mac, folder):
    if tool.__version__ != "5.1.0":
        raise ValueError("Use esptool 5.1.0")
    expected = mac.lower().replace(":", "").replace("-", "")
    if not re.fullmatch("[0-9a-f]{12}", expected) or expected in ("0" * 12, "f" * 12):
        raise ValueError("Check the full Wi-Fi MAC locally, not the node name")
    if not re.fullmatch(r"COM[1-9][0-9]*|/dev/[a-zA-Z0-9_.-]+", port):
        raise ValueError("Specify the local USB serial port")
    folder.mkdir(mode=0o700, exist_ok=False)
    with tool.detect_chip(port=port) as rom:
        if rom.CHIP_NAME != "ESP32-C6" or rom.secure_download_mode:
            raise ValueError("Wrong chip or restricted download mode")
        info = rom.get_security_info()
        if (
            info["chip_id"] != 13
            or info["parsed_flags"]["SECURE_BOOT_EN"]
            or info["flash_crypt_cnt"] != 0
        ):
            raise ValueError(
                "Unsupported chip or flash protection. Leave protection intact"
            )
        if bytes(rom.read_mac()).hex() != expected:
            raise ValueError("Different board. Stop and identify the correct USB port")
        chip = tool.run_stub(rom)
        tool.attach_flash(chip)
        if tool.detect_flash_size(chip) != "4MB":
            raise ValueError("Unexpected flash capacity")
        print("Reading twice. Do not disconnect until finished.")
        image = tool.read_flash(chip, 0, SIZE)
        check_image(image)
        if image != tool.read_flash(chip, 0, SIZE):
            raise ValueError("Flash reads differ")
        checksum = hashlib.sha256(image).hexdigest()
        path = folder / "original-4MB.bin"
        with path.open("xb") as file:
            file.write(image)
        if path.read_bytes() != image:
            raise ValueError("File verification failed")
        with (folder / "SHA256SUMS").open("x", encoding="ascii") as file:
            file.write(checksum + "  " + path.name + "\n")
        tool.reset_chip(chip)
    print("Two matching reads. Private raw backup only. Restore has NOT been tested.")
    print("SHA256", checksum)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument(
        "--mac", required=True, help="Full base Wi-Fi MAC, from the device or router"
    )
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="New private directory, outside Git and cloud sync",
    )
    args = parser.parse_args()
    import esptool

    backup(esptool, args.port, args.mac, args.out)
