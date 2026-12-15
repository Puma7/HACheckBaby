"""Exercise the private build boundary without ESPHome, hardware or real secrets."""

import contextlib
import io
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import yaml


class BenchBuildTests(unittest.TestCase):
    def setUp(self):
        module = runpy.run_path(str(Path(__file__).parents[1] / "bench.py"))
        self.tool = module["build"].__globals__
        self.files = module["sources"]()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.tool["HERE"] = self.root
        self.tool["version"] = lambda _: self.tool["ESP"]
        self.output = io.StringIO()
        with (
            patch("builtins.input", return_value="simulation"),
            patch("getpass.getpass", return_value="simulation-only"),
            contextlib.redirect_stdout(self.output),
        ):
            module["init"]()
            with self.assertRaises(FileExistsError):
                module["init"]()
        self.assertNotIn("simulation", self.output.getvalue())

    def build(self, image=None, fail=False):
        calls = []

        def simulate(args, *, check, cwd):
            self.assertTrue(check)
            self.assertNotEqual(cwd, self.root)
            self.assertEqual(args[1:3], ["-m", "esphome"])
            calls.append(args[3])
            self.assertTrue((cwd / "secrets.yaml").is_file())
            if fail:
                raise subprocess.CalledProcessError(1, args)
            if args[3] == "compile" and image is not None:
                (cwd / "firmware.factory.bin").write_bytes(image)

        with (
            patch("sys.version_info", (3, 13)),
            patch("subprocess.run", side_effect=simulate),
            contextlib.redirect_stdout(self.output),
        ):
            self.tool["build"](self.files)
        self.assertEqual(calls, ["config", "compile"])

    def test_build_boundary(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.build(fail=True)
        for invalid in (None, b"wrong", bytes(70000)):
            with self.assertRaises(ValueError):
                self.build(invalid)
        self.assertFalse((self.root / "private-build").exists())
        fake = bytes([0xE9]) + bytes(70000)
        self.build(fake)
        folder = self.root / "private-build" / self.tool["checksum"](fake)
        self.assertEqual((folder / "firmware.factory.bin").read_bytes(), fake)
        self.assertIn(self.tool["checksum"](fake), (folder / "SHA256SUMS").read_text())

    def test_dummy_settings_rejected(self):
        path = self.root / "secrets.yaml"
        data = yaml.safe_load(path.read_text())
        data["wifi_ssid"] = "checkbaby-build-only"
        path.write_text(yaml.safe_dump(data))
        with self.assertRaisesRegex(ValueError, "build-only"):
            self.build()


if __name__ == "__main__":
    unittest.main()
