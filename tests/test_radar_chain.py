"""Replay the production C++ UART/DSP output through a radar-only HA entry.

The bridge simulates a reliable two-second publisher. It cannot verify
real radio measurements, network behaviour or physical alarm delivery.
"""

from __future__ import annotations

import csv
import io
import math
import os
from pathlib import Path
import shutil
import subprocess

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall
import pytest

from custom_components.checkbaby.const import (
    CONF_BREATH_RATE_ENTITY,
    CONF_HEART_RATE_ENTITY,
    CONF_VITAL_HEARTBEAT_ENTITY,
    CONF_VITAL_STATUS_ENTITY,
    SOURCE_VITAL_SENSOR,
)
from custom_components.checkbaby.types import AlertKind, AlertLevel, ChildState

from .conftest import advance, make_entry, setup, turn_on


@pytest.fixture(scope="module")
def traces(tmp_path_factory: pytest.TempPathFactory) -> dict[str, list[dict[str, str]]]:
    """Build once with the checked-out DSP and parse fresh observations."""
    compiler = os.getenv("CXX") or shutil.which("g++") or shutil.which("clang++")
    if not compiler:
        if os.getenv("GITHUB_ACTIONS"):
            pytest.fail("The radar chain CI test requires a C++17 compiler")
        pytest.skip("Install g++ or clang++ to run the radar chain test")
    esp = Path(__file__).resolve().parents[1] / "esphome"
    exe = tmp_path_factory.mktemp("radar") / ("chain.exe" if os.name == "nt" else "chain")
    subprocess.run(
        [
            compiler, "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
            "-I", str(esp / "components/checkbaby_mr60bha2"),
            str(esp / "tests/chain.cpp"), "-o", str(exe),
        ],
        check=True, timeout=60,
    )
    output = subprocess.run([str(exe)], check=True, timeout=15, stdout=subprocess.PIPE, text=True)
    samples: dict[str, list[dict[str, str]]] = {}
    for row in csv.DictReader(io.StringIO(output.stdout)):
        samples.setdefault(row["case"], []).append(row)
    return samples


@pytest.mark.parametrize("scenario", ["flat", "heart92", "breath42", "masked42"])
async def test_radar_to_alert(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    pushes: dict[str, list[ServiceCall]],
    local_alarm: dict[str, list[ServiceCall]],
    traces: dict[str, list[dict[str, str]]],
    scenario: str,
) -> None:
    """Qualify clean periodic movement, then change the synthetic signal at 14 s."""
    entry = make_entry(place={
        CONF_VITAL_STATUS_ENTITY: "sensor.radar_status",
        CONF_VITAL_HEARTBEAT_ENTITY: "sensor.radar_frame",
        CONF_BREATH_RATE_ENTITY: "sensor.radar_rate",
        CONF_HEART_RATE_ENTITY: "sensor.radar_pulse",
    })
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    await turn_on(hass, entry, "breathing_alert")
    co = entry.runtime_data.coordinator
    samples = traces[scenario]
    assert [int(row["t"]) for row in samples] == list(range(2, 121, 2))
    for row in samples:
        t = int(row["t"])
        for field in ("rate", "pulse"):
            value = row[field] if math.isfinite(float(row[field])) else "unknown"
            hass.states.async_set(f"sensor.radar_{field}", value, force_update=True)
        hass.states.async_set("sensor.radar_status", row["status"])
        hass.states.async_set("sensor.radar_frame", row["counter"])
        await advance(hass, freezer, 2)

        incident = co.monitor.alerts.active.get(AlertKind.NO_BREATHING)
        if t == 12:
            assert co.data.breathing is True
            assert co.data.breathing_rate == pytest.approx(42, abs=1)
            assert co.heart_rate == pytest.approx(92, abs=2)
        if scenario != "flat" or t < 30:
            assert incident is None, (scenario, t)
        # Allow the old samples to leave the spectral window before requiring
        # the settled result. Check every later publication for reversals.
        if t < 30:
            continue
        assert co.heart_rate is None, (scenario, t)
        if scenario == "breath42":
            assert row["status"] == "periodic" and co.data.breathing is True
            assert co.data.breathing_rate == pytest.approx(42, abs=1)
            assert SOURCE_VITAL_SENSOR not in co.data.problems
        elif scenario == "flat":
            assert row["status"] == "no_motion" and co.data.breathing is False
            if t >= 50:
                assert incident is not None and incident.level is AlertLevel.CRITICAL
                assert not incident.shadow
        else:
            assert row["status"] == "unusable" and co.data.breathing is None
            assert co.data.breathing_rate is None and co.data.state is ChildState.UNKNOWN
            assert SOURCE_VITAL_SENSOR in co.data.problems
            assert AlertKind.MONITORING_FAILURE in co.monitor.alerts.active
    if scenario == "flat":
        assert co.monitor.alerts.local_wanted()
