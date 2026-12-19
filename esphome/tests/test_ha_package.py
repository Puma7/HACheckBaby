"""Check both HA exports and simulate the read-only backup without serial access."""

import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import backup_c6
import ha_package as kit


class HomeAssistantKit(unittest.TestCase):
    def test_exports(self):
        for lang in ("de", "en"):
            page = kit.page(lang, "a" * 40).decode()
            options = json.loads(page.split("const sources = ")[1].split(";\n")[0])
            self.assertEqual(set(options), set(kit.MODES))
            for mode, template in options.items():
                name = "seeedstudio-mr60bha2-kit-abcdef"
                self.assertEqual(len(name), 31)
                final = kit.configuration(mode, name)
                self.assertEqual(template.replace(kit.NODE, name), final)
                data = yaml.load(final, Loader=yaml.BaseLoader)
                stock = yaml.load(
                    kit.bench.sources()[kit.bench.CONFIG], Loader=yaml.BaseLoader
                )
                for key in (
                    "esp32",
                    "uart",
                    "light",
                    "i2c",
                    "checkbaby_mr60bha2",
                    "select",
                    "sensor",
                    "text_sensor",
                    "switch",
                ):
                    self.assertEqual(data[key], stock[key])
                self.assertEqual(
                    data["substitutions"]["lab_version"], kit.bench.RELEASE
                )
                self.assertEqual(data["substitutions"]["name"], name)
                self.assertEqual(
                    data["external_components"][0]["source"],
                    dict(type="local", path=kit.COMPONENT),
                )
                self.assertEqual(
                    data["api"]["encryption"]["key"], "cb6_api_encryption_key"
                )
                self.assertEqual("encryption" in data["ota"][0], mode == "encrypted")
                self.assertEqual("password" in data["ota"][0], mode == "password")
                self.assertEqual(
                    final.count("!secret cb6_"), 4 if mode == "encrypted" else 5
                )
        self.assertEqual(len(kit.component_files()), 9)
        for name in ("bad.local", "1234", "ab\n", "bad injected", "a" * 32):
            with self.assertRaises(ValueError):
                kit.configuration("encrypted", name)
        with self.assertRaises(ValueError):
            kit.configuration("unknown")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name) / "private"
        self.mac = "000000123456"
        self.tool = t = MagicMock()
        t.__version__ = "5.1.0"
        self.rom = r = t.detect_chip.return_value.__enter__.return_value
        r.CHIP_NAME = "ESP32-C6"
        r.secure_download_mode = False
        r.get_security_info.return_value = dict(
            chip_id=13, parsed_flags={"SECURE_BOOT_EN": False}, flash_crypt_cnt=0
        )
        r.read_mac.return_value = tuple(bytes.fromhex(self.mac))
        t.detect_flash_size.return_value = "4MB"
        self.image = (
            bytes([0xE9]) + bytes(11) + bytes([13]) + bytes(backup_c6.SIZE - 13)
        )
        t.read_flash.return_value = self.image

    def run_backup(self, folder=None):
        with contextlib.redirect_stdout(io.StringIO()):
            backup_c6.backup(self.tool, "COM8", self.mac, folder or self.dest)
        self.tool.write_flash.assert_not_called()
        self.tool.erase_flash.assert_not_called()

    def test_read_twice(self):
        self.run_backup()
        self.assertEqual(self.tool.read_flash.call_count, 2)
        self.assertEqual((self.dest / "original-4MB.bin").read_bytes(), self.image)
        self.assertIn(
            kit.bench.checksum(self.image), (self.dest / "SHA256SUMS").read_text()
        )
        with self.assertRaises(FileExistsError):
            self.run_backup()
        self.tool.detect_chip.assert_called_once()

    def test_abort(self):
        self.tool.read_flash.side_effect = [self.image, bytes(backup_c6.SIZE)]
        with self.assertRaises(ValueError):
            self.run_backup()
        self.assertFalse(list(self.dest.iterdir()))
        self.tool.read_flash.reset_mock()
        self.tool.detect_flash_size.return_value = "8MB"
        with self.assertRaisesRegex(ValueError, "capacity"):
            self.run_backup(self.dest / "size")
        self.tool.detect_flash_size.return_value = "4MB"
        self.rom.read_mac.return_value = (1, 2, 3, 4, 5, 6)
        with self.assertRaisesRegex(ValueError, "Different board"):
            self.run_backup(self.dest / "wrong")
        self.rom.get_security_info.return_value["flash_crypt_cnt"] = 1
        with self.assertRaisesRegex(ValueError, "protection"):
            self.run_backup(self.dest / "protected")
        self.rom.secure_download_mode = True
        with self.assertRaisesRegex(ValueError, "restricted"):
            self.run_backup(self.dest / "restricted")
        self.tool.read_flash.assert_not_called()
        self.tool.write_flash.assert_not_called()
        self.tool.erase_flash.assert_not_called()


if __name__ == "__main__":
    unittest.main()
