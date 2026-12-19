"""Reproducible, source-only USB kit for the Home Assistant Device Builder."""

import json
import re
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import bench

HERE = Path(__file__).resolve().parent
MODES = ("encrypted", "password")
COMPONENT = "cb6_components"
OUTPUT = "checkbaby-c6-alpha6.yaml"
NODE = "__HOSTNAME__"
TEMPLATE = HERE / "ha"


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Unexpected template at {old}")
    return text.replace(old, new)


def configuration(mode, name=NODE):
    """Same templates for CI and the browser. No user secrets are read."""
    if mode not in MODES:
        raise ValueError("Choose the OTA mode explicitly")
    if name != NODE and (
        not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,29}[a-z0-9]", name) or name.isdigit()
    ):
        raise ValueError("Invalid host")
    text = bench.sources()[bench.CONFIG].decode()
    text = replace_once(text, "  name: checkbaby-radar-crib", f'  name: "{name}"')
    text = replace_once(
        text,
        "  friendly_name: CheckBaby Radar Crib",
        "  friendly_name: CheckBaby C6 Lab",
    )
    text = replace_once(text, "      path: components", "      path: " + COMPONENT)
    text = (
        text[: text.index("# Local component")]
        + text[text.index("external_components:") :]
    )
    text = text[: text.index("  # Alternative:")] + text[text.index("\nuart:") :]
    if mode == "encrypted":
        text = replace_once(
            text, "    password: !secret ota_password", "    encryption:"
        )
    text = re.sub(r"^    # Migrate in two stages.*\n", "", text, flags=re.MULTILINE)
    for key in bench.KEYS:
        if mode == "encrypted" and key == "ota_password":
            continue
        text = replace_once(text, "!secret " + key, "!secret cb6_" + key)
    return text


def component_files():
    sources = bench.sources()
    return {
        COMPONENT + "/" + key.removeprefix("components/"): sources[key]
        for key in bench.FILES
        if key.startswith(bench.COMPONENT)
    }


def page(language, revision):
    data = json.dumps({mode: configuration(mode) for mode in MODES}, ensure_ascii=True)
    layout = (TEMPLATE / "page.html").read_text(encoding="utf-8")
    content = (TEMPLATE / (language + ".html")).read_text(encoding="utf-8")
    layout = replace_once(layout, "@CONTENT@", content)
    for marker, value in (
        ("@LANG@", language),
        ("@VERSION@", bench.RELEASE),
        ("@REVISION@", revision),
        ("@FILENAME@", OUTPUT),
        ("@SOURCES@", data.replace("</", r"<\/")),
    ):
        layout = replace_once(layout, marker, value)
    return layout.encode()


def package():
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=HERE, text=True
    ).strip()
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Missing source revision")
    protocol = ["first-run.md", "first-run.de.md", "first-run.csv"]
    inputs = [
        *(
            HERE / name
            for name in (*bench.FILES, "bench.py", "ha_package.py", "backup_c6.py")
        ),
        *(TEMPLATE / name for name in ("de.html", "en.html", "page.html")),
        *(HERE.parent / "hardware" / name for name in protocol),
        HERE.parent / "LICENSE",
    ]
    for path in inputs:
        key = path.relative_to(HERE.parent).as_posix()
        tracked = subprocess.check_output(["git", "show", f"HEAD:{key}"], cwd=HERE)
        if path.read_bytes().replace(b"\r\n", b"\n") != tracked.replace(b"\r\n", b"\n"):
            raise ValueError(f"Refusing uncommitted input {key}")
    files = component_files()
    files["backup_c6.py"] = (HERE / "backup_c6.py").read_text(encoding="utf-8").encode()
    for path in inputs[-4:]:
        data = path.read_bytes().replace(b"\r\n", b"\n")
        if path.suffix == ".md":
            # Make repository links work after extracting the archive.
            def link(match):
                from posixpath import normpath

                target = normpath("hardware/" + match.group(1))
                if target.startswith("hardware/first-run"):
                    return match.group(0)
                return (
                    "](https://github.com/Puma7/HACheckBaby/blob/"
                    + revision
                    + "/"
                    + target
                    + ")"
                )

            data = re.sub(
                r"\]\(((?!https?://|#)[^()\s]+)\)", link, data.decode()
            ).encode()
        files[path.name] = data
    files["Start.html"] = page("de", revision)
    files["Start.en.html"] = page("en", revision)
    files["REVISION.txt"] = (revision + "\n").encode()
    files["SHA256SUMS"] = bench.manifest(files)
    out = HERE / "dist" / "CheckBaby-ESPHome-HA-Alpha6.zip"
    out.parent.mkdir(exist_ok=True)
    with ZipFile(out, "w") as archive:
        for name, data in sorted(files.items()):
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    with ZipFile(out) as archive:
        if set(archive.namelist()) != set(files) or any(
            archive.read(k) != v for k, v in files.items()
        ):
            raise ValueError("Archive verification failed")
    print(out, bench.checksum(out.read_bytes()))


if __name__ == "__main__":
    package()
