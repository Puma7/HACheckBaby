"""Started as root the engine reads its options, then becomes another user for good."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from checkbaby_engine import config as config_module
from checkbaby_engine.config import RUN_AS_UID, ConfigError, drop_root

ENGINE_DIR = Path(__file__).resolve().parent.parent
as_root = pytest.mark.skipif(os.geteuid() != 0, reason="only root can change to another user")


class FakeOs:
    """The identity of a process, without touching that of the tests."""

    def __init__(self, uid: int = 0, groups: tuple[int, ...] = (0, 4), broken: str = "") -> None:
        self.uid = self.gid = uid
        self.groups = list(groups)
        self.broken = broken
        self.calls: list[str] = []
        self.environ: dict[str, str] = {}

    def _call(self, name: str) -> bool:
        self.calls.append(name)
        if self.broken == name:
            raise PermissionError(name)
        return self.broken != f"{name} without effect"

    def setgroups(self, groups: list[int]) -> None:
        if self._call("setgroups"):
            self.groups = groups

    def setgid(self, gid: int) -> None:
        if self._call("setgid"):
            self.gid = gid

    def setuid(self, uid: int) -> None:
        if self._call("setuid"):
            self.uid = uid

    def getgroups(self) -> list[int]:
        return self.groups

    def getresuid(self) -> tuple[int, int, int]:
        return self.uid, self.uid, self.uid

    def getresgid(self) -> tuple[int, int, int]:
        return self.gid, self.gid, self.gid


def _install(monkeypatch: pytest.MonkeyPatch, fake: FakeOs) -> FakeOs:
    monkeypatch.setattr(config_module, "os", fake)
    return fake


def test_root_gives_up_groups_then_group_then_user(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _install(monkeypatch, FakeOs())
    drop_root({RUN_AS_UID: "10001"})
    assert fake.calls == ["setgroups", "setgid", "setuid"]
    assert (fake.uid, fake.gid, fake.groups) == (10001, 10001, [])


@pytest.mark.parametrize("uid", [1000, 10001])
def test_another_user_stays_as_it_is(monkeypatch: pytest.MonkeyPatch, uid: int) -> None:
    fake = _install(monkeypatch, FakeOs(uid))
    drop_root({RUN_AS_UID: "10001"})
    assert fake.calls == []


def test_outside_the_image_nothing_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _install(monkeypatch, FakeOs())
    drop_root({})
    assert fake.calls == []


@pytest.mark.parametrize(
    "broken", [f"{call}{how}" for call in ("setgroups", "setgid", "setuid") for how in ("", " without effect")]
)
def test_the_engine_refuses_to_go_on_as_root(monkeypatch: pytest.MonkeyPatch, broken: str) -> None:
    _install(monkeypatch, FakeOs(broken=broken))
    with pytest.raises(ConfigError, match="root"):
        drop_root({RUN_AS_UID: "10001"})


@pytest.mark.parametrize("value", ["0", "", "engine", "-1", "٣", "4294967295", "4294967296", "1" * 5000])
def test_the_user_must_be_a_number_other_than_root(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    fake = _install(monkeypatch, FakeOs())
    with pytest.raises(ConfigError, match=RUN_AS_UID):
        drop_root({RUN_AS_UID: value})
    assert fake.calls == []


PROBE = """
import os, sys
from pathlib import Path
from checkbaby_engine import __main__ as cli, config
config.ADDON_OPTIONS = Path(sys.argv[1])

def no_engine(settings):
    print(settings.mqtt.host, os.getresuid(), os.getresgid(), os.getgroups())
    for forbidden in (lambda: os.setuid(0), lambda: open(sys.argv[1])):
        try:
            forbidden()
        except PermissionError:
            print("denied")
    raise SystemExit(0)

cli.build_source = no_engine
sys.exit(cli.main([]))
"""


@as_root
@pytest.mark.parametrize("start_as", [0, 10001])
def test_options_readable_for_root_only(tmp_path: Path, start_as: int) -> None:
    """The Supervisor writes the add-on options as root with mode 0600."""
    options = tmp_path / "options.json"
    options.write_text(json.dumps({"rtsp_url": "rtsp://cam/sub", "mqtt_host": "core-mosquitto"}))
    options.chmod(0o600)
    run = subprocess.run(
        [sys.executable, "-c", PROBE, str(options)],
        cwd=ENGINE_DIR,
        env={"PATH": os.environ["PATH"], RUN_AS_UID: "10001"},
        capture_output=True,
        text=True,
        timeout=60,
        user=start_as,
        group=start_as,
        extra_groups=[],
    )
    if start_as == 0:
        same = "(10001, 10001, 10001)"
        assert run.stdout.splitlines() == [f"core-mosquitto {same} {same} []", "denied", "denied"], run.stderr
        assert run.returncode == 0
    else:
        # Nothing to give up, and nothing it may read: an error, not a start without options.
        assert run.returncode == 2 and run.stdout == ""


def test_the_image_starts_as_root_and_names_the_user() -> None:
    dockerfile = (ENGINE_DIR / "Dockerfile").read_text()
    assert f"\nENV {RUN_AS_UID}=10001\n" in dockerfile
    assert "\nUSER " not in dockerfile
