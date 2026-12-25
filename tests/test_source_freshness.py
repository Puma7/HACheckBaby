"""HA input contracts, including events that never arrive."""

from types import SimpleNamespace
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import async_fire_mqtt_message
from pytest_homeassistant_custom_component.typing import MqttMockHAClient

from custom_components.checkbaby.const import (
    CONF_BREATH_RATE_ENTITY, CONF_CRY_ENTITY, CONF_DISTANCE_ENTITY, CONF_ENGINE_ID, CONF_FRIGATE_CAMERA, CONF_HEART_RATE_ENTITY,
    CONF_LEVEL_ENTITY, CONF_MOTION_ENTITY,
    CONF_PERSON_IS_CAREGIVER, CONF_PRESENCE_ENTITY, CONF_VITAL_HEARTBEAT_ENTITY, CONF_VITAL_STATUS_ENTITY,
)
from custom_components.checkbaby.types import AlertKind, AlertLevel, ChildState

from .conftest import CAMERA, advance, make_entry, setup, turn_on
from .test_monitoring import BASE, Pushes, _engine_frame, _radar_reports, _sound, _start


@pytest.mark.parametrize("final", ["periodic", "no_motion"])
async def test_stalled_counter_is_not_a_measurement(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes, final: str
) -> None:
    entry = make_entry(place={
        CONF_VITAL_STATUS_ENTITY: "sensor.status", CONF_VITAL_HEARTBEAT_ENTITY: "sensor.frame",
        CONF_HEART_RATE_ENTITY: "sensor.heart",
    })
    hass.states.async_set("sensor.status", "periodic")
    hass.states.async_set("sensor.frame", "1")
    hass.states.async_set("sensor.heart", "115")
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    await turn_on(hass, entry, "breathing_alert")
    await advance(hass, freezer, 2)
    co = entry.runtime_data.coordinator
    assert co.data.breathing
    hass.states.async_set("sensor.status", final)
    await advance(hass, freezer, 2)
    assert co.data.breathing  # Split delivery must not rewrite frame 1.
    await _radar_reports(hass, freezer, "sensor.frame", "2", 28, audio=False)
    assert co.data.breathing is None and co.heart_rate is None
    assert "vital_sensor" in co.data.problems
    assert AlertKind.NO_BREATHING not in co.monitor.alerts.active
    hass.states.async_set("sensor.status", "periodic")
    hass.states.async_set("sensor.frame", "3")
    await advance(hass, freezer, 2)
    assert co.data.breathing
    hass.states.async_set("sensor.frame", "unavailable")
    await advance(hass, freezer, 2)
    assert co.data.breathing is None


@pytest.mark.parametrize(("bed","radar"), [("on","bed_empty"), ("off","periodic"), ("unavailable","periodic")])
async def test_disagreeing_occupancy_excludes_vitals(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes, bed: str, radar: str
) -> None:
    entry = make_entry(place={
        CONF_VITAL_STATUS_ENTITY: "sensor.status", CONF_PRESENCE_ENTITY: "binary_sensor.bed",
        CONF_HEART_RATE_ENTITY: "sensor.heart",
    })
    hass.states.async_set("sensor.heart", "120")
    hass.states.async_set("sensor.status", radar)
    hass.states.async_set("binary_sensor.bed", bed)
    await setup(hass, entry)
    co = entry.runtime_data.coordinator
    await advance(hass, freezer, 2)
    assert co.data.breathing is None and co.heart_rate is None and co.data.in_bed is None
    assert "radar_disagreement" not in co.data.problems
    assert co.data.state is ChildState.UNKNOWN and not co.monitor.watchdog.ready(co._now())
    await advance(hass, freezer, 4)
    assert "radar_disagreement" in co.data.problems and co.data.state is ChildState.UNKNOWN
    hass.states.async_set("sensor.status", "periodic")
    hass.states.async_set("binary_sensor.bed", "on")
    await advance(hass, freezer, 2)
    assert co.data.breathing and "radar_disagreement" not in co.data.problems


async def test_reoccupancy_cannot_reuse_a_positive_raw_rate(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={
        CONF_PRESENCE_ENTITY: "binary_sensor.bed", CONF_BREATH_RATE_ENTITY: "sensor.rate",
        CONF_HEART_RATE_ENTITY: "sensor.pulse",
    })
    hass.states.async_set("binary_sensor.bed", "on")
    hass.states.async_set("sensor.rate", "40")
    hass.states.async_set("sensor.pulse", "115")
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    await turn_on(hass, entry, "breathing_alert")
    co = entry.runtime_data.coordinator
    await advance(hass, freezer, 2)
    assert co.data.breathing and co.heart_rate == 115
    hass.states.async_set("binary_sensor.bed", "off")
    await advance(hass, freezer, 6)
    assert co.data.in_bed is False
    hass.states.async_set("binary_sensor.bed", "on")
    await advance(hass, freezer, 2)
    assert co.data.in_bed and co.data.breathing is None and co.heart_rate is None
    await _radar_reports(hass, freezer, "sensor.rate", "0", 24, audio=False)
    assert AlertKind.NO_BREATHING not in co.monitor.alerts.active

    hass.states.async_set("sensor.rate", "40")
    await advance(hass, freezer, 6)
    assert co.data.breathing
    await _radar_reports(hass, freezer, "sensor.rate", "0", 24, audio=False)
    assert AlertKind.NO_BREATHING in co.monitor.alerts.active
    # A positive reading while empty cannot close the unanswered incident on return.
    hass.states.async_set("binary_sensor.bed", "off")
    await advance(hass, freezer, 2)
    hass.states.async_set("sensor.rate", "40")
    await advance(hass, freezer, 2)
    hass.states.async_set("binary_sensor.bed", "on")
    await advance(hass, freezer, 2)
    assert co.data.breathing is None and AlertKind.NO_BREATHING in co.monitor.alerts.active
    hass.states.async_set("sensor.rate", "40", force_update=True)
    await advance(hass, freezer, 2)
    assert co.data.breathing and AlertKind.NO_BREATHING not in co.monitor.alerts.active


@pytest.mark.parametrize("counter", [True, False])
async def test_new_occupancy_requires_current_status_and_independent_rates(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes, counter: bool
) -> None:
    place = {
        CONF_PRESENCE_ENTITY: "binary_sensor.bed", CONF_VITAL_STATUS_ENTITY: "sensor.status",
        CONF_HEART_RATE_ENTITY: "sensor.pulse", CONF_BREATH_RATE_ENTITY: "sensor.rate",
    }
    if counter:
        place[CONF_VITAL_HEARTBEAT_ENTITY] = "sensor.frame"
    entry = make_entry(place=place)
    hass.states.async_set("binary_sensor.bed", "on")
    hass.states.async_set("sensor.status", "periodic")
    hass.states.async_set("sensor.frame", "1")
    hass.states.async_set("sensor.rate", "40")
    hass.states.async_set("sensor.pulse", "115")
    await setup(hass, entry)
    co = entry.runtime_data.coordinator
    await advance(hass, freezer, 2)
    assert co.data.breathing and co.heart_rate == 115
    hass.states.async_set("binary_sensor.bed", "off")
    await advance(hass, freezer, 2)
    hass.states.async_set("binary_sensor.bed", "on")
    hass.states.async_set("sensor.frame", "1", force_update=True)
    await advance(hass, freezer, 2)
    assert co.data.breathing is None and co.heart_rate is None
    if counter:
        # A missing counter cannot assign a fresh poll time to cached status.
        hass.states.async_set("binary_sensor.bed", "off")
        hass.states.async_set("sensor.frame", "unavailable")
        await advance(hass, freezer, 2)
        hass.states.async_set("binary_sensor.bed", "on")
        await advance(hass, freezer, 2)
        assert co.data.breathing is None and co.heart_rate is None
        hass.states.async_set("sensor.frame", "2")
    else:
        hass.states.async_set("sensor.status", "periodic", force_update=True)
    await advance(hass, freezer, 2)
    assert co.data.breathing and co.data.breathing_rate is None and co.heart_rate is None
    hass.states.async_set("sensor.rate", "40", force_update=True)
    hass.states.async_set("sensor.pulse", "115", force_update=True)
    await advance(hass, freezer, 4)
    assert co.data.breathing_rate == 40 and co.heart_rate == 115


@pytest.mark.parametrize("counter", [True, False])
async def test_radar_only_reoccupancy_needs_new_independent_rates(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes, counter: bool
) -> None:
    place = {
        CONF_VITAL_STATUS_ENTITY: "sensor.status", CONF_BREATH_RATE_ENTITY: "sensor.rate",
        CONF_HEART_RATE_ENTITY: "sensor.pulse",
    }
    if counter:
        place[CONF_VITAL_HEARTBEAT_ENTITY] = "sensor.frame"
    entry = make_entry(place=place)
    hass.states.async_set("sensor.status", "periodic")
    hass.states.async_set("sensor.frame", "1")
    hass.states.async_set("sensor.rate", "40")
    hass.states.async_set("sensor.pulse", "115")
    await setup(hass, entry)
    co = entry.runtime_data.coordinator
    await advance(hass, freezer, 2)
    assert co.data.breathing_rate == 40 and co.heart_rate == 115
    for frame, status in enumerate(("bed_empty", "unusable", "periodic"), start=2):
        hass.states.async_set("sensor.status", status)
        hass.states.async_set("sensor.frame", str(frame))
        await advance(hass, freezer, 2)
    assert co.data.breathing and co.data.breathing_rate is None and co.heart_rate is None
    hass.states.async_set("sensor.rate", "40", force_update=True)
    await advance(hass, freezer, 2)
    assert co.data.breathing_rate == 40 and co.heart_rate is None
    hass.states.async_set("sensor.pulse", "115", force_update=True)
    await advance(hass, freezer, 2)
    hass.states.async_set("sensor.frame", "5")
    hass.states.async_set("sensor.status", "periodic", force_update=True)
    await advance(hass, freezer, 2)
    assert co.data.breathing_rate == 40 and co.heart_rate == 115


@pytest.mark.parametrize("enabled", [True, False])
async def test_raw_low_requires_opt_in_and_confirmed_presence(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes, enabled: bool
) -> None:
    entry = make_entry(place={CONF_VITAL_STATUS_ENTITY: "sensor.status", CONF_PRESENCE_ENTITY: "binary_sensor.bed"})
    hass.states.async_set("sensor.status", "periodic")
    hass.states.async_set("binary_sensor.bed", "on")
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    if enabled:
        await turn_on(hass, entry, "radar_low_rate")
    await advance(hass, freezer, 2)
    await _radar_reports(hass, freezer, "sensor.status", "raw_low", 24, audio=False)
    co = entry.runtime_data.coordinator
    assert (AlertKind.NO_BREATHING in co.monitor.alerts.active) == enabled
    hass.states.async_set("binary_sensor.bed", "off")
    await advance(hass, freezer, 2)
    assert co.data.breathing is None


async def test_delayed_video_frame_cannot_resolve_an_incident_on_reoccupancy(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={CONF_ENGINE_ID: "crib", CONF_PRESENCE_ENTITY: "binary_sensor.bed"})
    hass.states.async_set("binary_sensor.bed", "on")
    await setup(hass, entry)
    co = entry.runtime_data.coordinator
    await turn_on(hass, entry, "monitoring")
    await turn_on(hass, entry, "breathing_alert")
    live = "checkbaby/engine/crib/"
    async_fire_mqtt_message(hass, live + "availability", "online")
    async_fire_mqtt_message(hass, live + "state", _engine_frame("periodic", 36))
    await advance(hass, freezer, 2)
    assert co.data.breathing and co.monitor.watchdog.ready(co._now())
    co.monitor.alerts.raise_alert(AlertKind.NO_BREATHING, AlertLevel.CRITICAL, {"sources": ["video"]}, co._now())
    hass.states.async_set("binary_sensor.bed", "off")
    await advance(hass, freezer, 2)
    assert co.data.breathing is None
    old = _engine_frame("periodic", 36)
    await advance(hass, freezer, 2)
    hass.states.async_set("binary_sensor.bed", "on")
    await advance(hass, freezer, 2)
    assert co.data.breathing is None and not co.monitor.watchdog.ready(co._now())
    async_fire_mqtt_message(hass, live + "state", old)
    await advance(hass, freezer, 2)
    assert co.data.breathing is None and AlertKind.NO_BREATHING in co.monitor.alerts.active
    assert not co.monitor.watchdog.ready(co._now())
    async_fire_mqtt_message(hass, live + "state", _engine_frame("periodic", 36))
    await advance(hass, freezer, 2)
    assert co.data.breathing and AlertKind.NO_BREATHING not in co.monitor.alerts.active
    assert co.monitor.watchdog.ready(co._now())


async def test_a_picture_older_than_the_last_unusable_message_counts(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory
) -> None:
    """Without a picture the engine tells the time of the message, which is ahead of the camera's."""
    entry = make_entry(place={CONF_ENGINE_ID: "crib"})
    await setup(hass, entry)
    co = entry.runtime_data.coordinator
    live = "checkbaby/engine/crib/"
    async_fire_mqtt_message(hass, live + "availability", "online")
    picture = _engine_frame("periodic", 36)
    await advance(hass, freezer, 2)
    async_fire_mqtt_message(hass, live + "state", _engine_frame("unusable"))
    await advance(hass, freezer, 2)
    assert co.data.breathing is None
    async_fire_mqtt_message(hass, live + "state", picture)
    await advance(hass, freezer, 2)
    assert co.data.breathing

    # A picture that was already judged still counts once only.
    async_fire_mqtt_message(hass, live + "state", _engine_frame("unusable"))
    await advance(hass, freezer, 2)
    async_fire_mqtt_message(hass, live + "state", picture)
    await advance(hass, freezer, 2)
    assert co.data.breathing is None


@pytest.mark.parametrize("arrival", ["old", "old_then_quiet", "current"])
async def test_video_frames_received_before_the_first_occupancy_poll(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes, arrival: str
) -> None:
    entry = make_entry(place={CONF_ENGINE_ID: "crib", CONF_PRESENCE_ENTITY: "binary_sensor.bed"})
    hass.states.async_set("binary_sensor.bed", "off")
    await setup(hass, entry)
    co = entry.runtime_data.coordinator
    live = "checkbaby/engine/crib/"
    async_fire_mqtt_message(hass, live + "availability", "online")
    old = _engine_frame("periodic", 36)
    await advance(hass, freezer, 2)
    with patch.object(co, "async_refresh_now"):
        hass.states.async_set("binary_sensor.bed", "on")
        frame = _engine_frame("periodic", 36) if arrival == "current" else old
        async_fire_mqtt_message(hass, live + "state", frame)
        await advance(hass, freezer, 2)
        if arrival == "old_then_quiet":
            async_fire_mqtt_message(hass, live + "state", _engine_frame("no_motion"))
            await advance(hass, freezer, 2)
    co.async_refresh_now()
    if arrival == "current":
        assert co.data.breathing and co.data.breathing_rate == 36
    elif arrival == "old_then_quiet":
        assert co.data.breathing is False
        assert co.monitor.signals.vitals["video"].last_breathing is None
    else:
        assert co.data.breathing is None
        assert not co.monitor.watchdog.ready(co._now())


@pytest.mark.parametrize("old_motion", [True, False])
async def test_pre_poll_motion_only_vetoes_silence_for_the_current_occupancy(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes, old_motion: bool
) -> None:
    entry = make_entry(place={CONF_ENGINE_ID: "crib", CONF_PRESENCE_ENTITY: "binary_sensor.bed"})
    hass.states.async_set("binary_sensor.bed", "off")
    await setup(hass, entry)
    co = entry.runtime_data.coordinator
    live = "checkbaby/engine/crib/"
    async_fire_mqtt_message(hass, live + "availability", "online")
    motion = _engine_frame("gross_motion")
    await advance(hass, freezer, 2)
    with patch.object(co, "async_refresh_now"):
        hass.states.async_set("binary_sensor.bed", "on")
        async_fire_mqtt_message(hass, live + "state", motion if old_motion else _engine_frame("gross_motion"))
        await advance(hass, freezer, 2)
        async_fire_mqtt_message(hass, live + "state", _engine_frame("periodic", 36))
        await advance(hass, freezer, 2)
    co.async_refresh_now()
    assert co.data.breathing
    async_fire_mqtt_message(hass, live + "state", _engine_frame("no_motion"))
    await advance(hass, freezer, 2)
    signals = co.monitor.signals
    assert (signals.last_gross is None) == old_motion
    assert signals.vitals["video"].quiet_for(co._now(), signals.last_gross) == (2 if old_motion else None)


async def test_distance_debounce_does_not_transfer_an_empty_bed_frame(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={CONF_ENGINE_ID: "crib", CONF_DISTANCE_ENTITY: "sensor.distance"})
    hass.states.async_set("sensor.distance", "0")
    await setup(hass, entry)
    co = entry.runtime_data.coordinator
    live = "checkbaby/engine/crib/"
    async_fire_mqtt_message(hass, live + "availability", "online")
    await advance(hass, freezer, 62)
    hass.states.async_set("sensor.distance", "70")
    async_fire_mqtt_message(hass, live + "state", _engine_frame("periodic", 36))
    await advance(hass, freezer, 2)
    assert co.data.in_bed is False and co.data.state is ChildState.EMPTY and co.data.breathing is None
    await advance(hass, freezer, 10)
    assert co.data.in_bed and co.data.breathing is None and not co.monitor.watchdog.ready(co._now())
    async_fire_mqtt_message(hass, live + "state", _engine_frame("periodic", 36))
    await advance(hass, freezer, 2)
    assert co.data.breathing and co.monitor.watchdog.ready(co._now())


async def test_retained_and_synthetic_frames_never_arm_the_engine(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={CONF_ENGINE_ID: "crib"})
    await setup(hass, entry)
    co = entry.runtime_data.coordinator
    assert co.data.state is ChildState.UNKNOWN
    lab = "checkbaby/lab/engine/crib/availability"
    live = "checkbaby/engine/crib/"
    async_fire_mqtt_message(hass, lab, "online")
    await advance(hass, freezer, 2)
    assert "engine_simulated" in co.data.problems and co.data.breathing is None
    async_fire_mqtt_message(hass, lab, "offline")
    async_fire_mqtt_message(hass, live + "availability", "online")
    async_fire_mqtt_message(hass, live + "state", _engine_frame("periodic", 36), retain=True)
    await advance(hass, freezer, 2)
    assert "engine" in co.data.problems and co.data.breathing is None
    frame = _engine_frame("periodic", 36)
    async_fire_mqtt_message(hass, live + "state", frame)
    await advance(hass, freezer, 2)
    assert co.data.breathing
    async_fire_mqtt_message(hass, live + "state", frame)
    await advance(hass, freezer, 2)
    assert co.data.breathing is None
    async_fire_mqtt_message(hass, live + "state", _engine_frame("periodic", 36))
    await advance(hass, freezer, 16)
    assert "engine" in co.data.problems and co.data.state is ChildState.UNKNOWN
    async_fire_mqtt_message(hass, live + "state", _engine_frame("periodic", 36))
    await advance(hass, freezer, 2)
    assert co.data.breathing
    with patch.object(co, "_mqtt_connected", return_value=False):
        await advance(hass, freezer, 2)
    await advance(hass, freezer, 2)
    assert co.data.breathing is None and co.data.state is ChildState.UNKNOWN


async def test_lost_frigate_resets_do_not_pause_crying(
    hass: HomeAssistant, mqtt_mock: MqttMockHAClient, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={CONF_FRIGATE_CAMERA: CAMERA, CONF_PERSON_IS_CAREGIVER: True})
    await _start(hass, entry, freezer)
    co = entry.runtime_data.coordinator
    async_fire_mqtt_message(hass, f"{BASE}/person", "1")
    async_fire_mqtt_message(hass, f"{BASE}/motion", "ON")
    async_fire_mqtt_message(hass, f"{BASE}/audio/dBFS", "NaN")
    async_fire_mqtt_message(hass, f"{BASE}/person", "inf")
    await advance(hass, freezer, 2)
    assert co.data.attended
    async_fire_mqtt_message(hass, "frigate/available", "offline")
    async_fire_mqtt_message(hass, "frigate/available", "online")
    async_fire_mqtt_message(hass, f"{BASE}/person", "1", retain=True)
    async_fire_mqtt_message(hass, f"{BASE}/audio/crying", "ON")
    await _sound(hass, freezer, 20)
    assert not co.data.attended and not co.data.motion
    assert AlertKind.CRYING in co.monitor.alerts.active
    late = co._mqtt_callback(lambda *_: pytest.fail("late handler ran"))
    co._subscribe_generation += 1
    late(SimpleNamespace())


async def test_level_entity_must_still_report(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={CONF_CRY_ENTITY: "binary_sensor.cry", CONF_LEVEL_ENTITY: "sensor.level"})
    hass.states.async_set("binary_sensor.cry", "off")
    hass.states.async_set("sensor.level", "-50")
    await setup(hass, entry)
    await advance(hass, freezer, 62)
    co = entry.runtime_data.coordinator
    assert "audio_level" in co.data.problems
    co._sample_times.clear()
    assert co._sample_time("sensor.level", co._now(), 60.0) is None
    hass.states.async_set("sensor.level", "-50", force_update=True)
    await advance(hass, freezer, 2)
    assert "audio_level" not in co.data.problems


async def test_initial_raw_dip_and_unchanged_motion_are_not_new_evidence(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    entry = make_entry(place={CONF_MOTION_ENTITY: "binary_sensor.motion", CONF_BREATH_RATE_ENTITY: "sensor.rate"})
    hass.states.async_set("binary_sensor.motion", "on")
    hass.states.async_set("sensor.rate", "1")
    await setup(hass, entry)
    co = entry.runtime_data.coordinator
    movement_at = co.monitor.signals.last_gross
    await advance(hass, freezer, 4)
    assert co.data.state is ChildState.UNKNOWN and not co.monitor.watchdog.ready(co._now())
    assert "vital_sensor" not in co.data.problems
    await advance(hass, freezer, 1800, step=1800)
    hass.states.async_set("sensor.rate", "36")
    await advance(hass, freezer, 2)
    assert "motion_stale" in co.data.problems and co.monitor.signals.last_gross == movement_at
    hass.states.async_set("binary_sensor.motion", "off")
    await advance(hass, freezer, 2)
    assert "motion_stale" not in co.data.problems and co.data.breathing


async def test_lifting_the_child_out_is_no_radar_fault(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Pushes
) -> None:
    """The bed counts as empty only after a minute; until then the radar waits, it is not broken (#188)."""
    entry = make_entry(place={CONF_BREATH_RATE_ENTITY: "sensor.rate", CONF_DISTANCE_ENTITY: "sensor.distance"})
    await setup(hass, entry)
    await turn_on(hass, entry, "monitoring")
    await turn_on(hass, entry, "breathing_alert")
    monitor = entry.runtime_data.coordinator.monitor

    async def radar(rate: str, distance: str, seconds: int) -> None:
        for _ in range(seconds // 2):
            hass.states.async_set("sensor.rate", rate, force_update=True)
            hass.states.async_set("sensor.distance", distance, {"unit_of_measurement": "cm"}, force_update=True)
            await advance(hass, freezer, 2)
            assert AlertKind.MONITORING_FAILURE not in monitor.alerts.active

    await radar("40", "60", 30)
    assert monitor.signals.presence is True
    await radar("0", "0", 90)
    assert monitor.signals.presence is False
    # A radar that is really gone is still told.
    hass.states.async_set("sensor.rate", "unavailable")
    hass.states.async_set("sensor.distance", "unavailable")
    await advance(hass, freezer, 4)
    assert AlertKind.MONITORING_FAILURE in monitor.alerts.active
