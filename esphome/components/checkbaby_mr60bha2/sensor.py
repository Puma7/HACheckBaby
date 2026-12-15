"""Numeric sensors for CheckBaby MR60BHA2."""

import esphome.codegen as cg
from esphome.components import sensor
import esphome.config_validation as cv
from esphome.const import (
    CONF_DISTANCE,
    DEVICE_CLASS_DISTANCE,
    ENTITY_CATEGORY_DIAGNOSTIC,
    ICON_COUNTER,
    ICON_HEART_PULSE,
    ICON_PULSE,
    ICON_SIGNAL,
    STATE_CLASS_MEASUREMENT,
    UNIT_BEATS_PER_MINUTE,
    UNIT_CENTIMETER,
)

from . import CONF_CHECKBABY_MR60BHA2_ID, CheckBabyMR60BHA2Component

DEPENDENCIES = ["checkbaby_mr60bha2"]

CONF_BREATH_RATE = "breath_rate"
CONF_HEART_RATE = "heart_rate"
CONF_NUM_TARGETS = "num_targets"
CONF_PHASE_AMPLITUDE = "phase_amplitude"
CONF_PHASE_SNR = "phase_snr"
CONF_PHASE_RATE = "phase_rate"
CONF_CHECKSUM_ERRORS = "checksum_errors"
CONF_HEARTBEAT = "heartbeat"
DIAGNOSTICS = {
    "invalid_frames": None,
    "loop_stack_free": "B",
    "max_eval_us": "µs",
    "max_loop_gap_ms": "ms",
    "uart_discard_events": None,
    "research_a": "/min",
    "research_b": "/min",
    "research_c": "/min",
    "research_d": "/min",
    "research_e": "/min",
    "research_r2": "/min",
    "research_r4": "/min",
    "research_fit_c": None,
    "research_fit_d": None,
    "research_fit_e": None,
    "research_id": None,
    "research_samples": None,
    "research_span": "s",
    "research_max_slice_us": "µs",
    "research_cost_us": "µs",
    "research_drops": None,
}
PRECISION = {
    "research_a": 2,
    "research_b": 2,
    "research_c": 2,
    "research_d": 2,
    "research_e": 2,
    "research_r2": 2,
    "research_r4": 2,
    "research_fit_c": 3,
    "research_fit_d": 3,
    "research_fit_e": 3,
    "research_span": 3,
}

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(CONF_CHECKBABY_MR60BHA2_ID): cv.use_id(CheckBabyMR60BHA2Component),
        cv.Optional(CONF_BREATH_RATE): sensor.sensor_schema(
            unit_of_measurement="breaths/min",
            accuracy_decimals=1,
            state_class=STATE_CLASS_MEASUREMENT,
            icon=ICON_PULSE,
        ),
        cv.Optional(CONF_HEART_RATE): sensor.sensor_schema(
            unit_of_measurement=UNIT_BEATS_PER_MINUTE,
            accuracy_decimals=0,
            state_class=STATE_CLASS_MEASUREMENT,
            icon=ICON_HEART_PULSE,
        ),
        cv.Optional(CONF_DISTANCE): sensor.sensor_schema(
            device_class=DEVICE_CLASS_DISTANCE,
            unit_of_measurement=UNIT_CENTIMETER,
            accuracy_decimals=1,
            state_class=STATE_CLASS_MEASUREMENT,
            icon=ICON_SIGNAL,
        ),
        cv.Optional(CONF_NUM_TARGETS): sensor.sensor_schema(
            accuracy_decimals=0,
            icon=ICON_COUNTER,
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
        cv.Optional(CONF_PHASE_AMPLITUDE): sensor.sensor_schema(
            unit_of_measurement="rad",
            accuracy_decimals=3,
            state_class=STATE_CLASS_MEASUREMENT,
            icon="mdi:sine-wave",
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
        cv.Optional(CONF_PHASE_SNR): sensor.sensor_schema(
            accuracy_decimals=1,
            state_class=STATE_CLASS_MEASUREMENT,
            icon="mdi:signal-variant",
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
        cv.Optional(CONF_PHASE_RATE): sensor.sensor_schema(
            unit_of_measurement="Hz",
            accuracy_decimals=1,
            state_class=STATE_CLASS_MEASUREMENT,
            icon="mdi:waveform",
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
        cv.Optional(CONF_CHECKSUM_ERRORS): sensor.sensor_schema(
            accuracy_decimals=0,
            icon="mdi:alert-circle-outline",
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
        cv.Optional(CONF_HEARTBEAT): sensor.sensor_schema(
            accuracy_decimals=0,
            icon="mdi:heart-flash",
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
        **{
            cv.Optional(key): sensor.sensor_schema(
                accuracy_decimals=PRECISION.get(key, 0),
                entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
                **({"unit_of_measurement": unit} if unit else {}),
            )
            for key, unit in DIAGNOSTICS.items()
        },
    }
)


async def to_code(config):
    hub = await cg.get_variable(config[CONF_CHECKBABY_MR60BHA2_ID])
    for key, setter in (
        (CONF_BREATH_RATE, hub.set_breath_rate_sensor),
        (CONF_HEART_RATE, hub.set_heart_rate_sensor),
        (CONF_DISTANCE, hub.set_distance_sensor),
        (CONF_NUM_TARGETS, hub.set_num_targets_sensor),
        (CONF_PHASE_AMPLITUDE, hub.set_phase_amplitude_sensor),
        (CONF_PHASE_SNR, hub.set_phase_snr_sensor),
        (CONF_PHASE_RATE, hub.set_phase_rate_sensor),
        (CONF_CHECKSUM_ERRORS, hub.set_checksum_errors_sensor),
        (CONF_HEARTBEAT, hub.set_heartbeat_sensor),
        *((key, getattr(hub, f"set_{key}_sensor")) for key in DIAGNOSTICS),
    ):
        if sens_cfg := config.get(key):
            sens = await sensor.new_sensor(sens_cfg)
            cg.add(setter(sens))
